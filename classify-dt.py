#!/usr/bin/env python3
"""Classify exact enabled DT bindings, without claiming hardware parity from presence."""
import csv
from pathlib import Path
root = Path(__file__).resolve().parent
rows = csv.DictReader((root/'evidence/enabled-dt-nodes.tsv').open(), delimiter='\t')
# Rules use the exact 3.29.1.0 rev-F bindings, existing machine source and actual tests.
# Multiple bindings may refer to the same physical hardware. Unknown is deliberately not 'supported'.
rules = [
('logic', 'DT/grouping or kernel abstraction; no separately modeled hardware', ['simple-bus','fsl,aips-bus','fsl,spba-bus','fixed-clock','regulator-fixed','arm,idle-state','cache','operating-points-v2','shared-dma-pool','usb-c-connector','mmc-pwrseq-simple','i2c-mux-gpio','fsl,imx-display-subsystem']),
('functional', 'Cortex-A53 CPU, architectural timer and GIC run original Linux; performance not hardware-accurate', ['arm,cortex-a53','arm,armv8-timer','arm,gic-v3','nxp,sysctr-timer']),
('partial', 'Stock freeze and deep mem suspend wake passed; physical PMU timing unverified', ['arm,cortex-a53-pmu','arm,psci-1.0','fsl,imx8mm-gpc','fsl,imx_busfreq','remarkable,suspend-event','remarkable,sleep-monitor']),
('partial', 'Existing clock/controller and register-bank support; real DVFS and analog PLL not modeled', ['fsl,imx8mm-anatop','fsl,imx8mm-ccm','fsl,imx8mm-src','fsl,imx8mm-iomuxc','fsl,imx8mm-iomuxc-gpr','fsl,imx8mm-ocotp','fsl,imx8mm-soc','fsl,imx8mm-tmu','fsl,imx8mm-ddr-pmu']),
('partial', 'Existing secure monitor/CAAM models; unsupported descriptors observed and real keys/secure equivalence not supported', ['fsl,imx6q-caam-secvio','fsl,imx6q-caam-snvs','fsl,sec-v4.0-mon','fsl,sec-v4.0','fsl,sec-v4.0-job-ring','fsl,imx6q-caam-sm','fsl,imx8mm-snvs-lpgpr','fsl,sec-v4.0-pwrkey','fsl,sec-v4.0-mon-rtc-lp','nvmem-reboot-mode','remarkable,lpgpr']),
('mapped', 'Existing bus/peripheral model; ordinary boot works but individual modes not fully validated', ['fsl,imx8mm-gpio','fsl,imx8mm-sdma','fsl,imx8mm-i2c','fsl,imx8mm-uart','fsl,imx8mm-ecspi','fsl,imx8mm-usdhc','fsl,imx8mm-wdt','mmio-sram']),
('partial','Existing board hardware-monitor UART protocol; not original MCU execution',['rm-hwmon']),
('partial','Existing digital regulator/charger register models; analog energy behavior not modeled',['nxp,pca9450a','gmt,g2194-regulator','maxim,max77963-charger']),
('digital-tested','Native stock gauge reported 42%, 7.5 V, 37 C after register-level changes; no battery physics',['maxim,max1726x']),
('digital-tested','Implemented MAX77932 digital control/IRQ, QTest and stock Linux probe passed; no analog rails',['maxim,max77932']),
('digital-tested','Implemented CTN730 digital protocol, QTest and stock Linux probe passed; full stock 899-page transfer; synthetic marker event QTests pass, native marker test pending; no RF/power physics',['nxp,ctn730-rm']),
('digital-tested','FUSB303B digital Type-C attachment QTest passed; automatic device role and USB Ethernet ICMP verified; dynamic cable QTest passed, native reconnect pending',['onnn,fusb303b']),
('partial','ChipIdea mapped; isolated ECM host and VBUS verified by three ICMP exchanges; full USB protocol and DHCP unverified',['fsl,imx8mm-usb','fsl,imx8mm-usbmisc','usb-nop-xceiv']),
('digital-partial','Original 412940-byte stock firmware transfer and genuine Linux HCI UP RUNNING/poweroff passed; no external peer/RF',['nxp,88w8987-bt']),
('partial','Exact stock FPGA programming and native scanout/editor; waveform ghosting and physical colour approximation remain',['remarkable,cumulus-panel','lattice,sysconfig-crosslink-nx','fsl,imx8mm-lcdif','remarkable,cumulus-bridge','fsl,imx8mm-mipi-dsim','fsl,imx8mm-disp-blk-ctrl']),
('partial','ELAN actual touch/pen saves native files; pressure/tilt/eraser and multi-touch verified via actual SPI QTest; stock gesture tests pending',['elan,elants_spi']),
('digital-tested','Native stock accelerometer IIO raw axis responds to modeled gravity',['st,lis2dw12']),
('digital-tested','Native stock Hall input device reports all four independent transitions',['gpio-keys']),
('digital-partial','AW99703 digital 11-bit brightness register QTest pass; stock brightness sysfs check pending; no optical frontlight physics',['awinic,aw99703']),
('digital-partial','MXS APBH reset/gate/channel register QTest passes; sole enabled DT consumer absent (NAND disabled), no DMA data completion modeled',['fsl,imx7d-dma-apbh']),
('digital-partial','MU v1 idle mailbox transmit/empty flags and reset pass QTest; no enabled DT client or M4 peer',['fsl,imx8mm-mu']),
('logic','Stock U-Boot reserves bootlog; native platform node confirmed, verify char-device reads',['remarkable,bootlog']),
('digital-partial','HP SNVS 32.768kHz counter QTest and native Linux time_ms advance verified',['remarkable,ferrari-btc']),
('logic','SoC root DT binding',['fsl,imx8mm'])]
output = root/'evidence/enabled-dt-classified.tsv'
with output.open('w') as f:
    w = csv.DictWriter(f, fieldnames=['path','compatible','reg_hex','state','evidence_or_gap'],delimiter='\t');w.writeheader()
    for row in rows:
        binding = row['compatible'].split('|')[0]
        state,note=next(((s,n) for s,n,bindings in rules if binding in bindings),('unverified','Check actual driver binding and model source'))
        if '/mmc@30b50000' in row['path']:
            state,note='digital-partial','Exact stock WLAN firmware transfer, native wlan0, stock NM IPv4 DHCP, reconnect and four native ICMP replies verified; no RF'
        if '/mmc@30b40000' in row['path']:
            state,note='functional','Native boot and .rm file creation work; persistent user-area eMMC with synthetic boot/RPMB regions'
        w.writerow(dict(row,state=state,evidence_or_gap=note))
print(output)
