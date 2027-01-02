#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Four real original stock driver gates on disposable public Linux CI.

Downloads only the exact official public vendor objects. Original images,
private extracted blobs, raw serial logs and packet captures are temporary
and never uploaded. No account, factory identity, authenticated boot,
physical display or full Weft qualification is attempted.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import urllib.request

LAB=Path(__file__).resolve().parents[1]
OFFICIAL="https://remarkable-software.s3.us-east-2.amazonaws.com/"
CASES=(
    ("chiappa","3.22.0.65",145634304,"b494b36e6c1749bbe205ef26f2cea31728f6fe82aa5abf5057e37a09ec326ffa"),
    ("chiappa","3.29.1.0",168712192,"ce3b42e6178dc26fe5658c505aa97b54c062fe30597be26661c01ecd803e62df"),
    ("tatsu","3.27.1.0",141768192,"7008c8376e49a65b766bbd672f83454d55290af73b099bba396f3d9b2276ce3f"),
    ("tatsu","3.29.1.0",161858560,"966d632cd60927ef6f36aef0db8268aeab2285d27b772ea45f292f72bc692cc8"),
)
REQUIRED=("archive_and_embedded_fit_sha256","stock_kernel_root","legacy_emmc",
          "stock_wlan_driver","stock_typec_port","stock_wlan_association_dhcp_data",
          "stock_usb_gadget_control","stock_usb_gadget_data")


def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise RuntimeError("official vendor object redirected; fail closed")


def download(path,key,size,digest):
    opener=urllib.request.build_opener(NoRedirect())
    with opener.open(OFFICIAL+key,timeout=60) as response,path.open("xb") as out:
        if response.status!=200:
            raise RuntimeError("official vendor response not 200")
        if response.headers.get("Content-Length") not in (None,str(size)):
            raise RuntimeError("official vendor object length mismatch")
        total=0
        actual=hashlib.sha256()
        while chunk:=response.read(1024*1024):
            total+=len(chunk)
            if total>size:
                raise RuntimeError("official vendor object exceeded exact bound")
            out.write(chunk);actual.update(chunk)
    if total!=size or actual.hexdigest()!=digest:
        raise RuntimeError("official vendor object length/hash mismatch")


def bounded(cmd,root,timeout):
    with (root/"private-command.log").open("ab") as log:
        proc=subprocess.Popen(list(map(str,cmd)),stdout=log,stderr=subprocess.STDOUT,
                              start_new_session=True)
        try:
            return proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            # Stop our isolated process group, including any own QEMU
            # child, before proceeding to the next firmware case.
            try:os.killpg(proc.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                proc.wait()
            return 124



def sanitized_failure_category(root):
    """Map only known diagnostic phrases to static codes, never raw logs."""
    path=root/"private-command.log"
    if not path.is_file():
        return "no-private-command-result"
    content=path.read_text(errors="replace")[-100000:]
    known=(
        ("This does not look like a tar archive","swu-cpio-reader"),
        ("bsdtar required for SWU CPIO archive","swu-cpio-reader"),
        ("insufficient bounded scratch headroom","scratch-capacity"),
        ("ephemeral hosted scratch flag only allowed","scratch-scope"),
        ("missing or ambiguous exact stock root member","stock-root-member"),
        ("stock root extraction failed","stock-root-extraction"),
        ("root filesystem release does not match","stock-root-version"),
        ("original stock FIT path is absent","stock-fit-path"),
        ("default FIT board does not identify","stock-fit-board"),
        ("unsupported direct-boot kernel encoding","stock-kernel-format"),
        ("original archive object length/hash mismatch","stock-hash"),
        ("original root hash mismatch","stock-root-hash"),
        ("stock-fixture-absent-unqualified","stock-radio-firmware-absent"),
        ("original stock USB address policy mismatch","stock-usb-policy"),
        ("actual native USB ARP/ICMP data gate failed","stock-usb-packets"),
    )
    return next((code for phrase,code in known if phrase in content),
                "unclassified-private-command-failure")


def main(a):
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_OS")!="Linux":
        raise SystemExit("only use in disposable Linux GitHub Actions runner")
    raw_temp=os.environ.get("RUNNER_TEMP")
    if not raw_temp:
        raise SystemExit("RUNNER_TEMP missing")
    temp=Path(raw_temp).resolve()
    tree=a.qemu_tree.resolve()
    qemu=(tree/"build-lab/qemu-system-aarch64").resolve()
    slirp=a.slirp_qemu.resolve()
    fixture_host=tree/"tests/guest/imx93-ecm-host.py"
    qemu_sha=sha(qemu);slirp_sha=sha(slirp);host_sha=sha(fixture_host)
    matrix=json.loads((tree/"tests/guest/evidence/imx93-matrix-2027-01-02.json").read_text())
    catalog={r["key"]:r for r in matrix["include"]}
    result={"scope":"four exact original stock direct-root driver and packet tests; unqualified full boot/stock Xochitl/Weft",
            "qemu_sha256":qemu_sha,"slirp_qemu_sha256":slirp_sha,
            "isolated_host_fixture_sha256":host_sha,"cases":[]}
    for board,version,size,digest in CASES:
        key=f"remarkable-production-image-{version}-{board}-public.swu"
        row={"board":board,"version":version,"key":key,"original_swu_sha256":digest,
             "original_size":size,"official_download":"not-run","result":"not-run",
             "gates":{g:"not-run" for g in REQUIRED},
             "authenticated_boot":"unqualified","stock_xochitl_ui":"unqualified",
             "weft_bidirectional_sync":"unqualified"}
        result["cases"].append(row)
        r=catalog.get(key,{})
        if not r.get("archive_verified") or (r.get("device"),r.get("version"),r.get("size"),r.get("sha256"))!=(board,version,size,digest):
            row.update(result="catalog-mismatch")
            continue
        phase="official-download"
        with tempfile.TemporaryDirectory(prefix="imx93-native-",dir=temp) as name:
            root=Path(name)
            try:
                swu=root/"original.swu"
                download(swu,key,size,digest)
                row["official_download"]="exact-pass"
                phase="prepare"
                archive=root/"archive";archive.mkdir()
                record={k:r[k] for k in ("device","version","channel","size","sha256")}
                record.update(status="verified",format="swu")
                (archive/"manifest.json").write_text(json.dumps({"objects":{key:record}}))
                fixture=root/"fixture"
                rc=bounded([sys.executable,tree/"tests/guest/prepare-imx93-stock-fixture.py",
                    "--archive-root",archive,"--key",key,"--destination",fixture,
                    "--fit-parser",LAB/"ci/imx93-stock-dt-inventory.py",
                    "--debugfs",a.debugfs,"--swu",swu,"--ephemeral-hosted-runner"],root,240)
                if rc:
                    row["phase_exit"]=rc
                    raise RuntimeError("original fixture preparation failed")
                # Original download no longer needed after exact extraction.
                swu.unlink()
                phase="native-case"
                case=root/"case"
                rc=bounded([sys.executable,tree/"tests/guest/qualify-imx93-case.py",
                    "--archive-root",archive,"--key",key,"--expected-sha256",digest,
                    "--expected-board",board,"--expected-version",version,"--output",case,
                    "--qemu",qemu,"--fit-parser",LAB/"ci/imx93-stock-dt-inventory.py",
                    "--debugfs",a.debugfs,"--lock",root/"native.lock","--prepared-fixture",fixture,
                    "--network","--slirp-qemu",slirp,"--pcap-checker",LAB/"ci/imx93-network-pcap.py",
                    "--usb-qemu",qemu,"--usb-qemu-sha256",qemu_sha,
                    "--usb-host-fixture",fixture_host,"--usb-host-fixture-sha256",host_sha,
                    "--ephemeral-hosted-runner"],root,900)
                phase="native-result"
                row["native_case_exit"]=rc
                report=json.loads((case/"status.json").read_text())
                if (report.get("board"),report.get("version"),report.get("original_swu_sha256"))!=(board,version,digest):
                    raise RuntimeError("native report identity mismatch")
                row["gates"]={g:report.get("gates",{}).get(g,"not-proven") for g in REQUIRED}
                net=case/"stock-network/result.json"
                if net.is_file():
                    n=json.loads(net.read_text())
                    row["wlan"]={k:n.get(k) for k in ("association","dhcp_guest","icmp_guest",
                        "http_guest","complete_dhcp","icmp_roundtrips","frame_count")}
                usb=case/"stock-usb/result.json"
                if usb.is_file():
                    u=json.loads(usb.read_text())
                    row["usb"]={k:u.get(k) for k in ("stock_address_prefix","stock_ip_up",
                        "stock_carrier","controller_counters","arp_replies","icmp_roundtrips",
                        "independent_pcap","original_script_returned_zero","stock_soc_source_present",
                        "stock_role_device","stock_udc_configured","actual_host_configured_after_wait",
                        "actual_descriptor_mac_valid","stock_mac_marker_present",
                        "actual_descriptor_mac_matches","control_failure",
                        "stock_control_samples","stock_control_sample_count","stock_control_observed_transition")}
                    runtime=u.get("runtime_after_setup",{})
                    row["usb"]["actual_setup_packets"]=runtime.get("ecm-setup-packets")
                    row["usb"]["actual_bus_resets"]=runtime.get("ecm-bus-resets")
                    row["usb"]["actual_host_configured_at_initial_sample"]=runtime.get("ecm-host-configured")
                row["result"]="pass-exact-stock-diagnostic" if (
                    rc==0 and all(row["gates"][g]=="pass" for g in REQUIRED)) else "native-gate-failed"
            except Exception as e:
                row.update(result=phase+"-failed",failure_type=type(e).__name__,
                           failure_category=sanitized_failure_category(root))
        # No vendor or raw runtime files survive each case; print only
        # whitelisted status/identity metadata.
        print(json.dumps(row),flush=True)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("x") as f:json.dump(result,f,indent=2);f.write("\n")
    return int(any(c["result"]!="pass-exact-stock-diagnostic" for c in result["cases"]))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--qemu-tree",type=Path,required=True)
    p.add_argument("--slirp-qemu",type=Path,required=True)
    p.add_argument("--debugfs",type=Path,default=Path("/usr/sbin/debugfs"))
    p.add_argument("--output",type=Path,required=True)
    sys.exit(main(p.parse_args()))
