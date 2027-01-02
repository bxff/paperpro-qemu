#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
set -eu
lab=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
src=${1:-"$lab/repo-imx93"}
pin=5bb418945620213d98c20046a7e411617741b0d8
case "$src" in /*) ;; *) src="$(pwd)/$src";; esac
test ! -e "$src"
git clone --filter=blob:none --no-checkout https://github.com/kylefoxaustin/qemu-imx93.git "$src"
git -C "$src" checkout --detach "$pin"
test "$(git -C "$src" rev-parse HEAD)" = "$pin"
git -C "$src" apply --check "$lab/imx93-move-pure-models.patch"
git -C "$src" apply "$lab/imx93-move-pure-models.patch"
git -C "$src" apply --check "$lab/imx93-elan-input.patch"
git -C "$src" apply "$lab/imx93-elan-input.patch"
git -C "$src" apply --check "$lab/imx93-usdhc1-dma-diagnostic.patch"
git -C "$src" apply "$lab/imx93-usdhc1-dma-diagnostic.patch"
git -C "$src" apply --check "$lab/imx93-usb-bound-observation.patch"
git -C "$src" apply "$lab/imx93-usb-bound-observation.patch"
git -C "$src" apply --check "$lab/imx93-edma-bus-errors.patch"
git -C "$src" apply "$lab/imx93-edma-bus-errors.patch"
git -C "$src" apply --check "$lab/imx93-lcdif-dma-errors.patch"
git -C "$src" apply "$lab/imx93-lcdif-dma-errors.patch"
git -C "$src" apply --check "$lab/imx93-move-frontlight.patch"
git -C "$src" apply "$lab/imx93-move-frontlight.patch"
git -C "$src" apply --check "$lab/imx93-lis2dw12.patch"
git -C "$src" apply "$lab/imx93-lis2dw12.patch"
git -C "$src" apply --check "$lab/imx93-lis2dw12-native-diagnostic.patch"
git -C "$src" apply "$lab/imx93-lis2dw12-native-diagnostic.patch"
mkdir "$src/build-lab"
(cd "$src/build-lab" && ../configure --target-list=aarch64-softmmu \
    --disable-docs --disable-werror --disable-slirp -Dqom_cast_debug=false -Db_lto=false && \
    ninja -j "${JOBS:-2}" qemu-system-aarch64)
