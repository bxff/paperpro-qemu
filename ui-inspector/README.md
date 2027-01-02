# Native Qt UI inspection (experimental)

The stock QML tree supplies visible text, enabled state, roles and native
bounds; the action resolver uses ordinary touchscreen input. Screenshots remain
useful for visual assertions, not finding controls. No page-specific map.

In a synthetic Paper Pro or reMarkable 2 guest, the optional tested developer
profile uses a minimal matching ARM64 or ARMv7 helper to enable Qt's public debugger ABI and starts the stock
editor through the dynamic loader's `--preload` option. Do not export
`LD_PRELOAD`: it may break child processes. The profile must remain temporary
(`/run/systemd/system`), bind Qt debugger to **127.0.0.1 only**, and be removed
before ordinary operation. The Qt debug protocol itself is privileged; never
expose it on a network. The client accepts only a fixed read-only UI projection,
not arbitrary QML expressions, and rejects stale or disabled target IDs.

RM2 3.27.1.0 was qualified on a native Apple Silicon-hosted ARM guest.
Build the source-only helper with `./ui-inspector/build.sh armv7` (GNU armhf
binutils), then use `ci/native-ui-case.py --model remarkable-2`. The generic
native tree is independent of the panel scanout. For display evidence the
RM2 smoke observes actual active LCDIF drive counts and exact screenshot
hashes while guest and host time advance; it retains transitional frames
separately from stable frames. This is not optical hardware qualification.

For a future physically validated integration, use the existing `weft-tablet`
SSH alias and native touch helper. `weft_backend.py` is a pre-integration adapter
with unit tests, not a claim of physical validation. It needs an explicitly
enabled debugger on the tablet and an authenticated local-only SSH forward.
Developer Mode alone will not enable Qt debugging. Enabling Developer Mode on a
Paper Pro can erase it; don't turn it on automatically. The adapter does not
wake, restart or install anything on the physical tablet. Portrait 1620×2160
only until orientation calibration is independently verified.

For agent-friendly output, use `controller.py --local-port PORT snapshot --text --save snapshot.json`
(or `weft_backend.py --host HOST --local-port PORT snapshot --text --save snapshot.json`).
This lists the actual control IDs, visible labels, roles, enabled state and native
bounds without requiring an image per action. Use the saved JSON for a subsequent
click, which rechecks that the target is still present and unchanged. The
`find --label TEXT` command matches actual text, not a guessed icon meaning.
Private-use font glyphs are reported as icon hints, and unnamed controls remain
explicitly unnamed instead of receiving invented labels. Screenshots can be used
for those controls and visual assertions.

For reusable CI navigation, `ci/native-ui-case.py --actions path/to/actions.json ...`
executes a bounded list of exact native selectors. Available operations are
`wait`, `assert`, `snapshot`, `click`, `scroll`, and `screenshot`.
Each semantic step retains JSON and compact text evidence. A click or scroll
must resolve one enabled native control; ambiguous or absent targets fail.
See `ci/scenarios/native-quick-sheets-actions.json` for an example, with no
fixed UI coordinates or custom per-page implementation.

For interactive headless work, start the synthetic VM case with
`--interactive`. After the ready message, send one JSON object per stdin line:

```json
{"op":"snapshot"}
{"op":"find","selector":{"label":"Quick sheets","role":"control"}}
{"op":"screenshot"}
{"op":"quit"}
```

A click uses the exact numeric control ID and snapshot token returned by the
current snapshot; the controller rechecks live semantics before native touch.
The token is invalidated after every action, so take another snapshot before
the next one. This permits one long-lived guest and optional visual checking
of genuinely unnamed native controls without a fixed page map.

### Physical adapter parity (not yet hardware-qualified)

The same declarative and interactive protocols are available through the
existing `weft-tablet` CLI. After establishing the verified loopback SSH
forward, with an awake portrait Paper Pro and explicitly enabled native Qt
debug endpoint, use:

```sh
python3 ui-inspector/weft_backend.py --host VERIFIED_ALIAS --local-port PORT \
  actions --spec actions.json --artifacts new-run-directory
python3 ui-inspector/weft_backend.py --host VERIFIED_ALIAS --local-port PORT \
  interactive --artifacts new-interactive-directory
```

`scroll --snapshot snapshot.json --id ID --direction down` also works through
native `weft-tablet swipe`. Clicks and scrolls revalidate the live UI node;
input and screenshots refuse non-normal display state or non-portrait
orientation and use explicit native rotation 0. Optional screenshot evidence is
saved as PNG, and JSON/text snapshots use the same schema as the emulator.
The adapter never enables Developer Mode or changes the Qt profile by itself.
Physical SSH input, Qt debug lifecycle and coordinate calibration still require
hardware validation before claiming supported operation. The snapshots and
screenshots may contain private content; keep the artifacts locally.
