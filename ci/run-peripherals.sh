#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Local rootless development setup is optional; CI uses system dependencies.
if [ -d deps ] && [ -f env.sh ]; then . ./env.sh; fi
fixture=${1:-paperpro-scc-qtest}
for test in aw99703 max77932 max77963 ctn730 ctn730-fw fusb303b elants elants-iap wifi-probe wifi-control caam-hmac bt-boot panel-firmware snvs-hp-rtc gpc-wake mu-apbh hall dynamic-sensors; do
  python3 "test-$test.py" "$fixture"
done
python3 test-wifi-control.py "$fixture" --station
python3 test-wifi-control.py "$fixture" --ap
python3 test-gallery.py
python3 ci/run-case.py --scenario ci/scenarios/qmp-smoke.json --machine "$fixture" --artifacts ci-artifacts/qmp-smoke --timeout 60 --snapshot
