#!/bin/sh
set -eu
cd "$(dirname "$0")"
: "${AS:=aarch64-linux-gnu-as}" "${LD:=aarch64-linux-gnu-ld}"
"$AS" -o enable-qml.o enable-qml.S
"$LD" -shared -z max-page-size=4096 --strip-all -o enable-qml.so enable-qml.o
