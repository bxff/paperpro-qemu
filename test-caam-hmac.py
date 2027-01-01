#!/usr/bin/env python3
"""Submit real CAAM descriptors through the emulated i.MX job ring.
Validate raw plaintext HMAC and RSA using independent Python arithmetic, not mocks.
"""
import hashlib
import hmac
import os
from pathlib import Path
import shlex
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT / "repo")
name = sys.argv[1] if len(sys.argv) > 1 else "paperpro-matrix-3291-v2"
argv = shlex.split(subprocess.check_output(
    ["./eink", "run", name, "--headless", "--dry-run", "--", "-nic", "none"], text=True
).strip())
argv[argv.index("mon:stdio")] = "null"
argv += ["-S", "-snapshot", "-monitor", "none", "-qtest", "stdio", "-qtest-log", "/dev/null"]
p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=sys.stderr, text=True, bufsize=1)

def q(cmd):
    p.stdin.write(cmd + "\n")
    p.stdin.flush()
    line = p.stdout.readline().strip()
    assert line.startswith("OK"), (cmd, line, p.poll())
    return line.split()[1:]

def w(addr, v):
    q(f"writel {addr:#x} {v:#x}")

def r(addr):
    return int(q(f"readl {addr:#x}")[0], 16)

def put(addr, data):
    for i, b in enumerate(data):
        q(f"writeb {addr+i:#x} {b:#x}")

def get(addr, n):
    return bytes(int(q(f"readb {addr+i:#x}")[0],16) for i in range(n))

JR = 0x30901000
IN, OUT, DESC, KEY, DATA, DIGEST = [0x41000000 + i*0x1000 for i in range(6)]

def submit(commands, expected_status=0, start=0, output_size=64, shared=False):
    # A one-entry ring with plain 32-bit DMA pointer; neither CPUs nor the
    # guest OS execute. All actual work is in the CAAM MMIO device.
    w(JR + 0x00, 0); w(JR + 0x04, IN)
    w(JR + 0x0c, 1)
    w(JR + 0x20, 0); w(JR + 0x24, OUT)
    w(JR + 0x2c, 1)
    put(DESC, struct.pack("<" + "I" * (len(commands)+1),
                         0xB0800000 | (0x1000 if shared else 0) | (start << 16) | (len(commands)+1), *commands))
    w(IN, DESC)
    put(DIGEST, b"\xa5"*output_size)
    w(JR + 0x1c, 1)
    assert r(OUT) == DESC
    assert r(OUT + 4) == expected_status, hex(r(OUT+4))
    assert r(JR + 0x3c) == 1
    w(JR + 0x34, 1)

try:
    key = bytes(range(16))
    data = b"native CAAM HMAC regression"
    put(KEY, key); put(DATA, data)
    def commands(alg, length, keyflag=0):
        return [0x04000000 | keyflag | len(key), KEY,
                0x8400001d | (alg << 16),
                0x24140000 | len(data), DATA,
                0x54200000 | length, DIGEST]
    for ident, algo, length in [(0x41, hashlib.sha1, 20),
                                (0x43, hashlib.sha256, 32),
                                (0x45, hashlib.sha512, 64)]:
        submit(commands(ident, length))
        assert get(DIGEST, length) == hmac.new(key, data, algo).digest(), ident
    submit(commands(0x43, 12))
    assert get(DIGEST, 12) == hmac.new(key, data, hashlib.sha256).digest()[:12]
    assert get(DIGEST+12, 4) == b"\xa5"*4
    submit(commands(0x43, 32, keyflag=0x00400000), 0x40000004)
    assert get(DIGEST, 32) == b"\xa5"*32
    submit(commands(0x43, 32, keyflag=0x00030000), 0x40000004)
    assert get(DIGEST, 32) == b"\xa5"*32
    print("PASS: native CAAM DMA SHA1/SHA256/SHA512 HMAC, truncation, unsupported encrypted/split key rejection")
    # Stock Linux RSA public PDB convention (32-bit pointers).
    N, E = 0x41006000, 0x41007000
    exponent = 65537
    for nlen in (128, 256):
        modulus = int.from_bytes(hashlib.shake_256(b"synthetic modulus").digest(nlen), "big") | (1 << (8*nlen-1)) | 1
        put(N, modulus.to_bytes(nlen, "big"))
        put(E, exponent.to_bytes(3, "big"))
        def rsa(value, flen, status=0):
            put(DATA, value.to_bytes(flen, "big"))
            submit([(3 << 12) | nlen, DATA, DIGEST, N, E, flen, 0x80180000],
                   status, start=7, output_size=nlen)
        for value, flen in [(0,1), (1,1), (123456789,4), (modulus-1,nlen)]:
            rsa(value, flen)
            assert get(DIGEST,nlen) == pow(value, exponent, modulus).to_bytes(nlen,"big")
        rsa(modulus, nlen, 0x40000004)
        assert get(DIGEST,nlen) == b"\xa5"*nlen
    print("PASS: native CAAM DMA raw RSA public 1024/2048-bit independent modular exponentiation, left padding, invalid input rejection")
    # Public Linux CAAM XTS shared descriptor arrangement. Fixed expected
    # vectors generated independently by OpenSSL-backed Python cryptography.
    SHARED = 0x41008000
    iv = bytes(range(16)); plain = bytes(range(32))
    for keylen, expected_hex in [(32, 'b62412371f8d7cf1e27c05af1a83d9b9ec410e71eb4525fb59854e22d58d3b8f'), (64, 'b82298441f93d2a0ad34668c7df66e4c9ce4d6a936a41f0f8983a38c00a32efd')]:
        key = bytes(range(keylen)); kw = list(struct.unpack("<" + "I"*(keylen//4), key))
        expected = bytes.fromhex(expected_hex)
        for encrypt in (True, False):
            op = [0x8210050d] if encrypt else [0xa1004003,0x82100504,0xa0000002,0x82101504]
            program = [0xa1004000 | (len(kw)+5), 0x02800000|keylen, *kw,
                       0x12a02808, 0, 0x00800000, 0x1a202008, 0x1a203008,
                       *op, 0xa8080b04, 0xa8080a04, 0x2b120000, 0x69300000,
                       0x5a202008, 0x5a203008]
            put(SHARED,struct.pack("<"+"I"*(len(program)+1),0xb8801200|(len(program)+1),*program))
            put(DATA,iv+(plain if encrypt else expected))
            submit([SHARED,0xf0400000,DATA,48,0xf8400000,DIGEST,48],shared=True)
            assert get(DIGEST,48) == (expected if encrypt else plain)+iv
        # Last program is decrypt. Exercise the same scatter/gather stream
        # layout that the stock Linux driver uses: IV + ciphertext input,
        # plaintext + IV output, separate entries.
        INSG, OUTSG, IVBUF, IVOUT = [0x41009000+i*0x1000 for i in range(4)]
        put(IVBUF,iv);put(DATA,expected);put(IVOUT,b"\x5a"*16)
        def sg(addr, entries):
            put(addr,b"".join(struct.pack("<IIII",0,p,n|(0x40000000 if i==len(entries)-1 else 0),0)
                             for i,(p,n) in enumerate(entries)))
        sg(INSG,[(IVBUF,16),(DATA,32)]);sg(OUTSG,[(DIGEST,32),(IVOUT,16)])
        submit([SHARED,0xf1400000,INSG,48,0xf9400000,OUTSG,48],shared=True)
        assert get(DIGEST,32)==plain and get(IVOUT,16)==iv
        submit([SHARED,0xf0400000,DATA,47,0xf8400000,DIGEST,47],0x40000004,shared=True)
        assert get(DIGEST,48) == b"\xa5"*48
    print("PASS: CAAM native shared AES-XTS-128/256 encrypt/decrypt, linear and scatter/gather, independent vectors, single-sector index and invalid size rejection")
    for n in (16,223,512):
        a=hashlib.shake_256(b"public test A").digest(n)
        b=hashlib.shake_256(b"public test B").digest(n)
        put(DATA,a);put(KEY,b)
        expected=bytes(x^y for x,y in zip(a,b))
        def pkha(nreg,out,flags=0,status=0):
            submit([0x12920004,nreg,0x220c0000|n,DATA,0x220d0000|n,KEY,
                    0x81820002,0x600d0000|flags|n,out],status,output_size=n)
        pkha(n,DIGEST)
        assert get(DIGEST,n)==expected
        sg(OUTSG,[(DIGEST,n//2),(IVOUT,n-n//2)])
        pkha(n,OUTSG,0x01000000)
        assert get(DIGEST,n//2)+get(IVOUT,n-n//2)==expected
        pkha(n+1,DIGEST,status=0x40000004)
        assert get(DIGEST,n)==b"\xa5"*n
    print("PASS: PKHA binary-field equal-width addition via MMIO, direct and scatter/gather, length rejection")



finally:
    p.terminate()
    p.wait(timeout=10)
