"""Exercise the actual Weft tablet CLI over a disposable stock QEMU SSH guest.

Only launch after native-ssh-transport authenticated and pinned the stock host
key. Uses a private OpenSSH config wrapper, never the user's SSH configuration.
"""
import hashlib,importlib.util,json,os
from pathlib import Path
import shlex,shutil,socket,struct,subprocess,time
ROOT=Path(__file__).resolve().parents[1]
def new_port():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1',0));return s.getsockname()[1]

def exercise(vm,directory,key,known,ssh_port,host_binary,arm_binary,out,record):
    for binary in (host_binary,arm_binary):
        if not binary.is_file() or not os.access(binary,os.X_OK):
            raise ValueError('expected executable pinned Weft binary')
    out.mkdir(exist_ok=False)
    bindir=directory/'bin';bindir.mkdir()
    (bindir/'weft-tablet').symlink_to(host_binary)
    cfg=directory/'ssh_config'
    cfg.write_text(f'''Host paperpro-ci
  HostName 127.0.0.1
  Port {ssh_port}
  User root
  IdentityFile {key}
  IdentitiesOnly yes
  UserKnownHostsFile {known}
  GlobalKnownHostsFile /dev/null
  StrictHostKeyChecking yes
  BatchMode yes
  ForwardAgent no
''')
    real_ssh=shutil.which('ssh')
    if not real_ssh:raise ValueError('OpenSSH unavailable')
    wrapper=bindir/'ssh'
    wrapper.write_text('#!/bin/sh\nexec '+shlex.quote(real_ssh)+' -F '+shlex.quote(str(cfg))+' "$@"\n')
    wrapper.chmod(0o700)
    env={**os.environ,'PATH':str(bindir)+os.pathsep+os.environ['PATH']}
    prefix=[str(host_binary),'--host','paperpro-ci','--wait','60s']
    def run(args,timeout=180):
        r=subprocess.run([*prefix,*args],capture_output=True,text=True,env=env,timeout=timeout)
        if r.returncode:raise RuntimeError(f'weft-tablet {args[0]} failed: {r.stderr.strip()}')
        return r.stdout
    # Use the genuine client installer and ARM device-check, not a fake tap.
    status=json.loads(run(['status']))
    assert status['reachable'] is True
    assert 'Installed weft-tablet.' in run(['install',str(arm_binary)],180)
    record('actual Weft host and ARM tablet tools installed in snapshot')
    spec=importlib.util.spec_from_file_location('native_case',ROOT/'ci'/'native-ui-case.py')
    case=importlib.util.module_from_spec(spec);spec.loader.exec_module(case)
    case.wait_stock_panel(vm)
    helper=ROOT/'ui-inspector'/'enable-qml.so'
    if not helper.is_file():raise ValueError('build the Qt debug helper first')
    # Enable and remove exactly the same temporary synthetic profile as the
    # emulator native UI test. The actual editor binary remains unmodified.
    forward=None
    try:
        case.enable_synthetic(vm,helper)
        # The physical adapter refuses input without a current PID's native
        # display-state event. A fresh editor may not have emitted one yet.
        # In the disposable emulator, exercise the stock power button to
        # establish a genuine state transition; never manufacture journal data.
        def display():
            r=subprocess.run([*prefix,'display-state'],capture_output=True,text=True,env=env,timeout=60)
            (out/'display-state-last.json').write_text(json.dumps({'returncode':r.returncode,'state':r.stdout.strip(),'diagnostic':r.stderr[-500:]},indent=2)+'\n')
            return r.stdout.strip() if r.returncode==0 else None
        def wait_display(timeout=180):
            end=time.monotonic()+timeout
            while time.monotonic()<end:
                state=display()
                if state in ('Normal','LightSleep','DeepSleep'):return state
                time.sleep(2)
            raise RuntimeError('no real stock display-state event observed')
        # Keep the observed stock supervised PID/name in the synthetic
        # artifact so failures distinguish process discovery from UI state.
        proc=vm.guest_run("p=$(systemctl show -p MainPID --value xochitl.service); echo MAINPID=$p; cat /proc/$p/comm; pidof xochitl || true")
        (out/'editor-process.json').write_text(json.dumps(proc,indent=2)+'\n')
        state=display()
        if state not in ('Normal','LightSleep','DeepSleep'):
            vm.key('power')
            state=wait_display()
        if state in ('LightSleep','DeepSleep'):
            time.sleep(3)
            vm.key('power')
            state=wait_display()
            if state!='Normal':
                end=time.monotonic()+180
                while state!='Normal' and time.monotonic()<end:
                    time.sleep(2);state=display()
        assert state=='Normal','stock display is not Normal'
        assert run(['orientation']).strip()=='0','nonportrait guest'
        record('actual stock display state Normal and portrait verified')
        local=new_port()
        forward=subprocess.Popen([real_ssh,'-F',str(cfg),'-N','-T','-o','ExitOnForwardFailure=yes','-L',f'127.0.0.1:{local}:127.0.0.1:3768','paperpro-ci'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        ui=['ui',str(ROOT/'ui-inspector'/'weft_backend.py'),str(local)]
        state_file=out/'snapshot.json'
        def snapshot():
            run([*ui,'snapshot','--save',str(state_file)])
            state=json.loads(state_file.read_text());assert (state['width'],state['height'])==(1620,2160)
            return state
        def wait_for(predicate,timeout=600):
            end=time.monotonic()+timeout;last=None
            while time.monotonic()<end:
                if forward.poll() is not None:raise RuntimeError('authenticated Qt SSH forward closed')
                try:
                    last=snapshot()
                    if predicate(last):return last
                except (RuntimeError,subprocess.TimeoutExpired) as e:last=str(e)
                time.sleep(2)
            raise RuntimeError(f'native tablet-tool UI state not reached: {str(last)[:300]}')
        def enabled(state,label):
            return [n for n in state['nodes'] if n['role']=='control' and n['enabled'] and n['label'].casefold()==label.casefold()]
        selectors=['Action:2:1','QQuickMouseArea_QML_:3:1','QQuickMouseArea:3:1','QQuickMouseArea:2:1']
        home=wait_for(lambda s:bool(enabled(s,'Quick sheets') or case.empty_add_actions(s,selectors)))
        (out/'home.json').write_text(json.dumps(home,indent=2)+'\n')
        record('actual native Qt tree over Weft command and SSH forwarding')
        def click(state,node):
            state_file.write_text(json.dumps(state))
            run([*ui,'click','--snapshot',str(state_file),'--id',str(node['id'])])
        quick=enabled(home,'Quick sheets')
        if quick:
            assert len(quick)==1
            click(home,quick[0])
        else:
            clicked=case.empty_add_actions(home,selectors);assert len(clicked)==1
            click(home,clicked[0])
            menu=wait_for(lambda s:len(enabled(s,'Quick sheet'))==1)
            click(menu,enabled(menu,'Quick sheet')[0])
        editor=wait_for(lambda s:bool(enabled(s,'Primary pen')))
        (out/'editor.json').write_text(json.dumps(editor,indent=2)+'\n')
        record('actual Weft native input opened stock Quick sheet')
        # Screenshot through real stock helper, not the QMP scanout.
        png=out/'native-editor.png'
        capture=run(['--rotate','0','screenshot',str(png)],180)
        data=png.read_bytes()
        assert len(data)>24 and data[:8]==b'\x89PNG\r\n\x1a\n' and data[12:16]==b'IHDR'
        # Stock framebuffer capture is padded 1632×2154, not the native
        # semantic 1620×2160 panel/control coordinate space.
        assert struct.unpack('>II',data[16:24])==(1632,2154)
        (out/'summary.json').write_text(json.dumps({'native_controls':len(editor['nodes']),'semantic_size':[1620,2160],'capture_size':[1632,2154],'screenshot_sha256':hashlib.sha256(data).hexdigest(),'stock_emulator':True,'physical_tablet_verified':False},indent=2)+'\n')
        record('actual native Weft screenshot produced')
    finally:
        if forward is not None:
            forward.terminate()
            try:forward.wait(10)
            except subprocess.TimeoutExpired:forward.kill();forward.wait()
        case.cleanup(vm)
