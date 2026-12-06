#!/usr/bin/env python3
"""Convert published SearchBench results into nsop result directories.

Input: result files of a checkout of github.com/serenedb/searchbench,
  <engine>/results/<name>_otel_logs_<scale>.json
and the suite declaration (nsop.yaml) whose queries and scales the results
join. Output: one directory per file, named <system key>-<scale>, holding
  result.json     the result in nsop's format (docs/suites.md, "result.json")
  original.json   the published file, byte for byte
ready for `nsop suite check <dir>/result.json` and `nsop suite import`.

MAPPING

* system.name is the file's `system` verbatim ("Elasticsearch (dsl)");
  system.key is that name lowercased with runs of other characters than
  letters and digits replaced by '-', as nsop's ClickBench importer derives
  it. Each published file is one system, so an engine with several query
  dialects or builds gives several systems.
* A row of `result` is one query: `query_tags[i].id` names it (Q01 for the
  first row: the numbering starts at 1), and it becomes the declared key
  qNN. Rows of queries the suite does not declare are left out; a declared
  query the file has no row for gets an error.
* `result[i] = [cold, hot, hot]` as lib/benchmark.sh records it: the first
  try runs after a restart with dropped caches. A null try is a try that
  failed; a row of nulls is a query the engine does not answer (its queries
  file says UNSUPPORTED, or it fails by design). A try that hit the driver's
  per-try cap is written as the cap itself, a JSON integer, where measured
  times carry decimals; such a try is a failed attempt here, not a time, so
  nsop scores the query with its penalty for a missing time. Any other
  integer, and any time at or above its cap, stops the conversion of the
  file (see CAPS).
* load_time and data_size come from the engine's load record
  (results/load/<dataset>[.<build>].json), which upstream treats as the
  source of truth, else from the result file.
* source.url and source.scripts link to the file and the engine's directory
  at the commit of the checkout the files are read from, which must have no
  local changes to them.
* The environment is the machine class all published results ran on (GCP
  n2-standard-32: 32 vCPUs, 128 GB, 3 TB pd-ssd), named 32vcpu-128gb with no
  machine type, so that nsop compares the systems with LynxDB's results
  recorded under the same name.

Usage:
  lynxdb/import/convert.py --declaration nsop.yaml --out DIR \\
      ~/searchbench/*/results/*_otel_logs_1b.json
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

GITHUB = "https://github.com/serenedb/searchbench"
LICENSE = "Apache-2.0"
ENVIRONMENT = {
    "name": "32vcpu-128gb",
    "cores": 32,
    "memoryBytes": 128 << 30,
    # n2 machine types are x86-64 only.
    "arch": "amd64",
    "note": "GCP n2-standard-32, 3 TB pd-ssd",
}
# The per-try caps of the published runs in seconds, (cold, hot). The driver,
# lib/benchmark.sh, writes a try it killed at the cap as the cap itself, a JSON
# integer, and pads the tries it then skips with the hot cap. Its defaults are
# SEARCHBENCH_QUERY_TIMEOUT=60 for every try and SEARCHBENCH_COLD_TIMEOUT
# equal to it. No published file records its caps, so the runs that used
# others are listed by file. None is a cap that is not known: then no try may
# be an integer, and no time is too long.
DEFAULT_CAPS = (60, 60)
CAPS = {
    # clickhouse/README.md: run with SEARCHBENCH_COLD_TIMEOUT=180.
    "clickhouse/results/clickhouse_otel_logs_10b.json": (180, 60),
    # Published (028870b) before the driver had a cold cap (814f5a1): its cold
    # tries take up to 116.4 s and none hit a cap, so the run's one cap was
    # higher or off.
    "serenedb/results/serenedb_otel_logs_10b.json": (None, None),
}
# Top-level fields of a result file that the conversion uses.
MAPPED = {"system", "version", "os", "date", "dataset", "tags", "load_time",
          "data_size", "result", "query_tags"}
TAG_RE = re.compile(r"^\s*--.*task=")
COMMENT_RE = re.compile(r"^\s*(--|#|//|$)")
QUERY_KEY_RE = re.compile(r"^q(\d{2})$")
DATASET_RE = re.compile(r"^otel_logs_(\w+)$")
NON_KEY_RE = re.compile(r"[^a-z0-9]+")


class Error(Exception):
    pass


# ---------------------------------------------------------------- nsop.yaml
#
# nsop.yaml is YAML; the standard library has no YAML reader. This reads the
# subset nsop's own examples use: block mappings and sequences, flow
# mappings and sequences of scalars, plain and quoted scalars, comments.
# Anything else raises rather than being misread.

def _strip_comment(line):
    quote = None
    for i, c in enumerate(line):
        if quote:
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
    return line


def _scalar(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        return s[1:-1]
    return s


def _flow(s):
    """A flow mapping or sequence of scalars: { key: 1m, rows: 1000000 }."""
    s = s.strip()
    open_, close = s[0], s[-1]
    if (open_, close) not in (("{", "}"), ("[", "]")):
        raise Error("unsupported YAML value: %s" % s)
    items, cur, quote = [], "", None
    for c in s[1:-1]:
        if quote:
            cur += c
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
            cur += c
        elif c in "{}[]":
            raise Error("nested flow collections are not supported: %s" % s)
        elif c == ",":
            items.append(cur)
            cur = ""
        else:
            cur += c
    if cur.strip():
        items.append(cur)
    if open_ == "[":
        return [_scalar(i) for i in items]
    out = {}
    for item in items:
        k, sep, v = item.partition(":")
        if not sep:
            raise Error("not a key: value pair in %s" % s)
        out[_scalar(k)] = _scalar(v)
    return out


def _value(s):
    s = s.strip()
    if s[:1] in "{[":
        return _flow(s)
    if s[:1] in "|>&*!":
        raise Error("unsupported YAML value: %s" % s)
    return _scalar(s)


def _split_key(text):
    """'key: value' -> (key, value) outside quotes, else None."""
    quote = None
    for i, c in enumerate(text):
        if quote:
            if c == quote:
                quote = None
        elif c in "'\"" and i == 0:
            quote = c
        elif c == ":" and (i + 1 == len(text) or text[i + 1] == " "):
            return _scalar(text[:i]), text[i + 1:].strip()
    return None


def _block(lines, i, indent):
    """Parse the block whose lines start at column `indent`; return (value, next i)."""
    if lines[i][1].startswith("- ") or lines[i][1] == "-":
        seq = []
        while i < len(lines) and lines[i][0] == indent and (lines[i][1].startswith("- ") or lines[i][1] == "-"):
            rest = lines[i][1][1:].strip()
            if not rest:
                if i + 1 < len(lines) and lines[i + 1][0] > indent:
                    value, i = _block(lines, i + 1, lines[i + 1][0])
                else:
                    value, i = None, i + 1
            elif rest[:1] not in "{['\"" and _split_key(rest):
                # "- key: value" opens a mapping at the column of key.
                col = indent + len(lines[i][1]) - len(rest)
                lines[i] = (col, rest)
                value, i = _block(lines, i, col)
            else:
                value, i = _value(rest), i + 1
            seq.append(value)
        return seq, i
    mapping = {}
    while i < len(lines) and lines[i][0] == indent and not lines[i][1].startswith("- "):
        kv = _split_key(lines[i][1])
        if kv is None:
            raise Error("expected key: value, got %r" % lines[i][1])
        key, rest = kv
        if key in mapping:
            raise Error("key %s written twice" % key)
        if rest:
            mapping[key], i = _value(rest), i + 1
        elif i + 1 < len(lines) and (lines[i + 1][0] > indent or
                                     (lines[i + 1][0] == indent and lines[i + 1][1].startswith("- "))):
            mapping[key], i = _block(lines, i + 1, lines[i + 1][0])
        else:
            mapping[key], i = None, i + 1
    return mapping, i


def parse_yaml(text):
    lines = []
    for raw in text.splitlines():
        if "\t" in raw[:len(raw) - len(raw.lstrip())]:
            raise Error("tab in indentation")
        line = _strip_comment(raw).rstrip()
        if line.strip() in ("", "---"):
            continue
        lines.append((len(line) - len(line.lstrip(" ")), line.strip()))
    if not lines:
        return {}
    value, i = _block(lines, 0, lines[0][0])
    if i != len(lines):
        raise Error("cannot read line %r" % lines[i][1])
    return value


def _rows(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise Error("rows %r is not a number" % v)
    if f != int(f) or f <= 0:
        raise Error("rows %r is not a positive whole number" % v)
    return int(f)


def read_declaration(path, suite_key):
    """The declared query keys and scales of suite `suite_key`."""
    with open(path, encoding="utf-8") as fh:
        doc = parse_yaml(fh.read())
    for s in doc.get("suites") or []:
        if s.get("key") != suite_key:
            continue
        queries = [q["key"] for q in s.get("queries") or []]
        if not queries:
            raise Error("%s: suite %s declares no queries" % (path, suite_key))
        for q in queries:
            if not QUERY_KEY_RE.match(q):
                raise Error("%s: query key %r is not qNN" % (path, q))
        scales = {sc["key"]: _rows(sc["rows"]) for sc in s.get("scales") or []}
        return queries, scales
    raise Error("%s declares no suite %s" % (path, suite_key))


# ------------------------------------------------------------ published files

def system_key(name):
    return NON_KEY_RE.sub("-", name.lower()).strip("-")


def variant_of(base, dataset):
    """The variant slug of a results file name: elasticsearch_dsl_otel_logs_1b -> dsl."""
    stem = base[:-len(dataset)].rstrip("_") if base.endswith(dataset) else base
    slug = stem.rsplit("_", 1)[-1]
    return "" if slug == stem else slug


def load_record(engine_dir, dataset, variant):
    """The engine's load record, as frontend/build_results picks it; None without one."""
    names = ([dataset + "." + variant + ".json"] if variant else []) + [dataset + ".json"]
    for name in names:
        path = os.path.join(engine_dir, "results", "load", name)
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                return path, json.load(fh)
    return None, None


def queries_file(engine_dir, base):
    """The queries file a results file ran, as frontend/build_results picks it."""
    files = sorted(f for f in os.listdir(engine_dir)
                   if f.startswith("queries.") and ".bak" not in f)
    for f in files:
        if "_" + f[len("queries."):] + "_" in base:
            return os.path.join(engine_dir, f)
    for f in ("queries.dsl", "queries.esql"):
        if f in files:
            return os.path.join(engine_dir, f)
    return os.path.join(engine_dir, files[0]) if len(files) == 1 else None


def unsupported_reasons(path):
    """{"Q13": "match_phrase with slop: ..."} for the UNSUPPORTED lines of a queries file."""
    reasons, tag = {}, None
    if path is None:
        return reasons
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if TAG_RE.match(line):
                m = re.search(r"Q[0-9]+", line)
                tag = m.group(0) if m else None
                continue
            if COMMENT_RE.match(line):
                continue
            if tag and line.strip().startswith("UNSUPPORTED"):
                reasons[tag] = line.strip()[len("UNSUPPORTED"):].lstrip(": ").strip()
            tag = None
    return reasons


def tries_of(qid, row, caps):
    """The attempts of a published row, a try at its cap failed (None), and the number of those."""
    if not isinstance(row, list) or not row:
        raise Error("%s: row %r is not a list of tries" % (qid, row))
    tries, capped = [], 0
    for i, v in enumerate(row):
        kind, cap = ("cold", caps[0]) if i == 0 else ("hot", caps[1])
        if v is None:
            tries.append(None)
        elif isinstance(v, bool) or not isinstance(v, (int, float)):
            raise Error("%s: %s try %r is not a time" % (qid, kind, v))
        elif isinstance(v, int):
            if v != cap:
                raise Error("%s: %s try %d is a whole number but not the run's %s cap (%s)"
                            % (qid, kind, v, kind, "not known" if cap is None else "%d s" % cap))
            tries.append(None)
            capped += 1
        elif cap is not None and v >= cap:
            raise Error("%s: %s try %r is at or above the run's %s cap of %d s" % (qid, kind, v, kind, cap))
        else:
            tries.append(v)
    return tries, capped


def convert_query(key, row, tries, system, reason):
    """One declared query from its published row ([cold, hot, hot]) and its attempts, or None."""
    q = {"key": key}
    if row is None:
        q["error"] = "the published result has no row for this query"
        return q
    q["cold"], q["hot"] = tries[:1], tries[1:]
    if any(v is not None for v in tries):
        return q
    if any(v is not None for v in row):
        caps = ["cold %s s" % row[0]] if row[0] is not None else []
        caps += ["hot %s s" % c for c in sorted({v for v in row[1:] if v is not None})]
        q["error"] = "timed out: every try hit the published run's cap (%s)" % ", ".join(caps)
    elif reason:
        q["error"] = "not supported by %s: %s" % (system, reason)
    else:
        q["error"] = "not supported by %s: no try succeeded in the published result" % system
    return q


def git(root, *args):
    p = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True)
    if p.returncode != 0:
        raise Error("git %s in %s: %s" % (" ".join(args), root, p.stderr.strip()))
    return p.stdout.strip()


def checkout_commit(root, paths):
    """The commit of the git checkout at root, whose files `paths` must be as committed."""
    if os.path.realpath(git(root, "rev-parse", "--show-toplevel")) != os.path.realpath(root):
        raise Error("%s is not the top directory of a git checkout" % root)
    changed = git(root, "status", "--porcelain", "--", *paths)
    if changed:
        raise Error("the checkout has local changes to the files read:\n%s" % changed)
    return git(root, "rev-parse", "HEAD")


def convert(path, root, queries, scales, repo, suite_key):
    """The result.json of published file `path` of a checkout at `root`."""
    with open(path, "rb") as fh:
        original = fh.read()
    try:
        d = json.loads(original)
    except ValueError as e:
        raise Error("not JSON: %s" % e)
    if not isinstance(d, dict) or not isinstance(d.get("result"), list):
        raise Error("not a SearchBench result file: no result list")
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(root)).replace(os.sep, "/")
    parts = rel.split("/")
    if len(parts) != 3 or parts[1] != "results":
        raise Error("not <engine>/results/<file> under %s" % root)
    engine_dir = os.path.join(root, parts[0])
    base = parts[2][:-len(".json")]

    name = d.get("system") or ""
    key = system_key(name)
    if not key:
        raise Error("the file names no system")
    m = DATASET_RE.match(d.get("dataset") or "")
    if not m:
        raise Error("dataset %r is not otel_logs_<scale>" % d.get("dataset"))
    scale = m.group(1)
    if scale not in scales:
        raise Error("scale %s is not declared (declared: %s)" % (scale, ", ".join(scales)))

    tags = d.get("query_tags") or []
    caps = CAPS.get(rel, DEFAULT_CAPS)
    by_id, tries_by_id, capped = {}, {}, {}
    for i, row in enumerate(d["result"]):
        qid = tags[i].get("id") if i < len(tags) and isinstance(tags[i], dict) else ""
        qid = qid or "Q%02d" % (i + 1)
        by_id[qid] = row
        tries_by_id[qid], capped[qid] = tries_of(qid, row, caps)
    qfile = queries_file(engine_dir, base)
    reasons = unsupported_reasons(qfile)
    load_path, record = load_record(engine_dir, d["dataset"], variant_of(base, d["dataset"]))
    commit = checkout_commit(root, [p for p in (path, qfile, load_path) if p])

    result = {
        "schema": 1,
        "repository": repo,
        "suite": suite_key,
        "scale": {"key": scale, "rows": scales[scale]},
        "system": {"key": key, "name": name},
    }
    if d.get("version"):
        result["system"]["version"] = d["version"]
    if d.get("tags"):
        result["system"]["tags"] = d["tags"]
    env = dict(ENVIRONMENT)
    if d.get("os"):
        env["osVersion"] = d["os"]
        if re.search(r"linux|ubuntu|debian|centos|fedora|red hat|rhel|rocky|alma", d["os"], re.I):
            env["os"] = "linux"
    result["environment"] = env
    result["date"] = d.get("date")
    result["status"] = "ok"
    result["source"] = {
        "kind": "import",
        "format": "nsop",
        "url": "%s/blob/%s/%s" % (GITHUB, commit, rel),
        "scripts": "%s/tree/%s/%s" % (GITHUB, commit, parts[0]),
        "license": LICENSE,
        "original": "original.json",
    }
    ignored = sorted(set(d) - MAPPED)
    if ignored:
        result["source"]["ignored"] = ignored

    load_time, data_size = d.get("load_time"), d.get("data_size")
    if record is not None:
        load_time = record.get("load_time", load_time)
        data_size = record.get("data_size", data_size)
    if load_time is not None:
        result["load"] = {"seconds": load_time}
    if data_size is not None:
        result["storage"] = {"bytes": data_size}
    notes = []
    if record is not None and (record.get("load_time"), record.get("data_size")) != (d.get("load_time"), d.get("data_size")):
        notes.append("Load time and data size from %s/blob/%s/%s, which differs from the result file."
                     % (GITHUB, commit, os.path.relpath(load_path, root).replace(os.sep, "/")))

    result["queries"] = [convert_query(k, by_id.get(k.upper()), tries_by_id.get(k.upper()), name,
                                       reasons.get(k.upper())) for k in queries]
    if any(capped.get(k.upper()) for k in queries):
        notes.append("Tries that hit the per-try cap of the published run are recorded as failed attempts.")
    if notes:
        result["notes"] = " ".join(notes)
    if not any(q.get("cold") and any(v is not None for v in q["cold"] + q["hot"]) for q in result["queries"]):
        result["status"] = "failed"
        result["failure"] = "no declared query has a time in the published result"
    return "%s-%s" % (key, scale), result, original, sum(capped.get(k.upper(), 0) for k in queries)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("files", nargs="+", metavar="FILE",
                    help="<engine>/results/<name>_otel_logs_<scale>.json of a checkout")
    ap.add_argument("--declaration", required=True, help="nsop.yaml with the suite")
    ap.add_argument("--out", required=True, help="directory for the result directories")
    ap.add_argument("--root", help="root of the checkout (default: three levels above each file)")
    ap.add_argument("--suite", default="searchbench", help="suite key (default %(default)s)")
    ap.add_argument("--repo", default="lynxbase/lynxdb",
                    help="repository whose suite the results join (default %(default)s)")
    args = ap.parse_args(argv)

    try:
        queries, scales = read_declaration(args.declaration, args.suite)
    except (Error, OSError, KeyError) as e:
        print("convert: %s" % e, file=sys.stderr)
        return 1
    failed = 0
    for path in args.files:
        root = args.root or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(path))))
        try:
            if path.endswith(".partial.json"):
                raise Error("an unfinished run's snapshot, not a published result")
            name, result, original, capped = convert(path, root, queries, scales, args.repo, args.suite)
            out = os.path.join(args.out, name)
            if os.path.exists(out):
                raise Error("%s exists" % out)
            os.makedirs(out)
            with open(os.path.join(out, "original.json"), "wb") as fh:
                fh.write(original)
            with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as fh:
                json.dump(result, fh, indent=2, ensure_ascii=False)
                fh.write("\n")
        except (Error, OSError) as e:
            print("convert: %s: %s" % (path, e), file=sys.stderr)
            failed += 1
            continue
        timed = sum(1 for q in result["queries"] if any(v is not None for v in q.get("cold", []) + q.get("hot", [])))
        print("%s: %s %s at %s, %d of %d declared queries with a time, %d tries at the cap" % (
            out, result["system"]["key"], result["system"].get("version", "(no version)"),
            result["scale"]["key"], timed, len(result["queries"]), capped))
    if failed:
        print("convert: %d of %d not converted" % (failed, len(args.files)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
