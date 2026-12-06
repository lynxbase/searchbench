#!/usr/bin/env bash
# LynxDB entrypoint: PPL queries POSTed to /api/v1/query
set -e
cd "$(dirname "$0")"

export ENGINE_NAME="LynxDB"
export ENGINE_TAGS='["Go","LynxDB","PPL","REST","column-oriented"]'

export SEARCHBENCH_QUERIES=queries.ppl
exec ../lib/benchmark.sh "$@"
