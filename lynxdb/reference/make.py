#!/usr/bin/env python3
"""Write the reference answers of otel_logs_1m with ClickHouse.

  make.py <part_000.parquet of otel_logs_1m> [--members <dir>] > otel_logs_1m.json

Runs ../../clickhouse/create.sql and ../../clickhouse/queries.sql unchanged
in clickhouse local, on the rows of the slice, with the session in UTC (the
texts compare Timestamp with times written without a zone). Needs the
clickhouse binary on PATH (26.11 was used).

Changes made for the reference, none of which touches a predicate:
  - group_by: the LIMIT is dropped, to keep every group (compare.py takes the
    LIMIT from the query instead).
  - recent: the texts run without their LIMIT on a second table, otel_logs_ns,
    the same as create.sql but for Timestamp as DateTime64(9): the table of
    create.sql keeps whole seconds, and the whole slice falls in two of them,
    so its first 100 rows by Timestamp would be mostly ties.
  - Q13 (proximity) has no ClickHouse text (UNSUPPORTED upstream). Its
    reference is Lucene's match_phrase with slop 2, as the Elasticsearch,
    OpenSearch and Quickwit texts ask: 'failed' at token position p and
    'order' at q with q - p in {-1, 1, 2, 3}, over the tokens of
    splitByNonAlpha on lower(Body), as the other queries tokenize.
  - Queries without a ClickHouse text (top_k, fuzzy) get no reference.

--members writes, for each recent query without ORDER BY, the digests of all
rows its filter matches, one per line, to <dir>/qNN.txt; compare.py can then
check that every returned row matches. They are not committed (Q73 and Q81
match 416,919 rows).
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import compare  # noqa: E402

CH_DIR = os.path.join(HERE, "..", "..", "clickhouse")


def ch(db, sql, fmt=None):
    env = dict(os.environ, TZ="UTC")
    if fmt:
        sql = sql.rstrip().rstrip(";") + f" FORMAT {fmt}"
    r = subprocess.run(["clickhouse", "local", "--path", db, "--enable_full_text_index=1",
                        "--session_timezone=UTC", "--use_query_cache=0", "--multiquery", "--query", sql],
                       env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"clickhouse: {r.stderr.strip()[:2000]}\n{sql[:300]}")
    return r.stdout


def queries():
    """(qkey, tag line, text) of clickhouse/queries.sql."""
    out, tag = [], None
    with open(os.path.join(CH_DIR, "queries.sql"), encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            m = re.match(r"^-- Q(\d+) (.*)$", line)
            if m:
                tag = (f"q{int(m.group(1)):02d}", m.group(2))
                continue
            if tag and line.strip() and not line.startswith("--"):
                out.append((tag[0], tag[1], line))
                tag = None
    return out


def main(argv):
    slice_path = os.path.abspath(argv[1])
    members_dir = argv[argv.index("--members") + 1] if "--members" in argv else None
    with open(os.path.join(CH_DIR, "create.sql"), encoding="utf-8") as f:
        create = f.read()
    create_ns = create.replace("otel_logs", "otel_logs_ns")
    create_ns, n = re.subn(r"(`Timestamp`\s+)DateTime,", r"\1DateTime64(9),", create_ns)
    assert n == 1, "create.sql: Timestamp column not found"
    version = ch(tempfile.mkdtemp(), "SELECT version()").strip()

    with tempfile.TemporaryDirectory() as db:
        ch(db, create)
        ch(db, create_ns)
        for table in ("otel_logs", "otel_logs_ns"):
            ch(db, f"INSERT INTO {table} SELECT * EXCEPT (TimestampTime) FROM file('{slice_path}', Parquet)")
        rows = int(ch(db, "SELECT count() FROM otel_logs"))

        ref = {}
        for key, tag, sql in queries():
            task = re.search(r"task=(\w+)", tag).group(1)
            if sql.startswith("UNSUPPORTED"):
                if key == "q13":
                    ref[key] = {"task": "count", "count": int(ch(db, (
                        "WITH tokens(lower(Body), 'splitByNonAlpha') AS t, "
                        "arrayFilter(i -> t[i] = 'failed', arrayEnumerate(t)) AS pf, "
                        "arrayFilter(i -> t[i] = 'order', arrayEnumerate(t)) AS po "
                        "SELECT countIf(arrayExists(p -> arrayExists(q -> q - p IN (-1, 1, 2, 3), po), pf)) "
                        "FROM otel_logs")))}
                continue
            if task in ("count", "join"):
                ref[key] = {"task": task, "count": int(ch(db, sql))}
            elif task == "group_by":
                limit = re.search(r"\bLIMIT (\d+)\s*;?\s*$", sql)
                text = re.sub(r"\s*\bLIMIT \d+\s*;?\s*$", "", sql)
                res = json.loads(ch(db, text, "JSONCompact"))
                names = [c["name"] for c in res["meta"]]
                assert names[-1] == "cnt", names
                groups = [[compare.norm_key(v) for v in r[:-1]] + [int(r[-1])] for r in res["data"]]
                order = None
                if re.search(r"ORDER BY cnt DESC", sql):
                    order = "cnt desc"
                elif re.search(r"ORDER BY \w+\s*(LIMIT|;|$)", sql):
                    order = "key asc"
                ref[key] = {"task": task, "keys": names[:-1], "groups": groups,
                            "limit": int(limit.group(1)) if limit else None, "order": order}
            elif task == "recent":
                text = re.sub(r"\s*\bLIMIT \d+\s*;?\s*$", "", sql).replace("FROM otel_logs", "FROM otel_logs_ns")
                out = ch(db, text, "JSONEachRow")
                found = []
                for line in out.splitlines():
                    r = json.loads(line)
                    ts = compare.time_ns(r["Timestamp"])
                    found.append((ts, compare.row_id(ts, r["ServiceName"], r["SeverityText"], r["Body"])))
                entry = {"task": task, "matching": len(found)}
                if "ORDER BY Timestamp DESC" in sql:
                    found.sort(reverse=True)
                    if len(found) > 100:
                        cut = found[99][0]
                        entry["top"] = [i for ts, i in found if ts > cut]
                        entry["tied"] = [i for ts, i in found if ts == cut]
                    else:
                        entry["top"] = [i for _, i in found]
                        entry["tied"] = []
                elif members_dir:
                    os.makedirs(members_dir, exist_ok=True)
                    with open(os.path.join(members_dir, f"{key}.txt"), "w") as f:
                        f.write("".join(i + "\n" for _, i in found))
                ref[key] = entry

    json.dump({"dataset": "otel_logs_1m", "rows": rows,
               "source": f"ClickHouse {version}, clickhouse/create.sql and queries.sql; see reference/make.py",
               "queries": dict(sorted(ref.items()))}, sys.stdout, indent=1, sort_keys=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
