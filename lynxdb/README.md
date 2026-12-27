# LynxDB adapter

[LynxDB](https://github.com/lynxbase/lynxdb) is a pure-Go log and analytics
database with columnar storage, factorized word indexes, and PPL/SQL query
execution over HTTP (`POST /api/v1/query`).

```sh
./benchmark.sh --index      # build or copy the binary, load, run
./benchmark.sh              # query-only
```

See [BENCHMARK_LOG.md](BENCHMARK_LOG.md) for measured AWS `m6i.8xlarge` results
across `1b` (`71/71` ok, `20.23s` hot, `35.51 GiB`) and `10b` (`64/71` ok,
`206.53s` hot, `352.34 GiB`, overtaking ClickHouse's `63/71`) on `main`
`7791d8b5` and `v26.12.6.17-stable` alongside SereneDB, ClickHouse,
Elasticsearch, OpenSearch, Quickwit, and VictoriaLogs.

## Building LynxDB

`./install` copies `LX_BINARY` when set; otherwise it clones `LX_REF` and
builds it with Go 1.27 and `tools/dist/ldflags.sh` so `lynxdb version` embeds
the release tag and commit SHA (the `nsop` harness refuses binaries reporting
`dev`). For benchmark builds with hardware SIMD (`AVX-512` on `amd64`, `NEON`
on `arm64`):

```sh
CGO_ENABLED=0 GOEXPERIMENT=simd go build -trimpath \
    -ldflags "$(tools/dist/ldflags.sh)" -o lynxdb ./cmd/lynxdb
```

Host prerequisites: `curl`, `jq`, and `python3` (standard library only; `pyarrow`
is needed only for slicing the `1m` test file in `./test.sh`).

| Variable | Default | Meaning |
|---|---|---|
| `LX_HOST` | `0.0.0.0` | Listen address of the server (exposes `/metrics` for Prometheus) |
| `LX_PORT` | `3100` | Port of the server |
| `LX_DATA_DIR` | `./lynxdb-data` | Data directory |
| `LX_BIN` | `./lynxdb` | Binary that `./start` runs |
| `LX_LOAD_WORKERS` | CPUs | Ingest requests in flight |
| `LX_RESULT_LIMIT` | `50000` | Rows `./query` asks for; an answer that reaches it fails |

## Reference Hardware and OS Setup

Published LynxDB `1b` and `10b` runs execute on AWS `m6i.8xlarge` in `eu-north-1`:

- **CPU / RAM**: 32 vCPUs (`Intel Xeon Platinum 8375C @ 2.90GHz`, `amd64`, AVX-512), `123.78 GiB` (`132.91 GB`) RAM.
- **Storage**: EBS `gp3` (`750 GB` for `1b`, `1600 GB` for `10b`), `16000 IOPS`, `1000 MB/s` throughput, ext4 mounted on `/data`.
- **OS / Kernel**: Ubuntu 24.04.5 LTS (`7.0.0-1021-aws`), standard defaults with passwordless `drop_caches` (`root` or `sudo -n`) for cold attempts and open file descriptor limits raised (`ulimit -n 65536`).
- **Environment parity note**: Upstream SearchBench competitor runs execute on GCP `n2-standard-32` (32 vCPUs, 128 GiB RAM, `3 TB pd-ssd`). Both are recorded under `--env-name 32vcpu-128gb` in `nsop` with the host difference noted in `result.json`.

## Coverage: the log-search subset, 71 of 92

The adapter covers the 71 queries that filter, count, group, and list log lines
(including fuzzy queries `Q22-Q24` and `Q59`) plus all 9 trace semi-joins
(`Q84-Q92`). `queries.ppl` marks the remaining 21 queries as
`UNSUPPORTED: <reason>`; `./query` exits 3 on them and the driver records a null
latency:

| Queries | Why |
|---|---|
| 21 (`Q33-Q53`) | `top_k`: ordered by BM25 relevance |

Every supported query returns the exact rows of `reference/otel_logs_1m.json`
(see [Answers](#answers)). `Q09`, `Q13`, and the joins `Q84-Q92` use LynxDB's
native PPL syntax with matching semantics described below.

| Q | task | filter | freq | LynxDB | Note |
|---|---|---|---|---|---|
| Q01 | count | term | hi | in | |
| Q02 | count | term | lo | in | |
| Q03 | count | and | hi | in | |
| Q04 | count | and | hi | in | |
| Q05 | count | and | lo | in | |
| Q06 | count | or | hi | in | |
| Q07 | count | or | hi | in | |
| Q08 | count | or | mid | in | |
| Q09 | count | or,minmatch | hi | in | native `minimum_should_match` |
| Q10 | count | phrase | mid | in | |
| Q11 | count | phrase | mid | in | |
| Q12 | count | phrase | lo | in | |
| Q13 | count | phrase,proximity | hi | in | `match_phrase` slop 2, Lucene's rule; upstream engines differ |
| Q14 | count | phrase,or | hi | in | |
| Q15 | count | phrase,and | mid | in | |
| Q16 | count | regexp | hi | in | |
| Q17 | count | regexp | hi | in | |
| Q18 | count | regexp | mid | in | |
| Q19 | count | regexp | hi | in | |
| Q20 | count | prefix | mid | in | |
| Q21 | count | prefix | hi | in | |
| Q22 | count | fuzzy | mid | in | `match` `fuzziness=1` |
| Q23 | count | fuzzy | mid | in | `match` `fuzziness=2` |
| Q24 | count | fuzzy,prefix | mid | in | prefix + `match` `fuzziness=2` |
| Q25 | count | like | mid | in | |
| Q26 | count | like | hi | in | |
| Q27 | count | like | mid | in | |
| Q28 | count | and,negation | hi | in | |
| Q29 | count | or,negation | hi | in | |
| Q30 | count | term,window | hi | in | |
| Q31 | count | and,window | hi | in | |
| Q32 | count | or,window | mid | in | |
| Q33-Q53 | top_k | various | various | out | `top_k`: BM25 ranking (21 queries) |
| Q54 | group_by | or | hi | in | |
| Q55 | group_by | term | hi | in | |
| Q56 | group_by | and | hi | in | |
| Q57 | group_by | or | hi | in | |
| Q58 | group_by | regexp | hi | in | |
| Q59 | group_by | fuzzy | mid | in | `match` `fuzziness=1` |
| Q60 | group_by | or | hi | in | |
| Q61 | group_by | term | hi | in | |
| Q62 | group_by | and | hi | in | |
| Q63 | group_by | phrase | mid | in | |
| Q64 | group_by | or | hi | in | |
| Q65 | group_by | term | hi | in | |
| Q66 | group_by | and | hi | in | |
| Q67 | group_by | or | hi | in | |
| Q68 | recent | and,window | hi | in | |
| Q69 | recent | or,window | hi | in | |
| Q70 | recent | term,window | hi | in | |
| Q71 | recent | phrase,window | mid | in | |
| Q72 | recent | and,window | hi | in | |
| Q73 | recent | window | | in | |
| Q74 | recent | regexp,window | hi | in | |
| Q75 | recent | or,window | mid | in | |
| Q76 | recent | and,window | hi | in | |
| Q77 | recent | or,window | hi | in | |
| Q78 | recent | term,window | hi | in | |
| Q79 | recent | phrase,window | mid | in | |
| Q80 | recent | and,window | hi | in | |
| Q81 | recent | window | | in | |
| Q82 | recent | regexp,window | hi | in | |
| Q83 | recent | or,window | mid | in | |
| Q84-Q92 | join | term/or/phrase/regexp/and/prefix | hi/mid | in | `IN` subquery on `TraceId` + exact `dc(TraceId)` |

## Matching

LynxDB matches the reference semantics of `clickhouse/create.sql`
(`splitByNonAlpha` over `lower(Body)`), checked term by term on the `1m` slice:

- A token of `Body` is a maximal run of letters and digits, compared in
  lowercase; `_`, `.`, `-`, and every other character separate tokens.
  `Body=error` matches the token `error` in any case. On non-ASCII bytes,
  `splitByNonAlpha` keeps every non-ASCII byte inside a token whereas LynxDB
  keeps only letters and digits; on the `1m` slice none of the ~34,000
  non-ASCII rows places a non-ASCII delimiter adjacent to a workload term, so
  counts match identically.
- `Body="failed to place order"` matches adjacent tokens regardless of
  intervening punctuation.
- `Body=conn*`, `Body=*tion`, and `Body=*nnec*` match one token by prefix,
  suffix, or substring.
- `query_string(['Body'], '/charg.*/')` matches a regular expression against a
  whole token, anchored at both ends, case-insensitively.
- `NOT Body=cache` holds for every row lacking `cache`, including empty bodies.
- `ServiceName = 'cart'` in `where` compares the whole value (unlike search
  token matching, which would also match `valkey-cart`).
- `Q09` uses native `match(Body, '...', minimum_should_match=2)`.
- `Q13` uses `match_phrase(Body, 'failed order', slop=2)` under Lucene's rule
  (`q - p in {-1, 1, 2, 3}`), matching Elasticsearch, OpenSearch, Quickwit,
  CrateDB, and ParadeDB.
- `Q84-Q92` filter non-empty `TraceId` values against an `IN` subquery over the
  other service and count exact distinct trace IDs with `stats dc(TraceId)`.
- Time windows compare `_time` (from `Timestamp` at full nanosecond precision)
  in UTC with inclusive bounds. `recent` queries sort by `_time` descending.

## Load

`./load` streams each Parquet row group as an individual Parquet body to
`POST /api/v1/ingest` (`ingest.py`, copying column chunks directly behind a
single-row-group footer with no temp file on disk), keeping `LX_LOAD_WORKERS`
(default: CPU count) requests in flight. LynxDB decodes Parquet natively:
`SeverityNumber` and `TraceFlags` stay integers, attribute maps flatten to
dotted fields (`ResourceAttributes.service.name`), and `Timestamp` becomes
`_time`.

After all files ingest, `./load` requests `/api/v1/indexes/otel_logs/partitions`
to flush in-memory buffers to disk and verifies that
`source=otel_logs | stats count()` matches the exact row count of the Parquet
files. It does **not** call `POST /compact` or wait for background merges;
queries run on the index as the load leaves it.

## Settings

`lynxdb.yaml` overrides three server defaults:

- `retention: 0s`: keeps the 2025 corpus instead of applying the 7-day default TTL.
- `query.sync_timeout: 1h`: keeps long queries synchronous up to the client cap (`60s` in SearchBench).
- `query.result_cache_bytes: 0`: disables result and partial-aggregate caching so every hot attempt executes a genuine warm scan.

`index.json` sets `{"sort_key": ["ServiceName"]}`, matching ClickHouse's
`(ServiceName, Timestamp)` ordering.

`./start` binds `0.0.0.0:${LX_PORT}` and `./check` polls `GET /ready == 200`
(falling back to `/health` only on older binaries without `/ready`) so cold
attempts start only after all index footers finish opening.

## Reproduction

### 1. Local `1m` Correctness Gate

```sh
SEARCHBENCH_DATA_DIR=/data ./test.sh /path/to/lynxdb
```

`./test.sh` validates `queries.ppl`, runs `test_ingest.py`, executes
`nsop suite run --scale 1m`, checks the bundle with `nsop suite check`, and
verifies all 71 query answers against `reference/otel_logs_1m.json` via
`compare.py`:

```sh
python3 compare.py reference/otel_logs_1m.json \
    --results results/lynxdb_otel_logs_1m.results.log
```

### 2. Full `1b` and `10b` `nsop` Runs

The harness expects Parquet files in `$SEARCHBENCH_DATA_DIR/otel_logs_<scale>/`
(download via `../lib/download-otel-logs`; `1b` is `~41 GB`, `10b` is `~410 GB`).
Required free disk beyond the Parquet files: `71 GB` (`1b`), `701 GB` (`10b`).

```sh
# 1B scale
SEARCHBENCH_DATA_DIR=/data nsop suite run \
    --repo . --ref lynxdb-benchmarks \
    --suite searchbench --scale 1b \
    --env-name 32vcpu-128gb \
    --binary /path/to/lynxdb \
    --out /var/lib/bench/searchbench-1b

nsop suite check /var/lib/bench/searchbench-1b/result.json
nsop suite import /var/lib/bench/searchbench-1b \
    --data s3://lynxdb-nsop-runs --repo lynxbase/lynxdb --commit <lynxdb-sha>

# 10B scale
SEARCHBENCH_DATA_DIR=/data nsop suite run \
    --repo . --ref lynxdb-benchmarks \
    --suite searchbench --scale 10b \
    --env-name 32vcpu-128gb \
    --binary /path/to/lynxdb \
    --out /var/lib/bench/searchbench-10b

nsop suite check /var/lib/bench/searchbench-10b/result.json
nsop suite import /var/lib/bench/searchbench-10b \
    --data s3://lynxdb-nsop-runs --repo lynxbase/lynxdb --commit <lynxdb-sha>
```

For every query, `nsop-harness` stops `lynxdb`, writes `3` to
`/proc/sys/vm/drop_caches`, starts `lynxdb`, waits for `GET /ready == 200`,
runs 1 cold try, and immediately runs 2 hot tries (all capped at `60s` per
`lib/benchmark.sh`). `result.json` is rewritten after every query.

### 3. Importing Upstream Competitor Baselines

```sh
git clone https://github.com/serenedb/searchbench /tmp/searchbench-upstream
lynxdb/import/convert.py --declaration nsop.yaml --out /tmp/sb-import \
    /tmp/searchbench-upstream/*/results/*_otel_logs_1b.json \
    /tmp/searchbench-upstream/*/results/*_otel_logs_10b.json
```
