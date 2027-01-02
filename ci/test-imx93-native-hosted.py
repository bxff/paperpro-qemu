#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline exact official-object reception tests; no vendor bytes."""
import hashlib
import io
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch

mod=runpy.run_path(str(Path(__file__).with_name("run-imx93-native-representatives.py")))
data=b"synthetic public fixture"
digest=hashlib.sha256(data).hexdigest()
key="synthetic.swu"


class Response(io.BytesIO):
    status=200
    def __init__(self,payload,header):
        super().__init__(payload);self.headers={"Content-Length":header}


class Opener:
    def __init__(self,payload,header):self.payload,self.header=payload,header
    def open(self,url,timeout):
        assert url==mod["OFFICIAL"]+key and timeout==60
        return Response(self.payload,self.header)


with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    for name,payload,header,expected in (
        ("valid",data,str(len(data)),True),
        ("wrong-size",data,str(len(data)-1),False),
        ("oversize",data+b"!",str(len(data)),False),
        ("corrupt",b"!"+data[1:],str(len(data)),False),
        ("short",data[:-1],None,False),
    ):
        with patch("urllib.request.build_opener",return_value=Opener(payload,header)):
            try:
                mod["download"](p/name,key,len(data),digest)
                passed=True
            except RuntimeError:
                passed=False
            assert passed==expected
    assert (p/"valid").read_bytes()==data
try:mod["NoRedirect"]().redirect_request()
except RuntimeError:pass
else:raise AssertionError("official redirect accepted")
print("PASS exact official length/hash and redirect rejection")
