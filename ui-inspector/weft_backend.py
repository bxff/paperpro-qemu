#!/usr/bin/env python3
"""Experimental physical Paper Pro adapter, using existing weft-tablet input.
Requires explicit host, verified SSH forwarding and opt-in local Qt debug profile.
Read-only inspection does not restart Xochitl, enable developer mode or wake it.
"""
import argparse
import json
from pathlib import Path
import subprocess
from controller import UIController
from ui_tree import format_controls
from qt_protocol import Client

WIDTH, HEIGHT = 1620, 2160

class WeftTap:
    def __init__(self, host, run=subprocess.run):
        if not host or host.startswith('-'):
            raise ValueError('explicit verified SSH host or alias required')
        self.prefix = ['weft-tablet', '--host', host]
        self.run = run

    def __call__(self, x, y):
        if not 0 <= x < WIDTH or not 0 <= y < HEIGHT:
            raise ValueError('outside Paper Pro panel')
        orientation = self.run([*self.prefix, 'orientation'], check=True,
                               capture_output=True, text=True).stdout.strip()
        if orientation != '0':
            raise ValueError('portrait-only adapter; rotation requires calibration')
        self.run([*self.prefix, 'tap', f'{x/(WIDTH-1):.9f}', f'{y/(HEIGHT-1):.9f}'], check=True)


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
    c = cmd.add_parser('click')
    c.add_argument('--snapshot', required=True, type=Path)
    c.add_argument('--id', required=True, type=int)
    args=p.parse_args()
    client = Client(args.local_port)
    try:
        def tap(x,y):
            WeftTap(args.host)(x,y)
        ctl = UIController(client,tap)
        if args.action=='snapshot':
            result=ctl.snapshot()
        elif args.action=='find':
            result=ctl.find(args.label,args.role)
        else:
            previous=json.loads(args.snapshot.read_text())
            if (previous['width'],previous['height']) != (WIDTH,HEIGHT):
                p.error('only native portrait Paper Pro bounds currently supported')
            result=ctl.click(previous,args.id)
        if args.action=='snapshot' and args.save:
            args.save.write_text(json.dumps(result,indent=2)+'\n')
        print(format_controls(result) if args.action=='snapshot' and args.text else json.dumps(result,indent=2))
    finally:
        client.close()

if __name__ == '__main__':main()
