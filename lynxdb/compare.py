#!/usr/bin/env python3
"""Check LynxDB's answers against the reference answers of otel_logs_1m.

The reference (reference/otel_logs_1m.json, written by reference/make.py) holds
what ClickHouse answers to clickhouse/queries.sql on the same rows:

  count, join  the number;
  group_by     every group with its count, whatever LIMIT the query has, so
               that groups tied at the cut-off of a LIMIT are not held against
               either side;
  recent       the number of rows the filter matches and, when the query
               orders by Timestamp, the rows of the first 100 by the
               nanosecond Timestamp and the rows tied with the 100th. A row
               is known by a digest of Timestamp, ServiceName, SeverityText
               and Body.

The answer is what ./query prints: a count as a number, other answers as one
JSON object per line.

  compare.py <reference.json> <qNN> <answer file>     prints match or mismatch
  compare.py <reference.json> --results <results.log> [--members <dir>]
                                                      checks a native run

--members takes the files of reference/make.py --members, to check that each
row of a recent query without ORDER BY matches its filter.

Exits 0 on match, 1 on mismatch.
"""
import calendar
import datetime
import hashlib
import json
import re
import sys
from collections import Counter

_TIME = re.compile(r"^(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?Z?$")


def time_ns(text):
    """Nanoseconds since the epoch of a UTC time written as ClickHouse or
    LynxDB write it: 2025-09-23 00:00:01.767706264, 2025-09-23T00:00:01.7677059Z."""
    m = _TIME.match(text)
    if not m:
        raise ValueError(f"not a time: {text!r}")
    secs = calendar.timegm(tuple(map(int, m.group(1).split("-") + m.group(2).split(":"))) + (0, 0, 0))
    return secs * 1_000_000_000 + int((m.group(3) or "0").ljust(9, "0"))


def norm_key(value):
    """A group key as text; a time as RFC 3339 in whole seconds, UTC."""
    if value is None:
        return ""
    if isinstance(value, str) and _TIME.match(value):
        ns = time_ns(value)
        if ns % 1_000_000_000 == 0:
            when = datetime.datetime.fromtimestamp(ns // 1_000_000_000, datetime.timezone.utc)
            return when.strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(value)


def row_id(ts_ns, service, severity, body):
    data = json.dumps([ts_ns, service, severity, body], ensure_ascii=False).encode()
    return hashlib.sha1(data).hexdigest()[:16]


def parse_answer(text):
    rows = []
    for line in text.splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def check(ref, rows):
    """(True, detail) when the answer rows match the reference entry."""
    task = ref["task"]
    if task in ("count", "join"):
        if len(rows) != 1 or not isinstance(rows[0], int):
            return False, f"expected one number, got {len(rows)} rows"
        return rows[0] == ref["count"], f"{rows[0]} vs {ref['count']}"

    if task == "group_by":
        keys = ref["keys"]
        groups = {tuple(g[:-1]): g[-1] for g in ref["groups"]}
        want = min(ref.get("limit") or len(groups), len(groups))
        got = []
        for r in rows:
            if not isinstance(r, dict) or "cnt" not in r:
                return False, f"row without cnt: {r!r}"
            got.append((tuple(norm_key(r.get(k)) for k in keys), r["cnt"]))
        if len(got) != want:
            return False, f"{len(got)} groups vs {want}"
        for k, c in got:
            if groups.get(k) != c:
                return False, f"group {k} has {c}, reference {groups.get(k)}"
        if len(set(k for k, _ in got)) != len(got):
            return False, "a group appears twice"
        top = sorted(groups.values(), reverse=True)[:want]
        if sorted((c for _, c in got), reverse=True) != top:
            return False, "not the groups with the largest counts"
        if ref.get("order") == "cnt desc" and [c for _, c in got] != sorted((c for _, c in got), reverse=True):
            return False, "not ordered by cnt descending"
        if ref.get("order") == "key asc" and [k for k, _ in got] != sorted(k for k, _ in got):
            return False, "not ordered by the key"
        ties = sum(1 for c in groups.values() if top and c == top[-1]) if ref.get("limit") else 0
        return True, f"{len(got)} groups" + (f", {ties} tied at the cut-off" if ties > 1 else "")

    if task == "recent":
        n = ref["matching"]
        want = min(100, n)
        if len(rows) != want:
            return False, f"{len(rows)} rows vs {want}"
        ids, times = [], []
        for r in rows:
            ts = time_ns(r["Timestamp"])
            times.append(ts)
            ids.append(row_id(ts, r.get("ServiceName", ""), r.get("SeverityText", ""), r.get("Body", "")))
        if "top" not in ref:
            members = ref.get("members")
            if members is not None:
                missing = [i for i in ids if i not in members]
                if missing:
                    return False, f"{len(missing)} rows do not match the filter"
                return True, f"{len(rows)} rows, each matches the filter"
            return True, f"{len(rows)} rows (of {n} matching)"
        if times != sorted(times, reverse=True):
            return False, "not ordered by Timestamp descending"
        # The corpus holds rows that are equal in all four fields, so rows
        # are counted, not collected in sets.
        got, top, tied = Counter(ids), Counter(ref["top"]), Counter(ref["tied"])
        if top - got:
            return False, f"{sum((top - got).values())} of the newest rows are missing"
        rest = got - top
        if rest - tied or sum(rest.values()) != want - sum(top.values()):
            return False, "rows past the newest 100"
        return True, f"{len(rows)} rows" + (f", {len(tied)} tied at the cut-off" if len(tied) > 1 else "")

    return False, f"unknown task {task}"


def results_log(path):
    """Answers of a native run's .results.log, by query number."""
    out, cur, buf, unsupported = {}, None, [], False
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"^===== Q(\d+) \(rows: ([^)]*)\) =====$", line.rstrip("\n"))
            if m:
                if cur is not None and not unsupported:
                    out[cur] = buf
                cur, buf, state, unsupported = int(m.group(1)), [], "query", False
                continue
            if cur is None:
                continue
            if line.rstrip("\n") == "----- result -----":
                state = "result"
                continue
            if state == "query" and line.startswith("UNSUPPORTED"):
                unsupported = True
            if state == "result":
                buf.append(line)
    if cur is not None and not unsupported:
        out[cur] = buf
    return {k: "".join(v) for k, v in out.items()}


def main(argv):
    with open(argv[1], encoding="utf-8") as f:
        reference = json.load(f)["queries"]
    if "--members" in argv:
        d = argv[argv.index("--members") + 1]
        for key, ref in reference.items():
            path = f"{d}/{key}.txt"
            if ref["task"] == "recent" and "top" not in ref:
                with open(path, encoding="utf-8") as f:
                    ref["members"] = set(f.read().split())
    if argv[2] == "--results":
        answers = results_log(argv[3])
        bad = skipped = 0
        for key in sorted(reference):
            text = answers.get(int(key[1:]))
            if text is None:
                print(f"{key} not answered: UNSUPPORTED or missing in the log")
                skipped += 1
                continue
            try:
                ok, detail = check(reference[key], parse_answer(text))
            except (ValueError, KeyError, TypeError) as e:
                ok, detail = False, f"unreadable answer: {e}"
            print(f"{key} {'match' if ok else 'mismatch'}: {detail}")
            bad += not ok
        print(f"{len(reference) - bad - skipped} of {len(reference) - skipped} answered queries match")
        return 1 if bad else 0
    with open(argv[3], encoding="utf-8") as f:
        text = f.read()
    try:
        ok, detail = check(reference[argv[2]], parse_answer(text))
    except (ValueError, KeyError, TypeError) as e:
        ok, detail = False, f"unreadable answer: {e}"
    print(f"{'match' if ok else 'mismatch'}: {detail}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
