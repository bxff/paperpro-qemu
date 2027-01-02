#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "${1:-aarch64}" in
aarch64)
    : "${AS:=aarch64-linux-gnu-as}" "${LD:=aarch64-linux-gnu-ld}"
    name=enable-qml
    ;;
armv7)
    : "${AS:=arm-linux-gnueabihf-as}" "${LD:=arm-linux-gnueabihf-ld}"
    name=enable-qml-armv7
    ;;
*) echo 'expected aarch64 or armv7' >&2; exit 2;;
esac
"$AS" -o "$name.o" "$name.S"
"$LD" -shared -z max-page-size=4096 --strip-all -o "$name.so" "$name.o"
