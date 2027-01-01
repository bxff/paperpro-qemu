# Weft QEMU dense clipboard benchmark

Pinned real browser and ARM receiver source: bxff/weft@397bd0004900847f7656fc4d646f463d8eda87a5. Reuses the existing stock Paper Pro 3.29.1.0 QEMU guest, Wi-Fi and isolated test relay. No production pairing credentials, physical tablet or Mac are involved.

Run the opt-in `.github/workflows/weft-perf.yml` workflow with a fresh build of the pinned ARM companion and browser. The exact pinned clipboard generator creates 748 paths for the initial page. The benchmark performs 16 genuine OS clipboard paste actions, with 22 deterministic pen paths each, at 748–1078 preexisting strokes, final 1100. This matches historical density, not the exact historical paste data (the earlier text and drawing sequence is not available on this cloud machine). Each update verifies that the previous strokes and all native record IDs, geometry, color, tool and thickness are unchanged/equal to the browser's exported page. Native page parity uses a bounded, gzip-compressed UART transfer (up to 8 MiB uncompressed); the guest and host SHA-256 must match. The previous nonce POST transfer failed before the first measured edit on CI, so it is removed. Page bytes stay in the test host memory, and transfer occurs after timing, not inside it.

Measurements are deliberately distinct:

- Browser event-to-requestStart/responseEnd using the same Performance API browser clock and exact successful append resource. Missing/ambiguous resources are null. requestStart–responseEnd includes transport and relay response, not pure server time. Also retain browser fetch queue, request-to-first-byte, response receive, transfer bytes, overlapping long tasks and any Server-Timing headers. Examination of the pinned controller, clipboard, paste, offline-session, sync storage and relay server/pack-store source found no per-edit browser/relay timing interface; only unrelated render debug logs and an offline resource observer. Detailed app-internal prepare/seal/local storage traces therefore require new explicit opt-in instrumentation, not invented metrics.
- Host-key dispatch to exact documentFinished **upper bound**. A real stock guest dbus-monitor streams through a line-flushed awk filter that matches only the exact synthetic page. It sends a tiny serial/timestamp event by emulated Wi-Fi to the bridge's existing loopback-only host HTTP collector. The Python host records monotonic arrival before validating the header and emits that timestamp to Playwright, so repeated UART health polling is absent from the measured interval. The incoming event is cross-checked against an independently parsed retained monitor log. Both host clocks are checked to agree within a bridge request bracket. The callback includes guest shell/BusyBox wget startup, Wi-Fi, monitor and host scheduling overhead. This gives a valid upper bound, never exact D-Bus emission latency or physical latency.
- ARM receiver /api/health --sync-timings count/totalUs deltas on the guest's own monotonic clock. Includes capture, replay, install, dbus, queue, exchange, deferred. These are aggregate and can overlap; background work may contribute. Do not add the stages, add guest and host durations, or compare guest duration to physical 25ms goal. Per-operation maxUs cannot be obtained from subtraction of global maxima and is deliberately excluded.
- Guest process CPU user/system ticks sampled through /proc/PID/stat, with CLK_TCK granularity reported. Includes any background CPU within the sampled interval, not event-exclusive; an unavailable or restarted process yields null.
- The guest's realtime D-Bus timestamps are only used to match/record signals, never combined with the host clock. D-Bus notification is not screen rendering. The stock editor ~265ms physical result is separately documented by the earlier experiment; it is not reproduced here.

Known limits: the successful run measures a software-emulated ARM guest and shared Ubuntu runner, not a physical tablet. Exact 25+25/50ms physical target remains unverified. Actual optimization comparisons need the same machine configuration, binary sha256, same fixture, repeated A/B runs with stock/editor state equivalent, stable environment and physical validation. The monitor's exact path representations are unit-tested for printable and hex arrays; if the firmware emits a different representation, fail the run until the parser is validated.

Host validation: parser/collector unit tests and the real ephemeral D-Bus smoke test passed in CI. Native guest stock wget is used for callbacks, with a positive HTTP probe before timing.

## First qualified run (January 1, 2027)

[Run 53102086004](https://github.com/bxff/paperpro-qemu/actions/runs/53102086004) completed all 16 measured pastes with one exact matching native `documentFinished` signal per paste and all 1,100 final native records verified. [Raw synthetic timings](../evidence/weft-dense-perf-3291-2027-01-01.json) preserve all measured observations. Median browser input to request start was 286.15 ms; input to response end was 297.9 ms; host input to matching signal HTTP observation was 2,997.47 ms (2,378.57–3,681.22 ms). Median independent guest aggregate stages were exchange (two calls) 991.68 ms, install 351.27 ms, replay 100.81 ms, capture 67.11 ms and D-Bus 1.01 ms. Guest CPU tick sampling was unavailable. These are software-emulation regression baselines only, not the physical 50 ms target; the stock editor painting is excluded. No new performance optimization is claimed by this run.

## Internal browser trace and branch selection (January 1)

[Diagnostic run 53105972141](https://github.com/bxff/paperpro-qemu/actions/runs/53105972141) instrumented a disposable checkout of the same public main revision, not the production source. All 16 dense paste checks and matching signals passed. The [trace records](../evidence/weft-browser-trace-main-3291-2027-01-01.json) show browser input to request start at 293.0 ms median, local journal commit at 194.6 ms median, tldraw insertion at 26.2 ms, placement plus frame/commit scheduling at 29.0 ms and projection plus paint order at 7.6 ms (independent per-stage medians, not summed). These are diagnostic readings on shared CI, not physical timing. The earlier uninstrumented main benchmark remains the baseline.

Do not redo main-only receiver optimizations: the stacked [Weft PR #665](https://github.com/bxff/weft/pull/665) includes signed binding updates, offline pen recovery and the earlier sync architecture work. Exact revision `014f9dd2b2c3904c689807c647c2d4b37adbab07` completed the identical 16 × 22-stroke fixture ([run 53107804507](https://github.com/bxff/paperpro-qemu/actions/runs/53107804507)). A deeper disposable browser trace is running on this same revision ([run 53109920028](https://github.com/bxff/paperpro-qemu/actions/runs/53109920028)); it reuses the SHA-verified ARM artifact, not the main receiver. The physical target remains 25 ms browser/transport/relay plus 25 ms tablet receiver median before D-Bus, excluding stock editor rendering.

## Native editor reload diagnostic

[Run 53107271724](https://github.com/bxff/paperpro-qemu/actions/runs/53107271724) on main passed exact native 44 → 94 → 95 records (94 preceding records preserved) over actual emulated Wi-Fi, including offline native pen and reconnection. The [file observation](../evidence/weft-stock-editor-observer-3291-2027-01-01.json) recorded one exact D-Bus notification and replacement of the page inode 362 → 365. A passive, pathname-filtered fanotify observer was bound to the actual xochitl MainPID. It recorded no editor open/read of the new inode during the live observation; after deliberate close/reopen the editor produced OPEN/ACCESS/CLOSE events on inode 365 (positive control). The live pixel difference was 638 whereas reopening changed 5913 pixels; neither count by itself proves delivery of the second paste. Thus reload of the live document is **not qualified**, and the evidence favors a missing reload/callback in the synthetic guest over a pure panel scanout issue; it does not prove a physical tablet defect or establish the reason. The follow-up on the exact optimized stack ([run 53110318802](https://github.com/bxff/paperpro-qemu/actions/runs/53110318802)) observes native editor D-Bus match registration and signal owner, without altering xochitl or fabricating a signal.

## Optimized stack qualified, same fixture

[Run 53107804507](https://github.com/bxff/paperpro-qemu/actions/runs/53107804507) successfully measured all 16 incremental dense pastes at exact revision `014f9dd2b2c3904c689807c647c2d4b37adbab07` and original 3.29.1.0 firmware. ARM binary SHA-256 `36f02de8c2cb465c441e1275e0c08bfbbb400d327fa2a0e5fa4e8bf711cde162`. [Raw optimized timings](../evidence/weft-dense-perf-665-3291-2027-01-01.json) record all observed intervals. Both revisions achieved 16/16 exact native record and matching-signal checks (1,100 final strokes each).

| Independent median (ms) | Main | Optimized #665 |
| --- | ---: | ---: |
| Browser input → request | 286.15 | 232.25 |
| Browser input → response | 297.90 | 242.15 |
| Host input → matching D-Bus observation upper bound | 2,997.47 | 1,080.16 |
| Guest exchange (2 calls) | 991.68 | 146.90 |
| Guest install | 351.27 | 39.61 |
| Guest replay | 100.81 | 4.37 |
| Guest capture | 67.11 | 69.54 |
| Guest D-Bus | 1.01 | 1.09 |

Host observation decreased 64% across the same fixture; all 16 optimized observations were lower than the corresponding main sample. The optimized range is 981.96–2365.14 ms; the first sample includes an exchange spike of 849.49 ms. Browser first-byte median was 10.95 ms vs 8.80 on main. This is **one run per revision on shared CI, not controlled hardware A/B**; only the workload and pin/config are equivalent. Host observation is an upper bound including monitor/guest Wi-Fi/callback. Guest aggregates can overlap and CPU ticks were unavailable. No physical 50 ms claim. The #665 stack already provides the large observed improvement; next isolate remaining browser journal storage, receiver exchange and capture. Keep the exact existing optimized revision as the starting point, not main.

## Optimized detailed browser trace and editor match evidence

The instrumented exact #665 [run 53109920028](https://github.com/bxff/paperpro-qemu/actions/runs/53109920028) verified all 16 native edits and exact D-Bus signals. [Trace data](../evidence/weft-browser-trace-665-3291-2027-01-01.json) show 199.8 ms median input to request, 935.29 ms median host observation upper bound, and 123.7 ms median local journal commit. Independent browser spans: tldraw insertion 16.3 ms; placement/frame 22.5 ms; page preparation to built batch 32.5 ms; native serialize span 15.05 ms; native reparse 6.75 ms; batch build completion through WASM `log.prepare` return 51.4 ms (including argument construction); seal return to IndexedDB completion 3.75 ms. The journal is primarily compute, not just waiting on IndexedDB. These are nested diagnostic spans; the lower overall measurement compared with the previous uninstrumented run is not a speedup claim. Further Rust/WASM tracing isolates reservation, native diff/replay, overlay reconciliation and record capture, body encoding/digest, packaging/compression and signing, on the unchanged exact #665 browser source. The receiver substage run 53111682397 builds an instrumented ARM binary separately.

[Optimized editor diagnostic run 53110318802](https://github.com/bxff/paperpro-qemu/actions/runs/53110318802) passed exact 44 → 94 → 95 records with the 94 prior records unchanged. The [relevant synthetic file and match-registration evidence](../evidence/weft-stock-editor-observer-665-3291-2027-01-01.json) shows original inode 354 replaced with 357. Actual xochitl MainPID 978's four bus connections registered 23 AddMatch/RemoveMatch operations during the captured window (positive control, busctl and monitor both successful), none naming `no.remarkable.sync` or `documentFinished`. The actual sender `:1.34` matched the current well-known service owner. No xochitl read of the new inode occurred prior to manual reopen, and live ROI changed zero pixels; on reopen xochitl opened/read/closed inode 357, with 59,838 changed ROI pixels. This supports a subscription/activation difference in the unpaired synthetic editor session. It does **not** prove stock software lacks a reload callback, and must not be asserted as a physical tablet defect. A real paired device can have different account/service state; verify against a real tablet when authorized. Do not fabricate account status, inject a synthetic D-Bus signal, or modify the stock editor just to make the metric pass.

## Optimized ARM receiver substage trace

[Run 53111682397](https://github.com/bxff/paperpro-qemu/actions/runs/53111682397) passed all 16 exact native record and signal checks, final 1,100 strokes. Instrumented ARM binary SHA-256 `c2e61896ef93d5ca69325d0088c6661f106cf56d31916bf778f9fa3730cf1ca3`, disposable source based on #665. [Raw timing observations](../evidence/weft-receiver-trace-665-3291-2027-01-01.json) preserve the nested counters. Browser input→request 231.10 ms, host key dispatch→matching callback 1,089.81 ms.

| Independent guest median (ms) | Time | Observations per paste |
| --- | ---: | ---: |
| Exchange | 158.76 | 2 |
| HTTP inventory | 60.69 | 2 |
| Inventory parse/validate | 0.54 | 2 |
| Receive page including journal | 82.98 | 1 |
| Verify/write incoming save | 17.17 | 1 |
| Journal warm projection | 64.20 | 1 |
| Disk commit | 35.60 | 3 |
| Confirm inventory | 0.44 | 2 |
| Local capture | 67.55 | 1 |
| Capture file inventory | 0.062 | 1 |
| Capture journal lock | 0 | 1 |
| Capture preparation | 1.62 | 1 |
| Capture journal | 66.22 | 1 |
| Native install | 40.12 | 1 |
| Replay (delivery path) | 4.71 | 1 |
| D-Bus | 1.21 | 1 |

First warm projection was 742.45 ms (real observed outlier). Warm projection and durable journal commit run in parallel in the existing branch, and capture journal includes more than the scanner. The counters are process aggregates and overlap; they are not an additive end-to-end duration or proof that disk writes can be removed. The direct optimization opportunity is avoiding repeated historical native page reconstruction/verification when the unchanged physical input is *already* certified by an exact prior proof, plus preserving the expensive current projection. No production changes or new speedup are claimed for diagnostics.

## Exact browser WASM preparation substages

[Run 53113137166](https://github.com/bxff/paperpro-qemu/actions/runs/53113137166), on the same original #665 ARM binary, passed all 16 exact native edit and D-Bus checks; final 1,100 strokes. [Raw fixed-label browser/WASM trace](../evidence/weft-wasm-trace-665-3291-2027-01-01.json). Browser input→request 159.25 ms, host signal observation 706.25 ms, neither a controlled performance improvement nor physical measurement. Same-clock median WASM prepare 34.30 ms, JS call to return 34.50 ms; native follow path 17.75 ms including 15.20 ms overlay reconciliation, with native read/diff/apply 2.50 ms. Capturing and diffing shape records costs 15.60 ms (old 7.25, new 7.55, diff/validate 0.90). Encoding/signing/packaging from completed record diff to end is 0.90 ms. In particular the decode/validate repeated encoded body costs 0.20 ms, not a material bottleneck. Reuse exact unchanged rows and native state, not removal of safety validation or crypto. The diagnostic does not change the production checkout and uses fixed labels with no user data.
