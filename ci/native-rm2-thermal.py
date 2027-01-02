#!/usr/bin/env python3
"""Validate RM2 virtual thermal/register behavior and optional stock driver.

The test uses a disposable snapshot of the supplied firmware; nothing is
published or changed in the original disk.
"""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tabletvm import TabletVM

OTP = 0x30350000
TEMP = 0x30360300


def qtest(machine, repo, artifacts, temperature):
    args = shlex.split(subprocess.check_output(
        ['./eink', 'run', machine, '--headless', '--dry-run'], cwd=repo, text=True))
    for flag in ('-accel', '-icount'):
        if flag in args:
            index = args.index(flag)
            del args[index:index + 2]
    args[args.index('-serial') + 1] = 'none'
    args += ['-accel', 'qtest', '-qtest', 'stdio', '-monitor', 'none',
             '-snapshot', '-global', f'imx7-rm2-thermal.temperature-c={temperature}']
    with (artifacts / f'qtest-{temperature}.log').open('w') as log:
        p = subprocess.Popen(args, cwd=repo, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=log, text=True)
        try:
            events = []
            def command(s):
                p.stdin.write(s + '\n')
                p.stdin.flush()
                while True:
                    line = p.stdout.readline()
                    if not line:
                        raise RuntimeError('qtest ended: ' + s)
                    if line.startswith('OK'):
                        return line.split()[1:]
                    if line.startswith('IRQ '):events.append(line.strip())
                    if line.startswith('FAIL'):
                        raise RuntimeError(line)
            def read(addr):
                return int(command(f'readl {addr:#x}')[0], 16)
            def write(addr, v):
                command(f'writel {addr:#x} {v:#x}')
            def step(ns):
                command(f'clock_step {ns}')
            command("irq_intercept_in /machine/soc/gpcv2")
            assert read(OTP + 0x4f0) == 256 << 9
            assert read(TEMP + 0x10) == 1 << 9
            write(OTP + 0x20, 0xffffffff)
            assert read(OTP) & (1 << 9)
            write(OTP + 8, 1 << 9)
            assert not read(OTP) & (1 << 9)
            assert read(OTP + 0x4f0) == 256 << 9
            write(TEMP + 0x18, 1 << 9)
            write(TEMP + 0x14, 1 << 10)
            assert not read(TEMP + 0x10) & (1 << 11)
            step(16000)
            assert not read(TEMP + 0x10) & (1 << 11)
            step(1000)
            actual = read(TEMP + 0x10)
            assert actual & (1 << 11)
            assert (actual & 0x1ff) - 256 + 25 == temperature
            n = actual & 0x1ff
            write(TEMP, (n-1) << 9)
            assert events[-1] == "IRQ raise 49"
            write(TEMP, (n+1) << 9)
            assert events[-1] == "IRQ lower 49"
            write(TEMP, n+1)
            assert events[-1] == "IRQ raise 49"
            write(TEMP, 0)
            assert events[-1] == "IRQ lower 49"
            write(TEMP + 0x18, 1 << 10)
            assert not read(TEMP + 0x10) & (1 << 11)
            write(TEMP + 0x14, 1 << 9)
            write(TEMP + 0x14, 1 << 10)
            step(20000)
            assert not read(TEMP + 0x10) & (1 << 11)
            return dict(temperature_c=temperature, programmed=False, conversion_ns=17000,
                        measurement_valid=True, power_down_invalidates=True,
                        high_low_threshold_irq=True)
        finally:
            p.terminate()
            try: p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill(); p.wait()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--machine', required=True)
    p.add_argument('--repo', type=Path, default=ROOT/'repo')
    p.add_argument('--artifacts', type=Path, required=True)
    p.add_argument('--stock', action='store_true')
    args = p.parse_args()
    manifest=json.loads((args.repo/"machines"/args.machine/"machine.json").read_text())
    if manifest["model"]!="remarkable-2":raise ValueError("RM2 required")
    args.artifacts.mkdir(parents=True, exist_ok=True)
    result = {'qtest': [qtest(args.machine, args.repo, args.artifacts, t) for t in (30, -20)]}
    if args.stock:
        with TabletVM(args.machine,repo=args.repo,artifacts=args.artifacts/'stock',snapshot=True) as vm:
            if vm.model!='remarkable-2':raise ValueError('RM2 required')
            vm.wait_guest(240)
            vm.wait_guest_command('test -d /sys/class/thermal', timeout=120)
            output = vm.guest_run('for z in /sys/class/thermal/thermal_zone*; do printf "%s " "$(cat "$z/type")"; cat "$z/temp"; done; dmesg | grep -i -E "imx_thermal|tempmon"', timeout=90)
            if output['returncode'] or 'imx_thermal_zone 30000' not in output['stdout'].splitlines() or 'invalid sensor calibration' in output['stdout']:
                raise RuntimeError(str(output))
            result['stock'] = output['stdout']
    (args.artifacts/'thermal.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__': main()
