#!/usr/bin/env python3
"""Generate firmware-specific expectations from the verified local image."""
import argparse,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('metadata',type=Path)
p.add_argument('output',type=Path)
p.add_argument('--board-metadata',type=Path,help='verified FIT DTB capability metadata')
a=p.parse_args()
meta=json.loads(a.metadata.read_text())
board=json.loads(a.board_metadata.read_text()) if a.board_metadata else {}
launch=board.get('version')=='3.14.1.10'
a.output.mkdir(parents=True,exist_ok=True)
nfc=meta['ctn730.fw']
case=json.loads((ROOT/'scenarios/nfc-stock-update.json').read_text())
for step in case['steps']:
    prop=step.get('property')
    if prop=='update-pages' and 'equals' in step:step['equals']=nfc['pages']
    elif prop=='firmware-major':step['equals']=nfc['major']
    elif prop=='firmware-minor':step['equals']=nfc['minor']
    elif step.get('name')=='stock-driver-nfc-success':
        version=f"{nfc['major']:02d}.{nfc['minor']:02d}".replace('.',r'\.')
        step['command']=f"dmesg | grep -E 'FW update to {version} succeeded|FW already up-to-date: {version}'"
(a.output/'nfc.json').write_text(json.dumps(case,indent=2)+'\n')
elan=meta['elants_spi.bin']
case=json.loads((ROOT/'scenarios/legacy-input-and-update.json').read_text())
case['name']='Stock digitizer version and native kernel input'
for step in case['steps']:
    if step.get('property')=='update-received':
        # The model starts at the current hardware version. An identical image
        # requires no update; other firmware must transfer its actual bytes.
        step['equals']=0 if elan['version']==0x6712 else elan['bytes']
    elif step.get('property')=='firmware-version':step['equals']=elan['version']
(a.output/'digitizer.json').write_text(json.dumps(case,indent=2)+'\n')

# A genuine interface is required, not just a successful command probe.
wifi=meta['sd_w61x_v1.bin.se']
case=json.loads((ROOT/'scenarios/wifi-station-stock.json').read_text())
for step in case['steps']:
    if step.get('property')=='firmware-received':step['equals']=wifi['bytes']
(a.output/'wifi-station.json').write_text(json.dumps(case,indent=2)+'\n')

bt=meta['uartspi_n61x_v1.bin.se']
case=json.loads((ROOT/'scenarios/bluetooth-stock.json').read_text())
for step in case['steps']:
    if step.get('property')=='firmware-received':step['equals']=bt['bytes']
    elif step.get('name')=='stock-driver-firmware-complete':
        if launch:
            name=step['name'];step.clear();step.update(op='wait_trace',name=name,pattern=f"^rm_bt_firmware_complete verified firmware bytes={bt['bytes']}$",timeout=300)
        else:step['command']=f"dmesg | grep -F 'FW Download Complete: {bt['bytes']} bytes'" 
(a.output/'bluetooth.json').write_text(json.dumps(case,indent=2)+'\n')

panel=meta['cumulus_bridge.bit']
case=json.loads((ROOT/'scenarios/panel-stock.json').read_text())
for step in case['steps']:
    if step.get('property')=='firmware-received':step['equals']=panel['bytes']
    if launch and step.get('name')=='stock-fpga-programming-complete':
        name=step['name'];step.clear();step.update(op='wait_serial',name=name,pattern=r'^FPGA Loaded OK\r?$',timeout=300)
(a.output/'panel.json').write_text(json.dumps(case,indent=2)+'\n')

if a.board_metadata:
    board=json.loads(a.board_metadata.read_text())
    caps=board['board_capabilities']
    drivers=board.get('stock_driver_capabilities',{})
    system=json.loads((ROOT/'scenarios/system-board-stock.json').read_text())
    for step in system['steps']:
        key={'actual-stock-boot-counter-ticks':'boot_time_counter','native-bootloader-log':'bootlog_node'}.get(step.get('name'))
        driver={'native-bootloader-log':'bootlog_driver','native-mu-driver-binding':'mu_driver','native-apbh-driver-binding':'apbh_driver'}.get(step.get('name'))
        reason=None
        if key and not caps[key]:reason='Original selected vendor DTB lacks '+key
        elif driver and drivers.get(driver) is False:reason='Original stock kernel module/alias manifests omit '+driver
        if reason:
            name=step['name'];step.clear()
            step.update(op='not_applicable',name=name,reason=reason)
    (a.output/'system-board.json').write_text(json.dumps(system,indent=2)+'\n')
