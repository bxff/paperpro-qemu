# Experimental Move and Pure hardware emulation

Independent i.MX93 QEMU model research. The main Paper Pro build is unchanged;
this draft is not dependent on the RM1/RM2 pull request.

Four exact original stock Move and Pure releases have independently passed
native eMMC/WLAN data diagnostics and USB ECM control/ARP/ICMP in a direct-root
diagnostic, with firmware-specific board configuration. Native stock DRM
scanout has passed for both current models. These are separate hardware-driver
gates, not full authentic boot, stock Xochitl, network service or Weft CI
qualification. Missing factory calibration and authenticated ELE/TEE boot
remain explicit blockers; no device identity is supplied or fabricated.

## Build and source/MMIO test

On Ubuntu 24.04, install the dependencies in
the workflow and run:

    ci/build-imx93.sh
    ci/test-imx93-source.sh repo-imx93

This clones the exact public QEMU i.MX93 fork commit and applies only the
reviewed source diff. The workflow builds actual QEMU and runs unit and
MMIO tests with synthetic public descriptors. After that source gate,
the hosted public workflow downloads the four exact original SWUs directly
from the official vendor S3 host into disposable runner scratch and checks
length/SHA before decompression. No mirrors or redirect fallback are used.
The original native firmware, logs and captures are deleted after each case;
only a sanitized gate-result JSON is published. The local 30 GiB disk guard
is unchanged; a tightly scoped ephemeral GitHub RUNNER_TEMP policy is used
for the hosted lane.

## Run a native hardware diagnostic

Supply an unmodified original vendor SWU downloaded separately, with the exact
key and SHA in the source matrix. For example (Pure 3.29.1.0):

    python3 ci/prepare-imx93-public.py --qemu-tree repo-imx93 \
      --key remarkable-production-image-3.29.1.0-tatsu-public.swu \
      --swu /path/to/original.swu --output local-pure
    python3 repo-imx93/tests/guest/run-imx93-stock-usb-ecm.py \
      --board tatsu --qemu repo-imx93/build-lab/qemu-system-aarch64 \
      --kernel local-pure/fixture/kernel.img --dtb local-pure/fixture/stock.dtb \
      --card local-pure/fixture/direct-card.img --nfc-firmware local-pure/fixture/nfc.private \
      --host-fixture repo-imx93/tests/guest/imx93-ecm-host.py --output pure-usb-result

SWUpdate archives use CPIO; the prepare tool explicitly uses libarchive
(bsdtar) on both Linux and macOS. The fixture is verified by its exact catalog length, SHA-256, original rootfs
version, board DT and embedded FIT hashes, with no AHAB signature-verification
claim. Oldest Move requires the observed revision-D Type-C profile and /27
network policy; oldest Pure also uses /27. The case runner selects the
original stock policy and can require an explicit USB binary hash and host
fixture hash. The four original USB tests used the existing project RM2
isolated responder; the standalone extracted responder reproduced all 16
captured replies byte-for-byte independently, and is not yet separately
qualified in a new native run.

All original files, extracted vendor binaries, test disks, real device
identities and raw captures stay local. The repository contains source patches,
public-format metadata and sanitized evidence only. Upstream QEMU files
retain their original GPL-compatible notices; new source uses GPL-2.0-or-later.
The exact existing project FIT and PCAP utility sources are copied here to
make this draft independent of the other branch. They retain project licensing.

See the applied patch:
* docs/devel/imx93-stock-rom-handoff.rst
* tests/guest/evidence/imx93-native-usb-representatives.json
* tests/guest/evidence/imx93-native-network-3291.json
* tests/guest/evidence/imx93-matrix-2027-01-02.json

Intermediate historical identities remain pending, not silently marked
qualified.

## Opt-in ELAN input (separate stacked draft)

Move and Pure current original 3.29.1.0 direct-root kernels independently registered actual marker and touch evdev devices and produced exact coordinates, 3072 pressure then release, touch tracking and release (9 native events each). The two profile register Qtests passed. Firmware metadata is read from exact local same-model original firmware; no MCU firmware execution, real factory serial, firmware update or calibrated panel identity is claimed. Pure D1HE LT test retains the genuine original missing panel-map/firmware-update errors; input operates despite those errors. The opt-in model does not change existing default behavior. Stock Xochitl remains blocked on genuine secure-world PKCS11 initialization in the direct-root route. Hosted gates independently download exact official vendor archives, keep extracted bytes and raw runtime logs temporary/private, and publish only sanitized status.

## Opt-in uSDHC1 DMA diagnostic (separate stacked draft)

This experimental, default-off route guards one explicit host-test 16 KiB DDR region for uSDHC1 DID5 through its DMA MemoryRegion. It initially denies all and requires an explicit host test policy. It is not TRDC MMIO, real reset ownership, ELE authorization, key provisioning or authenticated boot. Strict 32-bit ADMA2 preflights full descriptor and payload before data mutation, checks transfer errors and raises the actual NXP DMA error interrupt (bit 28) rather than success. Unsupported DMA paths fail closed. CPU/PIO/other DMA remain outside this diagnostic. Test mode blocks migration; it does not model physical lock lifecycle.

Local native build, pure policy unit and all 11 real synthetic-card Qtest cases passed: default baseline, allowed read/write, denied descriptor/read/write, read-only and cross-boundary denial, revocation, lock and SDMA rejection. Real GIC IRQ86 assert/deassert via DMAE W1C, unchanged denied RAM and raw synthetic backing-card bytes were checked. Native binary SHA-256 `480ae2ed62963a6a29dd3f896ee13bdd709b7cb7436e0f6d1cbb456b5d4f1743`. No original firmware guest or proprietary fixture was used; hosted independent Qtests run from the existing public workflow.

### Hosted qualification observation

[First independent run 53244468100](https://github.com/bxff/paperpro-qemu/actions/runs/53244468100) on head `de3f07f82d774d052eaa5e54560cde0d7977a1c9`: build, source/MMIO and all 11 new actual ADMA cases passed. Three of four earlier stock native cases passed; current Move 3.29.1.0 failed mandatory actual USB role observation (`stock-role-not-device`) although original script returned 0, UDC configured and host saw 11 setup packets/configured. Actual earlier role value and failure cause remain unproven. The subsequent narrowly scoped runner change polls read-only `g_ether/UDC`, the exact `ci_hdrc.0-role-switch/role` and that UDC state together for up to 25 attempts, emits one complete observation record per sample, and requires final exact bound/device/configured. Wrong controller/state/malformed records fail closed. No state is forced or inferred from packets, no original test is removed. Whitelisted samples distinguish a real observed transition from a missing observation; the prior failure remains part of the record.

## Opt-in eDMA bus-error diagnostic (separate stacked draft)

Exact original Move and Pure DTs and public GPL 3.29 Linux eDMA driver specify shared error lines SPI94/127, CH_ES.ERR bit31 acknowledgement, source/destination bus cause bits 1/0, and CH_CSR.EEI bit2. Default eDMA behavior is unchanged. Explicit opt-in `-global driver=imx93.edma3,property=strict-bus-errors,value=on` checks actual bus transaction validity/results, stops failed transfers without new completion and propagates shared error IRQ/EEI/W1C. Existing successful beats remain, buffered-source failure does not publish partial buffer, and failed next scatter-gather descriptor read leaves preceding descriptor and legitimate prior payload intact. No rollback of peripheral side effects, full TCD scheduler, physical fault priority, TRDC ownership/DID filtering, ELE, or authenticated boot claim.

Actual local native build and synthetic Qtest default/strict profiles passed for both controller bases, with real GIC IRQ94/127, enabled/masked and aggregate error, W1C, fault rearm/recovery, mixed-width and SG negatives. Native binary SHA-256 `dfeb5890c5d0a6250ead628b2900295ea4cf0c32f0bfa4b37f18fa66401e74ee`. Initial harness corrections (dotted class global syntax and a valid virtio MMIO address mistakenly treated as unmapped) are preserved in sanitized evidence. No stock firmware guest or proprietary fixture was used. Existing public free hosted workflow runs the new independent synthetic Qtest along with earlier gates.

## Opt-in LCDIF scanout bus-error diagnostic (separate stacked draft)

Exact original reMarkable GPL 3.29 LCDIFv3 register headers specify DMA_ERR bit8, DMA_DONE bit16, status/enable and 36-bit plane base; original board wiring uses GIC SPI176. Explicit opt-in `-global driver=imx93.lcdif,property=strict-dma-errors,value=on` stages a bounded complete packed frame from a checked, single ordinary RAM AddressSpace range at virtual vblank. Bad range or failed transaction cannot publish partial pixels or successful trace data; preserves the prior complete frame and reports DMA_ERR without new DMA_DONE. No default behavior change, fabricated ownership, TRDC/DID or ELE/TEE/authenticated boot claim. Diagnostic limits and whole-frame behavior are not physical bandwidth, fault-priority, partial scanout or optical-model claims.

Actual local native incremental build and default/strict synthetic Qtests passed: exact console RGB and raw trace, actual SPI176, invalid/unmapped/MMIO/range/geometry, W1C, mask/re-enable, valid recovery and disable. Binary SHA-256 `f0f9bfb97479be95852a6bd6612156e933070834bf1b2f428d05c54b3814d5ea`. Initial harness incorrectly expected packed PPM RGB; exact pinned QEMU writer writes padded pixman stride, so corrected only screenshot decoding (no C changes). Exact local evidence and initial failure hashes are included in the patch. New independent free hosted Qtest is included automatically alongside previous stock driver gates. No vendor payload or raw proprietary capture is published.

### Hosted qualification observation

[Initial independent run 53252760969](https://github.com/bxff/paperpro-qemu/actions/runs/53252760969) on head `b44bee6ec3a3555ec2ff63cce4c56458fee05b77` stopped at source patch application: `docs/devel/imx93-stock-rom-handoff.rst:1058: patch does not apply`. No compiler or Qtest ran. The local documentation context assumed an earlier private RST addition that the public #7 patch intentionally omitted. This correction removes only that redundant documentation hunk (the LCDIF description and evidence remain here and inside the patch); hardware and tests are byte-identical. No gate is removed or weakened.

## Opt-in original Move AW99703 frontlight (separate stacked draft)

Original Move current and earliest DTs wire AW99703 LPI2C2 0x36/GPIO4.14 active-high; original stock kernel previously failed chip ID read (-110). Pure DT lacks this device. Explicit default-off `remarkable-power=chiappa,remarkable-move-frontlight=on` reuses the reviewed GPL Awinic AW99703 digital register model; default and Pure unchanged, incorrect explicit profiles rejected. No analog brightness, ramp optical behavior, factory identity or secure boot claim.

Actual native build and seven synthetic hardware profiles passed: absence on generic/default Move/Pure, current and rev-D GPIO/I2C positive, and rejected generic/Pure flags. Real initial/disabled NACK, immutable ID3, 11-bit register writes/reset/recovery, separate bus gauge proved. Both original Move stock direct-root kernels 3.29.1.0 and 3.22.0.65 then passed the native driver: ID3, rm_frontlight/max2047/default0, stock sysfs writes1/515/1023/0 exactly matching emulated register state. Original driver unbind disabled GPIO and removed backlight, rebind actually re-probed ID3 and restored brightness0. The disabled model's reset code2047 is register state, not emitted light. Native binary SHA256 `af58a06cb4c4c5e41b3d921967a010eb77531a92bc46a37d83cab131be051478`; only sanitized metadata/source, no firmware/captures. Independent free hosted workflow downloads both exact official originals, checks hash/FIT/root, and repeats both native gates with seven Qtest profiles and predecessor gates.

## Opt-in original LIS2DW12 accelerometer (separate stacked draft)

Exact oldest Move 3.22.0.65 and both Pure 3.27.1.0 / 3.29.1.0 DTs identify ST LIS2DW12 (not LIS2DU12), address0x19, GPIO3.3 rising-edge INT1; oldest Move LPI2C1 and Pure LPI2C4. Explicit default-off `remarkable-lis2dw12=on` supports these profiles only (Move requires rev-D). Default/rejected profiles unchanged. Current Move 3.29.1.0 is explicitly unqualified: stock DT level-low IRQ flag8 versus DS11811 active-high push-pull reset and stock GPL driver not programming H_LACTIVE; physical board inversion is unverified. Do not infer polarity or force success.

Primary ST [datasheet](https://www.st.com/resource/en/datasheet/lis2dw12.pdf) DS11811 rev9 and [application note AN5038](https://www.st.com/resource/en/application_note/an5038-lis2dw12-alwayson-3axis-accelerometer-stmicroelectronics.pdf): explicit calibrated-domain digital acceleration/temperature input, no sample generation without host-supplied vector, signed12/14-bit formats, ODR/FS, reset, BDU, continuous FIFO32, sample read wrap, watermark/overrun and actual configurable INT1 polarity. No physical measurement, noise/analog filtering/offset calibration, unsupported embedded events or full physical sensor behavior claim. No factory identity, secure boot, authenticated Xochitl or Weft claim.

Actual local model and seven synthetic profiles passed (three absent, two explicit hardware GPIO/I2C/FIFO tests, two rejected profiles), including ordered distinct samples, register/IRQ semantics, reset/overrun and unsupported negatives. All three exact original stock direct IIO reads, scale and temperature passed. At original default watermark1, oldest Move single-TCG diagnostic passed with first12 exact A, second24 ordered A→B, real IRQ advancement and restored settings/direct recovery. Both Pure exact endpoints passed the same stock diagnostic under explicit multi-threaded TCG, each with first12 A, next24 10A then14B, real IRQ0→54, monotonic native timestamps, restored settings/direct recovery. Local observed continuous FIFO54 pushes/54 complete pops, max occupancy1, final0, no overrun. This is narrow fixture conservation, not a general lossless/physical claim. Pure proof used separate trace-only diagnostic binary; this public source-only patch excludes the experimental timing instrumentation. Earlier single-TCG Pure watermark1 partial/failure evidence remains; one exact current single/multi original case demonstrated a different outcome, not a general physical speedup. MTTCG is explicitly selected by the Pure hosted diagnostic only; emulator and existing CI/default accelerator choices stay unchanged.

Original watermark4 tests across all three endpoint kernels failed: multi-sample regmap bulk read returned config bytes instead of the expected FIFO stream. Exact current GPL source uses REGCACHE_RBTREE and split incrementing reads across nonvolatile config registers; the model's real six-byte raw FIFO wrap passes synthetic checks. This is not a verified physical-device driver defect or resolved stock watermark4; no model workaround masks the failure. No current Move IRQ polarity or additional version qualification claim.

Free hosted CI independently downloads the three original official archive objects, verifies hash/size/FIT/root/kernel/DT, actual Linux QMP thread count (3 CPUs, one shared single-TCG thread or three MTTCG threads), exact stock driver samples/IRQ/timestamps/recovery. No firmware or proprietary guest traces uploaded. The hosted qualification has not run yet.
