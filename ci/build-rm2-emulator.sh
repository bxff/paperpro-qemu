#!/bin/sh
# Source-built QEMU runtime cache only. Never cache vendor firmware or images.
set -eu
cd "$(dirname "$0")/../repo/qemu"
verify() {
    test -r build/rm2-runtime.sha256 &&
    (cd build && sha256sum -c rm2-runtime.sha256) &&
    test -x build/qemu-system-arm && test -x build/qemu-img &&
    build/qemu-system-arm -machine help | grep -q '^imx7d-remarkable2 ' &&
    build/qemu-img --version | grep -q '^qemu-img version '
}
if verify; then
    echo "Exact RM2 QEMU runtime cache verified"
else
    test "${1:-}" != "--verify-only"
    if ! test -f build/build.ninja; then
        ./configure --target-list=arm-softmmu --disable-docs --disable-werror \
          --enable-slirp --disable-pvg -Dforce_fallback_for=slirp \
          -Dqom_cast_debug=false -Db_lto=true
    fi
    ninja -C build qemu-system-arm qemu-img
    (cd build && sha256sum qemu-system-arm qemu-img) > build/rm2-runtime.sha256
    verify
fi
