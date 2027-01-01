#!/usr/bin/env python3
"""Backend-independent native UI control. No page-specific mappings.
The debugger is an optional, explicitly enabled loopback developer endpoint.
The tap backend must deliver actual device input, not invoke QML signals.
"""
import argparse
import json
from pathlib import Path
import subprocess
from qt_protocol import Client, windows_from_context
from ui_tree import semantic_view, resolve_action, resolve_target, format_controls


class UIController:
    def __init__(self, client, tap=None, drag=None):
        self.client = client
        self.tap = tap
        self.drag = drag
        self._window = None
        self._cached_reads = 0

    @staticmethod
    def _visible(probe):
        return (probe.get('width',0)>0 and probe.get('height',0)>0 and
                probe.get('children',0)>0 and probe.get('visible') is not False)

    def _project(self,root,engine):
        result=semantic_view(self.client.snapshot(root,engine))
        if result['truncated']:
            raise ValueError('UI snapshot exceeds traversal bound')
        return result

    def snapshot(self):
        # The live native projection also reports its window's activation.
        # Reuse it instead of retransmitting the full Qt object catalog
        # or making an extra debugger round trip for each action.
        if self._window is not None:
            root,engine=self._window
            try:
                result=self._project(root,engine)
                if (result['width']>0 and result['height']>0 and result.get('window_visible') is not False
                    and (result.get('window_active') is True or
                         (result.get('window_active') is None and self._cached_reads<2))):
                    self._cached_reads+=1
                    return result
            except (ValueError,RuntimeError,TimeoutError,StopIteration):
                pass
            self._window=None
        windows = []
        for engine in self.client.engines():
            for obj in windows_from_context(self.client.contexts(engine['id'])):
                try:
                    probe = self.client.window_probe(obj['id'], engine['id'])
                except (ValueError, RuntimeError):
                    continue
                if self._visible(probe):
                    windows.append((obj['id'], engine['id'], probe))
        active=[x for x in windows if x[2].get('active') is True]
        selected=active if active else windows
        if len(selected) != 1:
            raise ValueError(f'expected one active/visible native screen window; found {len(selected)}')
        root,engine,_=selected[0]
        result=self._project(root,engine)
        self._window=(root,engine)
        self._cached_reads=0
        return result

    def click(self, previous, node_id):
        if self.tap is None:
            raise RuntimeError('input backend not configured')
        live = self.snapshot()
        if (previous['width'], previous['height']) != (live['width'], live['height']):
            raise ValueError('screen dimensions changed; refresh UI snapshot')
        x, y = resolve_action(previous, live, node_id)
        if not (0 <= x < live['width'] and 0 <= y < live['height']):
            raise ValueError('target outside screen')
        self.tap(x, y)
        return {'x': x, 'y': y, 'from_snapshot': previous['snapshot']}

    def find(self, label, role=None, enabled=True):
        """Return genuine semantic candidates; never guess an ambiguous click."""
        snap=self.snapshot()
        return {'snapshot':snap['snapshot'],'nodes':[n for n in snap['nodes']
              if n['label'].casefold()==label.casefold() and
              (role is None or n['role']==role) and (not enabled or n['enabled'])]}

    def scroll(self, previous, node_id, direction):
        if self.drag is None:raise RuntimeError('native drag backend not configured')
        if direction not in ('up','down','left','right'):raise ValueError('invalid scroll direction')
        live=self.snapshot()
        if (previous['width'],previous['height'])!=(live['width'],live['height']):
            raise ValueError('screen dimensions changed; refresh UI snapshot')
        target=resolve_target(previous,live,node_id,('scroll',))
        x,y,w,h=target['bounds']
        if min(w,h)<24:raise ValueError('scroll viewport too small')
        a=(x+w//2,y+3*h//4);b=(x+w//2,y+h//4)
        if direction in ('left','right'):
            a=(x+3*w//4,y+h//2);b=(x+w//4,y+h//2)
        if direction in ('up','left'):a,b=b,a
        pts=[(a[0]+(b[0]-a[0])*i//8,a[1]+(b[1]-a[1])*i//8) for i in range(9)]
        self.drag(pts)
        return {'from_snapshot':previous['snapshot'],'direction':direction,'points':pts}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--local-port', required=True, type=int)
    commands = p.add_subparsers(dest='action', required=True)
    show=commands.add_parser('snapshot')
    show.add_argument('--text',action='store_true')
    show.add_argument('--save',type=Path,help='also save the full action snapshot as JSON')
    find=commands.add_parser('find')
    find.add_argument('--label',required=True)
    find.add_argument('--role',choices=('control','input','scroll','label'))
    c = commands.add_parser('click')
    c.add_argument('--snapshot', required=True, type=Path)
    c.add_argument('--id', type=int, required=True)
    c.add_argument('--tap-command', nargs='+', required=True,
                   help='explicit trusted native input command; append x and y as arguments')
    args = p.parse_args()
    client = Client(args.local_port)
    try:
        tap = (lambda x, y: subprocess.run([*args.tap_command, str(x), str(y)], check=True)) if args.action == 'click' else None
        ctl = UIController(client, tap)
        if args.action == 'snapshot':
            result = ctl.snapshot()
        elif args.action=='find':
            result=ctl.find(args.label,args.role)
        else:
            result = ctl.click(json.loads(args.snapshot.read_text()), args.id)
        if args.action=='snapshot' and args.save:
            args.save.write_text(json.dumps(result,indent=2)+'\n')
        print(format_controls(result) if args.action=='snapshot' and args.text else json.dumps(result, indent=2))
    finally:
        client.close()


if __name__ == '__main__':
    main()
