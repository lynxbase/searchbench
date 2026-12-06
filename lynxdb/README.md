# LynxDB adapter

[LynxDB](https://github.com/lynxbase/lynxdb) 26.12.2.9, a Go log database with
columnar storage and token indexes, queried with PPL over HTTP
(`POST /api/v1/query`).

```
./benchmark.sh --index      # build or copy the binary, load, run
./benchmark.sh              # query-only
```

`./install` copies `LX_BINARY` when it is set; otherwise it clones the release
tag `LX_REF` (default `v26.12.2.9-stable`) and builds it as LynxDB's releases
are, `go build -trimpath -ldflags "$(tools/dist/ldflags.sh)" ./cmd/lynxdb`,
so that `lynxdb version` names the release. That needs Go 1.27. The scripts
also need `curl`, `jq` and `python3` (standard library only).

| Variable | Default | Meaning |
|---|---|---|
| `LX_PORT` | `3100` | Port of the server, on 127.0.0.1 |
| `LX_DATA_DIR` | `./lynxdb-data` | Data directory |
| `LX_BIN` | `./lynxdb` | Binary that `./start` runs |
| `LX_LOAD_WORKERS` | CPUs | Ingest requests in flight |

## Coverage: the log-search subset, 67 of 92

LynxDB answers the queries that filter, count, group and list log lines, and
the trace joins. It has no relevance ranking and no edit-distance matching, so
`queries.ppl` writes these as `UNSUPPORTED: <reason>`, `./query` exits 3 on
them and the driver records a null latency:

| Queries | Why |
|---|---|
| 21 (Q33-Q53) | top_k: ordered by BM25 relevance, which LynxDB does not compute |
| 4 (Q22-Q24, Q59) | fuzzy filter: edit distance, which LynxDB does not match |

Every query that runs returns the rows of the reference at `otel_logs_1m`
(see [Answers](#answers)). Q09, Q13 and the joins Q84-Q92 are written with
LynxDB's own forms of the predicate; their semantics are described below.

| Q | task | filter | freq | LynxDB | Note |
|---|---|---|---|---|---|
| Q01 | count | term | hi | in |  |
| Q02 | count | term | lo | in |  |
| Q03 | count | and | hi | in |  |
| Q04 | count | and | hi | in |  |
| Q05 | count | and | lo | in |  |
| Q06 | count | or | hi | in |  |
| Q07 | count | or | hi | in |  |
| Q08 | count | or | mid | in |  |
| Q09 | count | or,minmatch | hi | in | native minimum_should_match; lead to confirm |
| Q10 | count | phrase | mid | in |  |
| Q11 | count | phrase | mid | in |  |
| Q12 | count | phrase | lo | in |  |
| Q13 | count | phrase,proximity | hi | in | match_phrase slop 2 (Lucene); lead to confirm |
| Q14 | count | phrase,or | hi | in |  |
| Q15 | count | phrase,and | mid | in |  |
| Q16 | count | regexp | hi | in |  |
| Q17 | count | regexp | hi | in |  |
| Q18 | count | regexp | mid | in |  |
| Q19 | count | regexp | hi | in |  |
| Q20 | count | prefix | mid | in |  |
| Q21 | count | prefix | hi | in |  |
| Q22 | count | fuzzy | mid | out | fuzzy filter |
| Q23 | count | fuzzy | mid | out | fuzzy filter |
| Q24 | count | fuzzy,prefix | mid | out | fuzzy filter |
| Q25 | count | like | mid | in |  |
| Q26 | count | like | hi | in |  |
| Q27 | count | like | mid | in |  |
| Q28 | count | and,negation | hi | in |  |
| Q29 | count | or,negation | hi | in |  |
| Q30 | count | term,window | hi | in |  |
| Q31 | count | and,window | hi | in |  |
| Q32 | count | or,window | mid | in |  |
| Q33 | top_k | term | hi | out | top_k: BM25 ranking |
| Q34 | top_k | term | mid | out | top_k: BM25 ranking |
| Q35 | top_k | term | lo | out | top_k: BM25 ranking |
| Q36 | top_k | and | hi | out | top_k: BM25 ranking |
| Q37 | top_k | and | hi | out | top_k: BM25 ranking |
| Q38 | top_k | and | lo | out | top_k: BM25 ranking |
| Q39 | top_k | or | hi | out | top_k: BM25 ranking |
| Q40 | top_k | or | hi | out | top_k: BM25 ranking |
| Q41 | top_k | or | mid | out | top_k: BM25 ranking |
| Q42 | top_k | or,minmatch | hi | out | top_k: BM25 ranking |
| Q43 | top_k | phrase | mid | out | top_k: BM25 ranking |
| Q44 | top_k | phrase | mid | out | top_k: BM25 ranking |
| Q45 | top_k | phrase | lo | out | top_k: BM25 ranking |
| Q46 | top_k | regexp | mid | out | top_k: BM25 ranking |
| Q47 | top_k | prefix | hi | out | top_k: BM25 ranking |
| Q48 | top_k | fuzzy | mid | out | top_k: BM25 ranking |
| Q49 | top_k | fuzzy | mid | out | top_k: BM25 ranking |
| Q50 | top_k | like | mid | out | top_k: BM25 ranking |
| Q51 | top_k | phrase,or | hi | out | top_k: BM25 ranking |
| Q52 | top_k | and,negation | hi | out | top_k: BM25 ranking |
| Q53 | top_k | and,window | hi | out | top_k: BM25 ranking |
| Q54 | group_by | or | hi | in |  |
| Q55 | group_by | term | hi | in |  |
| Q56 | group_by | and | hi | in |  |
| Q57 | group_by | or | hi | in |  |
| Q58 | group_by | regexp | hi | in |  |
| Q59 | group_by | fuzzy | mid | out | fuzzy filter |
| Q60 | group_by | or | hi | in |  |
| Q61 | group_by | term | hi | in |  |
| Q62 | group_by | and | hi | in |  |
| Q63 | group_by | phrase | mid | in |  |
| Q64 | group_by | or | hi | in |  |
| Q65 | group_by | term | hi | in |  |
| Q66 | group_by | and | hi | in |  |
| Q67 | group_by | or | hi | in |  |
| Q68 | recent | and,window | hi | in |  |
| Q69 | recent | or,window | hi | in |  |
| Q70 | recent | term,window | hi | in |  |
| Q71 | recent | phrase,window | mid | in |  |
| Q72 | recent | and,window | hi | in |  |
| Q73 | recent | window |  | in |  |
| Q74 | recent | regexp,window | hi | in |  |
| Q75 | recent | or,window | mid | in |  |
| Q76 | recent | and,window | hi | in |  |
| Q77 | recent | or,window | hi | in |  |
| Q78 | recent | term,window | hi | in |  |
| Q79 | recent | phrase,window | mid | in |  |
| Q80 | recent | and,window | hi | in |  |
| Q81 | recent | window |  | in |  |
| Q82 | recent | regexp,window | hi | in |  |
| Q83 | recent | or,window | mid | in |  |
| Q84 | join | term | hi | in | semi join on TraceId; lead to confirm |
| Q85 | join | or | hi | in | semi join on TraceId; lead to confirm |
| Q86 | join | phrase | mid | in | semi join on TraceId; lead to confirm |
| Q87 | join | regexp | hi | in | semi join on TraceId; lead to confirm |
| Q88 | join | and | hi | in | semi join on TraceId; lead to confirm |
| Q89 | join | or | mid | in | semi join on TraceId; lead to confirm |
| Q90 | join | and | hi | in | semi join on TraceId; lead to confirm |
| Q91 | join | term | hi | in | semi join on TraceId; lead to confirm |
| Q92 | join | prefix | hi | in | semi join on TraceId; lead to confirm |

## Matching

LynxDB matches the reference semantics of `clickhouse/create.sql`
(`splitByNonAlpha` over `lower(Body)`), checked term by term on the slice:

- A token of `Body` is a maximal run of letters and digits, compared in
  lowercase; `_`, `.`, `-` and every other character separate tokens.
  `Body=error` matches the token `error` in any case, and so does
  `Body=ERROR`. They differ on characters outside ASCII: `splitByNonAlpha`
  keeps every such byte in a token, LynxDB only letters and digits, so `a⨯b`
  is one token for ClickHouse and two for LynxDB (`5µs` is one for both). About
  34,000 of the 1m Bodies hold `⨯` or `µ`; every query term counts the same
  rows in both.
- `Body="failed to place order"` is a phrase of adjacent tokens; punctuation
  between them does not count.
- `Body=conn*`, `Body=*tion` and `Body=*nnec*` match one token by prefix,
  suffix or substring, as the reference's `LIKE` over tokens.
- `query_string(['Body'], '/charg.*/')` matches a regular expression against a
  whole token, anchored at both ends, as `match(x, '^charg.*$')` over the
  tokens; it is case-insensitive, and the patterns of the workload are all
  lowercase.
- `NOT Body=cache` holds for every row whose Body lacks the token, empty
  Bodies included, as `NOT hasToken(Body, 'cache')`.
- `ServiceName = 'cart'` in `where` compares the whole value. The search form
  `ServiceName=cart` would match tokens and also select `valkey-cart`.
- Q09 (at least 2 of 4 terms) is `match(Body, '...', minimum_should_match=2)`,
  the predicate the reference writes as an OR of six ANDs.
- Q13 (`failed` within 2 of `order`) is `match_phrase(Body, 'failed order',
  slop=2)`, Lucene's sloppy phrase as the Elasticsearch, OpenSearch and
  Quickwit texts ask: with `failed` at position p and `order` at q, a row
  matches when q - p is -1, 1, 2 or 3. ClickHouse and VictoriaLogs have no
  text for Q13; the reference count is computed from token positions in
  `reference/make.py`.
- Joins: each query counts the distinct non-empty TraceIds of the rows of
  its filter that also occur in a row of the other service, with
  `join type=semi` on the TraceIds of both sides; the reference's
  `count(DISTINCT a.TraceId)` over a self-join is the same set.
- Time windows compare `_time`, which LynxDB takes from `Timestamp` at its
  full nanosecond precision, with both bounds inclusive and the times in UTC.
  The ClickHouse table keeps whole seconds; at 1m and 1b every row falls in
  both windows, and at 10b the window up to 00:30:00 differs by the rows of
  the second 00:30:00, which ClickHouse includes and LynxDB, SereneDB,
  Elasticsearch and VictoriaLogs leave out.
- Recent queries order by `_time` descending, at nanosecond precision.

## Load

`./load` sends each row group of the Parquet files as a Parquet body of its
own to `POST /api/v1/ingest` (`ingest.py`: the column chunks are copied as
they are, behind a footer for that row group alone), the files one after
another, a request per CPU in flight. LynxDB decodes the Parquet itself, so
the types of the corpus stay: `SeverityNumber` and `TraceFlags` are integers,
the attribute maps are flattened to fields such as
`ResourceAttributes.service.name`, and `Timestamp` becomes the time of each
event. A body is about 25 MB, below the default `ingest.max_body_size` of
100 MB, and needs no copy of the file on disk. `ingest.py` prints the rows
loaded and the rate every 30 s and fails on a row the server did not store.

The load then waits for `POST /api/v1/indexes/otel_logs/compact`, which merges
what the background merges would, and checks that the index holds as many
rows as the files.

## Settings

All of LynxDB's defaults, except:

- `retention: 0s` (`lynxdb.yaml`): the default 7d would drop the 2025 corpus.
- The index `otel_logs` is created with `sort_key: [ServiceName]`
  (`index.json`), as the ClickHouse table is ordered by
  `(ServiceName, Timestamp)`.
- The OTLP listener is off (`--otlp-http-listen ""`); it is not used.

`./query` hangs up after the driver's cap (`SEARCHBENCH_QUERY_TIMEOUT`, 60 s),
which cancels the query on the server, and exits 124, so the driver records
the cap also where it has no `timeout(1)`.

Between the tries of one query, without a restart, two things stay in
LynxDB's memory: the plan cache, keyed by the query text, and the cached
misses, the blocks a scan proved empty for a condition (they show as
`skipped_as_empty` in `meta.stats`). There is no result cache: every try
reads the data. A restart, before every cold try, clears both.

## nsop

`../nsop.yaml` declares the subset as the suite `searchbench` with the scales
1m, 1b (default) and 10b; `nsop-harness` is its harness. It reads the data
from `$SEARCHBENCH_DATA_DIR/otel_logs_<scale>/` (fetch it with
`../lib/download-otel-logs`) and exits 2 when the files are not there:

```
SEARCHBENCH_DATA_DIR=/data nsop suite run --repo <clone> --ref <commit> \
    --suite searchbench --scale 1b --binary <lynxdb> --out <dir>
```

Without `--binary` the harness builds `LX_REF` with `./install`; it refuses a
binary that reports the version `dev`. For each query it restarts LynxDB,
drops the OS page cache (as root or with passwordless sudo; otherwise it says
so in the log and in the result's notes), runs the cold try and then two hot
tries, under the caps of `lib/benchmark.sh` (`SEARCHBENCH_COLD_TIMEOUT`,
`SEARCHBENCH_QUERY_TIMEOUT`, 60 s each by default). A try that hits its cap is
a null attempt and the tries after it are not run, as in the driver. At 1m it
checks each answer against `reference/otel_logs_1m.json`.

The query texts under `queries/` and the query list of `../nsop.yaml` are
written by `generate-queries.py` from `queries.ppl` and from the
`queries.sql` and `queries.logsql` files of ClickHouse, SereneDB and
VictoriaLogs.

## Answers

`reference/make.py` runs `../clickhouse/create.sql` and `queries.sql` in
`clickhouse local` on the 1m slice and writes `reference/otel_logs_1m.json`:
the counts, every group of the group_by queries, and for the recent queries
the rows that match and the newest 100 of them. `compare.py` checks answers
against it: counts exactly, groups with their counts (groups tied at a
`LIMIT` either way), and rows of recent queries by a digest of their four
fields, rows tied at the 100th either way.

```
python3 compare.py reference/otel_logs_1m.json --results results/lynxdb_otel_logs_1m.results.log
```

## Test

```
SEARCHBENCH_DATA_DIR=/data ./test.sh [<lynxdb binary>]
```

checks that the query texts are current and that `nsop suite check` accepts
the declaration, runs the committed HEAD of this clone with
`nsop suite run --scale 1m`, and checks the result with `nsop suite check`,
that every declared query was measured, and that every answer matches the
reference. Without a binary it builds one (Go and network). It downloads the
1m slice when it is missing: about 51 MB of byte ranges of
`part_000.parquet` of the corpus, sliced to 74 MB with pyarrow (from
`SEARCHBENCH_PYTHON`, else a venv it creates). It needs nsop, jq, curl and
python3, and takes about a minute after the download.
