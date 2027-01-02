#!/usr/bin/env python3
"""Exact RM1 ABI-only qualification; stock owner, offline disposable snapshot."""
import base64, importlib.util, json, re, shlex, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
VERSION="3.30.0.119"
MODEL="remarkable-1"
MACHINE="rm1-execute-abi-ci"
PACKAGE="f8afd485c2d14b561b4777602e52c110e544b212210396bf05e8f04b9b3c2b73"
XOCHITL="9383c5ef0837dc33a5185c026f20ba806772f8957a181f016ec8dc391e1bd2db"
SYNC="4fd7ce01da760cac730dd64fe8c1256471e01fe4a410da9af8572503b82483f8"
SERVICE="no.remarkable.sync"
PATH="/Synchronizer"
IFACE=SERVICE+".Synchronizer"
PEER="org.freedesktop.DBus.Peer"
UNIQUE=r":[0-9]+\.[0-9]+"
FIELDS=("Type","Cookie","ReplyCookie","Sender","Destination","Path","Interface","Member","ErrorName","Signature")
# systemd v255 bus-dump.c: only header tokens and root MESSAGE signature.
# Never emit raw monitor stdout, method body, ErrorMessage or credentials.
AWK=r'''
function get(key,  i,p) {
  for(i=1;i<=NF;i++) {
    p=index($i,"=");
    if(p && substr($i,1,p-1)==key) return substr($i,p+1);
  }
  return "";
}
function val(s) {return s ~ /^[A-Za-z0-9_.:\/()-]*$/ ? s : "INVALID"}
state==0 && /^[^ ]+ Type=(method_call|method_return|method_error|signal)  Endian=/ {
  t=get("Type"); c=get("Cookie"); r=get("ReplyCookie");
  s=d=p=i=m=e=""; state=1; next
}
state==1 && /^  Sender=/ {
  s=get("Sender");d=get("Destination");p=get("Path");i=get("Interface");m=get("Member");next
}
state==1 && /^  ErrorName=/ {e=get("ErrorName");next}
state==1 && /^  MESSAGE "[A-Za-z(){}]*" \{$/ {
  sig=$2;gsub(/"/,"",sig);
  if(sig !~ /^[A-Za-z(){}]*$/) exit 20;
  record=sprintf("HDR|%s|%s|%s|%s|%s|%s|%s|%s|%s|%s",val(t),val(c),val(r),val(s),val(d),val(p),val(i),val(m),val(e),sig);
  state=2; next
}
state==2 && /^  };$/ {print record; state=0; next}
'''
def rows(text):
    out=[]
    for line in text.splitlines():
        if not line.startswith("HDR|"): continue
        xs=line.split("|")[1:]
        if len(xs)!=len(FIELDS) or "INVALID" in xs: raise ValueError("invalid capture metadata")
        row=dict(zip(FIELDS,xs))
        if row["Type"] not in ("method_call","method_return","method_error","signal"): raise ValueError("unknown message type")
        if not re.fullmatch(r"[1-9][0-9]*",row["Cookie"]): raise ValueError("invalid cookie")
        if row["ReplyCookie"] and not re.fullmatch(r"[1-9][0-9]*",row["ReplyCookie"]): raise ValueError("invalid reply cookie")
        out.append(row)
    if not out: raise ValueError("no observed wire headers")
    return out
def pair(messages, owner, iface, member, sig, positive):
    calls=[(i,m) for i,m in enumerate(messages) if m["Type"]=="method_call" and m["Destination"]==owner and m["Path"]==PATH and m["Interface"]==iface and m["Member"]==member ]
    if len(calls)!=1: raise ValueError("missing or ambiguous actual call")
    i,call=calls[0]; sender=call["Sender"]
    if call["Signature"] != sig: raise ValueError("actual request signature mismatch")
    if not re.fullmatch(UNIQUE,sender): raise ValueError("missing unique caller")
    replies=[m for m in messages[i+1:] if m["Type"] in ("method_return","method_error") and m["Sender"]==owner and m["Destination"]==sender and m["ReplyCookie"]==call["Cookie"]]
    if len(replies)!=1: raise ValueError("missing or ambiguous owner reply")
    reply=replies[0]
    qualified = ((reply["Type"],reply["Signature"],reply["ErrorName"])==("method_return","","")) if positive else (reply["Type"]=="method_error" and reply["ErrorName"] in ("org.freedesktop.DBus.Error.InvalidArgs","org.freedesktop.DBus.Error.UnknownMethod"))
    return {"call":call,"reply":reply,"qualified":qualified}
def diagnose(messages, owner, iface, member, sig):
    requests=[m for m in messages if m["Type"]=="method_call" and m["Destination"]==owner and m["Path"]==PATH and m["Interface"]==iface and m["Member"]==member]
    result={"request_count":len(requests),"observed_request_signatures":[m["Signature"] for m in requests],"linked_owner_replies":[],"linked_bus_daemon_replies":[],"linked_other_origin_count":0}
    if len(requests)!=1 or requests[0]["Signature"]!=sig: return result
    request=requests[0]
    if not re.fullmatch(UNIQUE,request["Sender"]): return result
    result["request"]=request
    for m in messages[messages.index(request)+1:]:
        if m["Type"] not in ("method_return","method_error") or m["Destination"]!=request["Sender"] or m["ReplyCookie"]!=request["Cookie"]: continue
        if m["Sender"]==owner: result["linked_owner_replies"].append(m)
        elif m["Sender"]=="org.freedesktop.DBus": result["linked_bus_daemon_replies"].append(m)
        else: result["linked_other_origin_count"]+=1
    return result

def identity(vm):
    c=lambda cmd:boot.checked(vm,cmd,30)
    owner=c("busctl --system call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus GetNameOwner s "+SERVICE).strip()
    m=re.fullmatch(r's "('+UNIQUE+r')"',owner)
    if not m: raise ValueError("not unique original bus owner")
    owner=m[1]
    pid=c("systemctl show -p MainPID --value rm-sync.service").strip()
    if not re.fullmatch(r"[1-9][0-9]*",pid): raise ValueError("missing stock service PID")
    buspid=c("busctl --system call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus GetConnectionUnixProcessID s "+shlex.quote(owner)).strip()
    if buspid!="u "+pid: raise ValueError("service owner mismatch")
    c("systemctl is-active --quiet rm-sync.service && test \"$(readlink /proc/"+pid+"/exe)\" = /usr/bin/rm-sync && printf '%s  /proc/"+pid+"/exe\\n' "+SYNC+" | sha256sum -c -")
    return owner,pid
def uart_command(shell):
    encoded=base64.b64encode(shell.encode()).decode()
    cmd="printf %s "+encoded+" | (if command -v base64 >/dev/null; then base64 -d; else openssl base64 -d -A; fi) | sh"
    if len(cmd)>3700 or "\n" in cmd or "\r" in cmd: raise ValueError("one bounded UART command required")
    return cmd

def observe(vm, owner, signature, argv, positive):
    # Explicitly isolated own test: capture monitor and CLI output in guest tmpfs only.
    call="busctl --system --timeout=10s call "+shlex.join([owner,PATH,IFACE,"execute",signature,*argv])
    ping="busctl --system --timeout=10s call "+shlex.join([owner,PATH,PEER,"Ping"])
    shell="""set -eu
umask 077
export LC_ALL=C SYSTEMD_COLORS=0 SYSTEMD_PAGER=cat
d=$(mktemp -d /run/rm1-abi.XXXXXX)
p=
trap 'if test -n "$p"; then kill "$p" 2>/dev/null || true; wait "$p" 2>/dev/null || true; fi; rm -f "$d"/wire "$d"/monitor "$d"/call "$d"/ping; rmdir "$d"' EXIT
busctl --system --match="type='error',sender='org.freedesktop.DBus'" monitor """+shlex.quote(owner)+""" >"$d/wire" 2>"$d/monitor" &
p=$!
n=0
until grep -Fxq 'Monitoring bus message stream.' "$d/monitor"; do
  kill -0 "$p" || exit 71
  n=$((n+1)); test "$n" -lt 10 || exit 72
  sleep 1
done
"""+ping+""" >"$d/ping" 2>&1
test ! -s "$d/ping"
rc=0
"""+call+""" >"$d/call" 2>&1 || rc=$?
sleep 1
kill -0 "$p"
kill "$p"; wait "$p" || true; p=
printf 'CALL_RC=%s\\n' "$rc"
awk """+shlex.quote(AWK)+""" "$d/wire"
"""
    actual=boot.checked(vm,uart_command(shell),40)
    rc=re.findall(r"^CALL_RC=([0-9]+)$",actual,re.M)
    if len(rc)!=1: raise ValueError("missing CLI result")
    records=rows(actual)
    diagnostic=diagnose(records,owner,IFACE,"execute",signature)
    diagnostic["ping"]=diagnose(records,owner,PEER,"Ping","")
    try:
        ready=pair(records,owner,PEER,"Ping","",True)
        proof=pair(records,owner,IFACE,"execute",signature,positive)
        if not ready["qualified"] or records.index(ready["reply"])>=records.index(proof["call"]): raise ValueError("monitor readiness not before execute")
    except ValueError as exc:
        proof={"qualified":False,"failure":str(exc)}
    proof["diagnostic"]=diagnostic
    proof["cli_returncode"]=int(rc[0]); proof["qualified"] &= (int(rc[0])==0)==positive
    return proof
def main():
    global boot
    sys.path.insert(0, str(ROOT))
    from tabletvm import TabletVM
    spec=importlib.util.spec_from_file_location("model_boot", ROOT/"ci/model-boot.py")
    boot=importlib.util.module_from_spec(spec); spec.loader.exec_module(boot)
    repo=ROOT/"repo"; artifacts=ROOT/"ci-artifacts"/MACHINE
    v=json.loads((repo/"firmware/versions"/MODEL/VERSION/"ci-vendor.json").read_text())
    if (v.get("model"),v.get("version"),v.get("sha256"),v.get("xochitl_sha256"))!=(MODEL,VERSION,PACKAGE,XOCHITL): raise ValueError("wrong verified original")
    if (repo/"machines"/MACHINE).exists(): raise ValueError("refuse reused machine")
    subprocess.run(["./eink","create",MACHINE,"--model",MODEL,"--firmware",VERSION],cwd=repo,check=True)
    artifacts.mkdir(parents=True,exist_ok=True)
    result={"status":"failed","scope":"native receiver ABI only, not live sync","firmware":VERSION,"original_sha256":PACKAGE,"stock_sync_sha256":SYNC,"stock_xochitl_sha256":XOCHITL,"cases":[]}
    try:
        with TabletVM(MACHINE,repo=repo,artifacts=artifacts,timeout=600,snapshot=True,allow_initial_reboot=True) as vm:
            vm.wait_guest(180)
            if v.get("release_identity_source")=="/usr/share/remarkable/update.conf":
                boot.checked(vm,"printf '%s  /usr/bin/xochitl\\n' "+XOCHITL+" | sha256sum -c -")
                boot.checked(vm,"grep -Fx 'REMARKABLE_RELEASE_VERSION="+VERSION+"' /usr/share/remarkable/update.conf && test $(grep -c '^REMARKABLE_RELEASE_VERSION=' /usr/share/remarkable/update.conf) -eq 1")
            else:
                boot.checked(vm,boot.identity_command(MODEL,VERSION,XOCHITL,v))
            vm.wait_guest_command("systemctl is-active --quiet rm-sync.service",timeout=60)
            result["busctl_version"]=boot.checked(vm,"command -v busctl >/dev/null && busctl --version | head -n 1")
            vm.wait_guest_command("systemctl is-active --quiet xochitl",timeout=60)
            boot.checked(vm,"v4=$(ip -4 route show default) && v6=$(ip -6 route show default) && test -z \"$v4\" && test -z \"$v6\"")
            boot.checked(vm,"test -d /home/root/.local/share/remarkable/xochitl && docs=$(find /home/root/.local/share/remarkable/xochitl -name '*.metadata' -print) && test -z \"$docs\"")
            owner,pid=identity(vm)
            advertised=boot.checked(vm,"busctl --system introspect "+shlex.join([owner,PATH,IFACE])+" | awk '$1==\".execute\" && $2==\"method\" {print $3}'")
            if advertised!="(asasasbi)": raise ValueError("unexpected advertised execute ABI")
            result["advertised_execute"]=advertised
            for label,sig,argv,positive in (
                ("old-before","(asasasb)",["0","0","0","false"],True),
                ("unrelated","s",[""],False),
                ("advertised-extra-int","(asasasbi)",["0","0","0","false","0"],False),
                ("old-after","(asasasb)",["0","0","0","false"],True),
            ):
                if identity(vm)!=(owner,pid): raise ValueError("owner changed before call")
                try:
                    proof=observe(vm,owner,sig,argv,positive)
                finally:
                    if identity(vm)!=(owner,pid): raise ValueError("owner changed after call")
                result["cases"].append({"name":label,**proof})
            if not all(case["qualified"] for case in result["cases"]): raise ValueError("actual stock ABI differs or is ambiguous")
            result["status"]="passed"
    finally:
        (artifacts/"abi.json").write_text(json.dumps(result,indent=2)+"\n")
if __name__=="__main__": main()
