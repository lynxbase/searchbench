# Published results for nsop

`convert.py` turns the results that SearchBench publishes,
`<engine>/results/<engine>_otel_logs_<scale>.json` in
[serenedb/searchbench](https://github.com/serenedb/searchbench), into result
directories that `nsop suite import` stores next to LynxDB's own results. It
needs Python 3 and git.

```bash
git clone https://github.com/serenedb/searchbench /tmp/searchbench-upstream
lynxdb/import/convert.py --declaration nsop.yaml --out /tmp/searchbench-results \
    /tmp/searchbench-upstream/*/results/*_otel_logs_1b.json
nsop suite check /tmp/searchbench-results/*/result.json
nsop suite import --data <store> /tmp/searchbench-results/*
```

Each published file becomes `<system key>-<scale>/` with `result.json` and the
published file, unchanged, as `original.json`. The converter keeps only the
queries that the suite in `nsop.yaml` declares, under the same keys (row
`Q13` of a published file is query `q13`), and refuses a file whose scale the
suite does not declare.

How the published numbers are read:

| Published | nsop |
|---|---|
| `system` | `system.name`; `system.key` is the name lowercased with other characters than letters and digits replaced by `-`. Each file is one system: `Elasticsearch (dsl)` and `Elasticsearch (esql)` are two |
| `version`, `tags`, `date` | `system.version`, `system.tags`, `date` |
| `os` | `environment.osVersion`, and `environment.os` `linux` |
| `dataset` | `scale`, with the rows the suite declares |
| `load_time`, `data_size` | `load.seconds`, `storage.bytes`, from the engine's `results/load/` record when there is one |
| `result[i]`, named by `query_tags[i].id` | the query's attempts: the first try is `cold`, the others `hot` |
| a `null` try | a failed attempt; a row of `null` is a query the engine does not answer, with the reason from its queries file when it says `UNSUPPORTED` |
| a try at the driver's cap, which the driver writes as the cap itself, an integer | a failed attempt, not a time; a query whose tries all hit the cap is an error `timed out` |
| any other integer, or a time at or above its cap | no result: the file is not converted, and the message names the query and the try |
| no row for a declared query | an error |

The caps are the driver's defaults, 60 s for every try, except for the runs
listed in `CAPS` in `convert.py`: ClickHouse at 10b ran with a cold cap of 180 s,
and SereneDB at 10b with a cap that is not known. No published file records its
caps; a newly published run with other caps needs its line there.

Every result records the machine all published results ran on, as the
environment named `32vcpu-128gb` (32 cores, 128 GiB, linux/amd64, note "GCP
n2-standard-32, 3 TB pd-ssd"), the licence Apache-2.0, and links to the file and
to the engine's directory on GitHub at the commit of the checkout. The checkout
must be a git checkout without local changes to the files read.

Test, without network:

```bash
python3 lynxdb/import/test_convert.py
```

The files under `testdata/upstream/` are cut from published results: a few
rows of each, chosen for the cases above.
