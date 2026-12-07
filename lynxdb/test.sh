#!/usr/bin/env bash
# One-command test of the nsop suite at 1m: runs the committed HEAD of this
# clone with nsop and checks the declaration, the result and every answer.
#
#   lynxdb/test.sh [<lynxdb binary>] [<result dir>]
#
# Without a binary it builds one with ./install (Go, network). It downloads
# the 1m slice (about 51 MB fetched from the corpus, 74 MB on disk) into
# $SEARCHBENCH_DATA_DIR/otel_logs_1m when it is not there; slicing needs a
# Python with pyarrow, given as SEARCHBENCH_PYTHON or set up in a venv under
# $SEARCHBENCH_DATA_DIR/.venv. Needs nsop, jq, curl and python3.
#
#   SEARCHBENCH_DATA_DIR  root of the datasets (default ~/searchbench-data)
#   LX_PORT               port of the LynxDB it starts (default 3100)
set -euo pipefail
cd "$(dirname "$0")"
here=$PWD
root=$(cd .. && pwd)

binary=${1:-${LX_BINARY:-}}
out=${2:-$(mktemp -d)/result}
: "${SEARCHBENCH_DATA_DIR:=${HOME}/searchbench-data}"
export SEARCHBENCH_DATA_DIR

for tool in nsop jq curl python3; do
    command -v "$tool" >/dev/null || { echo "missing prerequisite: $tool" >&2; exit 1; }
done

echo "==> query texts are current"
python3 generate-queries.py --check

echo "==> ingest.py progress wait"
python3 test_ingest.py

echo "==> nsop suite check"
nsop suite check --repo "$root"

if [[ ! -f "$SEARCHBENCH_DATA_DIR/otel_logs_1m/part_000.parquet" ]]; then
    echo "==> downloading otel_logs_1m"
    if [[ -z "${SEARCHBENCH_PYTHON:-}" ]]; then
        venv="$SEARCHBENCH_DATA_DIR/.venv"
        [[ -x "$venv/bin/python" ]] || { python3 -m venv "$venv" && "$venv/bin/pip" -q install pyarrow requests; }
        export SEARCHBENCH_PYTHON="$venv/bin/python"
    fi
    SEARCHBENCH_DATA_DIR="$SEARCHBENCH_DATA_DIR/otel_logs_1m" SEARCHBENCH_DATASET=otel_logs_1m \
        ../lib/download-otel-logs
fi

if [[ -z "$binary" ]]; then
    echo "==> building LynxDB"
    ./install
    binary="$here/lynxdb"
fi
binary=$(cd "$(dirname "$binary")" && pwd)/$(basename "$binary")

commit=$(git -C "$root" rev-parse HEAD)
branch=$(git -C "$root" rev-parse --abbrev-ref HEAD)
[[ -z "$(git -C "$root" status --porcelain --untracked-files=no -- nsop.yaml lynxdb)" ]] \
    || echo "note: uncommitted changes under lynxdb/ are not in the run; nsop runs commit ${commit:0:12}"

echo "==> nsop suite run at 1m, commit ${commit:0:12}, results in $out"
rc=0
nsop suite run --repo "$root" --ref "$commit" --branch "$branch" --suite searchbench --scale 1m \
    --binary "$binary" --out "$out" || rc=$?

echo "==> nsop suite check of the result"
nsop suite check --repo "$root" "$out/result.json"

echo "==> every declared query measured and its answer matching the reference"
python3 - "$root/nsop.yaml" "$out/result.json" <<'EOF'
import json, re, sys
declared = re.findall(r"^\s+- \{ key: (q\d+),", open(sys.argv[1]).read(), re.M)
result = json.load(open(sys.argv[2]))
got = {q["key"]: q for q in result.get("queries", [])}
bad = []
for k in declared:
    q = got.get(k)
    if q is None:
        bad.append(f"{k}: not in result.json")
    elif not any(t is not None for t in q.get("cold", []) + q.get("hot", [])):
        bad.append(f"{k}: no try succeeded: {q.get('error')}")
    elif q.get("answer", {}).get("check") != "match":
        bad.append(f"{k}: answer {q.get('answer')}")
print(f"status {result.get('status')}, load {result.get('load')}, storage {result.get('storage')}, "
      f"version {result.get('system', {}).get('version')}")
print(f"{len(declared) - len(bad)} of {len(declared)} declared queries measured with a matching answer")
for b in bad:
    print("  " + b)
sys.exit(1 if bad or result.get("status") != "ok" else 0)
EOF
echo "==> an answer cut at the result limit fails the try"
tmp=$(mktemp -d)
LX_BIN="$binary" LX_DATA_DIR="$tmp/data" ./start >/dev/null
trap 'LX_DATA_DIR="$tmp/data" ./stop; rm -rf "$tmp"' EXIT
python3 ingest.py --url "http://127.0.0.1:${LX_PORT:-3100}" --index otel_logs \
    "$SEARCHBENCH_DATA_DIR/otel_logs_1m/part_000.parquet" | tail -n 1
qrc=0
echo 'source=otel_logs | stats count() as cnt by TraceId' | ./query > /dev/null 2> "$tmp/err" || qrc=$?
grep -h "answer cut" "$tmp/err" || true
[[ $qrc -ne 0 ]] && grep -q "answer cut" "$tmp/err" || { echo "a cut answer was not refused" >&2; rc=1; }

exit "$rc"
