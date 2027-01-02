#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
set -eu
src=$(CDPATH='' cd -- "$1" && pwd)
qemu="$src/build-lab/qemu-system-aarch64"
test -x "$qemu"
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
for test in "$src"/tests/unit/test-chipidea-*.c "$src"/tests/unit/test-imx93-trdc-*.c; do
    "${CC:-clang}" -std=c11 -DNDEBUG -Wall -Wextra -Werror -I"$src/include" "$test" -o "$scratch/test"
    "$scratch/test"
done
for test in firmware-matrix matrix-runner prepared-fixture stock-dt-profile usb-policy hosted-scratch swu-cpio usb-ready; do
    python3 "$src/tests/guest/test-imx93-$test.py"
done
for test in "$src"/tests/functional/aarch64/imx93_*_qtest.py; do
    python3 "$test" "$qemu"
done
