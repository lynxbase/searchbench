# LynxDB adapter

[LynxDB](https://github.com/lynxbase/lynxdb) 26.12.3.29, a Go log database with
columnar storage and token indexes, queried with PPL over HTTP
(`POST /api/v1/query`).

```
./benchmark.sh --index      # build or copy the binary, load, run
./benchmark.sh              # query-only
```

`./install` copies `LX_BINARY` when it is set; otherwise it clones the release
tag `LX_REF` (default `v26.12.3.29-stable`) and builds it as LynxDB's releases
are, `go build -trimpath -ldflags "$(tools/dist/ldflags.sh)" ./cmd/lynxdb`,
so that `lynxdb version` names the release. That needs Go 1.27. The scripts
also need `curl`, `jq` and `python3` (standard library only).

| Variable | Default | Meaning |
|---|---|---|
| `LX_PORT` | `3100` | Port of the server, on 127.0.0.1 |
| `LX_DATA_DIR` | `./lynxdb-data` | Data directory |
| `LX_BIN` | `./lynxdb` | Binary that `./start` runs |
| `LX_LOAD_WORKERS` | CPUs | Ingest requests in flight |
| `LX_RESULT_LIMIT` | `50000` | Rows `./query` asks for; an answer that reaches it fails |

## Coverage: the log-search subset, 67 of 92

The adapter covers the queries that filter, count, group and list log lines,
and the trace joins. `queries.ppl` writes the others as
`UNSUPPORTED: <reason>`, `./query` exits 3 on them and the driver records a
null latency:

| Queries | Why |
|---|---|
| 21 (Q33-Q53) | top_k: ordered by BM25 relevance, which LynxDB does not compute |
| 4 (Q22-Q24, Q59) | fuzzy filter: fuzzy matching is outside the log-search subset this adapter covers |

LynxDB has fuzzy matching (`match(Body, 'connection', fuzziness=1)`); adding
the four is a change to `queries.ppl` only.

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
| Q09 | count | or,minmatch | hi | in | native minimum_should_match |
| Q10 | count | phrase | mid | in |  |
| Q11 | count | phrase | mid | in |  |
| Q12 | count | phrase | lo | in |  |
| Q13 | count | phrase,proximity | hi | in | match_phrase slop 2, Lucene's rule; upstream engines differ |
| Q14 | count | phrase,or | hi | in |  |
| Q15 | count | phrase,and | mid | in |  |
| Q16 | count | regexp | hi | in |  |
| Q17 | count | regexp | hi | in |  |
| Q18 | count | regexp | mid | in |  |
| Q19 | count | regexp | hi | in |  |
| Q20 | count | prefix | mid | in |  |
| Q21 | count | prefix | hi | in |  |
| Q22 | count | fuzzy | mid | out | fuzzy: outside the subset |
| Q23 | count | fuzzy | mid | out | fuzzy: outside the subset |
| Q24 | count | fuzzy,prefix | mid | out | fuzzy: outside the subset |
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
| Q59 | group_by | fuzzy | mid | out | fuzzy: outside the subset |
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
| Q84 | join | term | hi | in | IN subquery on TraceId |
| Q85 | join | or | hi | in | IN subquery on TraceId |
| Q86 | join | phrase | mid | in | IN subquery on TraceId |
| Q87 | join | regexp | hi | in | IN subquery on TraceId |
| Q88 | join | and | hi | in | IN subquery on TraceId |
| Q89 | join | or | mid | in | IN subquery on TraceId |
| Q90 | join | and | hi | in | IN subquery on TraceId |
| Q91 | join | term | hi | in | IN subquery on TraceId |
| Q92 | join | prefix | hi | in | IN subquery on TraceId |

## Matching

LynxDB matches the reference semantics of `clickhouse/create.sql`
(`splitByNonAlpha` over `lower(Body)`), checked term by term on the slice:

- A token of `Body` is a maximal run of letters and digits, compared in
  lowercase; `_`, `.`, `-` and every other character separate tokens.
  `Body=error` matches the token `error` in any case, and so does
  `Body=ERROR`. They differ on characters outside ASCII: `splitByNonAlpha`
  keeps every such byte in a token, LynxDB only letters and digits, so `a⨯b`
  and `error…` are one token each for ClickHouse, while LynxDB reads `a` and
  `b`, and `error` (`5µs` is one token for both), and `Body=error` then matches a row that
  `hasToken(Body, 'error')` does not. About 34,000 of the 1m Bodies hold a
  character outside ASCII, none next to a term of the workload, so every query
  term counts the same rows in both. Beyond the slice this is not verified: a
  term with such a character next to it in the full corpus would count more
  rows in LynxDB. The terms that could be affected are all of the workload's:
  error, failed, order, charge, card, cache, payment, place, send, email,
  confirmation, connection, request, conversion, exception, service, expected,
  refused, deadline, post, got, to, 200, 500, and the prefixes, suffixes and
  substrings charg, conn, ord, tion and nnec.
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
  slop=2)`, Lucene's sloppy phrase as the Elasticsearch, OpenSearch,
  Quickwit, CrateDB and ParadeDB texts ask: with `failed` at position p and
  `order` at q, a row matches when q - p is -1, 1, 2 or 3. A table of 30 rows
  made for the purpose confirms that LynxDB applies this rule. Upstream's
  engines do not agree on this query: SereneDB's `failed ## 2 ## order`
  means exactly 2 tokens between, in order, which its documentation makes
  stricter; Postgres and TigerData `<2>` and Manticore `~3` are other rules.
  On the 1m slice the exact gap of 2, slop 2 and plain `failed` and `order`
  all count 62,029. ClickHouse and VictoriaLogs have
  no text for Q13; the reference count is computed from token positions in
  `reference/make.py`.
- Joins: each query counts the distinct non-empty TraceIds of the rows of
  its filter that also occur in a row of the other service: the filter
  keeps the rows whose TraceId is `IN` a subquery over the other service's
  rows (`fields TraceId`), and `stats dc(TraceId)` counts them exactly; the
  reference's `count(DISTINCT a.TraceId)` over a self-join is the same set.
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
100 MB, and needs no copy of the file on disk.

Every 30 s `ingest.py` prints the rows stored, the row groups, the rate
overall and over the last 30 s, and when the load should end at the overall
rate (here with `--progress 1`):

```
[ingest] progress: 1,500,000 of 8,000,000 rows stored (18.8%), 24 of 128 row groups, 2 s, 747,511 rows/s overall, 748,859 rows/s in the last 1 s, ends in about 9 s (at 17:18:06)
```

It does not retry. A request that fails, an answer other than 200, or a row
the server did not store stops the load with the server's message, and
`./load` exits 1. LynxDB has no back-pressure answer on ingest: it sends no
429 there, and 503 only while it shuts down, which stops the load like any
other failure.

The load then lists the partitions of `otel_logs`, which writes out what the
index still holds in memory, as the Elasticsearch adapter's `_flush` and
VictoriaLogs' `force_flush` do, and checks that the index holds as many rows
as the files. It does not compact or wait for merges: LynxDB merges in the
background, as most engines here do, and the queries run on the index as the
load leaves it (the CrateDB and Manticore adapters do not optimize either;
the ClickHouse adapter stops its merges). The driver then takes the size of
the data directory.

Measured on this laptop, with the harness restarting LynxDB before every
query:

| Input | Load | Size after the load | Largest during the run | At the end |
|---|---|---|---|---|
| 1m slice | 1.2 s | 29.2 MB, 9 parts | 73.5 MB (in the load) | 29.5 MB, 4 parts, merges done 3 s after the load |
| 8M rows (the slice 8 times) | 4.0 s | 264.0 MB, 128 parts | 372.5 MB (a merge of the whole partition) | 247.8 MB, 78 parts, the merge not done |

At 8M rows a merge was running and the index stayed at 78 parts through all
the queries: the harness restarts LynxDB about once a second there, which
stops the merge in progress. A manual compaction leaves 5 parts and
230.7 MB, and makes Q01 3.6 ms instead of 12.2 ms on this laptop.

## Settings

All of LynxDB's defaults, except:

- `retention: 0s` (`lynxdb.yaml`): the default 7d would drop the 2025 corpus.
- The index `otel_logs` is created with `sort_key: [ServiceName]`
  (`index.json`), as the ClickHouse table is ordered by
  `(ServiceName, Timestamp)`.
- The OTLP listener is off (`--otlp-http-listen ""`); it is not used.
- Each query asks for up to 50,000 rows (`limit`; `LX_RESULT_LIMIT`). The
  server's default, `query.default_result_limit`, is 1,000, and an answer cut
  there says only `has_more: true`. The workload returns at most 100 rows;
  `./query` fails a try whose answer says `has_more` or reaches the limit, so
  a cut answer is never timed.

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
1m, 1b (default) and 10b; `nsop-harness` is its harness and follows
[upstream's methodology](https://github.com/serenedb/searchbench#methodology)
and the caps of `lib/benchmark.sh`.

```
SEARCHBENCH_DATA_DIR=/data nsop suite run --repo <clone> --ref <commit> \
    --suite searchbench --scale 1b --binary <lynxdb> --out <dir>
```

The harness does not download. It reads `$SEARCHBENCH_DATA_DIR/otel_logs_<scale>/`
and exits 2, naming `../lib/download-otel-logs`, when the files are missing or
hold another number of rows, so download time is never part of
`load.seconds`. A file of 1b is about 41 GB, and 10b is ten of them; at 100
to 250 MB/s that is about 3 to 7 minutes a file (an estimate, not measured).

It also exits 2 when the free disk of the data directory is less than the
peak of the index, 70 bytes a row and 1 GiB (`LX_DISK_NEED` overrides it), on
top of the files, which are already on disk:

| Scale | Files | Free disk needed | Total |
|---|---|---|---|
| 1m | 74 MB | 1.1 GB | 1.2 GB |
| 1b | 41 GB | 71 GB | 112 GB |
| 10b | 410 GB | 701 GB | 1.11 TB |

The peak is measured at 8M rows only (see [Load](#load)); 1b and 10b are
extrapolated.

Without `--binary` the harness builds `LX_REF` with `./install`; it refuses a
binary that reports the version `dev`. For each query it restarts LynxDB,
drops the OS page cache, runs the cold try and then two hot tries, under the
caps of `lib/benchmark.sh` (`SEARCHBENCH_COLD_TIMEOUT`,
`SEARCHBENCH_QUERY_TIMEOUT`, 60 s each by default). It drops the cache by
writing `/proc/sys/vm/drop_caches` as root, with `sudo -n` otherwise, and with
`purge` on macOS; when it cannot, it says so in the log and in the result's
notes. Nothing prompts. At 1m it checks each answer against
`reference/otel_logs_1m.json`.

A try that hits its cap is a null attempt and the tries after it are not run,
as in the driver. A try that fails is a null attempt and the next try runs,
as in the driver; when it failed because the server is gone, the harness
says so in the query's error (an OOM kill when the kernel log shows one),
starts LynxDB again and goes on with the next try and the next queries. A
try after such a restart is not hot. An answer other than 200 fails the try
with the server's message.

With `NSOP_TIMEOUT` set, the harness logs its deadline and, before each
query, stops when less time is left than the caps of a query and 120 s; the
result is then partial with that reason. It writes `result.json` after each
query, so an interrupted run keeps what it measured.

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

checks that the query texts are current, that `ingest.py` prints a progress
line once per interval whichever worker ends first (`test_ingest.py`), and
that `nsop suite check` accepts the declaration, runs the committed HEAD of this clone with
`nsop suite run --scale 1m`, and checks the result with `nsop suite check`,
that every declared query was measured, and that every answer matches the
reference. It then checks that `./query` fails a try whose answer reaches the
result limit. Without a binary it builds one (Go and network). It downloads the
1m slice when it is missing: about 51 MB of byte ranges of
`part_000.parquet` of the corpus, sliced to 74 MB with pyarrow (from
`SEARCHBENCH_PYTHON`, else a venv it creates). It needs nsop, jq, curl and
python3, and takes about a minute after the download.
