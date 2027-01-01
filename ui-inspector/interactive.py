"""Interactive, bounded native control protocol for one live synthetic VM.

Input: one JSON object per line. Output: one JSON result per command. No
arbitrary QML execution, no shell commands and no hard-coded page mappings.
"""
import json
from pathlib import Path
from ui_tree import format_controls
from actions import matches

class Interactive:
    def __init__(self,controller,out,screenshot):
        self.ctl=controller
        self.out=Path(out);self.out.mkdir(parents=True,exist_ok=True)
        self.screenshot=screenshot
        self.current=None;self.sequence=0
    def execute(self,cmd):
        if not isinstance(cmd,dict):raise ValueError('expected JSON command object')
        op=cmd.get('op');self.sequence+=1
        if op=='snapshot':
            self.current=self.ctl.snapshot()
            stem=self.out/f'{self.sequence:04d}-snapshot'
            stem.with_suffix('.json').write_text(json.dumps(self.current,indent=2)+'\n')
            text=format_controls(self.current)
            stem.with_suffix('.txt').write_text(text+'\n')
            return {'snapshot':self.current['snapshot'],'controls':text}
        if op=='find':
            if self.current is None:raise ValueError('take native snapshot first')
            return {'snapshot':self.current['snapshot'],'nodes':matches(self.current,cmd.get('selector'))}
        if op in ('click','scroll'):
            if self.current is None or cmd.get('snapshot')!=self.current['snapshot']:
                raise ValueError('snapshot token missing or stale; refresh native snapshot')
            node=cmd.get('id')
            if not isinstance(node,int) or isinstance(node,bool):raise ValueError('native numeric control ID required')
            result=self.ctl.click(self.current,node) if op=='click' else self.ctl.scroll(self.current,node,cmd.get('direction'))
            self.current=None
            return result
        if op=='screenshot':
            # Visual evidence remains optional, particularly for unlabeled icons.
            return {'file':str(self.screenshot(f'interactive-{self.sequence:04d}.ppm'))}
        if op=='quit':return {'quit':True}
        raise ValueError('unknown native control operation')

    def run(self,lines,emit):
        emit({'ready':True,'initial':self.execute({'op':'snapshot'})})
        for line in lines:
            if len(line)>8192:
                emit({'error':'command too large'});continue
            try:
                result=self.execute(json.loads(line))
                emit({'ok':True,'result':result})
                if result.get('quit'):return
            except (ValueError,RuntimeError,TimeoutError,StopIteration) as exc:
                emit({'error':str(exc)})
