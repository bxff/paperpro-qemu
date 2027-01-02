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
