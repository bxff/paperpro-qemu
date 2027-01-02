# Other reMarkable models (experimental)

The existing Paper Pro qualification is separate. These model-specific
work items are deliberately not counted in that matrix.

## reMarkable 2 (Zero Sugar)

Original upstream board: i.MX7D, dual Cortex-A7, 1 GiB RAM, 8 GiB eMMC.
Its 1404×1872 panel, Wacom I2C digitizer and Parade I2C touch are not the
Paper Pro's display/input devices. The upstream machine is
`imx7d-remarkable2`. See [upstream documentation][rm2] and
[vendor kernel source][rm2-linux].

Actual local ARM QEMU build on Apple Silicon, pinned upstream
`8e2b371ddf45231f499e320dff6cc53e16847952`, booted exact official RM2
3.27.1.0 through original vendor U-Boot and Linux. The guest reported
`armv7l`, `reMarkable 2.0`, the original Xochitl SHA256, active Xochitl
and native notebook directory. Initial nonblank panel qualification at
47.748 s was still the stock loading screen; later independent guest
showed “My files” at 84.49 s guest uptime and the three subsequent
native screendumps were identical. This is not a physical performance
measurement.

Use the existing upstream wrapper and exact official package:

```sh
python3 ci/firmware-matrix.py --model remarkable-2 --version 3.27.1.0 \
  --local-package /path/to/official-rm2.swu
(cd repo && ./eink create rm2-test --model remarkable-2 --firmware 3.27.1.0)
python3 ci/model-boot.py --model remarkable-2 --machine rm2-test \
  --firmware 3.27.1.0 --artifacts ci-artifacts/rm2-test
```

On macOS the host needs GNU `timeout`, e2fsprogs (including `debugfs`),
Ninja, pkgconf and normal QEMU libraries; the shell PATH should include
the relevant installed tool directories. Native ARM build can be
configured independently from AArch64. Do not distribute or cache the
original SWU, extracted Xochitl, firmware libraries, panel waveforms,
device images or synthetic guest disk publicly.

The offline stock kernel exposes Wacom and Parade touch character
devices. Actual stock semantic UI qualification on 3.27.1.0 used
the public Qt debugger protocol via the optional source-built ARMv7 helper,
an isolated loopback runtime profile, and native touch. The home exposed
11 visible native controls/labels and creating a Quick sheet exposed 41
editor controls/labels. Native Wacom emulation drew an actual stroke,
closed the editor, and reopened the sheet with identical saved .rm bytes
(SHA256 561a62da1d050d6f4c6d8f38f24c261e069434dc34e8767d30249595d4167919).
The unfiltered 1404×1872 panel after reopening showed clean white and ink.
First-run editor captures, however, showed both transient gray bands and
stable residual ghost text from the home/menu. The latter persisted with
unchanged active LCDIF frame counts and image digest over 5.95 guest seconds.
It is a real visual-model limitation, not simply screenshot timing. The
upstream panel integrator applies fixed saturating ±32 reflectance updates.
The source-only `rm2-models.patch` includes bounded QMP pixel-lane voltages
without modifying that integrator. `rm2_waveform_trace.py` verifies the
locally supplied ED103TC2M1 WBF CRC32/pointer/phase checksums (112 mode/temp
entries, 79 unique tables, 10–159 phases). In an actual 755-frame sample,
all 12 sampled points exactly replayed the current approximation, three
complete sequences correlated with unique black or white LUT target states,
but several ghost points had only short incomplete-looking pulses. With
the original stock 40 MHz LCDIF scan clock unchanged, doubling available
guest instructions per virtual frame (`icount1` versus `icount2`) produced
a clean exact native editor panel: all 12 sampled pixels correlated with
actual WBF sequences, and a known blank 544,000-pixel canvas region changed
from 61,468 nonwhite pixels to zero in matched settled-action tests. The
panel integrator, stock firmware and WBF were unchanged. This strongly
supports incomplete software waveform work at the original guest budget.
Use `rm2-runtime-timing.patch` for the source wrapper's model-specific
direct-launch profile. A new no-settle default icount1 repeat passed the
strict blank-canvas and saved/reopened native ink checks; one previous
icount1 guest stalled before login, so startup reliability still needs work. Physical waveform accuracy,
physical pressure/tilt fidelity and suspend remain unqualified. USB gadget exists
on the **second** i.MX7 USB controller at 0x30b20000; stock offers RNDIS
configuration 1 and ECM configuration 2. The baseline has no attached
Ethernet backend. The opt-in RM2 USB model selects the
existing ECM host transport only when an isolated explicit NIC is
provided; default offline behavior is unchanged. This passed the native stock ECM test: usb1 obtained its original
10.11.99.1/27 address automatically, the UDC reported configured with
carrier, and the isolated QEMU Ethernet socket host replied to one ARP
and three native ICMP echo requests (3/3, 0% loss). A second stock run verified physical-model link detach/reconnect:
carrier 1→0→1, stock address restored and a new 3/3 ICMP sequence;
6/6 total with zero loss and two host ARP replies. No TCP, external
network or physical timing claim. The default offline stock SDIO has no card despite the native Broadcom WLAN
driver. The separate opt-in CYW43455 protocol profile is qualified for
stock native SDIO 02d0:a9bf, native BCM4345/6 driver firmware and CLM
transfer (636,847 and 1,349 exact original bytes matching independent local
SHA256 identities), native wlan0 and actual open virtual AP association
(2/2 strict runs). It uses the guest's real SDPCM/CDC/BDC transport,
firmware/CLM validation, and W1C frame indication, not execution of vendor
ARM CR4 code, external radio or an advertised physical Wi-Fi. Optional
FullMAC iovars still return explicit unsupported responses. The virtual
thermal calibration model and opt-in nonsecret CAAM work are described
below; production secure hardening remains unqualified. No vendor cloud
account is used.

For the RM2 lab, apply the source-only QEMU patch after the
original patches and rebuild ARM (the basic tests use the socket network
backend; DHCP/TCP/SSH require QEMU's pinned libslirp):

```sh
git -C repo apply "$PWD/rm2-runtime-timing.patch"
git -C repo apply "$PWD/rm2-modern-getty.patch"
git -C repo apply "$PWD/rm2-waveform-container.patch"
git -C repo/qemu apply --check "$PWD/rm2-models.patch"
git -C repo/qemu apply "$PWD/rm2-models.patch"
git -C repo/qemu apply --check "$PWD/rm2-input.patch"
git -C repo/qemu apply "$PWD/rm2-input.patch"
# Rebuild qemu-system-arm for the selected host
python3 ci/native-rm2-usb.py --machine rm2-test --artifacts ci-artifacts/rm2-usb --reconnect
python3 ci/native-rm2-wifi.py --machine rm2-test --artifacts ci-artifacts/rm2-wifi --associate
# Enable QEMU's exact pinned libslirp subproject for the following:
python3 ci/native-rm2-wifi.py --machine rm2-test --artifacts ci-artifacts/rm2-wifi-ip --associate --user-network --reconnect
python3 ci/native-ssh-transport.py --model remarkable-2 --machine rm2-test --firmware 3.27.1.0 --artifacts ci-artifacts/rm2-ssh
```

The WLAN strict fixture hashes original local firmware inside the imported
rootfs; neither file is copied into source. New DHCP/TCP and USB SSH
tests use only restricted user networking, an explicit localhost service
or forwarding listener and a disposable guest. Native Wi-Fi DHCP and
reconnect passed: two leases via the stock client, three complete DORA
transactions in pcap, 83 actual Ethernet frames, six ICMP round trips
without loss, two fresh TCP/HTTP responses received from a restricted
loopback endpoint. Native USB SSH passed six checks: automatic stock
10.11.99.1/27, original ARMv7 Xochitl identity, fresh host/authorized
key and denial of the incorrect key, clean stock shutdown. No real
credentials, external network or RF are involved. See [raw derived RM2
evidence](evidence/rm2-native-3271-2027-01-02.json). Native timings are
software-emulation observations, not physical tablet latency.

## RM2 native input

The separate `rm2-input.patch` sends Wacom hardware-format pressure and
signed tilt packets and preserves native tool-invert, proximity and release
behavior. It validates host control ranges (pressure 0–4095, tilt ±9000),
and keeps the stock DT coordinate/tilt flips. Parade/CYTTSP5 packed PIP1
multi-touch reports carry complete simultaneous contact snapshots with
stable per-slot IDs and explicit liftoff records, not one partial frame per
finger. Legacy single-finger path stays available.

On the original 3.27.1.0 kernel, native evdev qualification captured 36
Wacom events with exact pressures 1234/3210/2080, signed stock tilt pairs
(-1200,2300) and (3400,-4500), pen/eraser and release. The Parade capture
contained five frames: two simultaneous native IDs (slot0/id0, slot1/id1),
retained motion, release slot0 retaining slot1/id1, and final empty frame.
Invalid controls were rejected; raw capture SHA256 was independently
verified during transfer. These are synthetic input/controller protocol
checks, not measurements of physical sensors. Run `ci/native-rm2-input.py`
with the prepared stock snapshot. The input fixture turns off autosleep
inside its disposable snapshot so that capture is not a suspend test.
See [input evidence](evidence/rm2-native-input-3271-2027-01-02.json).

## RM2 virtual thermal sensor

The RM2 thermal model exposes the original i.MX7D TEMPSENSE0/1 interface,
SET/CLR/TOG aliases and GPC IRQ49, with a synthetic read-only 25C
calibration count at OCOTP shadow 0x4f0 (not physical fuse data).
Programming requests fail. Fixed virtual input defaults to 30C and
can be selected with `-global imx7-rm2-thermal.temperature-c=-20`.
Conversion completes after 17µs of virtual time. Qtest verifies both
inputs, conversion timing, power-down invalidation, threshold IRQ and
rejected fuse writes. Original 3.27.1.0 Linux now exposes
`imx_thermal_zone 30000` with its normal Commercial CPU grade.
Analog thermal dynamics, real calibration/fuses and CPU OPP remain
unqualified. Run `ci/native-rm2-thermal.py` with the stock fixture and
`--stock` for the native driver test.

## Experimental RM2 CAAM job rings

`caam=on` opts in to the nonsecret job rings exposing the i.MX7D reference
chip ID `0x0a16030000000000`, Era 8 and IRQ105/106/114. All three rings
perform genuine modeled DMA, matched public SHA256, AES-128 ECB and
HMAC-SHA256 vectors; qtest verifies reset and rejects unsupported trusted,
blob, manufacturing-key and secure RNG requests with unchanged output.
Real MCFGR reset semantics fixed an initial stock U-Boot infinite poll.
An independently clean-built repeat reached the original stock kernel
shell; actual Linux registered three job rings, PKC/RNG and native
`sha256-caam` / `hmac-sha256-caam` driver entries. The 25 observed stock
job completions all returned status0. The byte-verified native AF_ALG
SHA256 helper reached the bind call but returned failure. The original
5.4.70 stock module metadata lists AF_ALG and `algif_skcipher`, not
`algif_hash`; no native SHA256 digest claim is made. An independent
CAAM-named AES skcipher vector helper bound, set the public key and
submitted an actual original-kernel DMA job; read failed with shared
descriptor status `0x40000004`. Native AES execution is not qualified.
Secure memory, secure boot, physical hardware keys and
production stock hardening are not emulated. Default CAAM remains off.
Run `ci/native-rm2-caam.py --stock` with the prepared fixture; optional
`--sha256-helper` / `--aes-helper` accepts the respective locally built ARMv7 helper from the supplied
assembly source.

Source chain: apply `cloud-lab-guest.patch`, `rm2-runtime-timing.patch`, `rm2-modern-getty.patch`, then `rm2-waveform-container.patch`
at the pinned wrapper root (the modern getty patch extends the disposable serial console only; actual newer stock boot remains a separate gate); apply `peripheral-models.patch` then
`rm2-models.patch` and `rm2-input.patch` at the pinned QEMU root. All 46 modified/new QEMU source
files and four wrapper changes matched byte-for-byte against an independent
clean worktree, which also compiled natively and reran all thermal/CAAM
register vectors. [Build/source evidence](evidence/rm2-source-parity-2027-01-02.json),
[thermal evidence](evidence/rm2-thermal-3271-2027-01-02.json),
[CAAM evidence](evidence/rm2-caam-3271-2027-01-02.json).

## Paper Pro Move (Chiappa) and Paper Pure (Tatsu)

Both official models use the NXP i.MX93 dual Cortex-A55 and 2 GiB RAM;
their board, display and input wiring is **not** Ferrari's i.MX8MM.
Sources: [Move][move], [Pure][pure], [vendor Linux][new-linux],
[vendor U-Boot][new-uboot]. The original pinned Katadelos QEMU lacks
an i.MX93 SoC model.

From independently downloaded exact 3.29.1.0 SWUs, the stock AHAB
container contains a FIT at offset 0x2000. The kernel load and entry
are 0x80400000 for both. Each kernel and DTB embedded SHA256 is
verified; this is not independent AHAB signature verification.

* Chiappa F–K all contain byte-identical DTBs, 103 enabled compatible
  nodes. Default is F. Its parallel Cumulus panel uses G2194 supply,
  AW99703 backlight; LIS2DW12 on LPI2C 0x44340000 and CTN730 on
  LPI2C 0x426b0000.
* Tatsu C–I contain four distinct DTBs (C, D/E, F/G, H/I), 102–103
  enabled compatible nodes; default is C. Its `eink,carta-panel`
  uses FP9931 display supply (0x18), plus extra temperature sensor;
  LIS2DW12 on 0x42540000 and CTN730 on 0x42530000.
* Default boards share 95 enabled node paths, common MAX77818,
  PCA9451A, SLG46824 GPIO/wakeup controller, FUSB303B, ELAN SPI,
  NXP BT, two USDHC instances and ChipIdea USB. The SLG46824 and
  FP9931 are new board-dependent model gaps; PCIe/Ethernet EVK
  peripherals do not substitute for these native tablet devices.

Derived exact inventory (including every enabled node, register cell,
revision alias and digest) is in [evidence](evidence/multimodel-stock-inventory-2027-01-02.json).
`ci/stock-dt-inventory.py` reproduces the metadata from a locally
extracted FIT or AHAB container; it never emits raw DTB/kernel bytes.

A promising independent GPL-2.0-or-later SoC fork is
[kylefoxaustin/qemu-imx93][imx93] at
`5bb418945620213d98c20046a7e411617741b0d8` (upstream base
`edcc429e9e41a8e0e415dcdab6aa52ad17ef8889`). Its own documented
Linux boot and peripheral tests are not our tablet qualification.
Source inspection confirms dual A55/GICv3, clocks, LPI2C/LPSPI, LPUART,
USDHC, LCDIFv3, ChipIdea and other SoC models. The EVK board wires
its own PMIC, HDMI/DSI, audio and SD rather than our tablets' eMMC,
parallel e-ink, touch, power/wakeup and Wi-Fi. It directly loads a
kernel with `arm_load_kernel`; secure boot chain and ELE crypto
behavior are separate gaps. The independently built native macOS binary passed the source-only
bare-metal UART hello fixture. Exact stock Chiappa Linux and DT reached
its own kernel, but the initial EVK run hit missing CQHCI MMIO; that
diagnostic is not original SPL/AHAB/U-Boot boot. Both tablet machine
models remain unqualified.

[rm2]: https://github.com/katadelos/eink-emulator/blob/a991abe423b6f01eb46abe8b36aa759d77ff5d56/docs/remarkable-2.md
[rm2-linux]: https://github.com/reMarkable/linux/tree/rm1xx_5.4.70_v1.6.x
[move]: https://support.remarkable.com/articles/Knowledge/About-reMarkable-Paper-Pro-Move
[pure]: https://support.remarkable.com/articles/Knowledge/About-reMarkable-Paper-Pure
[new-linux]: https://github.com/reMarkable/linux-imx-rm
[new-uboot]: https://github.com/reMarkable/uboot-imx-rm
[imx93]: https://github.com/kylefoxaustin/qemu-imx93/tree/5bb418945620213d98c20046a7e411617741b0d8


## Historical stock contract inventory (not native Weft qualification)

A local authorized archive can supply exact full CrAU v1 rootfs images via
`ci/extract-legacy-rootfs.py` (outer package and embedded partition SHA256
verified). `ci/stock-sync-contract.py` examines the original executable
embedded interface only; `ci/classify-private-legacy-matrix.py` processes
one exact archived RM1/RM2 original at a time, deduplicates by SHA256 and
preserves aliases. No original stock firmware is written to public output.

The original RM2 3.0.4.1305 has `sync.service` and a string-valued reload
contract; original 3.11.2.5 has `rm-sync.service` but still the older string
reload contract. The exact 3.27.1.0 original matches the reviewed Weft
Legacy XML contract. Exact archived latest stable RM2 3.29.2.1
is Current; latest beta 3.30.0.121 adds an int32 in the execute
request struct and is rejected by the reviewed signature detector.
[Derived evidence](evidence/rm2-legacy-profile-304-2027-01-02.json)
records these separate static observations. This is not a claim of full
historical live sync. Native daemon preflight, kernel network, actual
editor reload, signed browser/relay delivery, offline ink publication,
reopen and exact native data remain separate gates. Never skip the
production sync-service exclusion guard for an unsupported version.

The reviewed Legacy implementation deliberately waits 50ms before native
`documentFinished` and 50ms after, distinct from the stock editor paint
cost and independent of physical hardware timing. Its execute callback
also has a separate 100ms deferred timer. Changing those waits needs
native signal ordering evidence and durable correctness tests.


### Native Weft sync versus stock live repaint

The signed ordinary-cloud fixture proves exact native page delivery, real
D-Bus signal/path, exact close/reopen and offline native ink returned to the
browser. The original unpaired stock editor does not initialize its native
sync consumer in this state; its original account feature state selects the
supported sync protocol. Actual native D-Bus match observations and private
static analysis agree on this distinction. Original stock Qt serialization
uses the existing nested Paths type despite different advertised XML metadata.
The live visual gate remains unqualified without a genuine initialized stock
subscriber; do not fabricate account state. See
[evidence](evidence/rm2-stock-live-subscriber-gate-2027-01-02.json) and the
[actual native legacy execute A/B](evidence/rm2-legacy-execute-ab-2027-01-02.json).


Exact RM2 3.27.1.0 Legacy and 3.29.2.1 Current both completed
native signed USB roundtrips, with exact browser ingress, native D-Bus page
delivery and offline pen return. The latest stable Current sends one real
nested documentFinished, not the Legacy multi-signal delay sequence. The
[exact Current evidence](evidence/rm2-native-weft-32921-2027-01-02.json)
keeps the unpaired live display gate separate. The source-only RM2 CI
workflow builds the exact reviewed ARMv7 companion, obtains pinned official
firmware directly, and uploads only a validated metadata report.

## reMarkable 1 (Zero Gravitas; exact oldest archived release)

The distinct i.MX6SL ARM board boots original 2.10.2.356 with its own
verified original rootfs and embedded U-Boot. Native stock UI onboarding
pen input passed; saved notebook and Weft sync are not yet qualified.
The stock `sync.service` has an older protocol (`execute sssass`,
`documentFinished s` in runtime introspection), not the modern RM2 service.

Original legacy `g_ether` exposes RNDIS at descriptor index 0, configuration
value 2. The opt-in `remarkable1-usb-rndis` model implements original EP0
and endpoint transfers, successful RNDIS initialization/MAC query/filter
responses, and actual Ethernet framing. Stock `usb0` acquired its own
10.11.99.1/29, stock DHCP was active, and native ARP/ICMP (3/3 before and
3/3 after unplug/reconnect) and exact HTTP payload passed. The clean run
observed 37 guest and 22 host frames, no rejected frames. No external
network/account or physical latency claim. [Native evidence](evidence/rm1-native-rndis-2102356-2027-01-02.json).

Apply the five `rm1-rndis-*.patch` QEMU patches in the ordered CI workflow
**after** the existing RM2-model stack, then use the source-only
`ci/prepare-rm1-official-legacy.py` exact pin and `ci/native-rm1-rndis.py`
with `--reconnect`. Original firmware is downloaded only from the vendor,
never committed, cached or uploaded. Default offline and other boards'
USB routes are unchanged; their regression remains a separate CI gate.

The initial hosted RM1 run [53234153628](https://github.com/bxff/paperpro-qemu/actions/runs/53234153628)
passed source tests, ARM build, exact vendor download, all original partition
and executable hashes, but failed before boot because the older original
getty unit lives under `/lib/systemd/system`. The source wrapper now applies
`rm1-stock-getty-layout.patch`, the already native-tested strict real-unit
path lookup; differing dual templates or unknown commands are rejected.
The unchanged #2 RM2 workflow [53234153563](https://github.com/bxff/paperpro-qemu/actions/runs/53234153563)
passed all three jobs, but did not apply the RM1-specific QEMU patches. The
RM1 workflow now explicitly exercises stock RM2 ECM on its same patched ARM
binary as a separate gate. Hosted native RM1/this ECM test are pending.
