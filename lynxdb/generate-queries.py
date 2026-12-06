#!/usr/bin/env python3
"""Write the query texts of the nsop suite from the repository's query files.

  generate-queries.py        write lynxdb/queries/<system>/qNN.<ext>, the query
                        list of nsop.yaml and its dataset line
  generate-queries.py --check   change nothing; exit 1 when a file is not current

The suite holds the queries that lynxdb/queries.ppl answers (every line that
is not UNSUPPORTED), keyed qNN by the number of their tag line. For each
system the text of a query is the line under its tag in the system's file;
a system that marks a query UNSUPPORTED gets no file for it.
"""
import os
import re
import sys

LYNXDB = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(LYNXDB)
NSOP_YAML = os.path.join(ROOT, "nsop.yaml")
BEGIN = "    # BEGIN queries, written by lynxdb/generate-queries.py\n"
END = "    # END queries\n"

# system key -> (query file, extension)
SYSTEMS = {
    "lynxdb": ("lynxdb/queries.ppl", "ppl"),
    "clickhouse": ("clickhouse/queries.sql", "sql"),
    "serenedb": ("serenedb/queries.sql", "sql"),
    "victorialogs": ("victorialogs/queries.logsql", "logsql"),
}


def read(path):
    """{qNN: (tag, text)} of a query file; text None when UNSUPPORTED."""
    out, tag = {}, None
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            m = re.match(r"^--\s*Q(\d+)\s+(.*)$", line)
            if m:
                tag = (f"q{int(m.group(1)):02d}", m.group(2).strip())
                continue
            if tag is None or not line.strip() or line.startswith("--"):
                continue
            out[tag[0]] = (tag[1], None if line.startswith("UNSUPPORTED") else line)
            tag = None
    return out


def wanted():
    """{path: content} of every generated file."""
    own = read(SYSTEMS["lynxdb"][0])
    assert len(own) == 92, f"lynxdb/queries.ppl holds {len(own)} queries, not 92"
    keys = [k for k in sorted(own) if own[k][1] is not None]
    files = {}
    for system, (path, ext) in SYSTEMS.items():
        texts = read(path)
        for k in keys:
            text = texts.get(k, (None, None))[1]
            if text is not None:
                files[os.path.join(LYNXDB, "queries", system, f"{k}.{ext}")] = text + "\n"

    lines = []
    for k in keys:
        tag = own[k][0]
        kind = re.search(r"task=(\w+)", tag).group(1)
        title = tag.replace('"', "'")
        lines.append(f'      - {{ key: {k}, title: "{title}", kind: {kind} }}\n')
    with open(NSOP_YAML, encoding="utf-8") as f:
        yaml = f.read()
    # The site shows the dataset under the suite's title: it says the suite
    # is a subset.
    yaml, n = re.subn(r"(?m)^(    dataset: ).*$",
                      rf"\g<1>OpenTelemetry logs; log-search subset, {len(keys)} of {len(own)} queries", yaml)
    assert n == 1, "nsop.yaml: no dataset line"
    start, end = yaml.index(BEGIN) + len(BEGIN), yaml.index(END)
    files[NSOP_YAML] = yaml[:start] + "".join(lines) + yaml[end:]
    return files


def main(argv):
    check = "--check" in argv
    files = wanted()
    stale = []
    for path, content in files.items():
        try:
            with open(path, encoding="utf-8") as f:
                current = f.read()
        except FileNotFoundError:
            current = None
        if current != content:
            stale.append(path)
            if not check:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
    for system in SYSTEMS:
        d = os.path.join(LYNXDB, "queries", system)
        for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            path = os.path.join(d, name)
            if path not in files:
                stale.append(path)
                if not check:
                    os.remove(path)
    for path in stale:
        print(f"{'stale' if check else 'wrote'}: {os.path.relpath(path, ROOT)}")
    return 1 if check and stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
