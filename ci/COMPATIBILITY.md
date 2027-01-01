# Private historical compatibility matrix

This is a separate local qualification lane, not a replacement for the normal
reviewed-commit fast checks or the hosted deployment/build provenance. It never
publishes vendor firmware, extracted Xochitl, VM disks or private evidence.

A private archive owner can plan all known release objects with:

    python3 ci/archive-compatibility-plan.py \
      --catalog /private/archive/metadata/catalog.json \
      --manifest /private/archive/manifest.json \
      --weft-sha <reviewed-weft-commit> \
      --emulator-sha <reviewed-emulator-commit> \
      --private-output /private/evidence/new-plan.json

Use repeated `--model-emulator-sha DEVICE=SHA` options for model-specific
emulator source trees. The plan refuses inconsistent identities, includes
every catalogued key even if missing, retains unresolved registry entries, and
only deduplicates aliases of the exact same model/version/original SHA256.
No archive contents are required by the planner.

Each unique row carries separate stock kernel, peripheral register, complete
stock boot, native UI, native transport, Weft installation and real two-way sync
gates. Pending or blocked is not passing. The i.MX93 direct-kernel work must not
be mistaken for complete stock editor boot. The original reMarkable 1 runner
and the ARMv7 native sync bridge still need qualification.

The established Paper Pro real-Weft browser test defaults to its current
3.29.1.0 firmware. A private runner may explicitly set
`PAPERPRO_TEST_FIRMWARE` to the exact imported firmware version for historical
qualification; a new version must pass actual stock identity, UI, transport,
installation and native/browser parity checks before receiving credit.
