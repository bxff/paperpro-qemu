#!/usr/bin/env python3
"""Validate actual native signed test evidence; emit metadata only, never raw logs."""
import argparse,hashlib,json,re
from pathlib import Path
SHA=re.compile(r'[0-9a-f]{64}')
FIRMWARE=re.compile(r'[0-9]+(?:\.[0-9]+){3}')
def require(ok,message):
    if not ok:raise ValueError(message)
def load(path):
    if not path.is_file() or path.stat().st_size>1024*1024:raise ValueError('missing/oversized native evidence: '+path.name)
    return json.loads(path.read_text())
def digest(value):
    require(isinstance(value,str) and SHA.fullmatch(value),'invalid exact SHA');return value
def report(artifacts,model,firmware,weft,binary,transport,profile,*,wire_required=False,execute_required=False,require_live=False):
    require(model in ('remarkable-2','remarkable-paper-pro','remarkable-paper-pro-move','remarkable-paper-pure','remarkable-1'),'unsupported model identity')
    require(FIRMWARE.fullmatch(firmware) and transport in ('usb','wifi') and profile in ('legacy','current'),'invalid fixture coordinates')
    require(isinstance(weft,str) and re.fullmatch(r'[0-9a-f]{40}',weft),'invalid Weft git SHA');digest(binary)
    s=load(artifacts/'summary.json');i=load(artifacts/'ingress-milestones.json');d=load(artifacts/'offline-diagnostic.json');g=artifacts/'guest';p=load(g/'dbus-profile.json')
    require(s['actualStockEditor'] is True and s['firmware']==firmware and s['binarySha256']==binary and s['transport']==transport and s['dbusProfile']=='weft-dbus-profile='+profile,'native summary identity mismatch')
    require(p['model']==model and p['firmware']==firmware and p['profile']==s['dbusProfile'],'native actual preflight identity mismatch')
    require(i['firmware']==firmware and i['binarySha256']==binary and i['firstExact'] is True and i['secondExact'] is True,'signed ingress not exact')
    first,second,offline=(s[k] for k in ('firstStrokes','secondStrokes','offlineStrokes'))
    require((first,second,offline)==(44,94,95) and (i['firstStrokes'],i['secondStrokes'],d['secondStrokes'])==(first,second,second),'exact fixed workload mismatch')
    closed,reopened=d['reopen']['closed'],d['reopen']['reopened']
    require(closed['count']==reopened['count']==second and digest(closed['sha256'])==digest(reopened['sha256']),'native exact reopen failed')
    stroke=d['stroke'];poll=d['poll']
    require(stroke['before']['count']==second and stroke['before']['sha256']==reopened['sha256'] and stroke['after_close']['count']==offline and digest(stroke['after_close']['sha256'])==digest(poll['sha256']) and poll['count']==offline and poll['priorUnchanged']==second,'native offline previous ink not exact')
    reload=d['reload'];require(reload['document_finished_count']==reload['exact_relative_path_count']==1,'actual native D-Bus exact path delivery missing or repeated')
    headers=reload.get('actual_weft_wire_headers')
    wire={'observed_documentFinished_count':1,'exact_relative_path_count':1,'binary_signature':None}
    if headers is not None:
        matches=[h for h in headers if h.get('type')==4 and h.get('member')=='documentFinished']
        require(len(matches)==1 and matches[0].get('signature')=='(ay)(aay)(aay)','actual native wire shape mismatch')
        wire['binary_signature']=matches[0]['signature']
    elif wire_required:raise ValueError('required binary native D-Bus wire evidence missing')
    possible=None
    q=g/'qt-wire-after-signed-open.json';after=g/'xochitl-subscriber-after-reload.json'
    if q.is_file() and after.is_file():
        a=load(q)['subscriber_after_signed_ingress_clean_open'];b=load(after)
        if a.get('unparsed_requests')==b.get('unparsed_requests')==0:
            possible=bool(a['possible_documentFinished_requested_matches'] or b['possible_documentFinished_requested_matches'])
    visual=d['visual'];reopen_visual=d['reopen']['visual']
    require(visual['changed_pixels']==s['openEditorVisualChangedPixels'] and reopen_visual['matches_open_roi']==s['openEditorMatchesReopenedROI'],'panel evidence mismatch')
    qualified=visual['changed_pixels']>=100 and reopen_visual['matches_open_roi'] is True
    status='qualified-real-panel-repaint' if qualified else 'unqualified-no-matching-subscriber-observed' if possible is False else 'unqualified-live-repaint-not-observed'
    if require_live:require(qualified,'required live stock repaint not qualified')
    exec_report=None;ep=g/'legacy-execute-wire-timing.json'
    if ep.is_file():
        e=load(ep);require(profile=='legacy' and e['reply_before_first_signal'] is True and e['signal_members']==['isSyncingChanged','isSyncingChanged','finished','pathsDeleted'],'native Legacy execute order not exact')
        eh=e['actual_binary_headers'];call=[x for x in eh if x.get('type')==1 and x.get('member')=='execute'];reply=[x for x in eh if x.get('type')==2 and x.get('reply_serial')==e['call_serial']]
        require(len(call)==len(reply)==1 and call[0]['serial']==e['call_serial'] and call[0]['signature']=='s(asasasb)' and reply[0]['serial']==e['reply_serial'] and reply[0].get('signature','')=='','native Legacy execute wire mismatch')
        require(isinstance(e['reply_to_first_signal_guest_ms'],(int,float)) and e['reply_to_first_signal_guest_ms']>=0,'native Legacy execute invalid timing')
        exec_report={k:e[k] for k in ('reply_before_first_signal','reply_to_first_signal_guest_ms','call_to_reply_guest_ms','signal_members','timing_scope')}
    elif execute_required:raise ValueError('required native Legacy execute evidence missing')
    return {'model':model,'firmware':firmware,'weft_git_sha':weft,'native_binary_sha256':binary,'transport':transport,'actual_native_dbus_profile':profile,'durable_signed_roundtrip':'pass','first_strokes':first,'second_strokes':second,'native_offline_strokes':offline,'prior_native_strokes_unchanged':second,'native_reopen_sha256':reopened['sha256'],'offline_return_sha256':poll['sha256'],'native_dbus_delivery':wire,'live_stock_repaint':{'status':status,'open_changed_pixels':visual['changed_pixels'],'open_matches_reopened_roi':reopen_visual['matches_open_roi'],'possible_matching_subscriber_observed':possible},'legacy_execute':exec_report,'scope':'synthetic actual stock QEMU native receiver, not physical latency or original cloud account; no vendor binaries or raw payloads'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--artifacts',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    for k in ('model','firmware','weft','binary','transport','profile'):p.add_argument('--'+k,required=True)
    for k in ('wire-required','execute-required','require-live'):p.add_argument('--'+k,action='store_true')
    a=p.parse_args();r=report(a.artifacts,a.model,a.firmware,a.weft,a.binary,a.transport,a.profile,wire_required=a.wire_required,execute_required=a.execute_required,require_live=a.require_live);a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
if __name__=='__main__':main()
