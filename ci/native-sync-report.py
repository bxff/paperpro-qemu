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
    rm1=model=='remarkable-1'
    require(model in ('remarkable-2','remarkable-paper-pro','remarkable-paper-pro-move','remarkable-paper-pure','remarkable-1'),'unsupported model identity')
    require(FIRMWARE.fullmatch(firmware) and transport in ('usb','wifi') and profile in ('legacy','current','current-metadata-drift'),'invalid fixture coordinates')
    require((rm1 and firmware=='3.30.0.119' and transport=='usb' and profile=='current-metadata-drift' and wire_required and not execute_required and not require_live) or (not rm1 and profile in ('legacy','current')),'RM1 qualification requires exact drift runtime, no live claim')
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
    rm1_evidence=None
    if rm1:
        package='f8afd485c2d14b561b4777602e52c110e544b212210396bf05e8f04b9b3c2b73'
        stock='4fd7ce01da760cac730dd64fe8c1256471e01fe4a410da9af8572503b82483f8'
        require(p['preflight_exit']==0 and p['preflight_receipt']=='weft-dbus-profile=current-metadata-drift' and p['runtime_marker']=='dbus: claimed no.remarkable.sync with CurrentMetadataDrift profile' and p['ordinary_unpaired'] is True and p['stock_excluded'] is True and p['original_sha256']==package and p['stock_sync_sha256']==stock and p['original_rootfs_sha256']=='beb8e41ac772c5d86382fe086b3dc923bfb3f857926a77f7da1fb723e8dd966d' and p['original_bootloader_sha256']=='cd15a33616c6cbdf592fcdc5f1241b09cd2f495e05ccbce99dea173576f0a270' and p['stock_xochitl_sha256']=='9383c5ef0837dc33a5185c026f20ba806772f8957a181f016ec8dc391e1bd2db' and p['stock_advertised_execute']=='(asasasbi)','exact RM1 provenance drift receipt mismatch')
        owners=p['owners'];original=owners['stock'];candidate=owners['candidate']
        unique=lambda peer:isinstance(peer,str) and re.fullmatch(r':[0-9]+\.[0-9]+',peer)
        require(unique(original['owner']) and unique(candidate['owner']) and original['owner']!=candidate['owner'] and type(original['pid']) is int and original['pid']>0 and type(candidate['pid']) is int and candidate['pid']>0 and original['binary_sha256']==stock and candidate['binary_sha256']==binary,'stock/candidate owner provenance mismatch')
        require(d['beforeClose']['count']==second and digest(d['beforeClose']['sha256'])==closed['sha256']==reopened['sha256'],'RM1 before-close/closed/reopened hash mismatch')
        require(headers is not None and len(matches)==1 and reload['candidate_owner']==candidate['owner']==matches[0].get('sender'),'exact native candidate reload sender mismatch')
        wire['candidate_sender_verified']=True
        x=load(g/'rm1-current-execute.json');call=x['call'];reply=x['reply']
        require(x['cli_returncode']==0 and x['candidate_signal_count']==0 and call['type']==1 and call['member']=='execute' and call['signature']=='(asasasb)' and unique(call['sender']) and call['destination']==candidate['owner'] and type(call['serial']) is int and call['serial']>0 and reply['type']==2 and reply.get('signature','')=='' and reply['sender']==candidate['owner'] and reply['destination']==call['sender'] and reply['reply_serial']==call['serial'],'exact ordinary RM1 candidate execute call/reply mismatch')
        network=load(g/'rm1-rndis-evidence.json')
        for key in ('initial','reconnected'):
            n=network[key]
            require(n['rndis-host-ready'] is True and (n['rndis-host-phase'],n['rndis-enumeration-stage'],n['rndis-control-stage'])==(6,5,0) and n['rndis-guest-frames']>0 and n['rndis-host-frames']>0 and n['rndis-rejected-frames']==0 and n['stock_dhcp_unit']=='usb-ethernet-udhcpd-usb0.service' and n['stock_dhcp_unit_sha256']=='5a95fa3aa800dc69119988e79d7ce78a202cbcbef03dac8bb4a40c9cae60bd96' and n['stock_dhcp_config_sha256']=='e9165e28e701f3bb009283d5afc51c03a7646a7b1c0cec426aae5e2d38cc5025' and n['http_probe'] is True,'actual stock RNDIS network proof missing')
        require(network['disconnected']['rndis-host-ready'] is False and network['disconnected']['rndis-rejected-frames']==0,'actual stock RNDIS disconnect missing')
        rm1_evidence={'original_sha256':package,'original_rootfs_sha256':p['original_rootfs_sha256'],'original_bootloader_sha256':p['original_bootloader_sha256'],'stock_xochitl_sha256':p['stock_xochitl_sha256'],'stock_sync_sha256':stock,'ordinary_unpaired':True,'preflight_receipt':p['preflight_receipt'],'candidate_execute_signature':call['signature'],'candidate_execute_reply_verified':True,'native_before_close_sha256':d['beforeClose']['sha256'],'rndis_reconnect_verified':True,'stock_dhcp_unit':network['initial']['stock_dhcp_unit'],'stock_dhcp_unit_sha256':network['initial']['stock_dhcp_unit_sha256'],'stock_dhcp_config_sha256':network['initial']['stock_dhcp_config_sha256'],'initial_and_reconnect_http_verified':True}
    possible=None
    q=g/'qt-wire-after-signed-open.json';after=g/'xochitl-subscriber-after-reload.json'
    if q.is_file() and after.is_file():
        a=load(q)['subscriber_after_signed_ingress_clean_open'];b=load(after)
        if a.get('unparsed_requests')==b.get('unparsed_requests')==0:
            possible=bool(a['possible_documentFinished_requested_matches'] or b['possible_documentFinished_requested_matches'])
    visual=d['visual'];reopen_visual=d['reopen']['visual']
    require(visual['changed_pixels']==s['openEditorVisualChangedPixels'] and reopen_visual['matches_open_roi']==s['openEditorMatchesReopenedROI'],'panel evidence mismatch')
    if rm1:
        require(visual.get('status')==reopen_visual.get('status')=='not-measured' and visual['changed_pixels'] is None and reopen_visual['matches_open_roi'] is None,'RM1 display evidence must be unclaimed')
        qualified=False;status='unqualified-not-measured'
    else:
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
    return {'model':model,'firmware':firmware,'weft_git_sha':weft,'native_binary_sha256':binary,'transport':transport,'actual_native_dbus_profile':profile,'durable_signed_roundtrip':'pass','first_strokes':first,'second_strokes':second,'native_offline_strokes':offline,'prior_native_strokes_unchanged':second,'native_reopen_sha256':reopened['sha256'],'offline_return_sha256':poll['sha256'],'native_dbus_delivery':wire,**({'rm1_abi_and_transport':rm1_evidence} if rm1 else {}),'live_stock_repaint':{'status':status,'open_changed_pixels':visual['changed_pixels'],'open_matches_reopened_roi':reopen_visual['matches_open_roi'],'possible_matching_subscriber_observed':possible},'legacy_execute':exec_report,'scope':'synthetic actual stock QEMU native receiver, not physical latency or original cloud account; no vendor binaries or raw payloads'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--artifacts',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    for k in ('model','firmware','weft','binary','transport','profile'):p.add_argument('--'+k,required=True)
    for k in ('wire-required','execute-required','require-live'):p.add_argument('--'+k,action='store_true')
    a=p.parse_args();r=report(a.artifacts,a.model,a.firmware,a.weft,a.binary,a.transport,a.profile,wire_required=a.wire_required,execute_required=a.execute_required,require_live=a.require_live);a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
if __name__=='__main__':main()
