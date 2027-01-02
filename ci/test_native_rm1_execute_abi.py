#!/usr/bin/env python3
"""Synthetic monitor formatting fixtures; no guest or firmware runtime."""
import base64, importlib.util, re, subprocess, unittest
from types import SimpleNamespace
from pathlib import Path
spec=importlib.util.spec_from_file_location("abi",Path(__file__).with_name("native-rm1-execute-abi.py"))
abi=importlib.util.module_from_spec(spec);spec.loader.exec_module(abi)
OWNER=":1.12";CALLER=":1.90"
def msg(type,sig,cookie=8,reply=None,sender=CALLER,dest=OWNER,iface=abi.IFACE,member="execute",error="",body=""):
    hdr=f"‣ Type={type}  Endian=l  Flags=0  Version=1 Cookie={cookie}"+(f"  ReplyCookie={reply}" if reply else '')+'  Timestamp="test"\n'
    hdr+=f"  Sender={sender}  Destination={dest}"
    if type=="method_call":hdr+=f"  Path={abi.PATH}  Interface={iface}  Member={member}"
    hdr+="\n"
    if error:hdr+=f'  ErrorName={error}  ErrorMessage="dummy"\n'
    return hdr+f'  MESSAGE "{sig}" {{\n'+body+'  };\n\n'
def capture(raw):
    sanitized=subprocess.run(["awk",abi.AWK],input=raw,text=True,capture_output=True,check=True).stdout
    return abi.rows(sanitized),sanitized
def pair(raw,positive=True,sig="(asasasb)"):
    rows,_=capture(raw);return abi.pair(rows,OWNER,abi.IFACE,"execute",sig,positive)
def ret(sig="",sender=OWNER,dest=CALLER,reply=8):
    return msg("method_return",sig,cookie=10,reply=reply,sender=sender,dest=dest)
def err(name="org.freedesktop.DBus.Error.InvalidArgs",reply=8):
    return msg("method_error","s",cookie=10,reply=reply,sender=OWNER,dest=CALLER,error=name)
class ABI(unittest.TestCase):
    def setUp(self):self.call=msg("method_call","(asasasb)")
    def test_accept(self):self.assertTrue(pair(self.call+ret())["qualified"])
    def test_negative(self):
        for sig in ("s","(asasasbi)"):
            self.assertTrue(pair(msg("method_call",sig)+err(),False,sig)["qualified"])
    def test_actual_extra_accepted_is_not_qualified(self):
        self.assertFalse(pair(msg("method_call","(asasasbi)")+ret(),False,"(asasasbi)")["qualified"])
    def test_positive_error_is_not_qualified(self):self.assertFalse(pair(self.call+err())["qualified"])
    def test_method_level_error_does_not_qualify_negative(self):self.assertFalse(pair(msg("method_call","s")+err("no.remarkable.sync.Failed"),False,"s")["qualified"])
    def test_nonvoid_positive(self):self.assertFalse(pair(self.call+ret("s"))["qualified"])
    def test_missing_wrong_or_duplicate_reply(self):
        for raw in (self.call,self.call+ret(reply=9),self.call+ret(sender=":1.13"),self.call+ret(dest=":1.91"),self.call+ret()+ret(),ret()+self.call):
            with self.assertRaises(ValueError):pair(raw)
    def test_wrong_or_duplicate_request(self):
        for raw in (msg("method_call","(asasasbi)")+ret(),self.call+self.call+ret(),self.call+msg("method_call","s")+ret()):
            with self.assertRaises(ValueError):pair(raw)
    def test_private_body_not_emitted(self):
        secret='    STRING "secret specimen";\n    ErrorMessage=secret\n'
        rows,out=capture(msg("method_call","(asasasb)",body=secret)+ret())
        self.assertNotIn("secret",out);self.assertEqual(len(rows),2)
    def test_truncated_reply(self):
        with self.assertRaises(ValueError):pair(self.call+ret().rsplit("  };",1)[0])
    def test_uart_safe(self):
        shell="set -eu\nprintf 'hello\\n'\n"
        command=abi.uart_command(shell)
        self.assertNotIn("\n",command);self.assertNotIn("\r",command)
        encoded=re.match(r"printf %s ([A-Za-z0-9+/=]+) ",command)[1]
        self.assertEqual(base64.b64decode(encoded).decode(),shell)
        self.assertEqual(subprocess.run(["sh","-n"],input=shell,text=True).returncode,0)
        with self.assertRaises(ValueError):abi.uart_command("x"*4000)
    def test_actual_observe_shell_bounded(self):
        captured=[]
        def checked(vm,cmd,timeout):
            self.assertNotIn("\n",cmd);self.assertLess(len(cmd),3701)
            encoded=re.match(r"printf %s ([A-Za-z0-9+/=]+) ",cmd)[1]
            shell=base64.b64decode(encoded).decode()
            self.assertEqual(subprocess.run(["sh","-n"],input=shell,text=True).returncode,0)
            captured.append(shell)
            # This is a synthetic readiness+reply parser fixture, never native evidence.
            p=msg("method_call","",cookie=7,iface=abi.PEER,member="Ping")
            p+=msg("method_return","",cookie=9,reply=7,sender=OWNER,dest=CALLER)
            p+=msg("method_call","(asasasbi)")+err()
            _,out=capture(p)
            return "CALL_RC=1\n"+out
        abi.boot=SimpleNamespace(checked=checked)
        try:
            proof=abi.observe(None,OWNER,"(asasasbi)",["0","0","0","false","0"],False)
            self.assertTrue(proof["qualified"])
            self.assertIn("'(asasasbi)' 0 0 0 false 0",captured[0])
        finally:
            del abi.boot
    def test_daemon_error_observed_but_not_qualified(self):
        raw=msg("method_call","s")+msg("method_error","s",cookie=10,reply=8,sender="org.freedesktop.DBus",dest=CALLER,error="org.freedesktop.DBus.Error.NoReply")
        rows,_=capture(raw)
        observed=abi.diagnose(rows,OWNER,abi.IFACE,"execute","s")
        self.assertEqual(observed["request_count"],1)
        self.assertEqual(observed["linked_owner_replies"],[])
        self.assertEqual(observed["linked_bus_daemon_replies"][0]["ErrorName"],"org.freedesktop.DBus.Error.NoReply")
        with self.assertRaises(ValueError):abi.pair(rows,OWNER,abi.IFACE,"execute","s",False)
    def test_diagnostic_unrelated_cookie_and_destination_ignored(self):
        raw=self.call+ret(reply=9)+ret(dest=":1.99")+ret(sender=":1.23")+ret()
        rows,_=capture(raw)
        d=abi.diagnose(rows,OWNER,abi.IFACE,"execute","(asasasb)")
        self.assertEqual(len(d["linked_owner_replies"]),1)
        self.assertEqual(d["linked_other_origin_count"],1)
        self.assertEqual(d["linked_bus_daemon_replies"],[])
    def test_diagnostic_missing_reply_retains_actual_request(self):
        rows,_=capture(self.call)
        d=abi.diagnose(rows,OWNER,abi.IFACE,"execute","(asasasb)")
        self.assertEqual(d["request"]["Signature"],"(asasasb)")
        self.assertFalse(d["linked_owner_replies"])
        self.assertFalse(d["linked_bus_daemon_replies"])
    def test_unknown_header_format(self):
        with self.assertRaises(ValueError):capture("wrong format\n")
    def test_malformed_metadata(self):
        for raw in ("HDR|wrong","HDR|method_call|0||:1.1|:1.2|/Synchronizer|x|execute||(asasasb)","HDR|method_return|1|INVALID|:1.1|:1.2|||||"):
            with self.assertRaises(ValueError):abi.rows(raw)
if __name__=="__main__":unittest.main()
