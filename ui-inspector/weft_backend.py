#!/usr/bin/env python3
"""Experimental physical Paper Pro adapter, using existing weft-tablet input.
Requires explicit host, verified SSH forwarding and opt-in local Qt debug profile.
Read-only inspection does not restart Xochitl, enable developer mode or wake it.
"""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import sys
from controller import UIController
from ui_tree import format_controls
from qt_protocol import Client
from actions import run_actions
from interactive import Interactive

WIDTH, HEIGHT = 1620, 2160

class WeftTap:
    """Native touch and capture via the existing verified SSH client."""
    def __init__(self, host, run=subprocess.run):
        if not host or host.startswith('-'):
            raise ValueError('explicit verified SSH host or alias required')
        self.prefix = ['weft-tablet', '--host', host]
        self.run = run

    def _normal_portrait(self):
        state = self.run([*self.prefix, 'display-state'], check=True,
                         capture_output=True, text=True).stdout.strip()
        if state != 'Normal':
            raise ValueError('tablet display is not awake; leave wake to the caller')
        orientation = self.run([*self.prefix, 'orientation'], check=True,
                               capture_output=True, text=True).stdout.strip()
        if orientation != '0':
            raise ValueError('portrait-only adapter; rotation requires calibration')

    @staticmethod
    def _coords(x,y):
        if not 0 <= x < WIDTH or not 0 <= y < HEIGHT:
            raise ValueError('outside Paper Pro panel')
        return [f'{x/(WIDTH-1):.9f}', f'{y/(HEIGHT-1):.9f}']

    def __call__(self, x, y):
        coords=self._coords(x,y)
        self._normal_portrait()
        self.run([*self.prefix,'--rotate','0','tap',*coords],check=True)

    def drag(self,points):
        if len(points)<2:raise ValueError('swipe requires at least two points')
        for x,y in points:self._coords(x,y)
        # Controller.scroll generates one straight line. Do not silently turn
        # an arbitrary path into a swipe or a pen stroke.
        a,b=points[0],points[-1]
        if a==b or not (all(x==a[0] for x,y in points) or all(y==a[1] for x,y in points)):
            raise ValueError('native swipe requires one straight axis')
        self._normal_portrait()
        self.run([*self.prefix,'--rotate','0','swipe',*self._coords(*a),*self._coords(*b)],check=True)

    def screenshot(self,dest):
        dest=Path(dest).with_suffix('.png')
        if dest.exists():raise ValueError('refuse to overwrite screenshot')
        self._normal_portrait()
        self.run([*self.prefix,'--rotate','0','screenshot',str(dest)],check=True)
        with dest.open('rb') as f:header=f.read(24)
        if len(header)!=24 or header[:8]!=b'\x89PNG\r\n\x1a\n' or header[12:16]!=b'IHDR' or struct.unpack('>II',header[16:24])!=(WIDTH,HEIGHT):
            raise ValueError('unexpected native screenshot dimensions or format')
        return dest

class PhysicalController(UIController):
    def snapshot(self):
        snap=super().snapshot()
        if (snap['width'],snap['height'])!=(WIDTH,HEIGHT):
            raise ValueError('only native portrait Paper Pro bounds currently supported')
        return snap


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--host', required=True)
    p.add_argument('--local-port', type=int, required=True,
                   help='already established, authenticated loopback-only SSH forward')
    cmd = p.add_subparsers(dest='action', required=True)
    show=cmd.add_parser('snapshot')
    show.add_argument('--text',action='store_true')
    show.add_argument('--save',type=Path)
    find=cmd.add_parser('find')
    find.add_argument('--label',required=True)
    find.add_argument('--role',choices=('control','input','scroll','label'))
    for action in ('click','scroll'):
        c=cmd.add_parser(action)
        c.add_argument('--snapshot', required=True, type=Path)
        c.add_argument('--id', required=True, type=int)
        if action=='scroll':c.add_argument('--direction',required=True,choices=('up','down','left','right'))
    batch=cmd.add_parser('actions')
    batch.add_argument('--spec',required=True,type=Path)
    batch.add_argument('--artifacts',required=True,type=Path)
    inter=cmd.add_parser('interactive')
    inter.add_argument('--artifacts',required=True,type=Path)
    args=p.parse_args()
    backend=WeftTap(args.host)
    client=Client(args.local_port)
    try:
        ctl=PhysicalController(client,backend,backend.drag)
        if args.action=='snapshot':
            result=ctl.snapshot()
        elif args.action=='find':
            result=ctl.find(args.label,args.role)
        elif args.action in ('click','scroll'):
            previous=json.loads(args.snapshot.read_text())
            if (previous['width'],previous['height'])!=(WIDTH,HEIGHT):
                p.error('only native portrait Paper Pro bounds currently supported')
            result=ctl.click(previous,args.id) if args.action=='click' else ctl.scroll(previous,args.id,args.direction)
        else:
            out=args.artifacts.resolve();out.mkdir(parents=True,exist_ok=False)
            capture=lambda name:backend.screenshot(out/name)
            if args.action=='interactive':
                Interactive(ctl,out,capture).run(sys.stdin,lambda obj:print(json.dumps(obj),flush=True))
                return
            result=run_actions(ctl,json.loads(args.spec.read_text()),out,capture)
        if args.action=='snapshot' and args.save:
            args.save.write_text(json.dumps(result,indent=2)+'\n')
        print(format_controls(result) if args.action=='snapshot' and args.text else json.dumps(result,indent=2))
    finally:
        client.close()

if __name__=='__main__':main()
