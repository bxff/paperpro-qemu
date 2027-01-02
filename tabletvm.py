#!/usr/bin/env python3
"""Headless reMarkable control over local QMP and UART; optional loopback-only SSH.
The underlying disk must be a synthetic test instance, never a real tablet.
"""
from pathlib import Path
import json
import os
import queue
import re
import select
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parent
# These dimensions describe the upstream modeled native panel, not a
# display scale. Add new boards only after their QEMU machine exists.
WIDTH, HEIGHT = 1620, 2160
MODELS = {
    'remarkable-paper-pro': ('imx8mm-remarkable-paper-pro', WIDTH, HEIGHT),
    # Upstream has a distinct i.MX6SL board; native qualification is separate.
    'remarkable-1': ('imx6sl-remarkable1', 1404, 1872),
    'remarkable-2': ('imx7d-remarkable2', 1404, 1872),
}


def model_geometry(model):
    try:
        return MODELS[model]
    except KeyError:
        raise ValueError(f'unsupported QEMU tablet model: {model}') from None

def isolated_nic(usb=False,wifi_ap=False,service_forward=None,ssh_forward=None,*,rm2=False,rm1_rndis=False):
    if rm1_rndis and (rm2 or not usb or wifi_ap or ssh_forward is not None):
        raise ValueError('RM1 RNDIS requires separate isolated USB-only route')
    board='remarkable2' if rm2 else 'paperpro'
    usb_model='remarkable1-usb-rndis' if rm1_rndis else f'{board}-usb'
    usb_id='rm1-rndis' if rm1_rndis else 'rm2-usb' if rm2 else 'usb-lab'
    wifi_id='rm2-wifi' if rm2 else 'wifi-lab'
    nic=(f'user,model={usb_model},id={usb_id},restrict=on,'
         'net=10.11.99.0/29,host=10.11.99.2,dhcpstart=10.11.99.4') if usb else (
         f'user,model={board}-wifi,id={wifi_id},restrict=on,net=10.11.98.0/24,host=10.11.98.2,dhcpstart=10.11.98.4' if wifi_ap else 'none')
    if ssh_forward is not None:
        if not usb or wifi_ap or type(ssh_forward) is not int or not 1024<=ssh_forward<=65535:
            raise ValueError('SSH requires a valid local USB-only high port')
        # Fixed loopback binding and isolated USB guest/port, never external.
        nic+=f',hostfwd=tcp:127.0.0.1:{ssh_forward}-10.11.99.1:2222'
    if service_forward is None:return nic
    if not (usb or wifi_ap):raise ValueError('a native isolated NIC is required for service forwarding')
    def valid_pair(value):
        return isinstance(value,(list,tuple)) and len(value)==2 and all(type(p) is int and 1<=p<=65535 for p in value)
    if valid_pair(service_forward):pairs=[service_forward]
    elif isinstance(service_forward,(list,tuple)) and 1<=len(service_forward)<=8 and all(valid_pair(p) for p in service_forward):pairs=service_forward
    else:raise ValueError('service_forward must contain valid guest/host TCP port pairs')
    if len({p[0] for p in pairs})!=len(pairs):raise ValueError('duplicate guest service port')
    guest_ip='10.11.99.6' if usb else '10.11.98.100'
    script=ROOT/'ci'/'loopback-forward.py'
    # QEMU executes one fixed local helper per connection; only numeric ports
    # are configurable. The guest still uses the original stock TCP stack.
    for guest_port,host_port in pairs:
        command=' '.join(shlex.quote(a) for a in (sys.executable,str(script),str(host_port)))
        nic+=f',guestfwd=tcp:{guest_ip}:{guest_port}-cmd:{command.replace(chr(44),chr(44)*2)}'
    return nic

class NativeSuspendAborted(RuntimeError):
    """Stock Linux explicitly aborted before a valid suspend/wake cycle."""


class TabletVM:
    def __init__(self, name, *, repo='repo', clock=None, usb=False,
                 wifi_probe=False, wifi_firmware=None, wifi_control=False, wifi_station=False, wifi_ap=False, bt_firmware=None, panel_firmware=None, elan_update=None, nfc_update=None, timeout=2400, artifacts=None, snapshot=False, allow_initial_reboot=False, pcba_revision=None, caam_trace=False, charger_trace=False, wifi_trace=False, power_trace=False, service_forward=None, ssh_forward=None, rm2_socket_port=None, rm2_wifi_socket_port=None, rm2_wifi_identity=None, rm2_wifi_irq_trace=False, rm2_wifi_service_port=None, rm2_wifi_service_forwards=None, rm2_usb_ssh_port=None, rm2_usb_service_forwards=None, rm2_caam=False, rm1_usb_rndis_forwards=None):
        self.name = name
        self.repo = ROOT / repo
        manifest = json.loads((self.repo / 'machines' / name / 'machine.json').read_text())
        self.model = manifest['model']
        self.machine_type, self.width, self.height = model_geometry(self.model)
        # These device properties and native network backends belong to
        # Ferrari. A valid RM2 boot must not be made to appear compatible
        # by quietly accepting another board's peripherals.
        if self.model != 'remarkable-paper-pro' and any((
            usb, wifi_probe, wifi_firmware, wifi_control, wifi_station, wifi_ap,
            bt_firmware, panel_firmware, elan_update, nfc_update, pcba_revision,
            caam_trace, charger_trace, wifi_trace, power_trace,
            service_forward, ssh_forward,
        )):
            raise ValueError('Paper Pro-specific peripherals cannot be enabled for this model')
        if rm2_caam and (self.model != 'remarkable-2' or not snapshot):
            raise ValueError('RM2 CAAM requires isolated RM2 snapshot')
        self.rm2_caam = rm2_caam
        self.artifacts = Path(artifacts or ROOT / 'ci-artifacts' / name).resolve()
        if not self.artifacts.is_relative_to(ROOT):
            raise ValueError('artifact directory must be under laboratory root')
        self.artifacts.mkdir(parents=True, exist_ok=True)
        if rm2_socket_port is not None and (
            self.model != 'remarkable-2' or not snapshot or type(rm2_socket_port) is not int
            or not 1024 <= rm2_socket_port <= 65535
        ):
            raise ValueError('RM2 USB socket requires a disposable RM2 snapshot and high loopback port')
        if rm2_wifi_socket_port is not None and (
            self.model != 'remarkable-2' or not snapshot or
            type(rm2_wifi_socket_port) is not int or
            not 1024 <= rm2_wifi_socket_port <= 65535 or
            rm2_socket_port is not None
        ):
            raise ValueError('RM2 Wi-Fi socket requires a separate disposable RM2 snapshot')
        if any(port is not None and (self.model!='remarkable-2' or not snapshot or
                                    type(port) is not int or not 1024<=port<=65535)
               for port in (rm2_wifi_service_port,rm2_usb_ssh_port)):
            raise ValueError('RM2 userspace transport requires a disposable exact RM2 and high loopback port')
        for forwards,usb_transport in ((rm2_wifi_service_forwards,False),(rm2_usb_service_forwards,True)):
            if forwards is None:continue
            if self.model != 'remarkable-2' or not snapshot or not isinstance(forwards,(list,tuple)) or not 1<=len(forwards)<=8 or not all(isinstance(pair,(list,tuple)) and len(pair)==2 and all(type(port) is int and 1024<=port<=65535 for port in pair) for pair in forwards):
                raise ValueError('RM2 forwarding requires a disposable RM2 snapshot and high ports')
            isolated_nic(usb=usb_transport,wifi_ap=not usb_transport,service_forward=forwards,rm2=True)
        if sum(p is not None for p in (rm2_socket_port,rm2_wifi_socket_port,rm2_wifi_service_port,rm2_wifi_service_forwards,rm2_usb_ssh_port,rm2_usb_service_forwards))>1:
            raise ValueError('choose exactly one isolated RM2 transport')
        if rm1_usb_rndis_forwards is not None:
            if self.model!='remarkable-1' or not snapshot or not isinstance(rm1_usb_rndis_forwards,(list,tuple)) or not 1<=len(rm1_usb_rndis_forwards)<=8 or not all(isinstance(pair,(list,tuple)) and len(pair)==2 and all(type(port) is int and 1024<=port<=65535 for port in pair) for pair in rm1_usb_rndis_forwards):
                raise ValueError('RM1 RNDIS requires disposable RM1 snapshot and high loopback ports')
            isolated_nic(usb=True,service_forward=rm1_usb_rndis_forwards,rm1_rndis=True)
        self.rm1_usb_rndis_forwards=rm1_usb_rndis_forwards
        self.rm2_wifi_service_port=rm2_wifi_service_port
        self.rm2_wifi_service_forwards=rm2_wifi_service_forwards
        self.rm2_usb_ssh_port=rm2_usb_ssh_port
        self.rm2_usb_service_forwards=rm2_usb_service_forwards
        self.rm2_wifi_active=(rm2_wifi_socket_port is not None or rm2_wifi_service_port is not None or rm2_wifi_service_forwards is not None)
        if rm2_wifi_irq_trace and not self.rm2_wifi_active:
            raise ValueError('RM2 WLAN trace requires a native WLAN fixture')
        if rm2_wifi_identity is not None:
            if not self.rm2_wifi_active or not isinstance(rm2_wifi_identity,dict) or set(rm2_wifi_identity)!= {'firmware','clm'}:
                raise ValueError('RM2 WLAN identity needs both local firmware and CLM')
            for identity in rm2_wifi_identity.values():
                if (not isinstance(identity,(tuple,list)) or len(identity)!=2 or
                    type(identity[0]) is not int or not 0<identity[0]<=1024*1024 or
                    not isinstance(identity[1],str) or not re.fullmatch('[0-9a-f]{64}',identity[1])):
                    raise ValueError('invalid RM2 firmware identity')
        self.rm2_wifi_identity = rm2_wifi_identity
        self.rm2_wifi_irq_trace = bool(rm2_wifi_irq_trace)
        self.rm2_wifi_socket_port = rm2_wifi_socket_port
        self.rm2_socket_port = rm2_socket_port
        self.clock = ('icount1' if self.model=='remarkable-2' else 'icount2') if clock is None else clock
        self.usb, self.wifi_probe = usb, wifi_probe
        self.wifi_control = wifi_control
        self.wifi_station = wifi_station
        self.wifi_ap = wifi_ap
        if service_forward is not None and not snapshot:raise ValueError("service forwarding requires a disposable snapshot")
        self.service_forward = service_forward
        if ssh_forward is not None and (not snapshot or not usb):
            raise ValueError('SSH forwarding requires disposable USB snapshot')
        self.ssh_forward = ssh_forward
        if self.wifi_ap and (not self.wifi_station or self.usb): raise ValueError("Wi-Fi AP requires station mode and separate Wi-Fi-only NIC")
        if self.wifi_station and not self.wifi_control: raise ValueError("station control requires command engine")
        self.panel_firmware = Path(panel_firmware).resolve() if panel_firmware else None
        self.bt_firmware = Path(bt_firmware).resolve() if bt_firmware else None
        self.elan_update = Path(elan_update).resolve() if elan_update else None
        self.nfc_update = Path(nfc_update).resolve() if nfc_update else None
        self.wifi_firmware = Path(wifi_firmware).resolve() if wifi_firmware else None
        if self.wifi_firmware and not self.wifi_probe: raise ValueError("firmware fixture requires --wifi-probe")
        if self.wifi_control and not (self.wifi_probe and self.wifi_firmware): raise ValueError("command engine requires a firmware transport fixture")
        self.timeout = timeout
        self.snapshot = snapshot
        self.allow_initial_reboot = allow_initial_reboot
        self.pcba_revision = pcba_revision
        self.caam_trace = caam_trace
        self.charger_trace = charger_trace
        self.wifi_trace = wifi_trace
        self.power_trace = power_trace
        self._guest_ready = False
        self._reset_events = 0
        self.p = None
        self._id = 0
        self._messages = queue.Queue()
        self._serial_bytes = bytearray()
        self._condition = threading.Condition()
        self._stop = threading.Event()
        self._td = None
        self._lock = threading.Lock()

    def __enter__(self):
        try:
            self.start()
            return self
        except BaseException:
            self.close()
            raise

    def __exit__(self, *_):
        self.close()

    def start(self):
        nic = (isolated_nic(usb=True,service_forward=self.rm1_usb_rndis_forwards,rm1_rndis=True)
               if self.rm1_usb_rndis_forwards is not None else
               f'socket,model=remarkable2-usb,id=rm2-usb,listen=127.0.0.1:{self.rm2_socket_port}'
               if self.rm2_socket_port is not None else
               f'socket,model=remarkable2-wifi,id=rm2-wifi,listen=127.0.0.1:{self.rm2_wifi_socket_port}'
               if self.rm2_wifi_socket_port is not None else
               isolated_nic(wifi_ap=True,service_forward=self.rm2_wifi_service_forwards,rm2=True)
               if self.rm2_wifi_service_forwards is not None else
               isolated_nic(wifi_ap=True,service_forward=(8080,self.rm2_wifi_service_port),rm2=True)
               if self.rm2_wifi_service_port is not None else
               isolated_nic(usb=True,service_forward=self.rm2_usb_service_forwards,rm2=True)
               if self.rm2_usb_service_forwards is not None else
               isolated_nic(usb=True,ssh_forward=self.rm2_usb_ssh_port,rm2=True)
               if self.rm2_usb_ssh_port is not None else
               isolated_nic(self.usb,self.wifi_ap,self.service_forward,self.ssh_forward))
        argv = shlex.split(subprocess.check_output(
            ['./eink','run',self.name,'--headless','--dry-run','--','-nic',nic],
            cwd=self.repo, text=True).strip())
        if argv[argv.index('-machine')+1].partition(',')[0] != self.machine_type:
            raise RuntimeError('machine launcher does not match selected model')
        if argv.count('mon:stdio') != 1:
            raise RuntimeError('unexpected board launcher serial configuration')
        if self.pcba_revision is not None:
            if self.pcba_revision not in ('E','F'):raise ValueError('unsupported PCBA revision')
            argv[argv.index('-machine')+1] += f',pcba-revision={self.pcba_revision}'
        if self.rm2_caam:
            argv[argv.index('-machine')+1] += ',caam=on'
        if self.panel_firmware:
            argv[argv.index('-machine')+1] += f',panel-firmware={self.panel_firmware}'
        if self.bt_firmware:
            argv[argv.index('-machine')+1] += f',bt-firmware={self.bt_firmware}'
        if self.elan_update:
            argv[argv.index('-machine')+1] += f',elan-update={self.elan_update}'
        if self.nfc_update:
            argv[argv.index('-machine')+1] += f',nfc-update={self.nfc_update}'
        if self.wifi_probe:
            argv[argv.index('-machine')+1] += ',wifi-probe=on'
            if self.wifi_control: argv[argv.index('-machine')+1] += ',wifi-control=on'
            if self.wifi_station: argv[argv.index('-machine')+1] += ',wifi-station=on'
            if self.wifi_ap: argv[argv.index('-machine')+1] += ',wifi-ap=on'
            if self.wifi_firmware:
                argv[argv.index('-machine')+1] += f',wifi-firmware={self.wifi_firmware}'
        self._td = tempfile.TemporaryDirectory(prefix='paperpro-uart-')
        pipe = Path(self._td.name)/'uart'
        os.mkfifo(str(pipe)+'.in'); os.mkfifo(str(pipe)+'.out')
        self._rx=os.open(str(pipe)+'.out',os.O_RDWR|os.O_NONBLOCK)
        self._tx=os.open(str(pipe)+'.in',os.O_RDWR|os.O_NONBLOCK)
        i=argv.index('mon:stdio')
        argv[i:i+1] = ['chardev:guest-uart','-chardev',f'pipe,id=guest-uart,path={pipe}',
                       '-qmp','stdio','-monitor','none']
        # The optional RM2 wrapper profile supplies a direct-launch clock.
        # CI still owns its explicit clock choice; avoid duplicate -accel or
        # -icount. Reject unexpected duplicates instead of changing semantics.
        for option in ('-accel','-icount'):
            if argv.count(option)>1:raise RuntimeError('duplicate launcher timing option')
            if option in argv:
                if self.model!='remarkable-2':raise RuntimeError('unexpected model-specific timing option')
                idx=argv.index(option)
                del argv[idx:idx+2]
        argv += ['-accel','tcg,thread=single']
        if not self.allow_initial_reboot: argv.append('-no-reboot')
        if self.snapshot: argv.append('-snapshot')
        if self.caam_trace or self.rm2_caam: argv += ['-trace','enable=imx_caam_*']
        if self.rm2_caam: argv += ['-global','imx-caam.rm2-mmio-trace=on']
        if self.charger_trace: argv += ['-trace','enable=rm3_charger_*']
        if self.bt_firmware: argv += ['-trace','enable=rm_bt_*']
        if self.panel_firmware: argv += ['-trace','enable=rm_cumulus_*']
        if self.wifi_trace: argv += ['-trace','enable=w61x_*']
        if self.rm2_wifi_active:
            argv += ['-trace','enable=bcm4343w_power',
                     '-trace','enable=bcm43455_firmware_transfer',
                     '-trace','enable=bcm43455_clm_transfer',
                     '-trace','enable=bcm43455_firmware_rejected',
                     '-trace','enable=bcm4343w_firmware_start',
                     '-trace','enable=bcm4343w_ioctl',
                     '-trace','enable=bcm4343w_event',
                     '-trace','enable=bcm4343w_frame',
                     '-trace','enable=bcm43455_irq',
                     '-object',f'filter-dump,id=rm2-wifi-pcap,netdev=rm2-wifi,file={self.artifacts}/wifi.pcap']
        if self.rm2_wifi_irq_trace: argv += ['-trace','enable=sdhci_sdio_state']
        if self.rm2_wifi_identity:
            for name,(length,digest) in self.rm2_wifi_identity.items():
                argv += ['-global',f'cyw43455-sdio.{name}-size={length}',
                         '-global',f'cyw43455-sdio.{name}-sha256={digest}']
        if self.power_trace: argv += ['-trace','enable=imx8mm_gpc_*']
        if self.clock!='host':
            shift='auto' if self.clock=='auto' else self.clock.removeprefix('icount')
            if shift not in ('auto','1','2','3','4'):
                raise ValueError(f'invalid clock: {self.clock}')
            argv+=['-icount',f'shift={shift},sleep=on']
        if self.usb or self.rm1_usb_rndis_forwards is not None or self.rm2_socket_port is not None or self.rm2_usb_ssh_port is not None or self.rm2_usb_service_forwards is not None:
            netdev = 'rm1-rndis' if self.rm1_usb_rndis_forwards is not None else 'rm2-usb' if self.rm2_socket_port is not None or self.rm2_usb_ssh_port is not None or self.rm2_usb_service_forwards is not None else 'usb-lab'
            argv+=['-object',f'filter-dump,id=usb-pcap,netdev={netdev},file={self.artifacts}/usb.pcap']
        if self.wifi_ap:
            argv+=['-object',f'filter-dump,id=wifi-pcap,netdev=wifi-lab,file={self.artifacts}/wifi.pcap']
        self._stderr=(self.artifacts/'qemu-stderr.log').open('wb')
        self.p = subprocess.Popen(['timeout','--kill-after=10s',str(self.timeout),*argv],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self._stderr,
            text=True,bufsize=1,cwd=self.repo)
        self._uart_thread=threading.Thread(target=self._drain_uart,daemon=True)
        self._qmp_thread=threading.Thread(target=self._drain_qmp,daemon=True)
        self._uart_thread.start(); self._qmp_thread.start()
        hello=self._messages.get(timeout=30)
        if not isinstance(hello,dict) or 'QMP' not in hello:
            raise RuntimeError(f'QMP initialization failed: {hello}')
        self.request('qmp_capabilities')
        return self

    def _drain_uart(self):
        with (self.artifacts/'guest-serial.log').open('wb') as f:
            while not self._stop.is_set():
                if select.select([self._rx],[],[],.1)[0]:
                    try: data=os.read(self._rx,65536)
                    except BlockingIOError: continue
                    if data:
                        f.write(data); f.flush()
                        with self._condition:
                            self._serial_bytes.extend(data)
                            self._condition.notify_all()

    def _drain_qmp(self):
        try:
            for line in self.p.stdout:
                response=json.loads(line)
                if response.get('event')=='RESET' and response.get('data',{}).get('guest',False):
                    self._reset_events += 1
                self._messages.put(response)
        finally:
            self._messages.put(None)

    def _verify_reset_count(self):
        maximum=1 if self.allow_initial_reboot else 0
        if self._reset_events>maximum or (self._guest_ready and self._reset_events>self._ready_reset_count):
            raise RuntimeError("unexpected guest reboot")

    def request(self, cmd, args=None, timeout=30):
        with self._lock:
            if cmd not in ('quit','qmp_capabilities'):self._verify_reset_count()
            if not self.p or self.p.poll() is not None:
                raise RuntimeError('VM not running')
            self._id+=1; ident=self._id
            req={'execute':cmd,'id':ident}
            if args is not None: req['arguments']=args
            self.p.stdin.write(json.dumps(req)+'\n'); self.p.stdin.flush()
            deadline=time.monotonic()+timeout
            while True:
                left=deadline-time.monotonic()
                if left<=0: raise TimeoutError(f'QMP {cmd}')
                response=self._messages.get(timeout=left)
                if response is None: raise RuntimeError('QEMU closed QMP')
                if response.get('id')!=ident: continue
                if 'error' in response: raise RuntimeError(str(response['error']))
                return response.get('return')

    def status(self): return self.request('query-status')

    def wait_serial(self, pattern, *, after=0, timeout=600):
        rexp=re.compile(pattern,re.MULTILINE)
        deadline=time.monotonic()+timeout
        with self._condition:
            while True:
                self._verify_reset_count()
                text=bytes(self._serial_bytes[after:]).decode(errors='replace').replace('\r','')
                match=rexp.search(text)
                if match: return text,match
                if self.p.poll() is not None: raise RuntimeError('VM stopped before '+pattern)
                left=deadline-time.monotonic()
                if left<=0: raise TimeoutError('guest serial: '+pattern)
                self._condition.wait(min(left,.5))

    def wait_guest(self, timeout=900):
        self.wait_serial(r'root@[^\n]*# ',timeout=timeout)
        self._ready_reset_count=self._reset_events
        self._guest_ready=True
        return self.guest_run('if test -f /etc/systemd/system/dot-lab-diag.service; then systemctl stop --no-block dot-lab-diag.service; fi; echo guest-ready',timeout=90)

    def serial(self, line):
        if '\n' in line or '\r' in line:
            raise ValueError('one serial line at a time')
        data=(line+'\r').encode()
        while data:
            if not select.select([],[self._tx],[],10)[1]: raise TimeoutError('UART write')
            data=data[os.write(self._tx,data):]

    def guest_run(self, command, timeout=90):
        """Capture real guest command status/output; echo lines cannot match sentinels."""
        marker='DOTCI_'+uuid.uuid4().hex
        with self._condition: pos=len(self._serial_bytes)
        # Quote the complete command so shell metacharacters cannot swallow the end marker.
        self.serial(f"printf '\\n{marker}_BEGIN\\n'; sh -c {shlex.quote(command)}; "
                    f"printf '\\n{marker}_END:%d\\n' $?")
        text,match=self.wait_serial(r'^'+marker+r'_END:(\d+)$',after=pos,timeout=timeout)
        begin=re.search(r'^'+marker+r'_BEGIN$',text,re.MULTILINE)
        if begin is None: raise RuntimeError('guest marker lost')
        return {'returncode':int(match.group(1)), 'stdout':text[begin.end():match.start()].strip()}

    def wait_guest_command(self, command, *, contains=None, timeout=900, interval=2):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            result=self.guest_run(command,timeout=min(90,max(1,deadline-time.monotonic())))
            if result['returncode']==0 and (contains is None or contains in result['stdout']):
                return result
            time.sleep(interval)
        raise TimeoutError(f'guest condition not met: {command}')

    def suspend_resume(self, mode, wake, timeout=300):
        # The stock power manager can abort a legal request while a native
        # alarm or display PMIC transaction is active. Record each aborted
        # attempt and retry only a completed native abort, not a hang,
        # unexplained/spontaneous wake, wrong IRQ or reboot.
        for attempt in range(1, 4):
            try:
                result = self._suspend_resume_once(mode, wake, timeout)
                result['attempts'] = attempt
                return result
            except NativeSuspendAborted as exc:
                with (self.artifacts/'native-suspend-aborts.jsonl').open('a') as f:
                    f.write(json.dumps({'mode': mode, 'wake': wake,
                                        'attempt': attempt, 'detail': str(exc)})+'\n')
                if attempt == 3:
                    raise
                self._verify_reset_count()
                self.guest_run('sleep 2', timeout=90)

    def _suspend_resume_once(self, mode, wake, timeout=300):
        """Verify a real stock kernel suspend/exit sequence in a disposable VM.
        This explicitly tests the native sysfs path, not UI idle settings.
        """
        if not self.snapshot or mode not in ('freeze','mem') or wake not in ('key','rtc'):
            raise ValueError('suspend test requires a disposable snapshot and known mode/wake')
        result=self.guest_run(f"grep -w {mode} /sys/power/state && dmesg -n 7",timeout=180)
        if result['returncode']:raise RuntimeError('stock kernel suspend mode unavailable')
        mem_sleep=self.guest_run('cat /sys/power/mem_sleep 2>/dev/null || true',timeout=120)['stdout']
        # Launch firmware's stock EPD PMIC explicitly refuses suspend while
        # VCOM is active or the delayed VPDD shutdown timer is running. Wait
        # for the real driver to finish, without touching regulator state.
        pmic = '/sys/bus/i2c/devices/1-0048/vpdd_timeout_ms'
        detect=self.guest_run(f'test -r {pmic}',timeout=90)
        if detect['returncode']==0:
            self.wait_guest_command(f'test "$(cat {pmic})" = 0 && echo native-vpdd-idle',
                                    contains='native-vpdd-idle',timeout=180)
        if wake=='rtc':
            result=self.guest_run("test -w /sys/class/rtc/rtc0/wakealarm && echo 0 > /sys/class/rtc/rtc0/wakealarm && echo +10 > /sys/class/rtc/rtc0/wakealarm",timeout=180)
            if result['returncode']:raise RuntimeError('stock kernel RTC wakealarm unavailable')
        marker='DOTSUSPEND_'+uuid.uuid4().hex
        with self._condition: pos=len(self._serial_bytes)
        self.serial(f"printf '\\n{marker}_BEGIN\\n'; sync; echo {mode} > /sys/power/state; printf '\\n{marker}_END:%d\\n' $?")
        try:
            text,_=self.wait_serial(r'PM: suspend entry',after=pos,timeout=timeout)
            if wake=='key':
                # A sleep result returned before the requested wake is a failure.
                time.sleep(3)
                with self._condition:
                    current=bytes(self._serial_bytes[pos:]).decode(errors='replace').replace('\r','')
                if 'PM: suspend exit' in current or re.search(r'^'+marker+r'_END:',current,re.MULTILINE):
                    if ('PM: suspend exit' in current and
                        'Some devices failed to suspend, or early wake event detected' in current):
                        abort_text, abort_status = self.wait_serial(r'^'+marker+r'_END:(\d+)$',after=pos,timeout=90)
                        if int(abort_status.group(1)):
                            raise NativeSuspendAborted(abort_text[-3000:])
                    raise RuntimeError('guest resumed before the requested wake')
                self.key('power')
            text,match=self.wait_serial(r'^'+marker+r'_END:(\d+)$',after=pos,timeout=timeout)
            # The kernel console can flush its PM exit line after the
            # synchronous sysfs write has already returned on the UART.
            # Require both independent observations, in either order.
            if 'PM: suspend exit' not in text:
                text,_=self.wait_serial(r'PM: suspend exit',after=pos,timeout=90)
            if int(match.group(1)) and 'PM: suspend exit' in text and 'Some devices failed to suspend, or early wake event detected' in text:
                raise NativeSuspendAborted(text[-3000:])
            if int(match.group(1)) or 'PM: suspend exit' not in text or re.search(r'failed to suspend|suspend abort|aborted suspend|Freezing of tasks failed',text,re.I):
                raise RuntimeError('stock suspend/exit did not succeed: '+text[-1500:])
            self._verify_reset_count()
            result=self.guest_run('echo resumed && cat /proc/uptime',timeout=180)
            if result['returncode'] or 'resumed' not in result['stdout']:
                raise RuntimeError('stock guest shell did not resume')
            reason=self.guest_run("i=$(cat /sys/power/pm_wakeup_irq 2>/dev/null); echo wakeup-irq:$i; case \"$i\" in ''|*[!0-9]*) ;; *) grep -E \"^[[:space:]]*$i:\" /proc/interrupts || true;; esac",timeout=120)
            required_irq='snvs-powerkey' if wake=='key' else 'rtc alarm'
            if reason['returncode'] or required_irq not in reason['stdout']:
                raise RuntimeError('wrong or unattributed kernel wake source: '+reason['stdout'])
            return {'mode':mode,'mem_sleep':mem_sleep,'requested_wake':wake,'native_suspend_entry':True,'native_suspend_exit':True,'kernel_wakeup_irq':reason['stdout'],'reboot':False}
        except NativeSuspendAborted:
            # A completed native abort needs no emergency power-key input.
            self._verify_reset_count()
            raise
        except BaseException:
            # Fail the scenario even if emergency wake restores the guest.
            if self.p and self.p.poll() is None:
                try:self.key('power')
                except Exception:pass
            raise
        finally:
            if wake=='rtc' and self.p and self.p.poll() is None:
                try:self.guest_run('echo 0 > /sys/class/rtc/rtc0/wakealarm',timeout=30)
                except Exception:pass

    def stock_rpmb(self,timeout=600):
        """Exercise native authenticated eMMC RPMB on a disposable emulator.
        No physical hardware or real device keys are involved. The random
        test key lives only in the snapshot's temporary directory.
        """
        if not self.snapshot:
            raise ValueError('RPMB test requires a disposable synthetic snapshot')
        command=r"""set -e
dev=/dev/mmcblk0rpmb
test -e "$dev" && command -v mmc >/dev/null
d=$(mktemp -d /tmp/dot-rpmb.XXXXXX)
trap 'rm -rf "$d"' 0
umask 077
dd if=/dev/urandom of="$d/key" bs=32 count=1 2>/dev/null
dd if=/dev/urandom of="$d/wrong" bs=32 count=1 2>/dev/null
dd if=/dev/urandom of="$d/a" bs=256 count=1 2>/dev/null
dd if=/dev/urandom of="$d/b" bs=256 count=1 2>/dev/null
if mmc rpmb read-counter "$dev" >/dev/null 2>&1; then
  echo 'RPMB already provisioned; refusing test programming'; exit 1
fi
mmc rpmb write-key "$dev" "$d/key" >/dev/null
counter() { mmc rpmb read-counter "$dev" | sed -n 's/^Counter value: 0x//p'; }
initial=$(counter); test "$initial" = 00000000
mmc rpmb write-block "$dev" 0x02 "$d/a" "$d/key" >/dev/null
test "$(counter)" = 00000001
mmc rpmb write-block "$dev" 0x03 "$d/b" "$d/key" >/dev/null
test "$(counter)" = 00000002
cat "$d/a" "$d/b" > "$d/expected"
mmc rpmb read-block "$dev" 0x02 2 "$d/read" "$d/key" >/dev/null
cmp "$d/expected" "$d/read"
if mmc rpmb read-block "$dev" 0x02 2 "$d/wrongread" "$d/wrong" >/dev/null 2>&1; then
  echo 'Wrong-key verified read unexpectedly succeeded'; exit 1
fi
if mmc rpmb write-block "$dev" 0x02 "$d/b" "$d/wrong" >/dev/null 2>&1; then
  echo 'Wrong-key write unexpectedly succeeded'; exit 1
fi
if mmc rpmb write-key "$dev" "$d/wrong" >/dev/null 2>&1; then
  echo 'Key reprogramming unexpectedly succeeded'; exit 1
fi
test "$(counter)" = 00000002
mmc rpmb read-block "$dev" 0x02 2 "$d/read2" "$d/key" >/dev/null
cmp "$d/expected" "$d/read2"
echo 'Native RPMB authenticated data, two-block read, monotonic counter and wrong-key/reprogram rejection verified'
"""
        # UART accepts one shell line. Preserve separators via a single
        # encoded shell command without including any generated key bytes.
        import base64
        encoded=base64.b64encode(command.encode()).decode()
        r=self.guest_run(f"printf %s {encoded} | (if command -v base64 >/dev/null; then base64 -d; else openssl base64 -d -A; fi) | sh",timeout=timeout)
        if r['returncode'] or 'Native RPMB authenticated data' not in r['stdout']:
            raise RuntimeError('native RPMB test failed: '+r['stdout'])
        return r

    def power_milestone(self, label):
        if not self.power_trace:
            return
        state = {'label': label}
        for name in ('gpc-pending-mask','gpc-armed-mask','gpc-sleeping-mask'):
            state[name]=self.request('qom-get',{'path':'/machine/soc','property':name})
        with (self.artifacts/'gpc-wake-milestones.jsonl').open('a') as output:
            output.write(json.dumps(state,separators=(',',':'))+'\n')
        return state

    def stock_slumber_resume(self,timeout=600):
        """Restore the original autosleep service in a disposable VM only."""
        if not self.snapshot:
            raise ValueError('stock slumber test requires a disposable snapshot')
        identity=self.guest_run("grep -Fx 'IMG_VERSION=\"3.14.1.10\"' /usr/lib/os-release",timeout=90)
        legacy_hooks=identity['returncode']==0
        restore=("set -e; systemctl stop xochitl && mount -o remount,rw / && "
                 "for u in sleep.target suspend.target hibernate.target hybrid-sleep.target "
                 "suspend-then-hibernate.target remarkable-enable-slumber.timer remarkable-enable-slumber.service; "
                 "do p=/etc/systemd/system/$u; if test \"$(readlink $p)\" = /dev/null; then rm $p || exit 1; fi; done; "
                 "mount -o remount,ro / && systemctl daemon-reload && "
                 "p=/home/root/.config/remarkable/xochitl.conf; "
                 "if test -f \"$p\"; then sed -i '/^LightSleepEnabled=false$/d; /^IdleSuspendDelay=86400000$/d; /^LightSleepDelay=86400000$/d' \"$p\"; fi; "
                 "systemctl cat remarkable-enable-slumber.service | grep -F 'echo mem > /sys/power/autosleep' && "
                 "systemctl start --no-block xochitl && dmesg -n 7")
        result=self.guest_run(restore,timeout=300)
        if result['returncode']:
            raise RuntimeError('cannot restore stock slumber units: '+result['stdout'])
        self.wait_guest_command('systemctl is-active xochitl | grep -Fx active',timeout=900)
        with self._condition: pos=len(self._serial_bytes)
        self.serial('systemctl start --no-block remarkable-enable-slumber.service')
        try:
            # The native autosleep service may attempt suspend while a
            # transient wake lock exists. The kernel can abort freezing,
            # report an exit, then retry. Do not confuse that first attempt
            # with actual deep suspend. The last emitted pre-sleep console
            # message occurs after both task-freeze phases. The stock sleep
            # monitor logs may be buffered until the console resumes.
            entered=r'printk: Suspending console\(s\)'
            try:
                self.wait_serial(entered,after=pos,timeout=60)
            except TimeoutError:
                # Stock screen-on wake locks may inhibit automatic sleep. Use
                # the ordinary real power input, not a kernel state write.
                self.key('power')
                self.wait_serial(entered,after=pos,timeout=timeout)
            time.sleep(3)
            with self._condition:
                current=bytes(self._serial_bytes[pos:]).decode(errors='replace').replace('\r','')
                # Only a wake following the real sleep-monitor entry counts.
                final_entry=current.rfind('printk: Suspending console(s)')
            if final_entry < 0 or 'PM: suspend exit' in current[final_entry:]:
                raise RuntimeError('stock slumber exited before requested wake')
            # Ignore earlier aborted suspend/exit pairs when waiting for the
            # requested power-key wake.
            with self._condition: pos=len(self._serial_bytes)
            before_power=self.power_milestone('before-requested-wake')
            self.key('power')
            self.power_milestone('after-requested-key')
            resume_text,_=self.wait_serial(r'PM: suspend exit',after=pos,timeout=timeout)
            self.power_milestone('native-suspend-exit')
            modern_monitor = ('Enter autosleep' in current[final_entry:]+resume_text and
                              'Exit AUTOSLEEP' in resume_text)
            # Launch firmware predates sleep-monitor's newer log strings.
            # Its original systemd hooks and kernel deep entry are observable
            # instead; still require genuine all-core gating and native IRQ.
            launch_monitor = (legacy_hooks and before_power is not None and
                              before_power['gpc-sleeping-mask']==15 and
                              'sleep-00-slumber.sh: Stopping slumber' in current and
                              'sleep-wakesources.sh: Configuring sleep wakeup' in current and
                              'PM: suspend entry (deep)' in current and
                              'Some devices failed to suspend' not in current[final_entry:]+resume_text)
            if not (modern_monitor or launch_monitor):
                raise RuntimeError('stock sleep monitor did not confirm deep autosleep')
            self._verify_reset_count()
            if launch_monitor:
                # The original launch sleep-00-slumber hook records the
                # pre-suspend state, disables autosleep, then restores it
                # asynchronously after kernel resume. Wait for that actual
                # hook, not just PM suspend exit.
                self.wait_serial(r'sleep-00-slumber\.sh: Restoring slumber',after=pos,timeout=180)
                self.wait_guest_command('grep -Fx mem /tmp/autosleep.state && test "$(cat /sys/power/autosleep)" = mem && echo launch-slumber-restored',contains='launch-slumber-restored',timeout=180)
            wake=self.guest_run("a=$(cat /sys/power/autosleep); echo off > /sys/power/autosleep; "
                                "echo stock-autosleep:$a; systemctl show -p Result remarkable-enable-slumber.service; "
                                "i=$(cat /sys/power/pm_wakeup_irq); grep -E \"^[[:space:]]*$i:\" /proc/interrupts; "
                                "test \"$a\" = mem",timeout=180)
            if wake['returncode'] or 'snvs-powerkey' not in wake['stdout'] or 'Result=success' not in wake['stdout']:
                raise RuntimeError('stock slumber/wake not verified: '+wake['stdout'])
            if launch_monitor:
                # The launch release starts asynchronous stock resume hooks
                # (including restoring the power button and WLAN). Do not
                # request shutdown while those are still running.
                self.wait_serial(r'sleep-button\.sh: De-inhibit power button',after=pos,timeout=180)
                self.wait_guest_command('systemctl is-active xochitl | grep -Fx active', timeout=180)
                self.guest_run('sleep 8',timeout=180)
            return {'native_autosleep':True,'native_suspend_entry':True,'native_suspend_exit':True,
                    'monitor':'legacy stock hooks and all-core gating' if launch_monitor else 'stock sleep monitor',
                    'wake':wake['stdout'],'reboot':False}
        except BaseException:
            if self.p and self.p.poll() is None:
                try:self.key('power')
                except Exception:pass
            raise
        finally:
            if self.p and self.p.poll() is None:
                try:self.guest_run('echo off > /sys/power/autosleep',timeout=30)
                except Exception:pass

    def _absolute(self,x,y):
        if not (0<=x<self.width and 0<=y<self.height): raise ValueError('coordinate outside panel')
        return [{'type':'abs','data':{'axis':'x','value':round(x*32767/(self.width-1))}},
                {'type':'abs','data':{'axis':'y','value':round(y*32767/(self.height-1))}}]

    @staticmethod
    def _btn(down): return {'type':'btn','data':{'button':'left','down':down}}

    @staticmethod
    def _key(code,down): return {'type':'key','data':{'down':down,'key':{'type':'qcode','data':code}}}

    def input(self, events): return self.request('input-send-event',{'events':events})

    def key(self, code, hold=200):
        if code=='power': return self.request('send-key',{'keys':[{'type':'qcode','data':code}],'hold-time':hold})
        return self.input([self._key(code,True),self._key(code,False)])

    def tap(self,x,y,hold=.3):
        self.key('t'); self.input(self._absolute(x,y)+[self._btn(True)]);
        time.sleep(hold); self.input([self._btn(False)])

    def drag(self,points,*,pen=False,interval=.08):
        self.key('p' if pen else 't')
        self.input(self._absolute(*points[0])+[self._btn(True)])
        for pt in points[1:]:
            time.sleep(interval); self.input(self._absolute(*pt))
        self.input([self._btn(False)])

    def set_pen(self,pressure=3072,tilt_x=0,tilt_y=0,eraser=False):
        for prop,value in {'pen-pressure':pressure,'pen-tilt-x':tilt_x,'pen-tilt-y':tilt_y,'pen-inverted':eraser}.items():
            self.request('qom-set',{'path':'/machine/digitizer','property':prop,'value':value})

    def multitouch(self,kind,contacts):
        if kind not in ('begin','update','end','cancel'): raise ValueError(kind)
        events=[]
        for slot,x,y in contacts:
            if not 0<=slot<10: raise ValueError(slot)
            base={'slot':slot,'tracking-id':slot+1 if kind in ('begin','update') else -1}
            events.append({'type':'mtt','data':dict(base,type=kind,axis='x',value=0)})
            if kind in ('begin','update'):
                for axis in self._absolute(x,y):
                    events.append({'type':'mtt','data':dict(base,type='data',**axis['data'])})
        self.input(events)

    def screenshot(self,name):
        path=(self.artifacts/name).resolve()
        if not path.is_relative_to(self.artifacts): raise ValueError('invalid screenshot path')
        self.request('screendump',{'filename':str(path)},timeout=60)
        return path

    def shutdown(self,timeout=120):
        self.serial('sync; systemctl poweroff')
        try: self.p.wait(timeout=timeout)
        except subprocess.TimeoutExpired: raise TimeoutError('guest did not power off')

    def close(self):
        if self.p and self.p.poll() is None:
            try: self.request('quit',timeout=10)
            except Exception: self.p.terminate()
            try: self.p.wait(timeout=15)
            except subprocess.TimeoutExpired: self.p.kill();self.p.wait()
        self._stop.set()
        if getattr(self,'_uart_thread',None): self._uart_thread.join(timeout=1)
        if getattr(self,'_qmp_thread',None): self._qmp_thread.join(timeout=1)
        for fd in ('_rx','_tx'):
            if hasattr(self,fd): os.close(getattr(self,fd))
        if getattr(self,'_stderr',None): self._stderr.close()
        if self._td: self._td.cleanup()
