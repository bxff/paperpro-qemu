#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Prepare exact original local SWU without distributing firmware."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

lab=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--qemu-tree",type=Path,required=True)
p.add_argument("--key",required=True)
p.add_argument("--swu",type=Path,required=True,
               help="original vendor-downloaded SWU, never published by this tool")
p.add_argument("--output",type=Path,required=True)
p.add_argument("--debugfs",type=Path,default=Path("/usr/sbin/debugfs"))
a=p.parse_args()
tree=a.qemu_tree.resolve()
matrix=json.loads((tree/"tests/guest/evidence/imx93-matrix-2027-01-02.json").read_text())
rows=[r for r in matrix["include"] if r["key"]==a.key]
if len(rows)!=1:
    raise SystemExit("no unique original catalog key")
r=rows[0]
if not r["archive_verified"] or a.swu.stat().st_size!=r["size"]:
    raise SystemExit("original firmware size or catalog status mismatch")
with a.swu.open("rb") as f:
    if hashlib.file_digest(f,"sha256").hexdigest()!=r["sha256"]:
        raise SystemExit("original firmware SHA256 mismatch")
a.output.mkdir(mode=0o700,parents=False,exist_ok=False)
archive=a.output/"manifest"
archive.mkdir(mode=0o700)
row={k:r[k] for k in ("device","version","channel","sha256","size")}
row.update(status="verified",format="swu")
(archive/"manifest.json").write_text(json.dumps({"objects":{a.key:row}},indent=2)+"\n")
try:
    subprocess.run([sys.executable,str(tree/"tests/guest/prepare-imx93-stock-fixture.py"),
                    "--archive-root",str(archive),"--key",a.key,
                    "--destination",str(a.output/"fixture"),"--fit-parser",
                    str(lab/"ci/imx93-stock-dt-inventory.py"),"--debugfs",str(a.debugfs),
                    "--swu",str(a.swu.resolve())],check=True)
except BaseException:
    print("Original input untouched; partial scratch is private:",a.output,file=sys.stderr)
    raise
