# Build and test

This repository contains source patches and a headless test harness. It does not
contain reMarkable firmware, physical-device credentials, or guest disks.

## Build

On Ubuntu 24.04, install the dependencies listed in
`.github/workflows/firmware-matrix.yml`, then:

```sh
git clone https://github.com/katadelos/eink-emulator.git repo
git -C repo checkout --detach a991abe423b6f01eb46abe8b36aa759d77ff5d56
git -C repo config submodule.qemu.url https://github.com/katadelos/qemu.git
git -C repo submodule update --init qemu
test "$(git -C repo/qemu rev-parse HEAD)" = 8e2b371ddf45231f499e320dff6cc53e16847952
git -C repo apply "$PWD/cloud-lab-guest.patch"
git -C repo/qemu apply "$PWD/peripheral-models.patch"
(cd repo && ./eink build)
```

## Firmware and tests

```sh
python3 ci/firmware-matrix.py
python3 ci/firmware-matrix.py --version 3.29.1.0
python3 ci/extract-peripheral-fixtures.py 3.29.1.0
(cd repo && ./eink create paper-pro-test --model remarkable-paper-pro --firmware 3.29.1.0)
sh ci/run-peripherals.sh paper-pro-test
```

Manual CI dispatch defaults to the complete exact firmware-object catalog
with native stock UI tests. Select full for the longer per-version peripheral
qualification; pushes run native UI and register-level smoke tests on the three representative stable versions.

The test harness distinguishes register-level QTest, native stock-kernel
tests, and visual/semantic application tests. See the workflow for exact
scenario invocations. For CI UI automation, use the native selector actions
in `ci/scenarios/native-quick-sheets-actions.json` and
[the UI inspection instructions](ui-inspector/README.md).

The initial test guest is intentionally synthetic and isolated: no real
reMarkable account, device keys, or internet-facing services are needed.
Current physical display/charging/radio, secure provisioning and timing
limitations are recorded in [the audit](EMULATION-AUDIT.md). A successful
peripheral register test is not a claim of physical hardware fidelity.

## Upstream and redistribution

The emulator and QEMU bases are pinned to the katadelos repositories above.
QEMU changes retain their original per-file SPDX/license notices and the
upstream QEMU licensing terms. This source-only patch bundle contains no vendor firmware or private notebooks. See [component licensing](LICENSES/README.md) for original contributions and the upstream wrapper distinction.

## Isolated native service transport

Run the synthetic `ci/native-service-transport.py` case with a prepared disposable
stock machine and exact firmware version, choosing `--transport wifi` or
`--transport usb`. It exercises the native stock network setup, sends requests
to a locally created loopback HTTP server using QEMU guest forwarding, then
repeats after a genuine native disconnect/reconnect. No public listener or
internet access is introduced. The Wi-Fi case is verified on 3.29.1.0 with
25 steps and two HTTP responses. The USB-C gadget Ethernet case is also
verified on 3.29.1.0 with 11 steps and two HTTP responses, before and after
detach/reattach. These are network prerequisites for, not proof of, actual
paired Weft synchronization.

The full peripheral CI suite splits each exact firmware object into eight
independent jobs. This bounds per-job runtime and allows failed hardware
areas to be inspected independently. The three-release smoke lane schedules
24 jobs; for larger full-suite batches select at most 32 exact objects.
The USB group tests native transport; the separate native-ui group performs
editor ink/reopen checks. The old coordinate-only reference is not a USB test.
Each completed run produces an exact-object/group summary and a machine-
readable report artifact; failed, skipped, cancelled and missing jobs never
count as passes. Reports refer to the selected run attempt only.

## Native SSH and physical-tool parity

Original 3.29.1.0 stock Dropbear accepts an ephemeral authorized key over
loopback-only USB Ethernet, rejects a different key, and returns the verified
original editor digest. The listener and temporary credentials are confined
to a disposable snapshot. The separately dispatched Weft tablet native SSH
and UI integration workflow exercises the draft client and ARM helper against
the native guest; it does not claim physical tablet validation.

## Native Weft integration (experimental CI)

The separately dispatched **Weft live stock Paper Pro integration** workflow
builds the pinned Weft ARM receiver and real browser against a synthetic
private relay. The actual stock guest loads the binary/profile through the
isolated loopback service, keeps the production relay URL policy intact via a
Guest-local loopback TCP bridge over genuine native Wi-Fi, uses its original
Xochitl and system D-Bus, and
receives two browser edits. The test then disconnects native Wi-Fi, writes a
real pen stroke and requires convergence after reconnect. The disposable
snapshot runtime-masks original rm-sync while Weft owns its D-Bus name; it does
not modify any stock executable or contact reMarkable Cloud. This is an
experimental test case until the workflow passes; it is not proof of paired
reMarkable Cloud co-existence. It never uploads profiles, keys, binaries from
vendor firmware, or guest images.
