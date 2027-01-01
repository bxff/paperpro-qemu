#!/bin/sh
# Reuse the identical patched QEMU binaries from our own exact CI cache.
# Clone and apply the pinned source first; never rely on a cache without a
# matching executable manifest and an actual machine capability check.
set -eu
cd "$(dirname "$0")/../repo"
build=qemu/build
verify() {
    test -r "$build/paperpro-runtime.sha256" || return 1
    (cd "$build" && sha256sum -c paperpro-runtime.sha256) || return 1
    test -x "$build/qemu-system-aarch64" && test -x "$build/qemu-img" || return 1
    "$build/qemu-system-aarch64" -machine help | grep -q '^imx8mm-remarkable-paper-pro ' || return 1
    "$build/qemu-img" --version | grep -q '^qemu-img version ' || return 1
}
if verify; then
    echo 'Reusing verified patched QEMU runtime from exact build cache.'
elif [ "${1:-}" = --verify-only ]; then
    echo 'No usable cached QEMU runtime.' >&2
    exit 1
else
    ./eink build
    (cd "$build" && sha256sum qemu-system-aarch64 qemu-img) > "$build/paperpro-runtime.sha256"
    verify
fi
