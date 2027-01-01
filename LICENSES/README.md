# Component licensing (release candidate)

- The QEMU hardware-model changes in `peripheral-models.patch` are intended for the pinned QEMU fork and retain its per-file notices. The new hardware-model source files carry `GPL-2.0-or-later`; see `GPL-2.0.txt` and the upstream [QEMU source license](https://www.qemu.org/docs/master/about/license.html).
- The separate [eink-emulator wrapper](https://github.com/katadelos/eink-emulator) is fetched from its pinned upstream revision. The wrapper has no declared repository-level license at that revision. Do not infer its license from QEMU or redistribute the wrapper checkout. `cloud-lab-guest.patch` is a private development patch pending a redistribution review. It must not be included in a public release until this is resolved.
- Original harness and test code will receive an explicit open-source license at release. No third-party copyright or license is changed by this notice.
- Vendor firmware, Xochitl, bootloader binaries, radio/pen/NFC/panel images, guest disks and physical device credentials are not included. CI requests official vendor objects at runtime, checks exact identities, and publishes only test metadata/logs/synthetic captures. These images retain their original terms.

This is a record of the source inspection, not a legal determination or permission to redistribute third-party code.
