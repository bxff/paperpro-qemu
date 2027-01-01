"""Declarative native Qt UI actions. No page maps or arbitrary QML evaluation."""
import json
import time
from pathlib import Path
from ui_tree import format_controls

SELECTOR_FIELDS={'label','role','type','icon_hint','enabled'}

def matches(snap, selector):
    if not isinstance(selector,dict) or not selector or set(selector)-SELECTOR_FIELDS:
        raise ValueError('selector must specify actual native label, role, type, icon or enabled state')
    if 'enabled' not in selector:selector={**selector,'enabled':True}
    def same(node,key,value):
        if key=='label':
            return isinstance(value,str) and node.get(key,'').casefold()==value.casefold()
        return node.get(key)==value
    return [n for n in snap['nodes'] if all(same(n,k,v) for k,v in selector.items())]

def run_actions(ctl, steps, out, screenshot=None, *, clock=time.monotonic, sleep=time.sleep):
    """Each action resolves actual current screen semantics; ambiguity fails.
    Saves native snapshots/results for machine inspection and uses real input.
    """
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if not isinstance(steps,list) or not steps or len(steps)>200:
        raise ValueError('expected 1..200 declarative actions')
    results=[]
    for index,step in enumerate(steps):
        if not isinstance(step,dict):raise ValueError('action must be an object')
        op=step.get('op');selector=step.get('selector')
        if op not in ('snapshot','wait','assert','click','scroll','screenshot'):
            raise ValueError('unsupported native UI action')
        if op in ('wait','assert','click','scroll') and selector is None:
            raise ValueError('native selector is required')
        prefix=f'{index:03d}-{op}'
        result={'op':op}
        if op=='screenshot':
            if screenshot is None:raise ValueError('no screenshot backend')
            result['screenshot']=str(screenshot(prefix+'.ppm'))
        else:
            wanted=step.get('count',1)
            if not isinstance(wanted,int) or isinstance(wanted,bool) or wanted<0:
                raise ValueError('invalid expected match count')
            timeout=step.get('timeout',120)
            if not isinstance(timeout,(int,float)) or timeout<=0 or timeout>1200:
                raise ValueError('invalid native wait timeout')
            deadline=clock()+timeout
            while True:
                try:
                    snap=ctl.snapshot()
                except (RuntimeError,ValueError,TimeoutError,StopIteration):
                    if op!='wait' or clock()>=deadline:raise
                    sleep(1);continue
                (out/(prefix+'.json')).write_text(json.dumps(snap,indent=2)+'\n')
                (out/(prefix+'.txt')).write_text(format_controls(snap)+'\n')
                nodes=matches(snap,selector) if selector is not None else None
                if op=='snapshot' or (nodes is not None and len(nodes)==wanted):break
                if op!='wait' or clock()>=deadline:
                    raise ValueError(f'{prefix}: native selector got {len(nodes) if nodes is not None else 0}, wanted {wanted}')
                sleep(1)
            result['snapshot']=snap['snapshot']
            if nodes is not None:result['matches']=[n['id'] for n in nodes]
            if op in ('click','scroll'):
                if nodes is None or len(nodes)!=1:raise ValueError('action requires one unique native target')
                result['action']=ctl.click(snap,nodes[0]['id']) if op=='click' else ctl.scroll(snap,nodes[0]['id'],step.get('direction'))
        results.append(result)
        (out/'results.json').write_text(json.dumps(results,indent=2)+'\n')
    return results
