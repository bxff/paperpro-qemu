#!/usr/bin/env python3
"""Stock reMarkable/real Weft receiver test bridge, synthetic isolated guest only.
Fixed JSON operations; no arbitrary guest commands. No real account or secrets.
"""
import argparse,base64,struct,hashlib,importlib.util,json,re,sys,threading,time,uuid,zlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'ui-inspector')]
from tabletvm import TabletVM
from controller import UIController
from uart_client import UartClient

def load_case(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/'ci'/f'{name}.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
case=load_case('run-case');native=load_case('native-ui-case')
LIBRARY='/home/root/.local/share/remarkable/xochitl'
WORK='/home/root/.local/state/weft-qemu-test'
RM1_VERSION='3.30.0.119'
RM1_PACKAGE='f8afd485c2d14b561b4777602e52c110e544b212210396bf05e8f04b9b3c2b73'
RM1_ROOT='beb8e41ac772c5d86382fe086b3dc923bfb3f857926a77f7da1fb723e8dd966d'
RM1_BOOT='cd15a33616c6cbdf592fcdc5f1241b09cd2f495e05ccbce99dea173576f0a270'
RM1_XOCHITL='9383c5ef0837dc33a5185c026f20ba806772f8957a181f016ec8dc391e1bd2db'
RM1_SYNC='4fd7ce01da760cac730dd64fe8c1256471e01fe4a410da9af8572503b82483f8'
RM1_PROFILE='weft-dbus-profile=current-metadata-drift'
RM1_DHCP_UNIT='usb-ethernet-udhcpd-usb0.service'
RM1_DHCP_UNIT_PATH='/usr/lib/systemd/system/'+RM1_DHCP_UNIT
RM1_DHCP_UNIT_SHA='5a95fa3aa800dc69119988e79d7ce78a202cbcbef03dac8bb4a40c9cae60bd96'
RM1_DHCP_CONFIG='/etc/udhcpd-usb0.conf'
RM1_DHCP_CONFIG_SHA='e9165e28e701f3bb009283d5afc51c03a7646a7b1c0cec426aae5e2d38cc5025'
UUID=r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'

def private_origin(url):
    parsed=urlsplit(url)
    if parsed.scheme!='http' or parsed.hostname!='127.0.0.1' or not parsed.port or parsed.username or parsed.password or parsed.path not in ('','/') or parsed.query or parsed.fragment:
        raise ValueError('exact isolated loopback relay HTTP origin required')
    return parsed.port

def relative_page(value):
    if not isinstance(value,str) or not re.fullmatch(f'{UUID}/{UUID}\\.rm',value):raise ValueError('expected native document/page UUIDs')
    return value

def emit(value):print(json.dumps(value,separators=(',',':')),flush=True)
def checked(vm,command,timeout=180):return native.checked(vm,command,timeout=timeout)

def read_page(vm,value):
    path=LIBRARY+'/'+relative_page(value)
    command=(f"if ! test -f {path}; then exit 3; fi; cp {path} /tmp/weft-qemu-page.rm && "
             "printf 'PAGE_SHA ' && sha256sum /tmp/weft-qemu-page.rm && "
             "printf 'PAGE_B64_BEGIN\\n' && (base64 /tmp/weft-qemu-page.rm 2>/dev/null || openssl base64 -in /tmp/weft-qemu-page.rm) && printf '\\nPAGE_B64_END\\n'")
    r=vm.guest_run(command,timeout=180)
    if r['returncode']==3:return None
    if r['returncode']!=0:raise RuntimeError('native page read failed')
    lines=r['stdout'].splitlines()
    digests=[match for line in lines if (match:=re.fullmatch(r'PAGE_SHA ([0-9a-f]{64})\s+/tmp/weft-qemu-page.rm',line))]
    if len(digests)!=1 or lines.count('PAGE_B64_BEGIN')!=1 or lines.count('PAGE_B64_END')!=1:raise ValueError('native page transfer framing invalid')
    begin,end=lines.index('PAGE_B64_BEGIN'),lines.index('PAGE_B64_END')
    if begin>=end:raise ValueError('native page transfer marker ordering invalid')
    digest=digests[0];raw=base64.b64decode(''.join(lines[begin+1:end]),validate=True)
    if hashlib.sha256(raw).hexdigest()!=digest.group(1):raise ValueError('native page bytes did not match guest digest')
    return {'sha256':digest.group(1),'base64':base64.b64encode(raw).decode('ascii')}

def read_dense_page(vm,value):
    """Read a disposable native page via bounded compressed UART, outside timing."""
    path=LIBRARY+'/'+relative_page(value)
    copy='/tmp/weft-qemu-perf-copy.rm'
    packed=copy+'.gz'
    command=(f"if ! test -f {path}; then exit 3; fi; "
             f"cp {path} {copy} && n=$(wc -c < {copy}) && "
             f"test \"$n\" -gt 0 && test \"$n\" -le 8388608 && "
             f"gzip -c {copy} > {packed} && "
             f"printf 'PAGE_SHA ' && sha256sum {copy} && "
             f"printf 'PAGE_B64_BEGIN\\n' && "
             f"(base64 {packed} 2>/dev/null || openssl base64 -in {packed}) && "
             f"printf '\\nPAGE_B64_END\\n' && rm -f {copy} {packed}")
    r=vm.guest_run(command,timeout=480)
    if r['returncode']==3:return None
    if r['returncode']!=0:raise RuntimeError(f"compressed synthetic page transfer failed (guest status {r['returncode']})")
    lines=r['stdout'].splitlines()
    digests=[m.group(1) for line in lines if (m:=re.fullmatch(r'PAGE_SHA ([0-9a-f]{64})\s+'+re.escape(copy),line))]
    if len(digests)!=1 or lines.count('PAGE_B64_BEGIN')!=1 or lines.count('PAGE_B64_END')!=1:
        raise ValueError('compressed page transfer framing invalid')
    begin,end=lines.index('PAGE_B64_BEGIN'),lines.index('PAGE_B64_END')
    if begin>=end:raise ValueError('compressed page transfer marker ordering invalid')
    encoded=''.join(lines[begin+1:end])
    if len(encoded)>12*1024*1024:raise ValueError('compressed page transfer oversized')
    compressed=base64.b64decode(encoded,validate=True)
    decoder=zlib.decompressobj(wbits=31)
    raw=decoder.decompress(compressed,8*1024*1024+1)
    if not decoder.eof or decoder.unused_data or len(raw)>8*1024*1024:
        raise ValueError('compressed page exceeds bound or has invalid framing')
    if hashlib.sha256(raw).hexdigest()!=digests[0]:raise ValueError('compressed page digest mismatch')
    return {'sha256':digests[0],'base64':base64.b64encode(raw).decode('ascii')}

def page_inventory(vm,value):
    relative=relative_page(value)
    doc=relative.split('/')[0]
    # Only this disposable synthetic notebook, never other library data.
    command=(f"printf 'PAGE_INVENTORY_BEGIN\\n' && find {LIBRARY}/{doc} -maxdepth 1 -type f -name '*.rm' -exec sha256sum {{}} \\; && "
             "printf 'PAGE_INVENTORY_END\\n'")
    r=vm.guest_run(command,timeout=180)
    if r['returncode']!=0:raise RuntimeError('native inventory failed')
    lines=r['stdout'].splitlines()
    if lines.count('PAGE_INVENTORY_BEGIN')!=1 or lines.count('PAGE_INVENTORY_END')!=1:
        raise ValueError('native inventory framing invalid')
    begin,end=lines.index('PAGE_INVENTORY_BEGIN'),lines.index('PAGE_INVENTORY_END')
    if begin>=end:raise ValueError('native inventory marker ordering invalid')
    rows=[]
    for line in lines[begin+1:end]:
        m=re.fullmatch(r'([0-9a-f]{64})\s+'+re.escape(LIBRARY+'/'+doc+'/')+f'({UUID}\\.rm)',line)
        if m:rows.append({'sha256':m.group(1),'relative':doc+'/'+m.group(2)})
    if len(rows)>16:raise ValueError('unexpected synthetic document page count')
    return sorted(rows,key=lambda row:row['relative'])

def validate_elf(raw,model,limit):
    # Require the native ABI and static Linux ELF for this exact board.
    expected={'remarkable-paper-pro':(2,183),'remarkable-2':(1,40),'remarkable-1':(1,40)}[model]
    if not 4096<=len(raw)<=limit or raw[:4]!=b'\x7fELF' or raw[4:6]!=bytes((expected[0],1)) or int.from_bytes(raw[18:20],'little')!=expected[1]:
        raise ValueError('wrong native Linux ELF for '+model)
    if expected[0]==1:
        if int.from_bytes(raw[36:40],'little')&0xff000600!=0x05000400:raise ValueError('ARM EABI5 hard-float required')
        phoff,entsize,n=struct.unpack_from('<I',raw,28)[0],*struct.unpack_from('<HH',raw,42)
        minimum=32
    else:
        phoff,entsize,n=struct.unpack_from('<Q',raw,32)[0],*struct.unpack_from('<HH',raw,54)
        minimum=56
    if n<1 or entsize<minimum or phoff+entsize*n>len(raw):raise ValueError('invalid program headers')
    if any(struct.unpack_from('<I',raw,phoff+i*entsize)[0]==3 for i in range(n)):raise ValueError('static executable required')

def exact_owner(vm,unit,path,digest):
    import shlex
    raw=checked(vm,'busctl --system call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus GetNameOwner s no.remarkable.sync').strip()
    m=re.fullmatch(r's "(:[0-9]+\.[0-9]+)"',raw)
    if not m:raise ValueError('actual sync owner missing')
    owner=m[1];pid=checked(vm,'systemctl show -p MainPID --value '+unit).strip()
    if not re.fullmatch(r'[1-9][0-9]*',pid):raise ValueError('sync unit inactive')
    actual=checked(vm,'busctl --system call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus GetConnectionUnixProcessID s '+shlex.quote(owner)).strip()
    if actual!='u '+pid:raise ValueError('sync owner PID does not match unit')
    checked(vm,'test "$(readlink /proc/'+pid+'/exe)" = '+shlex.quote(path)+f" && printf '%s  /proc/{pid}/exe\\n' {digest} | sha256sum -c -")
    return {'owner':owner,'pid':int(pid),'binary_sha256':digest}

def rm1_stock_excluded(vm):
    checked(vm,"test $(systemctl show -p MainPID --value rm-sync.service) = 0 && test $(systemctl show -p ControlPID --value rm-sync.service) = 0 && test $(systemctl show -p ActiveState --value rm-sync.service) = inactive && case $(systemctl show -p UnitFileState --value rm-sync.service) in masked|masked-runtime) true;; *) false;; esac")

def rm1_dhcp_identity_command():
    enabled='/etc/systemd/system/multi-user.target.wants/'+RM1_DHCP_UNIT
    return (f'test -e {enabled} && '
            f"printf '%s  %s\\n' {RM1_DHCP_UNIT_SHA} {RM1_DHCP_UNIT_PATH} {RM1_DHCP_UNIT_SHA} {enabled} {RM1_DHCP_CONFIG_SHA} {RM1_DHCP_CONFIG} | sha256sum -c - && "
            f"case $(systemctl show -p FragmentPath --value {RM1_DHCP_UNIT}) in {RM1_DHCP_UNIT_PATH}|/lib/systemd/system/{RM1_DHCP_UNIT}) true;; *) false;; esac")

def rm1_rndis_preflight_diagnostic(vm,payload_url):
    # Failure-only metadata. It never turns a failed preflight into a pass.
    # All commands are fixed predicates or return bounded stock unit names.
    if not re.fullmatch(r'http://10\.11\.99\.6:8081/[0-9a-f]{32}/perf-probe',payload_url):raise ValueError('unexpected isolated diagnostics payload')
    tests={
        'udc_configured':'test "$(cat /sys/class/udc/ci_hdrc.0/state)" = configured',
        'usb0_carrier':'test "$(cat /sys/class/net/usb0/carrier)" = 1',
        'stock_usb0_ip':'ip -4 addr show dev usb0 | grep -F "10.11.99.1/29"',
        'stock_dhcp_files_verified':rm1_dhcp_identity_command(),
        'expected_dhcp_unit_active':'systemctl is-active --quiet '+RM1_DHCP_UNIT,
    }
    out={'status':'preflight-failed','configured_clock':'icount2','predicates':{},'qom':{},'usb_dhcp_unit_states':[]}
    for key,cmd in tests.items():
        try:out['predicates'][key]=vm.guest_run(cmd,timeout=15)['returncode']==0
        except (RuntimeError,TimeoutError,ValueError):out['predicates'][key]=None
    try:
        raw=vm.guest_run('systemctl show '+RM1_DHCP_UNIT+' -p LoadState -p ActiveState --no-pager',timeout=15)
        out['expected_dhcp_unit_states']=[line for line in raw['stdout'].splitlines() if re.fullmatch(r'(?:LoadState=(?:loaded|not-found|masked|error|bad-setting)|ActiveState=(?:active|inactive|failed|activating|deactivating|reloading|maintenance))',line)]
    except (RuntimeError,TimeoutError,ValueError):out['expected_dhcp_unit_states']=None
    try:
        raw=vm.guest_run("systemctl list-units --all --type=service --no-legend --plain --no-pager | awk 'tolower($1) ~ /(dhcp|usb|rndis)/ {print $1, $2, $3}'",timeout=15)
        if raw['returncode']==0:
            out['usb_dhcp_unit_states']=[line for line in raw['stdout'].splitlines() if re.fullmatch(r'[A-Za-z0-9_.@-]+\.service (?:loaded|not-found|masked|error|bad-setting) (?:active|inactive|failed|activating|deactivating|reloading|maintenance)',line) and re.search(r'dhcp|usb|rndis',line.split()[0],re.I)][:24]
    except (RuntimeError,TimeoutError,ValueError):pass
    for prop in ('rndis-host-ready','rndis-host-phase','rndis-enumeration-stage','rndis-control-stage','rndis-guest-frames','rndis-host-frames','rndis-rejected-frames'):
        try:
            value=vm.request('qom-get',{'path':'/machine/soc/usb0','property':prop},timeout=10)
            out['qom'][prop]=value if type(value) in (bool,int) else None
        except (RuntimeError,TimeoutError,ValueError):out['qom'][prop]=None
    if all(out['predicates'].get(k) is True for k in ('udc_configured','usb0_carrier','stock_usb0_ip')):
        for key,cmd in (
            ('isolated_icmp','ping -I usb0 -c 3 -W 2 10.11.99.2 | grep -F "3 packets received"'),
            ('isolated_http','wget -T 8 -q -O - '+payload_url+' | grep -Fx weft-perf-probe-ok'),
        ):
            try:out['predicates'][key]=vm.guest_run(cmd,timeout=15)['returncode']==0
            except (RuntimeError,TimeoutError,ValueError):out['predicates'][key]=None
    return out

def rm1_rndis_state(vm,up):
    if up:
        checked(vm,rm1_dhcp_identity_command())
        vm.wait_guest_command('test "$(cat /sys/class/udc/ci_hdrc.0/state)" = configured && test "$(cat /sys/class/net/usb0/carrier)" = 1 && ip -4 addr show dev usb0 | grep -F "10.11.99.1/29" && systemctl is-active '+RM1_DHCP_UNIT,timeout=300)
        checked(vm,'ping -I usb0 -c 3 -W 3 10.11.99.2 | grep -F "3 packets received"',180)
    else:
        vm.wait_guest_command('test "$(cat /sys/class/net/usb0/carrier)" = 0',timeout=180)
    props=('rndis-host-ready','rndis-host-phase','rndis-enumeration-stage','rndis-control-stage','rndis-guest-frames','rndis-host-frames','rndis-rejected-frames')
    state={p:vm.request('qom-get',{'path':'/machine/soc/usb0','property':p}) for p in props}
    if state['rndis-host-ready'] is not up or state['rndis-rejected-frames']!=0:raise ValueError('unexpected RNDIS host state')
    if up and (state['rndis-host-phase'],state['rndis-enumeration-stage'],state['rndis-control-stage'])!=(6,5,0):raise ValueError('stock RNDIS enumeration incomplete')
    if up:state.update(stock_dhcp_unit=RM1_DHCP_UNIT,stock_dhcp_unit_sha256=RM1_DHCP_UNIT_SHA,stock_dhcp_config_sha256=RM1_DHCP_CONFIG_SHA)
    return state

def rm2_connect(vm,identities,xochitl_sha256):
    vm.wait_guest(900)
    checked(vm,f"printf '%s  /usr/bin/xochitl\\n' {xochitl_sha256} | sha256sum -c -")
    checked(vm,'modprobe brcmfmac || test -d /sys/module/brcmfmac')
    # Same stock checks/order as the independently qualified native Wi-Fi case.
    checked(vm,'for d in /sys/bus/sdio/devices/*; do test -e "$d/vendor" || continue; cat "$d/vendor" "$d/device"; done')
    actual_files=checked(vm,"find -L /lib/firmware/brcm -name '*43455*bin' -type f -exec sha256sum {} \\; 2>/dev/null | sort -u")
    if identities['firmware'][1] not in actual_files:raise RuntimeError('stock WLAN blob SHA absent in guest')
    deadline=time.monotonic()+180
    while time.monotonic()<deadline:
        trace=(vm.artifacts/'qemu-stderr.log').read_text(errors='replace')
        if all((identities[name][0],identities[name][1]) in [(int(n),h) for n,h in re.findall(r'bcm43455_'+name+r'_transfer bytes=(\d+) sha256=([0-9a-f]{64})',trace)] for name in ('firmware','clm')):break
        time.sleep(2)
    else:raise RuntimeError('exact RM2 native WLAN firmware/CLM transfer not observed')
    clm_files=checked(vm,"find -L /lib/firmware/brcm -name '*43455*clm_blob' -type f -exec sha256sum {} \\; 2>/dev/null | sort -u")
    if identities['clm'][1] not in clm_files:raise RuntimeError('stock WLAN CLM SHA absent in guest')
    try:
        vm.wait_guest_command('test -d /sys/class/net/wlan0',timeout=75)
    except TimeoutError:
        # Retain native driver failure before any retry. No fabricated netdev.
        diagnostic=vm.guest_run("dmesg | grep -Ei 'brcmf|mmc1|sdio' | tail -70",timeout=60)
        (vm.artifacts/'rm2-network-probe-failure.json').write_text(json.dumps({'native_log':diagnostic['stdout']},indent=2)+'\n')
        raise
    checked(vm,"ip link set wlan0 up; printf '%s\\n' 'ctrl_interface=/tmp/dot-wpa' 'network={' 'ssid=\"Kindle-QEMU\"' 'key_mgmt=NONE' '}' >/tmp/dot-rm2-wpa.conf; wpa_supplicant -B -Dnl80211 -iwlan0 -c/tmp/dot-rm2-wpa.conf -f/tmp/dot-wpa.log")
    rm2_acquire(vm)
    # Keep only the disposable connected fixture awake; the normal stock
    # WLAN probe and association above are unchanged.
    checked(vm,'systemctl stop remarkable-enable-slumber.timer remarkable-enable-slumber.service 2>/dev/null || true; if test -w /sys/power/autosleep; then echo off > /sys/power/autosleep; fi')

def rm2_acquire(vm):
    vm.wait_guest_command('wpa_cli -p /tmp/dot-wpa -i wlan0 status | grep -Fx wpa_state=COMPLETED',timeout=180)
    checked(vm,'udhcpc -i wlan0 -q -n -t 5',180)
    checked(vm,"ip -4 addr show dev wlan0 | grep -F '10.11.98.'")
    checked(vm,'ping -I wlan0 -c 2 -W 5 10.11.98.2',180)

WIRE_MEMBERS=('execute','isSyncingChanged','syncProgressChanged','batchFinished','finished','documentFinished','pathsDeleted')
STOCK_INTERFACE='no.remarkable.sync.Synchronizer'
def start_wire_monitor(vm,unit,path,stock=False):
    import shlex
    rules=[f"type='signal',interface='{STOCK_INTERFACE}',member='{name}'" for name in WIRE_MEMBERS if name!='execute']
    if stock:
        rules.extend([f"type='method_call',interface='{STOCK_INTERFACE}',member='execute'", "type='method_return',sender='no.remarkable.sync'", "type='error',sender='no.remarkable.sync'"])
    command='umask 077; exec dbus-monitor --system --binary '+' '.join(map(shlex.quote,rules))+' > '+shlex.quote(path)
    checked(vm,'systemd-run --unit='+unit+' --property=Type=simple /bin/sh -c '+shlex.quote(command),120)
    vm.wait_guest_command('systemctl is-active '+unit+'.service | grep -Fx active',contains='active',timeout=60)

def stop_wire_monitor(vm,unit,path,include_peers=False):
    checked(vm,'systemctl stop '+unit+'.service',120)
    raw=checked(vm,f"test $(wc -c < {path}) -le 2097152 && printf 'WIRE_SHA ' && sha256sum {path} && printf 'WIRE_BEGIN\\n' && (base64 {path} 2>/dev/null || openssl base64 -in {path}) && printf '\\nWIRE_END\\n'",180)
    lines=raw.splitlines();digests=[m.group(1) for line in lines if (m:=re.fullmatch(r'WIRE_SHA ([0-9a-f]{64})\s+'+re.escape(path),line))]
    if len(digests)!=1 or lines.count('WIRE_BEGIN')!=1 or lines.count('WIRE_END')!=1:raise ValueError('native wire capture framing invalid')
    begin,end=lines.index('WIRE_BEGIN'),lines.index('WIRE_END')
    if begin>=end:raise ValueError('native wire capture ordering invalid')
    data=base64.b64decode(''.join(lines[begin+1:end]),validate=True)
    if hashlib.sha256(data).hexdigest()!=digests[0]:raise ValueError('native wire capture SHA mismatch')
    return load_case('stock-dbus-wire').headers(data,include_peers=include_peers)

def rm1_candidate_execute_probe(vm,owner):
    import shlex
    unit='dot-rm1-current-execute';path='/tmp/dot-rm1-current-execute.bin'
    start_wire_monitor(vm,unit,path,stock=True)
    try:
        result=vm.guest_run("busctl --system --timeout=10s call "+shlex.quote(owner)+" /Synchronizer "+STOCK_INTERFACE+" execute '(asasasb)' 0 0 0 false",timeout=30)
        time.sleep(2)
    finally:
        wire=stop_wire_monitor(vm,unit,path,include_peers=True)
    calls=[h for h in wire if h.get('type')==1 and h.get('member')=='execute' and h.get('destination')==owner]
    if len(calls)!=1 or calls[0].get('signature')!='(asasasb)' or not re.fullmatch(r':[0-9]+\.[0-9]+',calls[0].get('sender','')):raise ValueError('candidate execute call signature/owner not exact')
    call=calls[0];replies=[h for h in wire if h.get('type') in (2,3) and h.get('reply_serial')==call['serial'] and h.get('sender')==owner and h.get('destination')==call['sender']]
    if result['returncode'] or len(replies)!=1 or replies[0]['type']!=2 or replies[0].get('signature','')!='':raise ValueError('candidate execute void reply not exact')
    signals=[h for h in wire if h.get('type')==4 and h.get('sender')==owner]
    if signals:raise ValueError('ordinary current execute unexpectedly emitted sync signals')
    return {'call':call,'reply':replies[0],'cli_returncode':0,'candidate_signal_count':0}

def stock_sync_probe(vm):
    # Original stock service, before runtime mask/Weft activation. Empty
    # synthetic request in restricted isolated network; no real account.
    vm.wait_guest_command('systemctl is-active rm-sync.service && busctl --system status no.remarkable.sync >/dev/null',contains='active',timeout=120)
    text=checked(vm,'busctl --system introspect no.remarkable.sync /Synchronizer '+STOCK_INTERFACE,90)
    members=[line.strip().split()[:4] for line in text.splitlines() if any(line.lstrip().startswith('.'+member+' ') for member in WIRE_MEMBERS)]
    start_wire_monitor(vm,'dot-stock-sync-wire','/tmp/dot-stock-sync-wire.bin',stock=True)
    try:
        # Actual stock Legacy execute has string path + struct of 3 arrays
        # and bool. No entries or credentials; no remote account configured.
        result=vm.guest_run("busctl --system call no.remarkable.sync /Synchronizer "+STOCK_INTERFACE+" execute 's(asasasb)' /home/root/.local/share/remarkable/xochitl 0 0 0 false",timeout=90)
        time.sleep(5)
    finally:
        wire=stop_wire_monitor(vm,'dot-stock-sync-wire','/tmp/dot-stock-sync-wire.bin')
    return {'stock_runtime_introspection':members,'actual_empty_execute_exit':result['returncode'],'actual_observed_wire_headers':wire,'scope':'original stock empty request; no manufactured documentFinished, no user account'}

def legacy_execute_probe(vm):
    import shlex
    owner=checked(vm,'busctl --system call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus GetNameOwner s no.remarkable.sync').strip()
    m=re.fullmatch(r's "(:[0-9]+\.[0-9]+)"',owner)
    if not m:raise ValueError('native Weft owner missing')
    binary_unit='dot-legacy-execute-binary';binary_path='/tmp/dot-legacy-execute.bin'
    text_unit='dot-legacy-execute-timing';text_path='/tmp/dot-legacy-execute.log'
    rules=[f"type='signal',interface='{STOCK_INTERFACE}',member='{name}'" for name in ('isSyncingChanged','finished','pathsDeleted','documentFinished','syncProgressChanged')]
    rules.extend([f"type='method_call',interface='{STOCK_INTERFACE}',member='execute'","type='method_return',sender='no.remarkable.sync'","type='error',sender='no.remarkable.sync'"])
    command='umask 077; exec dbus-monitor --system '+' '.join(map(shlex.quote,rules))+' > '+text_path
    start_wire_monitor(vm,binary_unit,binary_path,stock=True)
    checked(vm,'systemd-run --unit='+text_unit+' --property=Type=simple /bin/sh -c '+shlex.quote(command),120)
    vm.wait_guest_command('systemctl is-active '+text_unit+'.service | grep -Fx active',contains='active',timeout=60)
    try:
        # Actual production receiver method, empty synthetic request only.
        # This is not claimed as an original Xochitl-generated request.
        checked(vm,"busctl --system call no.remarkable.sync /Synchronizer "+STOCK_INTERFACE+" execute 's(asasasb)' "+LIBRARY+" 0 0 0 false",90)
        time.sleep(2)
    finally:
        checked(vm,'systemctl stop '+text_unit+'.service',120)
        headers=stop_wire_monitor(vm,binary_unit,binary_path)
    calls=[h for h in headers if h.get('member')=='execute' and h['type']==1]
    if len(calls)!=1 or calls[0].get('signature')!='s(asasasb)':raise ValueError('native execute binary signature mismatch')
    replies=[h for h in headers if h.get('reply_serial')==calls[0]['serial'] and h['type']==2]
    if len(replies)!=1 or replies[0].get('signature','')!='':raise ValueError('native execute output signature mismatch')
    raw=checked(vm,'test $(wc -c < '+text_path+') -le 262144 && cat '+text_path,120)
    result=load_case('legacy-execute-wire-timing').parse(raw,m.group(1));result['actual_binary_headers']=headers
    if result['call_serial']!=calls[0]['serial'] or result['reply_serial']!=replies[0]['serial']:raise ValueError('native execute monitor cross-check failed')
    return result

MATCH_UNIT='dot-xochitl-match-monitor'
MATCH_LOG='/tmp/dot-xochitl-match-monitor.log'
def start_match_monitor(vm):
    import shlex
    rules=[f"type='method_call',interface='org.freedesktop.DBus',member='{name}'" for name in ('AddMatch','RemoveMatch')]
    cmd='umask 077; exec dbus-monitor --system '+' '.join(map(shlex.quote,rules))+' > '+MATCH_LOG
    checked(vm,'systemd-run --unit='+MATCH_UNIT+' --property=Type=simple /bin/sh -c '+shlex.quote(cmd),120)
    vm.wait_guest_command('systemctl is-active '+MATCH_UNIT+'.service | grep -Fx active',contains='active',timeout=60)

def actual_match_evidence(vm):
    import shlex
    pid=checked(vm,'systemctl show -p MainPID --value xochitl').strip()
    if not re.fullmatch(r'[1-9][0-9]*',pid):raise ValueError('invalid native editor PID')
    checked(vm,f'grep -Fq {native.QUERY_HELPER} /proc/{pid}/maps')
    names=checked(vm,"busctl --system --no-pager --no-legend list | awk -v pid="+pid+" '$2==pid && $1 ~ /^:/ {print $1}'").split()
    if not all(re.fullmatch(r':[0-9]+\.[0-9]+',n) for n in names):raise ValueError('invalid native editor connection')
    line=checked(vm,'busctl --system call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus GetNameOwner s no.remarkable.sync').strip()
    owner=re.fullmatch(r's "(:[0-9]+\.[0-9]+)"',line)
    if not owner:raise ValueError('native Weft D-Bus owner not verified')
    if not names:return {'xochitl_unique_connections':0,'actual_weft_owner':owner.group(1),'scope':'actual bus listing has no unique connection for native editor PID'}
    # Only capture AddMatch/RemoveMatch rules requested by the actual Xochitl
    # unique connections; never export unrelated native bus traffic.
    filt='BEGIN{split(names,a," ");for(i in a) include["sender=" a[i]]=1} /^method call /{keep=0;for(i=1;i<=NF;i++) if($i in include) keep=1;if(keep) print;next} keep{print;keep=0}'
    raw=checked(vm,"test $(wc -c < "+MATCH_LOG+") -le 262144 && awk -v names="+shlex.quote(' '.join(names))+" "+shlex.quote(filt)+" "+MATCH_LOG,120)
    result=load_case('stock-subscriber-rules').parse(raw,names,owner.group(1))
    result['xochitl_unique_connections']=len(names);result['actual_weft_owner']=owner.group(1)
    return result

def actual_qt_registry(vm):
    checked(vm,f'umask 077; touch {native.QUERY_MARKER}')
    vm.wait_guest_command(f'grep -Fx END {native.QUERY_OUTPUT}',contains='END',timeout=90)
    return load_case('qt-wire-query').parse(checked(vm,f'test $(wc -c < {native.QUERY_OUTPUT}) -le 2048 && cat {native.QUERY_OUTPUT}',90))

def scanout_roi(vm,name,stable=False):
    # Real emulated panel scanout, excluding toolbar/page footer. RM2
    # stable sampling requires actual panel active-drive count and time.
    raw=(native.stable_panel(vm,name,timeout=120) if stable and vm.model=='remarkable-2' else vm.screenshot(name)).read_bytes()
    magic,size,maxval,pixels=raw.split(b'\n',3)
    width,height=vm.width,vm.height
    if magic!=b'P6' or size!=f'{width} {height}'.encode() or maxval!=b'255' or len(pixels)!=width*height*3:raise ValueError('unexpected native panel capture')
    x,y,w,h=width*150//1620,height*240//2160,width*1300//1620,height*1700//2160
    return b''.join(pixels[3*(row*width+x):3*(row*width+x+w)] for row in range(y,y+h))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('machine','firmware','relay'):p.add_argument('--'+name,required=True)
    for name in ('profile','binary','relay-proxy','artifacts'):p.add_argument('--'+name,required=True,type=Path)
    p.add_argument('--model',choices=('remarkable-paper-pro','remarkable-2','remarkable-1'),default='remarkable-paper-pro')
    p.add_argument('--repo',type=Path,default=ROOT/'repo')
    p.add_argument('--transport',choices=('wifi','usb'),default='wifi')
    p.add_argument('--stock-dbus-probe',action='store_true',help='bounded original Legacy stock before Weft and matching reviewed signal metadata')
    p.add_argument('--dbus-wire-probe',action='store_true',help='capture binary actual reviewed native documentFinished wire metadata independently of stock Legacy execute')
    p.add_argument('--qt-wire-helper',type=Path,help='opt-in exact RM2 Qt6.8.2 registered type and actual subscriber diagnostic')
    a=p.parse_args();
    rm1=a.model=='remarkable-1'
    if a.transport=='usb' and a.model not in ('remarkable-2','remarkable-1'):p.error('USB sync fixture requires RM1/RM2')
    if rm1 and (a.firmware!=RM1_VERSION or a.transport!='usb' or not a.dbus_wire_probe or a.stock_dbus_probe or a.qt_wire_helper):p.error('RM1 qualification restricted to exact ordinary 3.30.0.119 USB and required wire probe')
    if a.qt_wire_helper and (a.model!='remarkable-2' or a.firmware!='3.27.1.0'):p.error('Qt query helper requires exact RM2 Qt6.8.2 fixture')
    payload_ip='10.11.99.6' if a.transport=='usb' else '10.11.98.100'
    relay_port=private_origin(a.relay);profile=json.loads(a.profile.read_bytes());assert profile['sync']['relay'].rstrip('/')==a.relay.rstrip('/')
    profile['sync']['relay']='http://127.0.0.1:8080';profile_bytes=json.dumps(profile).encode();binary=a.binary.read_bytes();proxy=a.relay_proxy.read_bytes()
    validate_elf(binary,a.model,64*1024*1024)
    validate_elf(proxy,a.model,16*1024*1024)
    proxy_digest=hashlib.sha256(proxy).hexdigest()
    digest=hashlib.sha256(binary).hexdigest();out=a.artifacts.resolve();out.mkdir(parents=True,exist_ok=False)
    firmware=a.repo/'firmware/versions'/a.model/a.firmware;vendor=json.loads((firmware/'ci-vendor.json').read_text())
    machine=json.loads((a.repo/'machines'/a.machine/'machine.json').read_text());assert machine['firmware_version']==a.firmware and machine['model']==a.model and vendor['model']==a.model
    if rm1 and (vendor.get('version'),vendor.get('sha256'),vendor.get('xochitl_sha256'),vendor.get('stock_sync_sha256'),vendor.get('artifacts',{}).get('rootfs'),vendor.get('artifacts',{}).get('bootloader'))!=(RM1_VERSION,RM1_PACKAGE,RM1_XOCHITL,RM1_SYNC,RM1_ROOT,RM1_BOOT):raise ValueError('wrong exact RM1 stock fixture')
    f=firmware/'peripheral-fixtures';nonce=uuid.uuid4().hex;payloads={f'/{nonce}/rmsyncd':binary,f'/{nonce}/profile':profile_bytes,f'/{nonce}/relay-proxy':proxy}
    from weft_perf_metrics import SignalCollector,awk_monitor,matching_signals,process_cpu
    import shlex
    collector=SignalCollector()
    signal_path=f'/{nonce}/perf-signal'
    payloads[f'/{nonce}/perf-probe']=b'weft-perf-probe-ok'
    class Payload(BaseHTTPRequestHandler):
        def do_GET(self):
            arrival=time.monotonic_ns()
            parsed=urlsplit(self.path)
            if parsed.path==signal_path:
                q=parse_qs(parsed.query,strict_parsing=True)
                try:
                    if set(q)!={'serial','stamp'} or any(len(v)!=1 for v in q.values()):raise ValueError('invalid signal query')
                    collector.arrive(q['serial'][0],q['stamp'][0],arrival)
                except ValueError:self.send_error(400);return
                self.send_response(200);self.send_header("Content-Length","0");self.end_headers();return
            data=payloads.get(self.path)
            if data is None:self.send_error(404);return
            self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
        def log_message(self,*_):pass
    with ThreadingHTTPServer(('127.0.0.1',0),Payload) as server:
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:
            forwards=[(8080,relay_port),(8081,server.server_address[1])]
            if rm1:
                options={'rm1_usb_rndis_forwards':forwards,'clock':'icount2'}
            elif a.transport=='usb':
                options={'rm2_usb_service_forwards':forwards,'clock':'icount1'}
            elif a.model=='remarkable-2':
                stock=load_case('native-rm2-wifi')
                identities={name:stock.stock_blob_identity(firmware/'rootfs.img','brcmfmac43455-sdio.'+suffix) for name,suffix in (('firmware','bin'),('clm','clm_blob'))}
                options={'rm2_wifi_service_forwards':forwards,'rm2_wifi_identity':identities,'clock':'icount1'}
            else:
                options={'pcba_revision':vendor['pcba_revision'],'wifi_probe':True,'wifi_control':True,'wifi_station':True,'wifi_ap':True,'wifi_firmware':f/'sd_w61x_v1.bin.se','panel_firmware':f/'cumulus_bridge.bit','elan_update':f/'elants_spi.bin','nfc_update':f/'ctn730.fw','bt_firmware':f/'uartspi_n61x_v1.bin.se','service_forward':forwards}
            with TabletVM(a.machine,repo=a.repo,artifacts=out,snapshot=True,timeout=2700,allow_initial_reboot=True,**options) as vm:
                rm1_network={}
                rm1_owners={}
                if rm1:
                    vm.wait_guest(900)
                    try:
                        rm1_network['initial']=rm1_rndis_state(vm,True)
                        checked(vm,f'wget -T 30 -q -O - http://{payload_ip}:8081/{nonce}/perf-probe | grep -Fx weft-perf-probe-ok',120)
                        rm1_network['initial']['http_probe']=True
                    except (RuntimeError,TimeoutError,ValueError):
                        try:
                            evidence=rm1_rndis_preflight_diagnostic(vm,f'http://{payload_ip}:8081/{nonce}/perf-probe')
                        except (OSError,RuntimeError,TimeoutError,ValueError,KeyError) as exc:
                            evidence={'status':'preflight-failed','diagnostic_error_class':type(exc).__name__}
                        (out/'rm1-rndis-preflight-failure.json').write_text(json.dumps(evidence,indent=2)+'\n')
                        raise
                    checked(vm,'systemctl stop remarkable-enable-slumber.timer remarkable-enable-slumber.service 2>/dev/null || true; if test -w /sys/power/autosleep; then echo off > /sys/power/autosleep; fi')
                    vm.wait_guest_command('systemctl is-active rm-sync.service && busctl --system status no.remarkable.sync >/dev/null',contains='active',timeout=120)
                    rm1_owners['stock']=exact_owner(vm,'rm-sync.service','/usr/bin/rm-sync',RM1_SYNC)
                    advertised=checked(vm,'busctl --system introspect no.remarkable.sync /Synchronizer '+STOCK_INTERFACE+" | awk '$1==\".execute\" && $2==\"method\" {print $3}'")
                    if advertised!='(asasasbi)':raise ValueError('unexpected original advertised execute')
                    checked(vm,'test -d '+LIBRARY+' && docs=$(find '+LIBRARY+" -name '*.metadata' -print) && test -z \"$docs\"")
                elif a.transport=='usb':
                    vm.wait_guest(900)
                    vm.wait_guest_command('ip -4 addr show dev usb1 | grep -F "10.11.99.1/"',contains='10.11.99.1/',timeout=300)
                    if checked(vm,'cat /sys/class/udc/ci_hdrc.0/state; cat /sys/class/net/usb1/carrier').splitlines()!=['configured','1']:raise RuntimeError('native stock USB ECM not configured')
                    checked(vm,'ping -I usb1 -c 3 -W 3 10.11.99.2',180)
                    checked(vm,'systemctl stop remarkable-enable-slumber.timer remarkable-enable-slumber.service 2>/dev/null || true; if test -w /sys/power/autosleep; then echo off > /sys/power/autosleep; fi')
                elif a.model=='remarkable-2':rm2_connect(vm,identities,vendor['xochitl_sha256'])
                else:
                    steps=json.loads((ROOT/'ci/scenarios/wifi-virtual-ap.json').read_text())['steps']
                    for step in steps:
                        case.run_step(vm,step)
                        if step.get('name')=='verify-lab-ip-and-gateway':break
                checked(vm,f"printf '%s  /usr/bin/xochitl\\n' {vendor['xochitl_sha256']} | sha256sum -c -")
                if a.stock_dbus_probe:
                    if a.model!='remarkable-2' or a.firmware!='3.27.1.0':raise ValueError('original stock Legacy execute diagnostic gated to exact known fixture')
                    try:probe=stock_sync_probe(vm)
                    except (RuntimeError,TimeoutError,ValueError) as exc:probe={'status':'stock-probe-failed','error_class':type(exc).__name__}
                    (out/'stock-dbus-probe.json').write_text(json.dumps(probe,indent=2)+'\n')
                # This is an empty, disposable snapshot, not a real tablet.
                # The production daemon explicitly requires the genuine stock
                # rm-sync service to be runtime masked and inactive.
                checked(vm,f'umask 077; mkdir -p {WORK}; test ! -e {WORK}/rmsyncd && test ! -e {WORK}/cloud.json')
                for remote,local in [('rmsyncd','rmsyncd'),('profile','cloud.json'),('relay-proxy','relay-proxy')]:
                    url=f'http://{payload_ip}:8081/{nonce}/{remote}'
                    checked(vm,f'if command -v curl >/dev/null; then curl -fsS --max-time 240 {url} -o {WORK}/{local}; else wget -T 240 -q -O {WORK}/{local} {url}; fi',600)
                checked(vm,f"printf '%s  {WORK}/rmsyncd\\n' {digest} | sha256sum -c - && chmod 700 {WORK}/rmsyncd && chmod 600 {WORK}/cloud.json")
                checked(vm,f"printf '%s  {WORK}/relay-proxy\\n' {proxy_digest} | sha256sum -c - && chmod 700 {WORK}/relay-proxy")
                if rm1:
                    preflight=vm.guest_run(f'{WORK}/rmsyncd --check-dbus-profile',timeout=90)
                    if preflight['returncode']!=0 or preflight['stdout'].strip()!=RM1_PROFILE:raise ValueError('expected exact metadata-drift preflight receipt')
                    if exact_owner(vm,'rm-sync.service','/usr/bin/rm-sync',RM1_SYNC)!=rm1_owners['stock']:raise ValueError('stock owner changed before exclusion')
                    dbus_profile=None
                else:
                    dbus_profile=checked(vm,f'{WORK}/rmsyncd --check-dbus-profile').strip()
                    if dbus_profile not in ('weft-dbus-profile=current','weft-dbus-profile=legacy'):raise RuntimeError('unknown reviewed daemon D-Bus contract')
                    (out/'dbus-profile.json').write_text(json.dumps({'model':a.model,'firmware':a.firmware,'profile':dbus_profile},indent=2)+'\n')
                checked(vm,f'systemd-run --unit=weft-qemu-relay --property=Type=simple {WORK}/relay-proxy')
                vm.wait_guest_command("grep -q '0100007F:1F90 .* 0A' /proc/net/tcp",timeout=300)
                # Relay origin is accepted by production Weft unchanged: the
                # loopback listener makes real WLAN TCP connections to QEMU.
                checked(vm,'systemctl stop xochitl.service rm-sync.service && systemctl mask --runtime rm-sync.service',300)
                if rm1:
                    rm1_stock_excluded(vm)
                    if vm.guest_run('busctl --system call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus GetNameOwner s no.remarkable.sync',timeout=30)['returncode']==0:raise ValueError('stock D-Bus owner not excluded')
                checked(vm,f'systemd-run --unit=weft-qemu-test --property=Type=simple {WORK}/rmsyncd --cloud-config {WORK}/cloud.json --port 18765 --sync-timings',180)
                try:
                    vm.wait_guest_command('systemctl is-active weft-qemu-test.service && busctl --system status no.remarkable.sync >/dev/null',contains='active',timeout=300)
                except TimeoutError:
                    diagnostic=vm.guest_run("systemctl show weft-qemu-test.service -p ActiveState -p SubState -p ExecMainCode -p ExecMainStatus; journalctl -b -u weft-qemu-test.service --no-pager -o cat -n 25",timeout=120)
                    # Synthetic test token/key material must not be uploaded or
                    # printed; retain only process state and recognized error class.
                    lines=[x for x in diagnostic['stdout'].splitlines() if re.fullmatch(r'(?:ActiveState|SubState|ExecMainCode|ExecMainStatus)=[a-zA-Z0-9-]+',x)]
                    known={'invalid data':'invalid data', 'FIRMWARE MISMATCH':'firmware mismatch','not confirmed masked and inactive':'stock service not excluded','cannot claim the editor D-Bus service':'D-Bus registration failed','Permission denied':'permission denied','No such file':'missing file'}
                    classes=[value for token,value in known.items() if token.lower() in diagnostic['stdout'].lower()]
                    (out/'startup-diagnostic.json').write_text(json.dumps({'state':lines,'error_classes':classes},indent=2)+'\n')
                    raise RuntimeError(f'actual receiver failed startup: {lines}, {classes}') from None
                if rm1:
                    rm1_stock_excluded(vm)
                    rm1_owners['candidate']=exact_owner(vm,'weft-qemu-test.service',WORK+'/rmsyncd',digest)
                    # Exact verified metadata receipt plus actual runtime owner; installer whitelist remains unchanged.
                    dbus_profile=preflight['stdout'].strip()
                    runtime_marker=checked(vm,"journalctl -b -u weft-qemu-test.service --no-pager -o cat | grep -Fx 'dbus: claimed no.remarkable.sync with CurrentMetadataDrift profile'")
                    if runtime_marker!='dbus: claimed no.remarkable.sync with CurrentMetadataDrift profile':raise ValueError('exact candidate profile startup marker missing/ambiguous')
                    (out/'dbus-profile.json').write_text(json.dumps({'model':a.model,'firmware':a.firmware,'profile':dbus_profile,'preflight_exit':0,'preflight_receipt':RM1_PROFILE,'runtime_marker':runtime_marker,'stock_advertised_execute':advertised,'original_sha256':RM1_PACKAGE,'original_rootfs_sha256':RM1_ROOT,'original_bootloader_sha256':RM1_BOOT,'stock_xochitl_sha256':RM1_XOCHITL,'stock_sync_sha256':RM1_SYNC,'owners':rm1_owners,'ordinary_unpaired':True,'stock_excluded':True},indent=2)+'\n')
                match_monitor_started=False
                if a.qt_wire_helper:
                    checked(vm,"test \"$(readlink /usr/lib/libQt6Core.so.6)\" = libQt6Core.so.6.8.2 && test \"$(readlink /usr/lib/libQt6DBus.so.6)\" = libQt6DBus.so.6.8.2")
                    start_match_monitor(vm);match_monitor_started=True
                native.enable_synthetic(vm,ROOT/'ui-inspector'/('enable-qml-armv7.so' if a.model in ('remarkable-1','remarkable-2') else 'enable-qml.so'),query_helper=a.qt_wire_helper)
                ctl=UIController(UartClient(vm),vm.tap,vm.drag)
                is_editor=lambda snap:any(n['label']=='Primary pen' for n in snap['nodes'])
                baseline=None
                open_visual=None
                monitor_started=False
                wire_monitor_started=False
                def open_notebook(label,diagnostic):
                    if not isinstance(label,str) or not 0<len(label)<=120:raise ValueError('expected synthetic notebook name')
                    target=lambda snap:[n for n in snap['nodes'] if n['label']==label and n['role']=='control' and n['enabled']]
                    snap=native.wait_ui(ctl,lambda s:len(target(s))==1,timeout=300)
                    ctl.click(snap,target(snap)[0]['id'])
                    return native.wait_ui(ctl,is_editor,timeout=300,diagnostic=out/diagnostic)
                def close_notebook(diagnostic):
                    page=native.wait_ui(ctl,is_editor,timeout=300)
                    close=[n for n in page['nodes'] if n['role']=='control' and n['label']=='close-documentview-button' and n['enabled']]
                    if len(close)!=1:raise ValueError('native document close control not unique')
                    ctl.click(page,close[0]['id'])
                    return native.wait_ui(ctl,lambda snap:any(n['label']=='My files' and n['role']=='control' for n in snap['nodes']),timeout=300,diagnostic=out/diagnostic)
                def dismiss_tutorial(page):
                    if any(n['role']=='label' and n['label']=='Writing tools and styles' for n in page['nodes']):
                        ctl.click(page,native.related_icon(page,'Writing tools and styles')['id'])
                        page=native.wait_ui(ctl,lambda snap:is_editor(snap) and not any(n['label']=='Writing tools and styles' for n in snap['nodes']),timeout=300,diagnostic=out/'native-tooltip-dismissed.json')
                    vm.tap(vm.width*1100//1620,vm.height*1400//2160)
                    time.sleep(3)
                    if a.model in ('remarkable-1','remarkable-2'):
                        # The original RM2 may leave the pencil palette open
                        # when the onboarding tooltip is dismissed. Verify
                        # normal canvas state via actual QML nodes before
                        # assessing live reload; do not count popup pixels.
                        palette=lambda snap:any(n['type'].startswith(('FoldoutGridItem','FoldoutSectionHeader')) for n in snap['nodes'])
                        page=native.wait_ui(ctl,is_editor,timeout=120)
                        if palette(page):
                            pen=[n for n in page['nodes'] if n['role']=='control' and n['label']=='Primary pen' and n['enabled']]
                            if len(pen)!=1:raise ValueError('native open pen palette control not unique')
                            ctl.click(page,pen[0]['id'])
                        page=native.wait_ui(ctl,lambda snap:is_editor(snap) and not palette(snap),timeout=120,diagnostic=out/'native-clean-canvas.json')
                    return page
                try:
                    native.wait_ui(ctl,lambda s:any(n['label']=='My files' and n['role']=='control' for n in s['nodes']),timeout=600,diagnostic=out/'native-home.json')
                    emit({'ready':True,'firmware':a.firmware,'binary_sha256':digest,'actual_stock_editor':True,'dbus_profile':dbus_profile,'transport':a.transport})
                    for line in sys.stdin:
                        cmd=json.loads(line);op=cmd.get('op')
                        try:
                            if op=='page':result=read_page(vm,cmd.get('relative'))
                            elif op=='inventory':result=page_inventory(vm,cmd.get('relative'))
                            elif op=='open':
                                page=open_notebook(cmd.get('label'),'native-editor.json')
                                page=dismiss_tutorial(page)
                                result={'controls':len(page['nodes'])}
                            elif op=='baseline':
                                if rm1:raise ValueError('RM1 display fidelity not qualified; no visual claim')
                                if a.model=='remarkable-2':
                                    native.wait_ui(ctl,lambda snap:is_editor(snap) and not any(n['type'].startswith(('FoldoutGridItem','FoldoutSectionHeader')) for n in snap['nodes']),timeout=120,diagnostic=out/'native-clean-baseline.json')
                                baseline=scanout_roi(vm,'native-first-canvas.ppm',stable=a.model=='remarkable-2')
                                deadline=time.monotonic()+60
                                while time.monotonic()<deadline:
                                    time.sleep(3)
                                    sample=scanout_roi(vm,'native-first-canvas.ppm')
                                    if sample==baseline:break
                                    baseline=sample
                                else:raise TimeoutError('native canvas baseline not stable')
                                result={'sha256':hashlib.sha256(baseline).hexdigest(),'dark_pixels':sum(max(baseline[i:i+3])<160 for i in range(0,len(baseline),3))}
                            elif op=='qt-wire-evidence':
                                if not a.qt_wire_helper or not match_monitor_started:raise ValueError('Qt wire query not enabled')
                                native.wait_ui(ctl,lambda snap:is_editor(snap) and not any(n['type'].startswith(('FoldoutGridItem','FoldoutSectionHeader')) for n in snap['nodes']),timeout=120)
                                result={'actual_registry':actual_qt_registry(vm),'subscriber_after_signed_ingress_clean_open':actual_match_evidence(vm),'helper_sha256':hashlib.sha256(a.qt_wire_helper.read_bytes()).hexdigest(),'scope':'original Xochitl after signed ordinary Weft enrollment; no original Connect account; no fake signal or custom registration'}
                                (out/'qt-wire-after-signed-open.json').write_text(json.dumps(result,indent=2)+'\n')
                            elif op=='monitor-reload':
                                if monitor_started:raise ValueError('reload monitor already started')
                                # Filter to the exact native stock reload signal;
                                # never capture auth or text messages.
                                rule="type='signal',interface='no.remarkable.sync.Synchronizer',member='documentFinished'"
                                import shlex
                                command='dbus-monitor --system '+shlex.quote(rule)+' >/tmp/dot-lab-reload.log 2>&1'
                                checked(vm,'systemd-run --unit=dot-weft-reload-monitor --property=Type=simple /bin/sh -c '+shlex.quote(command),120)
                                vm.wait_guest_command('systemctl is-active dot-weft-reload-monitor.service | grep -Fx active',contains='active',timeout=60)
                                monitor_started=True;result=True
                                if a.stock_dbus_probe or a.dbus_wire_probe:
                                    start_wire_monitor(vm,'dot-weft-wire','/tmp/dot-weft-wire.bin')
                                    wire_monitor_started=True
                            elif op=='reload-evidence':
                                path=relative_page(cmd.get('relative'))
                                if not monitor_started:raise ValueError('reload monitor not started')
                                raw=checked(vm,'cat /tmp/dot-lab-reload.log',120)
                                from weft_perf_metrics import matching_signals
                                signals=matching_signals(raw,path)
                                if rm1:
                                    # The durable file may become visible shortly before D-Bus
                                    # notification. Wait for the actual exact signal, not a fixed delay.
                                    deadline=time.monotonic()+60
                                    while not signals and time.monotonic()<deadline:
                                        time.sleep(1)
                                        raw=checked(vm,'cat /tmp/dot-lab-reload.log',120)
                                        signals=matching_signals(raw,path)
                                result={'document_finished_count':sum('member=documentFinished' in line for line in raw.splitlines() if line.startswith('signal ')),'exact_relative_path_count':len(signals)}
                                if match_monitor_started:
                                    checked(vm,'systemctl stop '+MATCH_UNIT+'.service',120);match_monitor_started=False
                                    result['subscriber_after_reload']=actual_match_evidence(vm)
                                    (out/'xochitl-subscriber-after-reload.json').write_text(json.dumps(result['subscriber_after_reload'],indent=2)+'\n')
                                if wire_monitor_started:
                                    try:
                                        result['actual_weft_wire_headers']=stop_wire_monitor(vm,'dot-weft-wire','/tmp/dot-weft-wire.bin',include_peers=rm1)
                                        if rm1:
                                            rm1_stock_excluded(vm)
                                            if exact_owner(vm,'weft-qemu-test.service',WORK+'/rmsyncd',digest)!=rm1_owners['candidate']:raise ValueError('candidate owner changed during native reload')
                                            result['candidate_owner']=rm1_owners['candidate']['owner']
                                        journal=vm.guest_run("journalctl -b -u xochitl --no-pager -o cat | grep -Ei 'QDBus|signature|documentFinished|syncProgressChanged|Cannot connect|No such signal' | tail -80",timeout=90)['stdout']
                                        result['qt_warning_counts']={pattern:len(re.findall(pattern,journal,re.I)) for pattern in ('QDBus','signature','documentFinished','syncProgressChanged','Cannot connect','No such signal')}
                                    except (RuntimeError,TimeoutError,ValueError) as exc:result['wire_diagnostic_error']=type(exc).__name__
                                    finally:wire_monitor_started=False
                                    (out/'reviewed-dbus-wire.json').write_text(json.dumps(result,indent=2)+'\n')
                            elif op=='perf-monitor':
                                path=relative_page(cmd.get('relative'))
                                if monitor_started:raise ValueError('reload monitor already started')
                                # Reuse the exact D-Bus monitor as the evidence
                                # source. A line-buffered awk stream forwards
                                # matching native signals directly to host.
                                checked(vm,f'wget -T 30 -q -O - http://{payload_ip}:8081/{nonce}/perf-probe | grep -Fx weft-perf-probe-ok',120)
                                json.loads(checked(vm,'wget -T 30 -q -O - http://127.0.0.1:18765/api/health',120))
                                rule="type='signal',interface='no.remarkable.sync.Synchronizer',member='documentFinished'"
                                monitor='dbus-monitor --system '+shlex.quote(rule)
                                awk='awk -v '+shlex.quote('target='+path)+' -v '+shlex.quote('targethex='+path.encode().hex())+' '+shlex.quote(awk_monitor())
                                target=f'http://{payload_ip}:8081{signal_path}'
                                # HTTP GET delivers only serial/stamp from the
                                # matching synthetic signal, no document bytes.
                                notify='while read -r serial stamp; do wget -T 30 -q -O /dev/null "'+target+'?serial=$serial&stamp=$stamp" || exit 1; done'
                                command=monitor+' | tee /tmp/dot-lab-reload.log | '+awk+' | '+notify
                                # The native UART requires one physical shell
                                # line; preserve the AWK program exactly via
                                # bounded base64 instead of literal line breaks.
                                encoded=base64.b64encode(command.encode()).decode()
                                if len(encoded)>3000:raise ValueError('monitor command exceeds safe UART line size')
                                launch='systemd-run --unit=dot-weft-reload-monitor --property=Type=simple /bin/sh -c "$(printf %s '+encoded+' | (if command -v base64 >/dev/null; then base64 -d; else openssl base64 -d -A; fi))"'
                                checked(vm,launch,120)
                                vm.wait_guest_command('systemctl is-active dot-weft-reload-monitor.service | grep -Fx active',contains='active',timeout=60)
                                # Verify service startup without injecting a
                                # manufactured documentFinished signal.
                                monitor_started=True
                                result={'hostNowMs':time.monotonic_ns()/1e6}
                            elif op=='perf-await':
                                count=cmd.get('count')
                                if type(count) is not int or not 0<=count<=64:raise ValueError('invalid collector cursor')
                                if not monitor_started:raise ValueError('reload monitor not started')
                                result=collector.wait(count,600)
                            elif op=='perf-status':
                                path=relative_page(cmd.get('relative'))
                                if not monitor_started:raise ValueError('reload monitor not started')
                                raw=checked(vm,'cat /tmp/dot-lab-reload.log',120)
                                cpu=checked(vm,'pid=$(systemctl show weft-qemu-test.service -p MainPID --value); getconf CLK_TCK 2>/dev/null && cat /proc/$pid/stat || true',120)
                                result={'signals':matching_signals(raw,path),'callbacks':collector.snapshot(),
                                        'cpu':process_cpu(cpu),
                                        'health':json.loads(checked(vm,'wget -T 30 -q -O - http://127.0.0.1:18765/api/health')),
                                        'hostNowMs':time.monotonic_ns()/1e6}
                            elif op=='perf-fast-page':
                                result=read_dense_page(vm,cmd.get('relative'))
                            elif op=='visual-diff':
                                if baseline is None:raise ValueError('native canvas baseline not captured')
                                current=scanout_roi(vm,'native-second-canvas.ppm')
                                different=sum(baseline[i:i+3]!=current[i:i+3] for i in range(0,len(current),3))
                                result={'changed_pixels':different,'sha256':hashlib.sha256(current).hexdigest()}
                            elif op=='visual-stable':
                                if baseline is None:raise ValueError('native canvas baseline not captured')
                                if a.model=='remarkable-2':
                                    native.wait_ui(ctl,lambda snap:is_editor(snap) and not any(n['type'].startswith(('FoldoutGridItem','FoldoutSectionHeader')) for n in snap['nodes']),timeout=120,diagnostic=out/'native-clean-after-live.json')
                                open_visual=scanout_roi(vm,'native-open-stable.ppm',stable=a.model=='remarkable-2')
                                result={'changed_pixels':sum(baseline[i:i+3]!=open_visual[i:i+3] for i in range(0,len(open_visual),3)),'sha256':hashlib.sha256(open_visual).hexdigest()}
                            elif op=='reopen':
                                path=relative_page(cmd.get('relative'))
                                close_notebook('native-before-offline-close.json')
                                closed=read_page(vm,path)
                                page=open_notebook(cmd.get('label'),'native-offline-reopened.json')
                                page=dismiss_tutorial(page)
                                current=None if rm1 else scanout_roi(vm,'native-reopened-canvas.ppm',stable=a.model=='remarkable-2')
                                visual={'status':'not-measured','changed_pixels':None,'sha256':None,'matches_open_roi':None,'open_to_reopened_changed_pixels':None} if rm1 else {'changed_pixels':sum(baseline[i:i+3]!=current[i:i+3] for i in range(0,len(current),3)) if baseline is not None else None,'sha256':hashlib.sha256(current).hexdigest(),'matches_open_roi':None if open_visual is None else current==open_visual,'open_to_reopened_changed_pixels':None if open_visual is None else sum(open_visual[i:i+3]!=current[i:i+3] for i in range(0,len(current),3))}
                                result={'closed':closed,'reopened':read_page(vm,path),'inventory':page_inventory(vm,path),'visual':visual}
                            elif op=='stroke':
                                path=relative_page(cmd.get('relative'))
                                page=native.wait_ui(ctl,is_editor,timeout=300,diagnostic=out/'native-before-stroke.json')
                                page=dismiss_tutorial(page)
                                before=read_page(vm,path)
                                if not rm1:vm.set_pen(3072,0,0)
                                vm.drag([(x*vm.width//1620,1050*vm.height//2160) for x in range(700,1301,20)],pen=True,interval=.08)
                                page=native.wait_ui(ctl,lambda snap:any(n['role']=='control' and n['label']=='Undo' and n['enabled'] for n in snap['nodes']),timeout=300,diagnostic=out/'native-after-stroke.json')
                                after_draw=read_page(vm,path)
                                close_notebook('native-after-close.json')
                                result={'before':before,'after_draw':after_draw,'after_close':read_page(vm,path),'inventory':page_inventory(vm,path)}
                            elif op=='offline':
                                if rm1:
                                    vm.request('set_link',{'name':'rm1-rndis','up':False})
                                    rm1_network['disconnected']=rm1_rndis_state(vm,False)
                                elif a.transport=='usb':
                                    vm.request('set_link',{'name':'rm2-usb','up':False})
                                    vm.wait_guest_command('test "$(cat /sys/class/net/usb1/carrier)" = 0',timeout=180)
                                elif a.model=='remarkable-2':
                                    checked(vm,'wpa_cli -p /tmp/dot-wpa -i wlan0 disconnect | grep -Fx OK')
                                    vm.wait_guest_command('wpa_cli -p /tmp/dot-wpa -i wlan0 status | grep -Fx wpa_state=DISCONNECTED',timeout=180)
                                else:checked(vm,'nmcli --colors no -w 30 device disconnect wlan0',180)
                                result=True
                            elif op=='online':
                                try:
                                    if rm1:
                                        vm.request('set_link',{'name':'rm1-rndis','up':True})
                                        rm1_network['reconnected']=rm1_rndis_state(vm,True)
                                        checked(vm,f'wget -T 30 -q -O - http://{payload_ip}:8081/{nonce}/perf-probe | grep -Fx weft-perf-probe-ok',120)
                                        rm1_network['reconnected']['http_probe']=True
                                        (out/'rm1-rndis-evidence.json').write_text(json.dumps(rm1_network,indent=2)+'\n')
                                    elif a.transport=='usb':
                                        vm.request('set_link',{'name':'rm2-usb','up':True})
                                        vm.wait_guest_command('test "$(cat /sys/class/net/usb1/carrier)" = 1 && ip -4 addr show dev usb1 | grep -F "10.11.99.1/"',timeout=300)
                                        checked(vm,'ping -I usb1 -c 3 -W 3 10.11.99.2',180)
                                    elif a.model=='remarkable-2':
                                        checked(vm,'wpa_cli -p /tmp/dot-wpa -i wlan0 reconnect | grep -Fx OK')
                                        rm2_acquire(vm)
                                    else:
                                        checked(vm,'nmcli --colors no -w 90 connection up dot-lab-wifi ifname wlan0',300)
                                        vm.wait_guest_command("nmcli --colors no -g GENERAL.STATE dev show wlan0 | grep -F '100'",timeout=300)
                                        checked(vm,'ping -I wlan0 -c 2 -W 5 10.11.98.2',180)
                                    result=True
                                finally:
                                    # Export only DHCP/ICMP metadata, never
                                    # raw captures (synthetic profile tokens
                                    # travel over the isolated service).
                                    try:
                                        report=load_case('check-network-pcap').report(out/('usb.pcap' if a.transport=='usb' else 'wifi.pcap'))
                                    except (OSError,ValueError):
                                        report={'capture_available':False}
                                    try:
                                        state=vm.guest_run('nmcli --colors no -g GENERAL.STATE,GENERAL.REASON dev show wlan0',timeout=45)
                                        report['device_state']=[line for line in state['stdout'].splitlines() if re.fullmatch(r'[0-9]+(?: \(.*\))?',line)]
                                    except (RuntimeError,TimeoutError):pass
                                    (out/'network-diagnostic.json').write_text(json.dumps(report,indent=2)+'\n')
                            elif op=='clock-probe':
                                # Host-only clock calibration. No guest command, no
                                # wall/guest clock mixing, and no fixture mutation.
                                if set(cmd)!={'op'}:raise ValueError('clock probe takes no arguments')
                                result={'hostNowMs':time.monotonic_ns()/1e6}
                            elif op=='rm1-current-execute-probe':
                                if not rm1 or dbus_profile!=RM1_PROFILE:raise ValueError('exact RM1 current drift runtime only')
                                rm1_stock_excluded(vm)
                                before=exact_owner(vm,'weft-qemu-test.service',WORK+'/rmsyncd',digest)
                                if before!=rm1_owners['candidate']:raise ValueError('candidate owner changed')
                                result=rm1_candidate_execute_probe(vm,before['owner'])
                                rm1_stock_excluded(vm)
                                if exact_owner(vm,'weft-qemu-test.service',WORK+'/rmsyncd',digest)!=before:raise ValueError('candidate owner changed after execute')
                                (out/'rm1-current-execute.json').write_text(json.dumps(result,indent=2)+'\n')
                            elif op=='legacy-execute-probe':
                                if dbus_profile!='weft-dbus-profile=legacy':raise ValueError('Legacy execute only on actual Legacy profile')
                                result=legacy_execute_probe(vm)
                                (out/'legacy-execute-wire-timing.json').write_text(json.dumps(result,indent=2)+'\n')
                            elif op=='health':
                                # Diagnostics are emitted only on guest loopback.
                                result=json.loads(checked(vm,'wget -T 30 -q -O - http://127.0.0.1:18765/api/health'))
                            elif op=='quit':emit({'ok':True,'result':True});break
                            else:raise ValueError('unsupported native operation')
                            emit({'ok':True,'result':result})
                        except (ValueError,RuntimeError,TimeoutError,AssertionError) as exc:emit({'ok':False,'error':str(exc)})
                finally:
                    if match_monitor_started:
                        checked(vm,'systemctl stop '+MATCH_UNIT+'.service',120)
                    if wire_monitor_started:
                        checked(vm,'systemctl stop dot-weft-wire.service',120)
                    if monitor_started:
                        checked(vm,'systemctl stop dot-weft-reload-monitor.service',120)
                    native.cleanup(vm)
                    checked(vm,'systemctl stop weft-qemu-test.service weft-qemu-relay.service',180)
                    vm.shutdown(240)
        finally:server.shutdown();worker.join(5)
if __name__=='__main__':main()
