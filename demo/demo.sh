#!/usr/bin/env bash
# Reproduce the demo: a bike shop's bot team using kb, then the offload harness in mock mode.
# Needs: pip install -e .   (no network, no keys)
set -euo pipefail
WORK=${DEMO_WORK:-$(mktemp -d)}
mkdir -p "$WORK"
export KB_DIR="$WORK/kb-data"
run() { printf '$ %s\n' "$1"; eval "$1" || true; echo; }

run 'kb init'
run 'kb --agent chief add "Return policy" -t policy --owner chief -b "30 days with receipt. Store credit after 30 days."'
run 'kb --agent stock add "Reorder points" --json -t stock --owner stock -b '"'"'{"tube-700x35": 12, "chain-11s": 4}'"'"''
run 'kb --agent chief add "Delegation: review replies" -t approvals --owner owner -b "Inbox Triage may answer 4-5 star reviews with the approved template. Expires in 90 days."'
run 'kb --agent desk add "Supplier login" -b "password: hunter2hunter2"'
run 'kb --agent books edit return-policy -a "Sale items: store credit only."'
run 'kb search store credit'
run 'kb history return-policy'
run 'kb list'
run 'kb verify'
run 'kb --agent chief doctor'
run 'offload'
rm -rf "$WORK"
