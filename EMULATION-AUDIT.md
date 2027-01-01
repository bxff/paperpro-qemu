# reMarkable Paper Pro emulator: hardware gap audit

Scope: stock Ferrari 3.29.1.0 public vendor update, revision F DTB (SHA-256 `9d1dca977bcaa658be32a3498203a8694072acc4fb1b78a06034ec7b7c2a7934`); emulator source `a991abe423b6f01eb46abe8b36aa759d77ff5d56`; QEMU fork `8e2b371ddf45231f499e320dff6cc53e16847952`, QEMU 11.0.2. Linux x86_64, software TCG. Stock executable hash matched source and prepared image (`35e940d8acb3de0dfaf61f1a421d450e61dbaa915f885c818a2a3cc5c94c8ecd`). No vendor firmware files, real data, keys or account credentials are intended for repository publication.

## Latest qualification (2027-01-01)

- [69/69 exact available official firmware objects](evidence/native-matrix-qualified-2027-01-01.json)
  passed native stock UI qualification (24 stable + 45 beta objects, 59
  distinct version strings); 3.22.0.65 and 3.24.2.0 unavailable from checked
  sources. This is not a full peripheral test of every version.
- [23/24 representative hardware groups](evidence/representative-hardware-qualified-2027-01-01.json)
  passed in the initial run plus exact corrective jobs; launch-era power
  remains unqualified. The original current and launch USB and Wi-Fi
  targeted retests passed, including actual stock association/DHCP,
  gateway packets, cable/network detach and reassociation. Legacy USB had
  initially failed an unrelated fixed display threshold after its network
  checks; the dedicated stock UI suite qualifies that separately.
- [Live Weft guest run](https://github.com/bxff/paperpro-qemu/actions/runs/53083935045)
  passed exact native page pen-array equality after two real browser
  edits through the isolated relay and actual ARM receiver. The first
  offline pen test failed while a genuine editor tutorial covered the
  canvas. Corrected native ink action enabled Undo and closed the page,
  but did not yet verify a new persisted line beyond the 94 browser lines.
  The next test records actual native page state at each transition. No full two-way or
  real tablet claim yet. [Weft tablet CLI draft](https://github.com/bxff/weft/pull/668)
  [actually read native controls and clicked to open a stock Quick sheet](https://github.com/bxff/paperpro-qemu/actions/runs/53086093213)
  over authenticated SSH, with genuine display-state/portrait checks. The
  [native framebuffer capture also passed](https://github.com/bxff/paperpro-qemu/actions/runs/53087858694)
  with 11/11 steps, 46 actual controls and a genuine 1632×2154 PNG;
  physical device still unverified.
- The optional classic Bluetooth discovery model supports empty inquiry,
  an explicitly attached locally administered synthetic peer and remote
  name request, cancellation and unknown peer errors. Its genuine UART
  QTest passed with original launch and current firmware byte fixtures.
  Native stock `hcitool` discovery, name lookup and empty/attached/detached
  scans passed on [all three representative releases](https://github.com/bxff/paperpro-qemu/actions/runs/53087033807);
  this model does not advertise a usable Bluetooth connection, pairing,
  radio, BLE/GATT or accessory profile.

## Status and priority

The vendor DTB has 110 enabled compatible nodes, including buses, clocks, CPU, regulators and logical bindings (not 110 physical chips). `evidence/enabled-dt-nodes.tsv` contains the complete inventory. Compare it with `qemu/hw/arm/imx8mm-remarkable-paper-pro.c`, `qemu/hw/arm/fsl-imx8mm.c` and actual runtime logs. “Mapped” does not mean fully modeled; “not verified” is not necessarily absent.

| Priority | Area | Current state / evidence | Completion test |
|---|---|---|---|
| P0 | Repeatable boot | Exact original 3.29, 3.27 and 3.14 stock binaries boot with board revision, real FPGA sequence and TCG timeout corrections. Native stock UI/file tests pass on modern and onboarding/home on historical. | Clean cold/warm boots, all registry versions, no unexpected restarts; validate normal power management separately. |
| P0 | Display pipeline | Native 1620×2160 voltage scanout. Corrected clock and pigment travel; strict CrossLink-NX programming: both original bitstreams pass SPI QTest, modern kernel exact 189288 bytes and DONE verified; launch-era stock U-Boot exact 191272 bytes and DONE verified after the authentic PROGRAMN pointer reset fix. Optical grayscale ghosting/colour approximation remains. | Actual modern clean native reopen recorded 867 display-drive frames and 20 sampled locations, all with nonzero drive; native file hash unchanged. Physical colour/ghosting/timing remain uncalibrated. Physical colour/panel latency require physical evidence. |
| P0 | Power/suspend | Upstream GPC wake model exists. Isolated guest idle suspend masked after prior freeze/reboot; explicit original freeze and deep mem suspend passed, native SNVS power-key and RTC IRQs verified, no reboot. HP RTC QTest passes. Restored original stock autosleep passes deep sleep and native power-key wake on 3.27, exact service Result=success; 3.29 real sleep-monitor and wake logs independently observed. | Stock explicit freeze/mem, power-key/RTC wake, kernel wake reason and no reboot; then restore actual native idle settings. |
| P0 | Native file/D-Bus testing | Modern stock editor from a clean empty library creates, writes, saves and reopens native strokes; actual file SHA identical on reopen, Qt semantic controller verified. Historical Guides and Quick settings dismissed natively; empty home Add → genuine Quick sheet menu → 15 actual editor controls and panel capture verified. No paired real-account live page sync attempted. | Generic native creation/navigation across releases, isolated service/Weft test with synthetic account, prove actual native path. |
| P1 | USB network | FUSB303B digital Type-C and actual isolated QEMU ECM guest Ethernet/ICMP verified, including actual kernel role detach/reconfigure and six verified ping pairs. Host uses restricted user networking and QMP over local stdio/FIFO. | Repeat reconnect/DHCP/packet transfer across firmware and real device-role transitions; no physical USB signal claim. |
| P1 | Wi-Fi | Exact stock 719556-byte firmware transfer, native Linux wlan0 and stock NetworkManager ready after removing old emulator supplicant mask. Stock NetworkManager discovered Weft-Lab; actual SDIO/QTest legacy/extended scan, timed channel dwell, pre-association open auth, association and ARP through slirp now pass. Stock native association, dynamic IPv4, gateway ICMP and reconnect 24/24 passed on 3.29; original 3.27 station init native 14/14 including exact 691432 bytes after legacy FUNC_INIT correction. | Real unmodified stock manager sees virtual AP, associates, DHCP, bidirectional packets and reconnect; no RF or real nearby networks. |
| P1 | Bluetooth | Real native UART3/GPIO boot, exact 412940-byte original firmware download, HCI UP RUNNING and power-off; 20/20 stock steps pass. Older 371700-byte exact fixture QTest passes. No RF/peer claim. | Older stock native HCI boot and local virtual accessory scenario using actual protocol. |
| P1 | MAX77932 regulator | Digital register/IRQ and original stock driver probe pass; no analog rail physics. | Exercise regulator voltage/control and expected failure behavior with actual guest where observable. |
| P2 | CTN730 NFC / marker charging | Digital I2C transport, 899-page genuine firmware/stock 11.04 driver update, native synthetic Marker UID/present/capacity 42→73%, charging state and detach pass. RF, physical charging and app-data peer not modeled. | Stock marker state/charging events with specified digital peripheral, without inventing RF/energy fidelity. |
| P2 | Pen/touch | ELAN SPI actual variable pressure/tilt, multitouch and eraser inputs, old stock firmware IAP 180708 bytes and actual evdev pass; modern native ink saved/reopened. | Native stock UI gestures and serialized attributes across version matrix; real tablet input backend validation. |
| P2 | Sensors / charging | Digital Type-C, charger/regulator control; battery capacity/cell voltage/temp, threshold IRQ, accelerometer and independent Hall inputs pass QTest. Native stock battery 42%, 7.5 V, 37°C, IIO X=0 Y=-16384, and all four Hall evdev switch transitions pass. Native frontlight writes 512/1536 reach exact modeled digital brightness registers. | Change modeled state, verify actual stock UI and system actions, document physical limitations. |
| P2 | SoC completeness | Core/GIC/SDMA/USDHC/LCDIF/etc mapped, exact HP RTC and idle MU/APBH digital register QTests pass; modern stock boot counter advances 66707→67837 ms, bootlog, mailbox and DMA nodes present but original 3.14/3.27/3.29 module manifests omit their drivers, so native binding/read is inapplicable on these versions; QTest covers the idle digital contracts. No enabled MU client or NAND, no fabricated DMA completion. Power/clock/secure blocks remain partial. | Stock driver bindings and actual runtime operations; do not claim full silicon or unimplemented peer engines. |
| P2 | Storage/restart fidelity | Persistent qcow2 user storage; modern native file save/reopen verified. Native RPMB authentication, two-block read, monotonic counter and wrong-key/rekey rejection pass in disposable snapshot; home/swap synthetic unencrypted; native upgrade/recovery and physical secure provisioning not verified. | Synthetic persistence/restart, crash/update/recovery without account secrets; distinguish synthetic storage from real secure hardware. |
| P2 | Performance fidelity | TCG not physical hardware timing; original user-visible display/sync latencies require real device. | Relative functional benchmark only; separate physical timing/optical measurements. |
| P3 | Host display UI | Native QMP screendumps and actual semantic Qt controls available over local test transport. User-facing bezel optional; no synthetic mockups substituted. | Generic UI actions, clean headless artifacts and later actual physical developer-mode backend. |

Source: https://github.com/katadelos/eink-emulator/blob/a991abe423b6f01eb46abe8b36aa759d77ff5d56/docs/remarkable-paper-pro.md ; https://github.com/katadelos/qemu/tree/8e2b371ddf45231f499e320dff6cc53e16847952 .

This is a prioritized audit, not a claim that every device's driver or register behavior has been exhaustively validated. The physical vendor DTB and guest logs establish where evidence is strong; the next deliverable is repeatable stock UI boot and a clean virtual test harness.

## Cloud boot iterations, December 31

- QEMU built rootlessly from the pinned fork. Firmware SHA-256 verified against official S3 metadata; original and prepared `xochitl` exact hash matched. Start via ordinary PTY multiplexed serial and HMP; no host sockets needed. The 3.29 guest getty moved to `/usr/sbin/agetty` and the vendor `xochitl-service-override.conf` sorts after the previous `90-` override; match the exact service syntax and apply a lexically later lab-only timeout.
- First attempts reached Linux/automatic serial login but startup timed out or the kernel logged aborted freeze then rebooted. Masking systemd sleep targets alone did not prevent the direct suspend path. Do not claim this masked mode is proper power-management emulation.
- Exact public U-Boot source for 3.29.1.0 (commit `462dc7a45d35fd0538cdaee0652856af0f0699be`, source archive SHA-256 `2dba1054eae58f78c7f0052a234e638e07f5301be0cc3bf08aac840938081f1a`) checks INITN low shortly after PROGRAMN assertion, before polling for ready. QEMU models a 100 µs virtual erase pulse. Normal TCG runs alternated between successful FPGA initialization and `-EIO`; two instruction-clock attempts produced `FPGA Loaded OK`. This supports a clock/scheduling hypothesis, not an exhaustive hardware validation. Do not extend delays arbitrarily or suppress unsuccessful probes.
- On instruction-clock run, real guest `/dev/dri/card0` and LVDS connector existed, but xochitl and rm-sync reported inactive at the console; system suspend aborted and rebooted. Thus the DRM device exists, but application readiness is not proven. The diagnostic image adds a read-only boot trace and synthetic no-idle-sleep profile with normal editor executable. Test still in progress.

### 3.29.1.0 cloud boot iteration — 16:50 IST

The stock firmware produced its developer-mode splash on the emulated
1620×2160 panel (`evidence/diag2-screen.png`, actual HMP screendump). This is
not yet evidence of an interactive editor. The diagnosis confirms DRM card0 and
LVDS-1 are created; stock xochitl was inactive at guest uptime 132.72 s;
the kernel attempted to freeze userspace at 144.40 s. The prior attempts had
similar freeze failures. The verified vendor rootfs contains
`remarkable-enable-slumber.timer` (OnBootSec=30s) and its service
`ExecStart=/bin/bash -c 'echo mem > /sys/power/autosleep'`.
This is independent of systemd's suspend/sleep target masks. The next
isolated diagnostic image masks that service/timer (only for testing before
suspend support is implemented), prints autosleep state and outstanding jobs
before waiting for other diagnostics. The hardware suspend path remains an
explicit unimplemented feature, not solved by this guest-only workaround.

### MAX77932 digital interface

Added a separate digital MAX77932 device (datasheet reset values, driver-visible
enable/current-limit registers, read-only identity/status, reserved-bit masks,
auto-increment, fault input/latch and IRQ masking), wired to I2C2 address 0x68
and GPIO4 line 3, exactly as in Ferrari rev F DT. Analog voltage/current
conversion, actual fault physics, dynamic I2C address and rail behavior remain
unmodeled. The stock kernel source confirms OCP2/OCP1 register transactions;
the public MAX77932C datasheet is the direct register reference:
https://www.analog.com/media/en/technical-documentation/data-sheets/MAX77932C.pdf

The rebuilt QEMU passed a QTest over the actual emulated i.MX I2C controller
using a separate synthetic snapshot, including interrupt assertion, read-clear,
masking and read-only identity. `test-max77932.py` and
`max77932-qtest.log` capture the regression. This is evidence for the digital
device interface only; Linux guest probe must be verified in another boot.

### Acceptance gate (separate from a boot splash)

1. Boot two independent fresh overlays, with the vendor Xochitl binary hash
   recorded. Verify the real My Files screen and no unexplained service failure.
2. Create a synthetic notebook, inject an actual emulated pen stroke, capture
   before/after framebuffer and verify native document data. Reopen after a
   complete shutdown/restart on the same overlay and verify the stroke persists.
   A new overlay must not contain it.
3. Test power management, network/sync, and display/pen fidelity independently;
   list all remaining limitations rather than describing an editor loop as
   complete tablet hardware emulation. TCG timings are not physical performance.
4. Only publish a private repository after the requested completion gate.
   Include scripts, original patches, tests, documented hashes and dependency
   versions, no vendor payloads or private notebooks. Verify clean checkout from
   another path, fetch/rebuild from supported vendor sources, and inspect the
   full qcow2 backing chain so host-local state cannot mask a missing step.


### 17:04 IST results

Masking the stock direct autosleep timer in the synthetic guest prevented the
earlier freeze: diag3 reached 464 seconds of guest uptime with stock xochitl,
rm-sync, D-Bus, keystore and tee-supplicant active. Stock xochitl loaded
waveforms, initialized library and multiple modules and visibly rendered its
"Better paper. Better thinking." splash. However it had not reached My files
before the bounded 12-minute run ended; no pen/edit test is claimed. Headless
stdout and the console remain usable. Need diagnose remaining startup gating,
possibly version-specific, and test the known 3.27.1.0 baseline separately.

The rebuilt MAX77932 QEMU passed QTest twice, including multi-byte register
writes and pending unmask. A new exact 3.29.1.0 guest bound its stock Linux
driver `/sys/bus/i2c/devices/1-0068/driver -> .../drivers/max77932`,
created regulator.29 named scc, reported 9600000 microamps (matching board
DT's configured threshold), and no former OCP2/register error. Its state was
reported disabled at sampling time; no claim of analog rail fidelity.

### 17:20 IST: resumed after cloud suspension; CTN730 progress

The 17:06 tests were interrupted by the cloud becoming unavailable between
turns. Persistent disk and patched QEMU were intact, but sessions were gone.
Restarted both 3.27 and 3.29 on their own synthetic overlays. They reached
active xochitl and loaded waveforms, with 3.27 progressing further into input
and application initialization; visually still loading in latest capture.

Implemented the CTN730 digital NFC host protocol with power GPIO, mux-select
gating, active rising-edge IRQ, firmware boot/reset modes, framed header and
payload reads, persistent and session parameter storage, no-marker detection,
status and explicit rejected firmware-update commands (no simulated vendor
firmware identity or false firmware update). Analog RF, actual marker pairing,
battery charging, full GPIO mux isolation and vendor NFC firmware remain
unmodeled. QTest passes actual i.MX I2C transactions for boot, IRQ, reset,
parameter roundtrip, explicit update rejection, detection/no marker, and
power/mux isolation. Re-running previous MAX77932 test also passes.

New `run-qmp.py` uses QMP over stdio with a local FIFO UART, no network/listening
socket. Smoke-tested query-status, real framebuffer screendump and quit. It
provides absolute emulated pen/touch input for verifying actual document edits,
not injecting fake files. Start a fresh 3.29 guest with CTN730 implementation
and confirm stock driver probe; functional editing still not verified.

### 17:43 IST: actual stock editor and USB implementation

- Exact 3.27.1.0 and 3.29.1.0 both independently reached the real My Files screen; see `evidence/baseline-327-current6.png` and `evidence/nfc-myfiles.png`. Actual 3.29 stock driver binds CTN730 at `5-0028`, exposes `/dev/ctn730`; genuine chip firmware upload is explicitly unsupported. MAX77932 is also bound and its regulator registered. All these observations are from the running guest, not a UI mock-up.
- On 3.29, injected touch through QEMU input to create Quick Sheets, followed by a multi-segment pen stroke. The stock editor wrote a native `.rm` file only after interaction, with SHA-256 `81b647a16be59edf674d6139bc6552e1c3e54f01afd54390eef7d99212e8c6dd`. `evidence/nfc-page-ready.png`, `nfc-after-stroke.png`, `nfc-saved-list.png` demonstrate the interaction and actual saved thumbnail. Reopen initiated; timeout ended this run after the visible native toolbar appeared but before the refreshed page settled. File was `sync`ed first. Reboot and hash verification pending. E-ink transition ghosting remains clearly visible. No assertion that colour or display timing is accurate.
- USB: the original boot exposed actual `usb0` RNDIS and `usb1` ECM but neither carried data. Manually selecting device role alone produced no ECM carrier. The synthetic USB host selects config 1 (RNDIS); its packet backend instead transports unencapsulated Ethernet. New optional USB-C digital attach model for FUSB303B implements debounce, W1C, IRQ masks and active-low enable/interrupt using public datasheet and stock Linux driver. Reconfigure actual ChipIdea controller to select stock config 2 (CDC-ECM) on that physical port only. USBMISC PHY status returns VBUS_VALID when the virtual USB host is connected; standard USB current, not full USB-PD. Tested FUSB303B with actual QTest bus, and QMP launches the opt-in restricted slirp local network (`10.11.99.0/29`, no external networking), with packet capture. Runtime guest data transfer remains to be proven. No Wi-Fi/BT claims.
- Latest patches regenerated as `peripheral-models.patch` including NFC, power and USB. QEMU rebuilt with slirp (local Debian dependencies). The current QMP warm restart tests the same document on the new USB build. The actual guest is entirely synthetic. The old run's console log was overwritten by the runner; subsequent runs should archive prior logs automatically.

### 17:48 IST: actual USB networking, restart persistence, richer input

- Cold restart of the saved synthetic overlay with FUSB303B and ECM-enabled QEMU: stock driver selected `ci_hdrc.0` role `device` automatically and UDC `configured`; `usb1` became carrier=1 / LOWER_UP after the guest was brought up with a local address. Actual ICMP echo 3/3 to isolated host gateway 10.11.99.2, 0% packet loss; pcap confirms all three requests and replies. The `.rm` SHA-256 is identical after reboot. The file has survived the actual VM stop/start; visual reopen still pending. The existing harness intentionally masks DHCP services, so IP setup was explicit; full stock DHCP lifecycle and TCP service integration remain separate tests. The ping timings are virtual, not a claim about hardware latency.
- ELAN: public exact Linux `elants_spi.c` documents 0–4096 pressure, signed tilt ±9000, tool-invert/eraser flags, 10 touch slots and checksum. Added QOM pen-pressure/tilt/inverted controls with range validation and tool switch only when released. Added native QMP multi-touch event handling for ten hardware slots, release/cancel and coordinates. No changes to stock guest editor. Test `test-elants.py` uses independent QMP plus QTest through actual i.MX eCSPI, verifies pen pressure/tilt, tip and eraser flags, two simultaneous touch contacts (including slot 9), motion, cancellation/release, and valid frame checksums. Build and QTest both pass. More testing needed for real editor gestures, physical pressure response, orientation and palm rejection.
- Complete enabled-binding classification in `evidence/enabled-dt-classified.tsv`, generated by `classify-dt.py`: 110 bindings including 27 logical nodes, 8 functional, 18 mapped, 3 digital-tested, 48 partial, 3 unverified, two missing peripherals and one missing endpoint. This is a source/runtime audit, not assertion that every modeled binding is complete. The three explicitly missing are APBH DMA, NXP Bluetooth endpoint, and Wi-Fi SDIO endpoint; other limitations span partial models and unverified states. Unknown hardware not present in the DT requires separate investigation.

### 17:54 IST: precise Wi-Fi identification and digital transport foundation

The exact installed Wi-Fi module is `iw61x_sdw61x` (version 543.p18), alias
`sdio:c*v0471d0205*`, and firmware filename `nxp/sd_w61x_v1.bin.se`.
That is the SD9177/IW61x protocol in the public source, not the Atheros card
already emulated by the fork. The Bluetooth DT compatible is separately
`nxp,88w8987-bt`, with stock `btnxpuart` and `nxp/uartspi_n61x_v1.bin.se`.
No SDIO devices existed before our optional model. Added an explicitly opt-in
`wifi-probe=on` SDIO enumeration-only model with the exact manufacturer/device
identity, CIS/CCCR/FBR, power GPIO1_6 and active-low reset GPIO2_19, card
insertion/reset, CMD5/3/7/52 and explicit R5 errors for unsupported vendor
register/bulk requests. It is intentionally off by default until actual
firmware protocol, association and packet transfer are implemented; does not
pretend to execute or authenticate vendor firmware. Bus-level QTest through
actual USDHC2 verifies all stated transport behavior. Next step: boot this
model in a separate synthetic overlay and capture real stock driver probes;
implement confirmed registers and signed-firmware host protocol incrementally.

Native editor software entered sleep despite kernel autosleep being disabled.
A held virtual power button (200ms virtual hold, not instantaneous down/up)
produced an actual stock log `Changing display state from DeepSleep to Normal`
and restored My Files, including the previously saved Quick Sheets thumbnail.
This proves app/display wake only. Physical kernel suspend/hibernate is still
masked in the diagnostic profile and unverified. Updated QMP runner so power
uses a timed key press rather than a zero-duration pair.

### 17:56 IST: native reopen verified

`evidence/usb-reboot-page3.png` is the unmodified native screen following the
full restart, then a held power key and actual finger tap on Quick Sheets.
The original zigzag is visibly rendered by stock xochitl, which logs the exact
page UUID and tile render. File hash on reboot matched. This clears the basic
stock editor loop milestone, not the full hardware gate. Original rendered
image was delivered to user; app sleep/wake works with diagnostic masks, actual
kernel suspend remains open. Guest is being shut down cleanly before next
independent probe overlay.

### 17:58 IST: washed-out appearance investigation

The existing physical-panel approximation accumulates a single grayscale
pigment scalar per pixel and linearly maps it to reflectance. This does not
represent the four pigment species in Gallery 3. Prior 3.29 also emitted many
`generator thread has fallen behind` warnings, so updates can be incomplete
under TCG even if the display transform is unchanged. Distinguish optical
calibration from lost/late waveform updates. A true held power key restored
actual UI; no contrast post-processing is applied to any evidence. New
independent VM compares slower virtual clock (`icount2` vs prior `icount4`,
4ns vs 16ns per instruction), aiming to give stock ARM software more work per
virtual frame without changing panel hardware rates. Separately, new fresh
Wi-Fi-probe VM tests actual stock enumeration. `display-calibration.pdf` is a
small known two-page synthetic fixture (neutral and primary colour patches;
second page blank except distinct marks) for logical-content vs settled panel,
and A→B→A ghosting comparison. No vendor assets or real notebooks included.

### 18:06 IST: washed-out UI root cause experimentally demonstrated

`icount2-screen2.png` is native stock 3.29 My Files on the exact same persistent
notebook, running with a 4 ns instruction clock rather than 16 ns. No panel
algorithm or screenshot contrast change. The fixed regions of the reMarkable
logo and My Files title have identical non-white pixel counts (3208 and 1702)
but median grayscale changes from 127 to 0; black pixels <=10 change from zero
to 2479 and 1293. The menu's 432 non-white pixels also all reach black. Prior
boot log contains 25 occurrences of generator-behind warnings (some copied by
the diagnostic journal sampler), new boot log contains none so far. This is
strong evidence that the washed-out monochrome UI was caused in large part by
insufficient emulated CPU time per waveform frame. The physical optical model
remains grayscale and not Gallery 3 colour-correct; do not claim optical parity
or equate virtual times with real device performance. Native screenshot
was sent to user. Next test reopens same document and compares raw framebuffer.

Actual boot of the SDIO probe model produced `mmc1:0001:1`, `DRIVER=wlan_sdio`,
`SDIO_CLASS=07`, `SDIO_ID=0471:0205` in stock kernel sysfs, and the driver reached
`woal_sdio_probe`. It hit a NULL pointer in its error cleanup after a vendor
register request was rejected. This is a functional emulator gap, not a
successful radio initialization. Added the exact SD9177 host IRQ mask/readback,
CMD53 mode configuration, command port config, card read-clear and documented
empty status registers used by `wlan_sdio_init_ioport` / `wlan_sdio_probe`.
These do not spoof radio firmware running. QTest verifies the real host SDIO
register accesses and explicitly rejects unknown vendor operations. Fresh
second guest probe needed. User confirmed intent: actual stock Wi-Fi and USB
hardware paths, not injected network drivers. Once genuinely complete, separate
repository with minimal README; possibly public after review, no vendor blobs.

### 18:12 IST: headless/CI automation

User explicitly requested CI-friendly feature tests and control without an
agent manually clicking/screenshotting. Added `tabletvm.py` (local QMP plus
UART API; readiness, serial command exit/output sentinels, typed input, power,
pen pressure/tilt/eraser, multitouch, raw capture and poweroff) and
`ci/run-case.py` (declarative JSON scenarios, machine-verifiable guest and
panel ROI assertions, timeout, raw failure capture, JSON/JUnit artifacts).
`ci/scenarios/qmp-smoke.json` passed 5/5 exercising the actual VM with no
manual clicks. `ci/run-peripherals.sh` runs five real bus-level tests and
that smoke case. Added stock boot/USB, stock editor and Wi-Fi probe scenarios;
the scripted fresh Wi-Fi probe is booting under the CI runner, while other
long scenarios are not yet passed and must be verified before publishing.
Keep all generated firmware/images/outputs and vendor content excluded.

### 18:14 IST: decode actual panel waveform data, not artificial contrast

The slower-clock run also reopened the same native page, with no generator
behind warnings to this point. Its stroke outline occupies exactly 1534
non-white pixels in the same ROI as before; its shade remains similar
(107 prior vs 111 new median grayscale). Thus the clock correction fixes the
washed-out Home UI, not all optical rendering. Existing grayscale model still
needs actual colour-state handling.

Using the exact vendor waveform selected by stock log (not bundling this file),
examined `acep2_lut_init`, `Decompress`, `load_wf_data` and
`acep2_lut_new_image` from the original exported library functions locally.
Implemented an independent bounded decoder `gallery_waveforms.py`: XOR outer
wrapper, compressed backreference/literal stream, inner mode/temperature
pointer tables, packed RLE, 32×32 old/new 5-bit states per frame. It decoded
all 81 mode/temperature tables from the exact 3.29 selected GAL3 file;
553565 decoded bytes, 9 modes × 9 temperature ranges, 4–238 frames per table.
Each waveform consists of real 4-bit drive symbols; these are not RGB values.
The next step is to correlate actual LCDIF wire lane sequences with these
transition tables, then reconstruct logical target colours using the stock
colour LUTs, without inventing optical physics. Metadata only saved to
`evidence/gallery-waveform-metadata.json`; no vendor LUT bytes in repository.
Source format analysis also corroborated by public primary-source community
project https://github.com/gitman-101111/chiappa/blob/main/docs/eink.md (Move
transport differs from Paper Pro; do not copy Move-specific wiring).

### Native QML agent control and stock Wi-Fi transport (2026-12-31 18:35 IST)

- The unmodified 3.29 Xochitl binary advertises the genuine `QmlDebugger` and `QmlInspector` services after an explicitly enabled optional runtime Qt debugging profile. The endpoint was bound to guest loopback only. Runtime enablement uses the public Qt ABI (`QQmlDebuggingEnabler::enableDebugging`) in a minimal developer helper, not a binary patch or an inherited `LD_PRELOAD` environment. No debug endpoint is needed for ordinary stock emulation.
- The client discovers the active native QML window from actual engine contexts and obtains a fixed, read-only projection of visible objects, bounds, text, native role indicators and enabled state. No OCR, screenshot matching or per-page mappings. Text fields are excluded from the text projection; anonymous controls remain anonymous. The generic action resolver re-reads the target immediately before issuing real touch coordinates and rejects disabled or stale controls.
- Evidence: `evidence/qml-context.json`, `qml-ui-semantic.json`, `qml-ui-fresh.json`, `qml-ui-after.json`. The native Quick sheets control was located from live bounds, tapped via QMP digitizer, and the next native tree identified editor pen, typing, eraser, selection, layers, disabled Undo/Redo, tags and close-document controls. Real physical tablet transport is not yet tested. `ui-inspector/controller.py` separates UI discovery and input backend; future real tablet integration must use authenticated SSH forwarding and native input, with explicit temporary developer opt-in. No public or LAN debugging listener.
- The exact stock NXP firmware file was selected by the actual stock SDIO driver, and all 719,556 bytes crossed the modeled SDIO transport byte-for-byte (`ci-artifacts/wifi-transport/junit.xml`, 7/7). This is firmware-transfer verification, not firmware execution, radio association or a working Wi-Fi adapter. Native firmware command engine and actual packet flow remain outstanding.

### Backtesting matrix and CI readiness checks (18:47 IST)

- The actual [reManager source](https://github.com/rmitchellscott/reManager/blob/4236b4830992857c5b095d1da69458b069f12aad/internal/swupdate/versions.go) discovers public vendor S3 objects. Directly queried that same bucket: 369 objects, no pagination needed in this snapshot, 18 exact Ferrari Paper Pro public releases (3.17.0.72 through 3.29.1.0). Inventory `evidence/paperpro-firmware-catalog.json`. Do not filter out older releases as reManager does when installing on consumer devices.
- `ci/firmware-matrix.py` enumerates exact model versions, validates vendor HTTPS SHA-256 metadata and package byte length, imports into isolated version directories, checks the rootfs `IMG_VERSION`, and hashes the stock Xochitl executable and firmware artifacts. The 3.29.1.0 local package passed exact official SHA and stock Xochitl digest; local CI runner automatically checks actual guest editor SHA/image version after boot. No vendor data in Git or uploaded artifacts. Draft GitHub workflow `ci/github-firmware-matrix.yml` builds pinned sources and runs one isolated version per job with separate USB/editor tests; not yet installed or executed remotely. The 20 GB Dot disk cannot hold 18 full sets concurrently.
- Fresh initial editor automation exposed a real **test harness** false positive: a completely black early boot framebuffer passed old dark-pixel-only checks and synthetic taps hit the boot splash, not My Files. Native save did not occur; these results are invalid, not a regression in the previously manually proven editor. Added full-screen brightness, bounded dark pixels and consecutive valid samples; running fresh 3.29.1.0 versioned fixture `matrix-3291-v2` now. A follow-up should strengthen the readiness guarantee with actual QML-based UI checks. No measured waveform claim from the incorrect fixture.
- The optional Weft tablet experimental adapter uses existing documented `weft-tablet --host ALIAS orientation` and `tap` fractions, not a new low-level input driver. Three local tests pass (coordinate conversion, rotation refusal, invalid bounds). It intentionally requires explicit portrait verification and authenticated SSH forward; not deployed to physical tablet. The generic controller also passes two recorded UI projection regressions. A UART transport implementation was added for the synthetic VM but still needs live testing.

### Complete public-firmware inventory and launch-era CAAM work (19:32 IST)
- Vendor object inventory: 69 exact Ferrari firmware packages, 59 distinct version numbers, 24 stable entries and 45 beta entries. All 69 returned HTTP 200 HEAD. The inventory includes launch-era 3.14.1.10 (September 2024). 3.22.0.65 and 3.24.2.0 are Chiappa (Paper Pro Move) packages, not missing Ferrari releases. 48 vendor SHA-256 headers, 14 matching pinned historical stable registry digests, 7 older betas with no independently published SHA yet; the latter use official HTTPS and ETag/length validation with a locally observed SHA. See evidence/paperpro-firmware-catalog-all.json and evidence/paperpro-firmware-head-all.json. No stock images are part of the source patch.
- Unmodified 3.14.1.10 kernel reaches systemd with board revision E and the older vendor DTB, but stock keystore initialization fails. Original CAAM request traces identify unsupported class-2 plaintext key load, shared sequence load and RSA public primitive; OP-TEE also reports RPMB key not ready. The failure is not hidden by skipping the keystore or modifying the editor.
- Implemented bounded plaintext HMAC (SHA-1/224/256/384/512, one-shot, including truncation) and raw RSA public modular exponentiation using the real PDB and DMA buffers. HMAC and RSA tests run against hardware MMIO job rings while the CPU is halted: independent Python expected outputs for SHA-1/256/512, truncation, RSA 1024/2048-bit, output padding, invalid operand and unsupported encrypted/split key rejection. Both pass (ci-artifacts/caam-hmac-rsa.log). The guest still needs to pass signature checks itself; no signature-verification shortcut. Shared descriptors and RPMB factory provisioning remain distinct work. This is not a claim that 3.14 now boots.
- 19:35 retest: the original 2024 firmware now successfully submits the actual raw RSA jobs, but still reaches emergency reboot after RPMB key readiness and TA-load failure. The remaining 0x1a202008 legacy shared descriptor was identified from the exact vendor GPL CAAM source as **AES-XTS**, not GCM: the two 8-byte sequence loads establish the sector index, a preceding context load selects 32768-byte sector size, and sequence output appends the sector index. Implemented the strictly single-sector, block-aligned form for AES-XTS-128/256. Direct and scatter/gather genuine MMIO tests match fixed independent OpenSSL-backed Python vectors on encrypt/decrypt, and unsupported lengths fail. Sector-crossing/CTS, persistent context sharing and RPMB factory provisioning remain unverified. Third old stock boot is in progress with the new model; do not claim it boots. A subsequent TA trace reaches another unsupported native PKHA operation (0x81820002); further investigation necessary.
- 19:38: old stock run v3 returns success for the previously failing repeated XTS shared descriptors on ring 1 (real guest traffic), but still fails its keystore. Model the next exact native PKHA binary-field addition (equal-width operands, XOR over GF(2), not a substituted signature result); direct and scatter/gather hardware job tests pass at 16, 223 and 512 bytes, including mismatched-size rejection (ci-artifacts/caam-hmac-rsa-xts-pkha.log). Stock verification still pending. Separately, the native UI automation has obtained a genuine semantic home tree (ci-artifacts/native-ui-case-v3/home.json) with 15 nodes at 1620x2160 including Quick sheets, My files and Last modified. Editor transition test is still running.
- 19:43: **live native UI case passed with exit code 0.** Stock 3.29.1.0 opened Quick sheets using the native Qt tree and a real emulated touch at (176,491), then found 45 semantic nodes in the actual editor. Artifacts home.json/action.json/editor.json/editor.ppm under ci-artifacts/native-ui-case-v3. Temporary helper removed and guest shut down successfully. Physical tablet integration still untested. Added integrity-checked gzip stream option to UART for fast CI (3 tests pass, one actual captured 154373-byte Qt response compresses to 11962 bytes, 92.3% fewer bytes; actual compressed live run still pending). Native case now accepts version identity and fresh fixture; workflow drafts add per-version register/IRQ and native UI checks, with exact vendor SHA identity verification. The full local peripheral suite with 11 PASS lines and 5 QMP steps exited 0, cf. ci-artifacts/peripherals-regression-1941.log. Local suite is not remote GitHub matrix execution.
- Fourth actual 3.14 boot with PKHA GF2 addition no longer reports the old invalid-descriptor or ldelf error at the previous point; it has processed hundreds of additional genuine CAAM jobs while keystore is still running. RPMB key-not-ready remains reported. No declaration of full boot before stock service/check results.
- 19:47: stock 3.14.1.10 reached genuine graphical Guides/My files screen after its splash (ci-artifacts/matrix-3141-caam-v4/launch-ui-proof.png), with visible old-panel ghosting. It is not yet a successful full interaction test: stock ELAN initialization logs error get info and charger reports ADC timeout. Exact official 3.14 Linux GPL archive from reMarkable/linux-imx-rm branch rmpp_6.1.55_v3.14.x downloaded as a stream, observed SHA-256 3f358792529ecae637b01e82425e780ac918ceead0beb82544cd2e3639d362a6 matching GitHub LFS ETag; only relevant ELAN touchscreen and MAX77963 charger sources extracted. It proves old ELAN probes a 17-byte 0x5b geometry response plus 0x53/0xd6 finger OSR. Implemented geometry from the existing modeled 2832×2064 touch and 15340×11180 marker coordinate ranges, consistent with older driver marker OSR=260 (60 RX, 44 TX and finger OSR 48); these counts are model-derived, not a separately measured real sensor. Real QTest SPI command replies and existing pen/multitouch tests pass (ci-artifacts/elan-legacy-qtest.log). Next verify actual old ALS input devices and native Guide dismissal using fresh guest, and diagnose charger ADC via original driver rather than faking status.
- 19:53: archived original 3.14 DTB E extracted from signed FIT (not included in patch). MAX77963 intb1 is wired exactly to GPIO4_11 on both old and modern DT; charger driver's 10 ms completion timeout is not evidence of an absent timer. Actual existing MAX77963 implementation passes a new QTest covering selected-channel single-shot conversion with virtual-time step, status/OK bits, read-clear behavior, active-low IRQ and interrupt mask. Added narrowly scoped register/ADC trace and stable charger QOM path; no fake ADC success added. Next confirm actual old stock sysfs reads after IRQ registration and trace only if still failing. New old v5 guest is booting with legacy ELAN geometry correction; separate scenario tests real input devices and raw evdev touch/marker capture. v4 remains a graphical-UI proof but readiness gate pending after first-run Guides overlay.
- 19:55: stock 3.14 v5 verifies both real Linux input device names and gives actual evdev nodes event2 (marker), event3 (touch), with stock Xochitl/rm-sync/D-Bus active. All queried stock power-supply properties read without an error: MAX77963 battery voltage 7,999,992 uV, system same, current 0, charger disconnected. The startup ADC timeouts occurred before/around driver IRQ registration; no persistent ADC read failure observed. v5 event-capture test failed due name parsing (Handlers=event2), v6 fixed name discovery but BusyBox od flags unsupported. v7 uses checked base64 data and parses actual AArch64 input_event records, looking for actual touch tracking, XY, pen pressure, release and SYN_REPORT; do not count prior harness failures as input success.
- 20:04: the actual 3.14 and 3.29 ELAN bundled firmware bytes are both 180708 bytes, same chip ID 0x4100 and remark ID 0x7915, but versions 0x6711 and 0x6712 respectively. The old firmware was attempting a real update/downgrade from model default 0x6712, not failing geometry anymore. Implemented optional byte-exact update transport from the original 2024 driver: remark-ID query, independent ISP byte entry, 132-byte page writes, actual mismatch reject and retry, metadata only updates after full image transfer. Actual QTest test passes ALL 1369 page bursts and version changes 0x6712 -> 0x6711 after reset in a synthetic test fixture, plus invalid page and incomplete update negative tests. This is genuine control/transfer modeling, not MCU code execution. Actual stock vendor-image update run planned separately. Logs ci-artifacts/elan-iap-full-qtest.log; no vendor image included in release patch.
- 20:04: optional Wi-Fi command engine now parses authentic SD9177 SDIO HIF framing and stock FUNC_INIT boot-time/RX-size TLVs, explicit GET_HW_SPEC model MAC/no unimplemented RF capabilities; uses actual CMD53 byte/block data, command sequence IDs, register snapshot and response length, SDIO IRQ masks. Unknown/malformed commands fail rather than fabricated success. Legacy transport-only mode still passes. New genuine QTest against USDHC2 passes synthetic upload, firmware-ready status, FUNC_INIT, GET_HW_SPEC, mismatch/error, interrupts (ci-artifacts/wifi-control-qtest.log). Actual stock 3.29 opt-in test running against matched official 719556-byte SDIO firmware. Radio scanning/association and data traffic remain unimplemented; no WLAN claim.
- 20:13: **launch-era 3.14.1.10 genuine stock digitizer update and input test passed (17/17, exit zero).** Original vendor xochitl digest/version verified; stock services active. Actual vendor ELAN controller image 180708 bytes transferred byte-for-byte against imported package, model identity changed to 0x6711 (decimal 26385). Both real Linux event devices registered. Stock kernel produced 9 touch events (tracking begin/end, x/y, BTN_TOUCH, SYN_REPORT) and 21 marker events (BTN_TOOL_PEN, x/y, pressure 3072 then 0, BTN_TOUCH begin/end, SYN_REPORT), captured with actual open evdev character-device file descriptors and checked SHA-256 over raw capture. Actual stock power-supply readings succeeded; orderly shutdown passed. Proof ci-artifacts/matrix-3141-elan-v8/results.json and kernel-input-events.json. The input test's screenshot was captured before GUI settled and is not used as visual evidence; actual earlier launch UI was verified separately in v4. Prior v7 failure was test harness: launch BusyBox lacks timeout and base64 applets, corrected using POSIX cat background verification and actual installed OpenSSL. Optical color/ghosting and Qt semantic interaction on 3.14 not yet validated.
- 20:13: stock 3.29 NXP control probe finished (13 diagnostic steps, exit 0, not successful Wi-Fi initialization). Actual 719556 official firmware bytes matched, six real commands received, four rejected, last 0x0003 GET_HW_SPEC status 0. Driver logs 0x008f CFG_DATA error and Get_hw_spec_complete fail to update drv_tbl; ip link only lo/usb0/usb1. Actual driver source shows CFG_DATA OID_TYPE_CAL and BGA capability check; model now supports bounded typed calibration write/read and rejects malformed size, tested with genuine SDIO transaction. Added header-only command tracing and diagnostic counters surviving function reset. Do not advertise 802.11 capabilities until corresponding virtual station control/data plane is implemented. Existing QEMU xradio and aic8800 SDIO models show isolated virtual AP and NIC backends; reuse concepts, not unrelated chip commands. Exact driver command forms for the next stage in mlan_cmdevt.c wlan_adapter_init_cmd and mlan_sta_cmd.c wlan_ops_sta_init_cmd. Remaining Wi-Fi control commands and scan/association/data plane not yet implemented.
- Historic Qt6.5.2 library exports the same debugging-enabler ABI as tested 3.29. Portable UART helper now supports OpenSSL where base64 and timeout are absent, bounded POSIX nc child watchdog, optional gzip. Added optional explicit first-run semantic Close and minimum-virtual-uptime gate for historical UI case; no per-page coordinate map. Unit tests 8/8 pass; historical live test still to run.

### Peripheral fidelity and backtest expansion (20:33 IST)

- CTN730: original vendor kernel's binary-IHEX format and I2C download/commit sequence implemented, with exact per-page fixture validation, CRC32 and persistent version only after a valid full commit. QTest uses the actual emulated I2C controller; rejects partial, invalid address and wrong checksum; valid 16-page synthetic transfer passes. Both verified stock 3.14 and 3.29 images contain the same 899-page (11.4) CTN firmware; actual stock driver run is in progress. No claim of radio, charging-coil or MCU execution fidelity.
- Wi-Fi: optional disconnected station control interface supports bounded exact command forms for 802.11b, radio, MAC filtering, MIB, wake, buffer, rates, PS, AMSDU and empty scan. QTest passed protocol round trips and malformed/unsupported command rejection. No virtual AP or Ethernet data plane yet; actual stock station initialization remains unverified.
- CI now extracts two local, hash-verified controller images from each exact firmware version, generates version-specific expected transfer sizes and runs original guest driver tests. It exposes fixture metadata and synthetic results, not the proprietary firmware. No remote matrix pass claimed; unsupported format/version is a failing test, not silent success.
- Old native UI test 3.14.1.10 is running at icount1; original xochitl identity verified, older shell tooling adapted, waiting for genuine stock UI and the semantic Qt control tree.

20:36 update: QTest using the complete 899-page genuine stock CTN730 input (not synthetic data) passed over emulated I2C: CRC 3e81e453 and reset-reported version 11.4. The original stock guest run reached its shell but failed the 90-second identity-verification command timeout under concurrent TCG load; no assertion about CTN730 driver outcome from that run. Increased identity verification timeout to 600 seconds; rerun same clean snapshot at icount3 ongoing. Historical 3.14 reached the genuine Guides UI at 120s virtual uptime with zero generator-behind messages yet visible residual splash/panel ghost, native debugger enabling now. Do not treat the current grayscale optical approximation as accurate. Correlation against the exact selected 3.29 waveform file for the two active pixels in the existing pen trace yielded no exact single-transition match even allowing a bijective mapping of nonzero drive symbols. This is inconclusive (trace may contain multiple transitions or different phase encoding); a controlled static transition capture and source-specific mapping are needed.

20:41 verified **original stock 3.29.1.0 NFC driver 8/8 pass, exit 0**. Real xochitl SHA/version matches official stock image; QOM update-pages 899, firmware-major/minor 11/4, actual Linux driver log at guest 116.275546s "FW update to 11.04 succeeded", actual /sys/class/power_supply/nfc-marker-battery online/present/capacity 0 and status Unknown (no marker attached), clean poweroff. Evidence ci-artifacts/nfc-stock-update-v2/results.json and guest-serial.log. This proves digital update and no-marker supply interface, not RF or charging physics. Stock Wi-Fi station initialization probe now running with exact extracted 3.29 signed firmware, 719556 bytes SHA256 d581749f8b64dab5e5b045c977d47e36e9121977ad361dd8bc1a89e579ee864a.
Historical Qt 6.5 debugger emits native OBJECT_CREATED notifications before the hello reply during startup (captured hello at frame 25 and frame 9, with actual LIST_ENGINES responses to the expected IDs). Old decoder wrongly expected hello as first packet. Added strict pre-handshake async notification handling and regression: only recognized OBJECT_CREATED with id -1 before a valid hello, reject unexpected service/reply; actual captured frames now decode successfully. Nine unit tests pass. Live native interaction test still running with original decoder and is now progressing beyond initial asynchronous startup. Helper transport gzip option reduces redundant serial round trips while still requiring exact SHA verification.

20:44 historical 3.14.1.10 proof: the native Qt projection returned 19 actual nodes, not truncated, 1620×2160, including the actual Guides title, its native text labels, and enabled Close control with native bounds [590,1679,442,76]. This is the original guest's true control tree; no OCR or manually assigned position. Action and reopened editor verification still running. Updated draft CI includes strict Wi-Fi interface readiness test and per-version exact signed Wi-Fi fixture extraction. Current Wi-Fi diagnostic boot is not yet proof of network; disconnected test requires genuine WLAN interface and loaded firmware byte count, not blanket command ACK.

20:46 stock Wi-Fi progression: 719556 signed firmware bytes match, calibration 0x008f succeeds, GET_HW_SPEC accepted and real driver advances from six to 21 commands. Driver still reports firmware-init failure; no WLAN claim. Header trace identifies missing 0x00e4 14-byte STA power-save layout, 0x0119 ADDBA rejection conditions, 0x0020 1×1 antenna query, 0x007f tx-rate query, 0x023a WMM EDCA configuration. Source structures verified in original vendor mlan_fw.h/mlan_cmdevt.c. Added exact typed state and validation for those forms (legacy 12-byte/current 14-byte PS, fixed single modeled antenna, disconnected no-TX default, bounded ADDBA conditions, four DSSS EDCA records with unique AC and valid ECW/AIFSN), rejected malformed values. Extended real SDIO QTest passed. REGION_POWER_CFG and CHAN_REGION_CFG errors explicitly permitted by original driver; HE/EDMAC remain unsupported until genuine capability or configuration semantics implemented. Next actual boot will assess whether these changes create a real WLAN interface, then implement AP/data path separately rather than blanket ACK.

20:54–57: stock Wi-Fi v2 advanced through 37 actual controller commands. Real source-specific 14-byte power-save, reject-ADDBA, single antenna query and legacy rate query now succeed. Driver proceeds to later Linux interface configuration calls (country domain, multicast filter, Tx power); actual network interface assertion is still pending. WMM actual request still rejected, so a narrowly scoped diagnostic now reports only EDCA fields and action in synthetic traces. Implemented and SDIO-QTest verified exact 32-address multicast filter, retained 802.11d country/subband metadata (not RF emission), and automatic power configuration (no transmitter). Migration v6 validates stored lengths. No generic arbitrary register reads, no HE or RF/AP claim. Next stock run only after current finishes.
Historical v9 genuinely dismissed Guides via native control and actual Qt scene advanced from 19 to 12 nodes with a Quick settings tooltip. Two subsequent native snapshots show the tooltip remains; stopped stale Quick Sheets wait, started v10 with generic scoped tooltip selection, async-aware decoder and compressed request. Scope resolution uses native ancestry, not fixed screen coordinates; test requires actual tooltip disappearance. v10 source has optional last-state diagnostics so failures remain inspectable.

21:02 **stock 3.29.1.0 Wi-Fi station 14/14 pass, exit0**: exact stock xochitl, 719556 signed vendor firmware bytes match, 51 real command transactions (18 rejected optional/unimplemented), native Linux wlan0 created and up in disconnected NO-CARRIER state, stock driver teardown and VM poweroff succeeded. Source ci-artifacts/wifi-station-stock-v2/results.json. Earlier v1 had no network interface. Further v3 configuration test is ongoing. This is only driver-level station readiness until network connection is tested.

21:07 **virtual Wi-Fi AP/data transport QTest passed**, using exact public driver scan beacon parser and 802.11 association response structure, new-mode SDIO data port bitmaps, native TxPD/RxPD, Ethernet-II ↔ 802.3 SNAP conversion, packet/IRQ state, and an explicitly requested isolated QEMU user NIC (restrict=on). Synthetic SSID Weft-Lab, BSSID 02:52:4d:00:00:06, channel 6, open access. Tests read actual scan BSS reply, reject other SSID/BSSID, associate, send an actual ARP frame through emulated SDIO to the QEMU slirp gateway and check the genuine ARP response returned via the RX data port; then deauthenticate. No external network credentials, RF or real nearby networks involved. QTest ci-artifacts/wifi-ap-qtest-v2.log. Full stock NetworkManager scan/association/DHCP/gateway ping is a separate unverified test; prepared ci/scenarios/wifi-virtual-ap.json and --wifi-ap, restricted NIC and local packet capture. WMM actual trace confirms action 2 reset-default (four zeros), implemented exact default behavior; latest test/build pending. Source driver scan, join, TX/RX, WMM code extracted from exact existing GPL archive; no vendor files for publication.

21:13: second stock station validation (wifi-station-stock-v3) also completed 14/14, exact signed bytes and real wlan0; additional multicast and automatic power config commands succeeded. WMM reset-default observed via bounded trace and corrected; latest AP QTest passed after explicit NIC-backend guard. First stock virtual-AP DHCP test booting now, no network claim until actual guest packets pass. Modern NetworkManager and legacy wpa_cli/udhcpc paths are explicit in draft CI test; legacy path unvalidated.
Historical v10: native root/UI discovery succeeded again despite many pre-hello async notifications, but revalidation before click correctly rejected corrupted/interleaved UART capture and shut down without acting (no false semantic pass). Added up to 3 bounded read-only retries with fresh query IDs for transient hash/timeout/framing failure, not ambiguous or changed target; 10 unit tests pass. v11 new clean snapshot run started with this fix. No user data/touch replay on failure. Old stock splash ghost persisted at icount2 too; independent waveform-match diagnostic tests exact LUT symbol &7 hypothesis, catalog 5492 nonidle patterns, no exact phase substring matches in two active pen trace samples. This is negative evidence against arbitrary mapping, not physical optical proof.

21:23: AP QTest v5 passed again including the corrected WMM reset and country/DFS/channel-band TLVs. First real stock AP test reached stock NetworkManager but failed at scan: device unavailable, before any scan command. No DHCP/stock association verified. Rerunning on a discarded snapshot with explicit readiness gate and native radio/rfkill/NetworkManager/wpa_supplicant diagnostics. 
New IW612 Bluetooth UART3/GPIO model uses genuine driver boot signatures, CRC8 V3 requests and CRC32 controls, exact stock firmware chunks, independent reset and shared Wi-Fi regulator, bounded basic HCI without RF/peers. QTest passed 412940 **exact original 3.29 firmware bytes** via actual emulated UART3, CRC controls and basic HCI (ci-artifacts/bt-real-fw-qtest.log). QOM path /chardevs/ferrari.bluetooth verified; stock Linux Bluetooth initialization still untested. Local fixture extraction now includes exact signed Bluetooth image from checked stock rootfs; no proprietary blob bundled. Stock case prepared; wait for a guest slot before running. 
21:25: found a concrete reason NetworkManager reported Wi-Fi unavailable: upstream image builder deliberately masked the original wpa_supplicant.service when Wi-Fi was unsupported. Actual stock binary and service remain present. Removed unconditional mask for future builds, and added narrowly scoped restoration of only the emulator's known /dev/null mask in disposable Wi-Fi test snapshots (remount original rootfs rw then ro, start stock service). This is not a fake network manager or patch to xochitl. Current v2 still exercises previous fixture before discovering this; v3 will run with corrected service. 
21:30: v2 diagnostic confirmed actual NetworkManager error "Couldn't initialize supplicant interface: Failed to D-Bus activate wpa_supplicant" and stock unit explicitly masked. rfkill Wi-Fi not blocked. Sent a single explicit stock-service restoration command via the running isolated snapshot UART to avoid discarding another cold boot; v2 is now an exploratory run with this manual intervention recorded in guest logs, not a clean unattended CI pass. The scripted scenario has the same narrowly scoped restoration and noninteractive pager configuration for next run.
21:34: historical 3.14 v11 passed actual native Qt Guides Close and Quick settings tooltip-associated icon actions, with verified tooltip removal and resulting genuine My files state (9 nodes, including two unnamed Action items). No Quick Sheets control exists in repeated home snapshots on this fresh old firmware. Stopping obsolete single-notebook predicate on this disposable snapshot; this is partial semantic onboarding/home validation, NOT historical editor pass. Future UI projection additionally reads standard native Action text/tooltips and Accessible.name, and avoids ambiguous descendant labels/icon hints. 10 unit tests pass. Added explicit home-only diagnostic mode with screenshot; next historical run should inspect unnamed actions/actual create menu, not guess coordinates.
21:37: CrossLink-NX strict sysCONFIG SPI model now verifies SSPI magic, ISC enable, address initialization, actual whole local Cumulus bitstream, disable/DONE, error and reset. QTest passed synthetic 768-byte fixture, exact stock modern 189288 bytes (3.29), and exact launch-era 191272 bytes (3.14) through actual emulated eCSPI. Both reject partial/corrupted images and refuse DONE until exact success. This models programming transport rather than running the real FPGA; optical Gallery 3 color still unverified. Original board's 54 MHz and ±6/12/24 V rails confirmed in stock panel DT and public driver, no arbitrary contrast changes. New fixture extraction + optional --panel-firmware + strict CI scenario; Bluetooth and panel combined exploratory stock guest session 76080 started 21:35. 
Wi-Fi stock-v2 manual restoration confirmed missing RX_MGMT_IND 0x010c, a 6-byte action + 32-bit subtype bitmap from exact driver. Model now retains low 16-bit registration mask, rejects invalid bits/lengths, with migration v8. AP QTest v6 passes again. v2 ended with marker timeout during manual service restart under load (not stock pass). New unattended v3 snapshot session 17934 started 21:33 with single daemon reload, known emulator mask restoration, pager disabled, actual RX_MGMT_IND supported. Both guests active, historical v11 explicitly powered down after real home observation. CI draft now includes full stock fixture BT and Cumulus tests and actual original stock HCI/FPGA scenarios, plus corrected wait_qom bounds support; workflow parsed but remote CI not run.
21:44: clean unattended Wi-Fi v3 reached actual stock NetworkManager disconnected-ready state (8/9 steps); service restoration and RX_MGMT_IND work. Scan then rejected genuine 0x0107 extended scan. Implemented default extended scan report event (real driver 0x58, BSS_SCAN_RSP/INFO TLVs, strict SSID/BSSID/mode/channel filters, separate queued 0x0107 command reply following event on command port; unsupported enhanced scan errors) and AP QTest v7 passed packet layout, filter, event order, ARP and deauth. New stock v4 **session 9466** started with corrected scan wait gate. Stock BT+FPGA v1 reports native kernel "FPGA programming took 23 ms" with strict model, actual QOM exactness pending result; Bluetooth stock rootfs deliberately blacklists btnxpuart module until enabled (not a model fault). Verified exact config and stock module, sent a single explicit modprobe command to own disposable guest to test the real driver; this exploratory run now includes manual module activation. Clean stock scenario adds same activation step before HCI readiness. 
21:48: first actual Bluetooth stock driver now reached real hci0 on explicit stock module load, identified IW612 ChipID 7601, selected correct vendor firmware; reported FW Download Timeout. offset: 7168, and model rejected byte mismatch at exact same offset. We previously repeated non-signature requests every 100ms while Linux might still be scheduling ACK; adjusted deterministic UART to one request per control/data chunk while retaining discovery retries, and added metadata-only mismatch/offset diagnostics (no firmware bytes in logs). Full 412940-byte QTest v4 passed. v1 being deliberately powered down after recording real failure; next stock v2 will include native module load and revised transport. The stock 3.29 FPGA kernel programming succeeded (23 simulated ms), awaiting exact QOM results from saved run.
21:55–22:00: clean unattended stock Wi-Fi v4 passed 10 steps including exact genuine NetworkManager SSID "Weft-Lab" after real default extended-scan messages. Association failed with firmware 0x010d remain-on-channel errors and stock network-not-found result. Implemented exact default 10-byte GET/SET/REMOVE ABI, actual 2.4GHz timed virtual channel state, cancellation and 0x5f expiration event, queued behind existing response if necessary; QTest v9 passed timer/expiry/filter/ARP. New v5 session 16293 started 21:56, logs ext-scan match and channel metadata. 
Bluetooth stock v2 **full 412940-byte real driver transfer now verified** (QEMU trace rm_bt_firmware_complete verified firmware bytes=412940), actual hci0 then ran core reset/local features/version/BDADDR/commands/buffer/class/name/IAC stages. First rejected mandatory command 0x0c16 (Write Connection Accept Timeout), confirmed exact stock hci_sync.c sets 0x7d00, modeled bounded write/read and migration v2; QTest passes. Real v3 started 22:00 (session 49648). Earlier stock FPGA QOM 189288 and programmed=true confirmed; old full image QTest pass. 
Added stock Linux HP counter QTest and observed genuine time_ms=69124 in v2 (next diagnostic checks delta). Idle MU/APBH front ends QTest pass no fake peer or DMA completion. Added actual active-low GPIO3_1 folio and GPIO3_4 marker Hall contacts independent from radio; QTest pass. Dynamic fuel gauge SOC/capacity/cell voltage/signed temperature and accelerometer static ±1g axis/scaled output at actual I2C registers, QTest pass. These are testable digital physical-state controls, not actual battery kinetics/magnet/RF/optical properties. Added bounded explicit native suspend/wake test with no restart and recorded kernel wake IRQ, and native static reopen trace scenario; actual tests pending guest slot. 
22:01–22:08: complete latest peripheral regression suite including QMP smoke, actual register/IRQ tests, exact data transfers, Wi-Fi extended scan and timed ROC, Hall, sensors and Gallery parser passed (ci-artifacts/full-peripheral-regression-2201.log); later fuel-gauge alert-specific I2C/GPIO test also passed. Native Qt read-only search/scroll viewport detection and true drag action added with stale-target/role checks; 11 recorded-projection/transport unit tests pass. New FIT metadata extracts exact selected DTB instead of version guesses: old 3.14 E lacks BTC/bootlog nodes, modern 3.29 F has both; hall GPIO keys in both. CI marks absent DT features explicitly not applicable, keeps failures visible; native system-board/sensors/suspend scenarios added but not run remotely. Gauge threshold and capacity-change alert bits now latch per exact public Linux ABI and signal real board GPIO4_9; clear/status verified.

### 2026-12-31, 22:15 IST — verified Bluetooth controller, open-system Wi-Fi auth work
- Bluetooth native run `bt-panel-stock-v3`: all 20 scenario steps complete, original 412,940-byte UART firmware matched, original kernel HCI driver powers controller on and reports UP RUNNING, 19 genuine HCI commands; power-off and clean shutdown verified. No physical Bluetooth peripheral/RF or pairing behavior is claimed.
- Wi-Fi: v5 stock NetworkManager finds Weft-Lab and issues the correct channel-6 remain-on-channel request. It failed authentication, because the model previously allowed SDIO data-port transfers only after association. From the actual IW61x driver, host MLME sends an E5 management TxPD before association and consumes an E5 RxPD management frame. The model now allows bounded preassociation data credits during a modeled remain-on-channel window, returns only valid local open-system authentication responses (correct channel, station, BSSID, subtype registration, sequence, algorithm), and uses the driver's 48-byte RxPD layout. Rejected wrong AP and algorithm; actual SDIO/QTest confirms management exchange plus network ARP and deauthentication. Native stock driver association/DHCP verification is underway; no physical RF or protected Wi-Fi support claimed.
- Follow-up source check: the NXP driver only uses the final eight EASYMESH descriptor bytes when the corresponding capability is advertised. The modeled station does not advertise EASYMESH. Corrected to compact 20-byte TxPD / 40-byte RxPD, including valid unaligned payload offsets. QTest v11 passes all cases. In-flight native v6b uses the previous extended-Rx build; its results must be interpreted accordingly. The next stock run will use the compact descriptor build if necessary.
- Full peripheral regression 22:19: all tests passed on the preceding expanded-descriptor build, compact descriptor targeted QTest passed afterward. Native UI text projection now offers an explicit compact control view and JSON snapshot saving, preserves unnamed controls and private glyphs as icon hints; 12 unit tests passed. The native reopen test additionally requires changed actual stroke-file hashes and identical read-only reopened hashes.

### 22:23 IST — real stock sensor events
The unmodified 3.29 kernel's battery driver reported 42% capacity, 7,500,000 µV
(two cells at 3,750 mV) and 370 tenths of a degree C after QOM changes. The
original IIO driver reported X=0 and Y=-16384 after switching to Y−; actual
`/dev/input/event1` reported all four GPIO-keys switch events (folio/lid code 0
and marker insertion code 15, asserted and cleared) with SYN frames. This
checks native software and digital inputs, not actual battery or magnetic
physics. Shutdown is proceeding normally.
- Sensor scenario completed all 21 steps, including clean native power-down. Stock suspend test started in a separate disposable snapshot. Wi-Fi native v6b is alive and verified original editor identity/wlan0.
- Added exact IW61x independent-reset config GET/disabled SET, explicitly reports no independent firmware GPIO, and CIU digital SDIO slew-rate register field for the SD9177 driver's exact 0x2328 offset, bits 12–13. Unknown registers and out-of-mask writes reject. Both tested through actual SDIO command path; QTest v13 passed. This models digital register state, not electrical signal slew.
- Source-only staging export includes 69 text source and metadata files, passes 12 UI unit tests in the export. No firmware, raw QML context, disk image, binaries, credentials or guest logs included. No repository has been published.

### 22:30 IST — host-MLME boundary identified; USB cable control
- Native Wi-Fi v6b: actual stock NetworkManager scan, channel dwell, raw open authentication response consumed by the native driver, repeated native association command receiving success. Connection still failed because the driver/supplicant timed out at the association event boundary. The exact source `wlan_ret_802_11_associate` checks for a *full* 24-byte native IEEE 802.11 management header with matching BSSID when Host MLME is requested; our previous response returned only six association-result bytes for firmware-managed MLME. The new model validates the explicit Host MLME TLV (0x0233), requires prior actual open auth, returns the full native association response header and supported-rate IE; rejects host association without authentication. Legacy full-MAC path remains independently tested. Also implemented documented RSSI query (consistent virtual signal) and bounded actual virtual-frame statistics, key-removal-only command rejecting key installs. Multi-block SDIO QTest v14b passes all including 764-byte stats request, both auth modes and real virtual ARP. Native stock v7 ongoing, including explicit reconnection and DHCP/ICMP; full connected state remains unverified.
- FUSB303B dynamic cable-attached QOM input now drives actual controller debounce/IRQ, preserves selected state across resets and allows stock Type-C driver role changes. Existing I2C QTest and QMP native runtime property read/write passed. Stock USB disconnect/reconnect scenario added to CI draft; genuine role/UDC reconfiguration and ping must pass before claiming completion.

### 22:34 IST — unmodified kernel suspend and wake pass
Stock firmware completed all six suspend scenario steps. Kernel entry/exit
for freeze and deep mem suspend passed, with actual `pm_wakeup_irq` values:
20, GICv3 36, `30370000.snvs:snvs-powerkey` for the power key; 21, GICv3 51,
`rtc alarm` for the programmed RTC wake. Both resumed the same kernel,
without a reboot, and powered down cleanly. The new validation now requires
the matching named native IRQ. The default idle autosleep service is still
masked in the diagnostic fixture; a separate snapshot-only scenario restores
the original unit and synthetic settings, invokes the genuine autosleep
service, and requires native suspend and power-key wake. This must be tested
before stating default idle is supported.
- Generic declarative Qt-native action sequences now support exact selectors,
  waiting, assertions, clicking, scrolling, compact text and JSON evidence,
  and explicit screenshots. There is no page-coordinate lookup table or
  arbitrary QML execution. All 14 recorded/unit tests passed. Actual native
  Quick Sheets close/reopen trace (file hash and voltage samples) is running.

### 22:39 IST — associated stock Wi-Fi, IPv4 pending
Native Wi-Fi v7: original NetworkManager reports successful wlan0 activation
and 100 (connected). The explicit lab IPv4 subnet check failed (no matching
address), so association is verified, DHCP and packet connectivity are not.
Added exact associated-AP channel GET response and metadata-only packet
trace around native TxPD/RxPD, explicit stock NM profile with required
IPv4 DHCP and disabled IPv6 for this isolated IPv4-only lab, diagnostics
for unsuccessful activation, interface/IP/gateway, and actual data counters
before the IP assertion. QTest v15 passed; native v8 running.
The verified 3.27.1.0 official SWU now has a versioned immutable fixture:
package SHA matches both recorded vendor metadata and independently pinned
registry; decompressed rootfs, U-Boot and hwmon were checked byte-for-byte
against the existing pristine source. Exact stock binary/selected rev F
DTB identity recorded; all five peripheral fixtures extracted, new current
emulator machine prepared. This is a third verified stock fixture, not yet a
completed native run. To free disk without losing evidence, 46 historical
synthetic panel captures and the obsolete 3.27 baseline disk were losslessly
archived and their decompressed SHA hashes verified. No real device data or
vendor files have been distributed.

### 22:48 IST — actual packet capture, virtual marker and secure-storage tests
- Re-analysis of native Wi-Fi v7 capture confirms actual DHCP DORA: same
  transaction ID, Discover from stock guest, Offer from 10.11.98.2 for
  10.11.98.4, stock Request, server ACK for 10.11.98.4. Guest IPv4 address
  assertion nevertheless failed. The renewed native profile requires IPv4
  and demonstrates IP configuration and ICMP separately; the next run
  was interrupted by cloud executor detach, then restarted from snapshot.
  New PCAP verification checks ordered transactions and ICMP request/reply.
- Added digital CTN730 virtual marker from exact native driver's protocol:
  device-detected event 0x12 with synthetic 7-byte UID, status-tag battery
  capacity, charging state 0x14, subscription-controlled charging info 0x15,
  pause/resume and lost events. Native I2C QTest verifies exact frame bytes,
  battery query, charge/pause/resume, and detach; firmware transfer regression
  and QMP configurable capacity/presence pass. New original kernel power-supply
  test requires actual present/capacity/UID/charging/changed capacity/detach.
  This is a digital virtual endpoint only, not RF, real marker app-data or
  energy/charging physics. The actual stock kernel test is still pending.
- Added disposable snapshot-only native eMMC RPMB verification using the
  vendor's included mmc-utils, random synthetic ephemeral test key, authenticated
  data, read-back, counter and wrong-key/reprogram rejection. No real device
  credentials are read or exposed. This does not claim OP-TEE hardware identity,
  factory attestation, encrypted-home provisioning or persistence of the
  in-memory RPMB partition across full power cycles. Test is prepared, unrun.

### 22:54–22:57 IST — stock Wi-Fi complete
Native stock 3.29 run v8b completed 24/24 steps, including actual
NetworkManager activation, dynamic `10.11.98.4/24`, native gateway ICMP
2/2, disconnect/reconnect, second 2/2 ICMP, final disconnect and clean
shutdown. Captured 36 Ethernet frames, complete ordered DHCP DORA,
four ICMP request/reply pairs. This is isolated virtual networking; no
real radio, WPA, or external Wi-Fi network is claimed.
- AW99703 native I2C QTest covers startup enable, chip ID, 11-bit brightness
  register writes/masks, software reset and disable. Actual kernel
  `rm_frontlight` brightness 512/1536 scenario prepared; QOM reports actual
  programmed bits, not optical screen brightness. Removed continuous
  boot diagnostic/forced Qt log service from new clean guest image;
  original Xochitl SHA remains identical, new clean machine under test.
- Compact native Qt API now reuses the discovered active window where
  live native projection confirms it remains active, avoiding repeated
  full object-catalog dumps; inactive/stale windows trigger rediscovery.
  All actions still use fresh native bounds and reject stale IDs.
  Fifteen recorded/unit tests pass; live optimized root-cache verification pending.
- CI draft now seeds a shared cache of patched QEMU build files only
  (no firmware), tests 3.14/3.27/3.29 on regular smoke runs, and supports
  all 69 exact public vendor objects via explicit full matrix dispatch.
- Clean modern proof fixture prepared and exact Xochitl SHA matches vendor; the new guest removes the unconditionally noisy diagnostic service. Native marker, frontlight, USB reconnect, system counters and authenticated synthetic RPMB scenario is running in one disposable VM.
- The agent-facing interactive JSON-lines adapter holds one live native Qt session. Actual control IDs/active-window token and fresh revalidation drive each touch; screenshots are optional for genuinely unnamed controls. A new active-window projection avoids extra debugger trips and repeated full catalog dumps in the normal single-window case. Sixteen recorded/unit tests pass; old stock interactive navigation will be verified on a live guest.
- Clean original stock driver passed the CTN730 firmware commit again. Native
  supply initially shows `online=0` (RF-killed by actual stock state), so
  a synthetic RF marker alone does not yet make the driver report a marker.
  The exact driver requires ordinary rfkill unblock after power-off and
  re-enters detection. The revised native test explicitly stimulates the
  matching Hall dock input and uses the original rfkill interface, waits for
  actual online=1, then checks presence/UID/capacity and charge events. The
  in-flight initial attempt is left as evidence, not rewritten or counted as
  a pass.

### 23:07 IST: clean integrated qualification
The first clean native NFC combined run verified 899 stock CTN730 update
pages and the original stock driver success, but marker discovery failed
while the native NFC RF kill remained blocked. This was not counted as
a marker pass. The second clean snapshot explicitly docks the simulated
marker and enables the native NFC device, followed by independent
frontlight, USB reconnect, system-board, RPMB and stock autosleep groups.
A failure in a group skips only its dependent checks and does not turn
the overall result green.

The modern static reopen v2 reached real native Quick Sheets and an
editor control tree but failed before native serialization. Inspection of
the actual framebuffer and Qt tree revealed the first-run "Writing tools
and styles" tooltip was still up. The next test uses its real Qt icon
control, requires enabled Undo after actual stylus input, and waits for
the stock file after editor close. No static reopen trace is claimed on
the failed run. The launch-era interactive native test runs separately.
The UI suite still passes 16 tests, and catalog tests pass 5 tests.

### 23:13–23:18 IST: three native peripheral milestones and launch boot fix
Combined clean native v2 verified the real CTN730 original firmware (899
pages, version 11.04), NFC online with simulated docking, native Marker
presence/UID 02524d00000001, capacity 42%, Charging, capacity event 73%,
Not charging, and detach. Host-side QTest still rejects malformed data.
The same original stock guest set frontlight codes 512 and 1536 through
the stock sysfs provider and read exact I2C register codes through QMP.
USB cable detach gave native role "none", UDC "not attached"; reattach
returned device/configured, six ICMP roundtrips with zero loss (44 pcap
frames, six independently verified pairs). Native authenticated eMMC
RPMB test also passed a disposable generated test key, two writes and
two-block read, monotonic write counter 0→1→2, wrong-key read/write
rejection and key reprogramming rejection. No physical key, OP-TEE
secure provisioning or cold RPMB persistence is inferred.
Native system-board boot counter advanced 73912→74954 ms; bootlog read
failed, MU/APBH native binding was skipped by dependent group. The
bootlog driver needs genuine reserved-memory bootloader data; no
invented content. Inspect separately rather than claiming it passed.
The stock automatic-sleep test remains in progress at this timestamp.

Historical v12 rebooted at kernel uptime 96 s because native FPGA ISC
programming failed, DRM card never appeared, and stock emergency
service requested reboot. Added only diagnostic transaction/header and
PROGRAMN pin traces. In v13, actual original launch-era U-Boot sequence
was PROGRAMN low, validated SSPI 00a4c6f48a, ID, PROGRAMN high, C6
ISC enable, F0 poll, 3C status, 7A burst 191272 bytes, F0 poll, 26
completion. It does not send separate 46 address initialization.
Previously strict model rejected every byte; genuine PROGRAMN reset
initializes SRAM address zero. Updated the modeled reset accordingly,
still requiring ISC enable, exact byte count and bytes, and valid finish.
QTest passes both explicit-address and observed older implicit-address
paths, refuses uninitialized/unauthorized/partial/corrupt writes.
Native v14 trace now proves exact 191272 original bytes accepted and
configured=1, rejected=0, rather than trusting the bootloader's text.
Native launch UI verification continues.
CTN730 stock Marker manager requested an unavailable app data channel
after detach. Previously it timed out waiting for event. Model now
returns kernel-documented ACTIVATION_FAILED/DISCONNECTED events,
without fabricating peer data or successful app-channel access; QTest
passes. Actual native app channel remains intentionally unavailable.

### 23:37 IST: launch-era editor and empty-library native actions
The 3.14.1.10 v14 fixture successfully booted original hash-verified
Xochitl with exact 191272-byte bitstream and native DRM. Guides and
Quick settings were dismissed using actual live Qt controls. The empty
library exposed two unlabelled native Action objects; the actual panel
capture identified Add. A snapshot-safe click on that native ID exposed
the genuine Create new menu with labelled Notebook, Folder, Quick sheet
and descriptions. Clicking the live Quick sheet control opened the stock
editor: 15 actual controls; native PenMenu, TypingMenu, EraserMenu,
TagsMenu, LayersMenu, ShareMenu types were present even where launch
firmware omitted text labels. Real 1620×2160 capture confirms the editor.
Interactive runner exited and cleaned its debugger helper and snapshot.
Old native kernel stylus and touch event tests independently passed,
but this old editor run did not draw and persist ink.
The generic semantic text output now also exposes actual QML type names
for unlabeled controls, not guessed page-specific labels. Native fixture
test accepts a verified explicit native empty-library action selector
and follows the real named Quick sheet menu. Modern clean v3 showed
"Make your mark" and three unlabeled native controls; old pre-existing
Quick Sheets predicate could not create a document. That run was
stopped intentionally after verifying modern exact boot and native home.
Modern v4 now tests the observed Add control in the clean empty library,
with actual native menu selection and all original peripheral fixtures.

### 23:42 IST: distinguish stock driver availability from modeled hardware
Original verified 3.14.1.10, 3.27.1.0 and 3.29.1.0 root filesystems'
modules.dep, modules.builtin, modules.alias and modules.builtin.modinfo
contain no bootlog, i.MX MU mailbox, or APBH DMA driver entries/compatible
aliases. The MU MSI irqchip is a separate driver and must not be
mistaken for the mailbox driver. The enabled DT platform nodes alone
are insufficient evidence of kernel support. Exact vendor module
manifests now determine whether those native binding/read scenarios
are applicable; unknown/incomplete manifests retain the test. These
three absent drivers are explicitly not applicable on the examined
stock versions, while QTest retains the actual mapped idle register
contracts. No synthetic bootlog or DMA completion is injected. Earlier
raw scenario failures remain visible as test history.
On the independent clean v3 stock autosleep test, the exact original
service completed, an initial transient freeze aborted, then real deep
autosuspend succeeded: native sleep-monitor Enter autosleep at 64.559633,
Exit AUTOSLEEP at 64.665844, PM suspend exit at 64.787186 with native
SNVS power-key wake. The real key was issued by the harness's timeout
fallback, because printk buffers sleep-monitor events until console
resumes. The harness reported a false failure by treating that requested
wake as spontaneous. Corrected its gate to the pre-suspend console
message (after both freeze phases), then require genuine stock sleep
monitor entry/exit in captured logs and native wake IRQ after requested
key. The raw v3 failure is retained, and successful native real
sleep/wake evidence is separate from an automated green rerun.

### 23:49–23:53 IST: third stock version and modern native save
Original exact 3.27.1.0 integrated fixture booted the actual signed
firmware, verified Xochitl SHA and OS version, and programmed the exact
189288-byte bitstream. Native boot-time counter advanced 53739→54868
ms. Three omitted stock driver checks were explicitly N/A. Corrected
native autosleep test passed: original service Result=success,
autosleep=mem, actual deep entry/exit and SNVS power-key IRQ 20, no
reboot, clean shutdown. 3.27 Wi-Fi initialization initially failed;
separate old-driver wire trace proves verified 691432-byte firmware
download followed by FUNC_INIT (0x00a9) length 16 rather than modern
24. Legacy stock supplies BootTimeCfg without optional newer host RX
size TLV. Model now accepts and validates precisely this older form
while retaining strict modern TLV validation. Actual SDIO QTest
passed legacy and modern FUNC_INIT, rejects wrong TLV, verifies
station/virtual AP, ARP and IRQ regressions. Native 3.27 retry running;
do not infer a native association pass yet.
Modern v4, clean original 3.29 with exact peripheral fixtures, created
a new Quick sheet via the actual native menu from an empty library.
Dismissed the genuine writing tooltip, delivered real stylus input,
observed native Undo enabled, and stock ink file appeared after editor
close (before: none; SHA-256 3e52e64532b2c45123c6739b2dbcfc82304c5698433136732ccbefd2a0c5bd24).
Read-only reopen and real drive trace pending at this timestamp.

23:54 IST: modern v4 native read-only reopen verified identical saved and
reopened file SHA-256, captured native reopened line and exact voltage
stream history 867 frames across 20 points (all recorded nonzero codes).
This is genuine display transport evidence, not photometric calibration.
UI controls remain a genuine stock tree, not handcrafted screen mappings.

### 00:00 IST Jan 1: functional qualification milestone
The final 3.27 native WLAN retry passed all 14 steps and cleanly shut
down. The 691432-byte original signed firmware transport matched
exactly; corrected BootTimeCfg-only FUNC_INIT succeeded, native Linux
reported "Driver loaded successfully", created real wlan0, and native
NetworkManager established the disconnected station state. There were
52 command responses and five explicit unsupported-command replies;
the driver tolerated those, no fabricated blanket success was added.
Modern 3.29 native isolated Wi-Fi DHCP/reconnect was independently
verified earlier (24/24, four ICMP roundtrips). This is a real digital
station/AP interface, not an RF or encrypted Wi-Fi physics claim.
Latest complete peripheral register/IRQ protocol suite and QMP smoke
also exited successfully. Modern v4 closed its debugger and powered off
with unchanged native reopened ink hash. Three representative exact
vendor versions boot; original 3.14 and 3.29 native editor navigation
and 3.29 ink persistence verified, 3.27 actual stock automatic sleep
and Wi-Fi initialization verified. Historical optical/physical
calibration, actual real-tablet adapter use, protected Bluetooth/NFC
application peer, upgrade/secure provisioning, and complete 69-object
remote backtest remain explicit limits. No hardware-perfect claim.

### Additional stock firmware backtest, 2027-01-01

The official catalog's 69 exact object keys (24 stable, 45 beta; 59 distinct version numbers) all passed a fresh vendor HEAD/ETag/Content-Length check. Of these, 48 have vendor SHA metadata, 14 have independent pinned registry digests, and seven have only official object identity (the SHA is measured on actual download). HEAD qualification is not execution coverage. The historical 3.14.3.0 stable object additionally booted the exact stock editor, made a Quick sheet through the native UI, exposed 16 semantic controls, and shut down cleanly. Its original and prepared Xochitl SHA-256 match; screenshot and catalog provenance are recorded in the source-only evidence directory. The remaining cases are not claimed to pass.

### First complete native-UI matrix, 2027-01-01

[Original CI run](https://github.com/bxff/paperpro-qemu/actions/runs/53071217645) completed all 69 exact firmware objects: 52 passed and 17 failed, the latter during the same old empty-home fixture selector. Their native QML snapshots all contained the real control and independently resolved under the corrected geometry-based fixture selection. These are still recorded as failed until the corrected runtime tests complete. See [exact initial results](evidence/native-matrix-initial-2027-01-01.json). Full hardware qualification and actual Weft synchronization are separate tests.

The corrected native-UI retries subsequently all passed: [13-object retry](https://github.com/bxff/paperpro-qemu/actions/runs/53079412352), [three-object retry](https://github.com/bxff/paperpro-qemu/actions/runs/53080653417) and the stable 3.27.1.0 native-ui job in the [full hardware smoke run](https://github.com/bxff/paperpro-qemu/actions/runs/53080048778). All **69/69 exact available objects** (24 stable and 45 beta, 59 distinct version strings) thus passed native UI qualification. [Exact qualification record](evidence/native-matrix-qualified-2027-01-01.json). This does not certify all hardware peripherals across all versions.

### Launch firmware deep-power diagnosis (2027-01-01)

The 3.14.1.10 native freeze/power-key path passes with the Linux SNVS
power-key wake IRQ. The remaining deep-suspend timeout occurs earlier than
CPU0 power gating. Four read-only register samples in the stock boot chain
showed CPU0 polling the GIC redistributor wake register, waiting for
Quiescent after requesting global Sleep; cores 1–3 had gated, core 0 was
armed but not asleep, and an RTC interrupt actually reached its GPC wake
mask. This identified the missing Arm GIC-500 global Sleep/Quiescent
semantics, rather than a missing tablet power-key or RTC input.

The opt-in i.MX8MM GIC model now implements the shared two-bit state and
synchronous quiescence only when all redistributors are asleep. It preserves
the per-core ProcessorSleep/ChildrenAsleep flags and suppresses GIC
CPU-interface wake signals during global sleep; the independently modeled
GPC can still receive the physical wake IRQ. This is a digital model, not
a timing model of GIC internal caches or electrical power. See the
[Arm GIC-500 TRM, register description](https://documentation-service.arm.com/static/5e9085b8c8052b1608761814?token=#page=52)
and [Arm TF-A's save/restore sequence](https://github.com/ARM-software/arm-trusted-firmware/blob/master/drivers/arm/gic/v3/arm_gicv3_common.c).
QTest verified the all-core precondition, shared cross-redistributor bits,
read-only status, exit from sleep, and GPC wake independence; native
deep power qualification remains pending and is not counted as passing.

The direct suspend qualification also preserves up to three explicitly
reported completed Linux aborts (e.g. a native alarmtimer or EPD PMIC
transaction) in a separate JSONL diagnostic record, then retries. A
timeout, reboot, spontaneous wake, wrong IRQ or exhausted aborts still
fails the case. This avoids mistaking a transient kernel rejection for
either successful sleep or an emulator hang; policy unit tests cover
retry, no-retry and bounded failure.

The corrected GIC model subsequently passed real 3.14.1.10 explicit
freeze (SNVS power-key IRQ 19) and deep mem suspend (RTC alarm IRQ 200),
with no reset, stock editor restarted and kernel shutdown. The explicit
kernel-only case now quiesces the original editor service first, then
restarts it; the separate original stock autosleep case keeps it active.
A separate native autosleep run demonstrated armed/sleeping masks 15/15,
real power-key input, wake of core 0, all CPU masks cleared and kernel
suspend exit. The launch release uses original systemd sleep hooks rather
than the newer sleep-monitor strings. The revised launch-only assertion
still requires the real hooks, real deep entry, all four cores gated,
native wake IRQ and successful service before qualification.

The fifth [Weft native test](https://github.com/bxff/paperpro-qemu/actions/runs/53089276730)
verified 44 and 94 exact browser line records followed by 95 after a real
offline pen stroke and native close; all 94 prior lines were unchanged.
The open-editor canvas did not change in the sampled region before
reopening, so live visual reload is **not** qualified. The next failure
was native NetworkManager reconnect DHCP/IP activation. A regression
using actual SDIO data packets and isolated slirp shows that the old
association leaks a queued ARP reply into the next association. Dropping
backend frames while unassociated and flushing the previous receive
queue on deauthentication makes that regression pass. The stronger
native HTTP service scenario now keeps a real TCP response outstanding
across Wi-Fi disconnection. Full reconnect and browser upload still
require a successful native run; no raw packet captures or profile
credentials are published by the Weft workflow.

The first launch-specific autosleep check witnessed all four cores gated,
the requested SNVS power-key triggering IRQ 19, kernel exit, and an
original successful service. Its post-resume assertion ran before the
launch-era stock sleep hook finished: the untouched 3.14.1.10 rootfs
contains a pre-hook that saves /sys/power/autosleep then disables it,
and a post-hook that restores the saved value. The revised check waits
for the real “Restoring slumber” log and a saved and restored mem
state. It does not write mem itself. Only then does the test disable
autosleep for orderly cleanup.

The local stock 3.29.1.0 [held TCP reconnect test](evidence/native-wifi-held-reconnect-3291.json)
passed all 26 steps. An isolated real HTTP connection remained open while
the stock radio disconnected; the loopback service offered 64,512 bytes
during that gap. Native NetworkManager reacquired its DHCP lease,
completed two gateway pings and a new real HTTP request, and the tablet
shut down cleanly. This directly validates the stronger Wi-Fi reconnect
path, distinct from the still-running browser/ARM Weft integration.

The following local run confirmed the launch stock post-resume hook
restored mem, original service Result=success, power-key IRQ 19 and
all-core GPC wake (no reboot). [Exact local power evidence](evidence/native-launch-power-3141.json)
records both successful suspend/wake paths and a separate failed
subsequent shutdown, rather than treating a monitor or poweroff failure
as proof that waking did not occur. The full board-power CI test still
requires all steps, including clean poweroff.

The launch stock autosleep retest using actual panel/Elan/NFC/Wi-Fi
firmware fixtures passed all five steps, including the original hook's
restoration of mem, real power-key IRQ, active resumed editor,
gracefully quiesced editor before shutdown, and native kernel poweroff.
The earlier poweroff timeout is preserved as a historical attempt. The
3.14 board-power CI run 53093069124 separately verified the other
explicit freeze/RTC/RPMB tests. Its older autosleep harness failed the
post-resume race described above. The 3.29 explicit freeze job in that
run also exposed an unrelated console ordering race: the native sysfs
write returned success before its kernel 'PM: suspend exit' print.
The corrected test requires both observations in either order; still
requires the requested wake IRQ and rejects genuine aborts or resets.

The sixth [real browser/ARM native integration run](https://github.com/bxff/paperpro-qemu/actions/runs/53093069126)
passed end-to-end. Stock NetworkManager reconnected; the synthetic
offline native pen edit reached the browser with all 95 exact line
records and all 94 preceding records preserved. [Sanitized evidence](evidence/native-weft-roundtrip-3291.json)
records exact firmware and source identity. The test still observed
zero changed pixels in the already-open editor region after the second
browser edit, so visual refresh without reopen remains independently
unqualified. The next test places the second edit away from the first,
observes only the real documentFinished signal, records whether the
exact synthetic page is named, and compares panel scanout both before
and after reopen. It does not substitute a mock editor.

### Dense Weft performance qualification

In response to the January 1 request, an opt-in
[performance harness](ci/WEFT-PERFORMANCE.md) uses the pinned actual
Weft browser clipboard generator, 748 initial editable strokes plus
16 real 22-stroke pastes (1,100 final). It validates exact prior and
new native pen records after each measured operation. Browser event
and resource timing, guest-native receiver timing counters and CPU
ticks, and host observation of a real matching D-Bus notification
are separate measurements. The host D-Bus upper bound includes
emulated Wi-Fi, monitor and callback overhead, and cannot be used as
a physical tablet latency; guest aggregate stages may overlap.
[The first full benchmark passed](https://github.com/bxff/paperpro-qemu/actions/runs/53102086004): 16 exact incremental pastes, one matching D-Bus signal each, 1,100 final strokes. Browser input to request median 286.15 ms, host D-Bus observation upper-bound median 2,997.47 ms. Separate guest stage medians and raw measurements are in [the benchmark documentation](ci/WEFT-PERFORMANCE.md). These values are not physical performance.

The launch-only [public board-power CI](https://github.com/bxff/paperpro-qemu/actions/runs/53093811735)
passed all native explicit freeze/RTC, original stock autosleep and
RPMB tests, with native poweroffs in all cases. All 24 representative
hardware groups now have actual successful CI qualification at the
recorded revisions. This is not a claim that every one of the 69
firmware objects has passed every group or that later regressions are
impossible; a 3.29 console-ordering assertion retest remains running.
