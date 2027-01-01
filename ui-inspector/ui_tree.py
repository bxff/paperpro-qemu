#!/usr/bin/env python3
"""Generic screen semantics from a real Qt Quick UI projection.
No page names, coordinates, pre-written actions or OCR guesses are used.
"""
import hashlib, json, re
from pathlib import Path
from html import unescape

def clean_label(value):
    # Some QML labels use rich text. Preserve visible text; don't treat it as
    # an instruction or render markup. Input/password contents are redacted in
    # the actual projection before transmission.
    return ' '.join(unescape(re.sub(r'<[^>]*>',' ',value or '')).split())[:200]


def is_private_glyph(text):
    return bool(text) and all(0xe000 <= ord(c) <= 0xf8ff or
                              0xf0000 <= ord(c) <= 0x10fffd for c in text)


def format_controls(snapshot):
    """A compact, truthful agent view. Keep the JSON snapshot for actions."""
    lines=[f"Snapshot {snapshot['snapshot']} ({snapshot['width']}×{snapshot['height']})"]
    for n in snapshot['nodes']:
        label=json.dumps(n['label'],ensure_ascii=False) if n['label'] else '(unlabelled)'
        icon=n.get('icon_hint')
        if icon:label+=f" [icon {json.dumps(icon,ensure_ascii=True)}]"
        if not n['label']:
            # Expose actual native type names when older QML supplies no
            # accessible text. This is not an invented label or page mapping.
            name=re.sub(r'_QML(?:TYPE)?_\d+$','',n['type'])
            if name:label+=f" [native type {name}]"
        state='' if n['enabled'] else ' disabled'
        lines.append(f"{n['id']:>3} {n['role']}{state}: {label} @ {','.join(map(str,n['bounds']))}")
    return '\n'.join(lines)


def contains(parent,child):
    x,y,w,h=parent; a,b,c,d=child
    return a>=x and b>=y and a+c<=x+w+2 and b+d<=y+h+2


def semantic_view(snapshot):
    items=snapshot['elements'];controls=[];claimed=set()
    for item in items:
        if item['role'] not in ('control','input','scroll'):continue
        path=item['path'];box=list(item['bounds']);text=clean_label(item['text'])
        # Gesture surfaces and scrolling containers are not click targets.
        # The actual content item/button remains independently available.
        typ=item['type']; area=box[2]*box[3]
        if 'MouseArea' in typ and area>0.55*snapshot['width']*snapshot['height'] and not text and not item['name']:
            continue
        role='scroll' if any(x in typ for x in ('Flickable','ListView','GridView')) else item['role']
        descendants=[x for x in items if x['role']=='label' and x['path'].startswith(path+'.') and x['text'] and contains(box,x['bounds'])]
        icons=[x.get('icon') for x in items if x.get('icon') and (x['path']==path or x['path'].startswith(path+'.')) and contains(box,x['bounds'])]
        descendants.sort(key=lambda x:(x['path'].count('.'),x['path']))
        if not text and descendants and role!='scroll':
            nearest=descendants[0]['path'].count('.')
            candidates={clean_label(x['text']) for x in descendants if x['path'].count('.')==nearest}
            if len(candidates)==1:text=candidates.pop()
        # A font private-use glyph is a pictogram, not a textual label.
        # Keep the actual glyph as an icon hint rather than inventing its name.
        if is_private_glyph(text):
            icons.append(text)
            text=''
        if text:
            for x in descendants:
                if clean_label(x['text'])==text:claimed.add(x['path'])
        # Keep explicit roles; an unlabelled icon is a real control, not an
        # inferred name. The agent can use an accompanying panel capture.
        controls.append({'path':path,'role':role,'label':text or clean_label(item['name']),
                         'type':item['type'],'enabled':item['enabled'],'bounds':box,'icon_hint':icons[0] if len(set(icons))==1 else None})
    labels=[]
    for item in items:
        if item['role']!='label' or item['path'] in claimed:continue
        text=clean_label(item['text']);
        if not text or is_private_glyph(text):continue
        labels.append({'path':item['path'],'role':'label','label':text,'type':item['type'],
                       'enabled':item['enabled'],'bounds':list(item['bounds'])})
    # Deterministic IDs only for this snapshot. Dedupe exact coincident
    # semantic nodes (style wrapper and immediate button sometimes overlap).
    unique=[];seen=set()
    for node in controls+labels:
        key=(node['role'],node['label'],tuple(node['bounds']),node['enabled'])
        if key in seen:continue
        seen.add(key);unique.append(node)
    # When a labelled actual control and anonymous overlapping mouse area
    # have exactly identical bounds, prefer the semantic control.
    labelled_boxes={tuple(n['bounds']) for n in unique if n['role']=='control' and n['label']}
    unique=[n for n in unique if not (n['role']=='control' and not n['label'] and tuple(n['bounds']) in labelled_boxes)]
    for n,node in enumerate(unique,1):node['id']=n
    digest=hashlib.sha256(json.dumps(unique,sort_keys=True).encode()).hexdigest()[:16]
    return {'snapshot':digest,'width':snapshot['width'],'height':snapshot['height'],
            'truncated':snapshot.get('truncated',False),'window_visible':snapshot.get('window_visible'),
            'window_active':snapshot.get('window_active'),'nodes':unique}


def resolve_target(old,new,node_id,roles,tolerance=3):
    """Refuse stale targets, disabled controls, and unrecognized actions.
    Action backend issues a normal touch at these native screen coordinates.
    """
    match=next((n for n in old['nodes'] if n['id']==node_id),None)
    if not match or match['role'] not in roles or not match['enabled']:
        raise ValueError('target is not an enabled requested role')
    live=next((n for n in new['nodes'] if n['path']==match['path'] and
              n['type']==match['type'] and n['label']==match['label'] and n.get('icon_hint')==match.get('icon_hint') and
              n['role']==match['role'] and n['enabled']),None)
    if not live or any(abs(a-b)>tolerance for a,b in zip(match['bounds'],live['bounds'])):
        raise ValueError('stale target; refresh UI snapshot')
    return live

def resolve_action(old,new,node_id,tolerance=3):
    live=resolve_target(old,new,node_id,('control','input'),tolerance)
    x,y,w,h=live['bounds'];return (x+w//2,y+h//2)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('snapshot',type=Path);args=p.parse_args()
    print(json.dumps(semantic_view(json.loads(args.snapshot.read_text())),indent=2))
