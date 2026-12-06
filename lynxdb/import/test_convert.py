#!/usr/bin/env python3
"""Tests of convert.py on files cut from published results (testdata/).

Run: python3 lynxdb/import/test_convert.py
When nsop is on PATH, every converted result is also checked with
`nsop suite check`.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import convert  # noqa: E402

DATA = os.path.join(HERE, "testdata")
UPSTREAM = os.path.join(DATA, "upstream")
DECLARATION = os.path.join(DATA, "nsop.yaml")
FILES = {
    "clickhouse-10b": "clickhouse/results/clickhouse_otel_logs_10b.json",
    "elasticsearch-esql-1b": "elastic/results/elasticsearch_esql_otel_logs_1b.json",
    "manticore-1b": "manticore/results/manticore_otel_logs_1b.json",
    "opensearch-1b": "opensearch/results/opensearch_otel_logs_1b.json",
    "victorialogs-1b": "victorialogs/results/victorialogs_otel_logs_1b.json",
}


class ConvertTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="searchbench-convert-")
        files = [os.path.join(UPSTREAM, f) for f in FILES.values()]
        rc = convert.main(["--declaration", DECLARATION, "--out", cls.out] + files)
        assert rc == 0, "convert failed"
        cls.results = {}
        for name in FILES:
            with open(os.path.join(cls.out, name, "result.json"), encoding="utf-8") as fh:
                cls.results[name] = json.load(fh)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out)

    def queries(self, name):
        return {q["key"]: q for q in self.results[name]["queries"]}

    def test_declaration(self):
        queries, scales = convert.read_declaration(DECLARATION, "searchbench")
        self.assertEqual(queries, ["q01", "q02", "q13", "q26", "q54", "q84", "q88"])
        self.assertEqual(scales, {"1m": 1000000, "1b": 1000000000, "10b": 10000000000})

    def test_original_is_the_published_file(self):
        for name, rel in FILES.items():
            with open(os.path.join(UPSTREAM, rel), "rb") as a, \
                    open(os.path.join(self.out, name, "original.json"), "rb") as b:
                self.assertEqual(a.read(), b.read(), name)
            self.assertEqual(sorted(os.listdir(os.path.join(self.out, name))),
                             ["original.json", "result.json"])

    def test_identity_scale_environment_source(self):
        r = self.results["clickhouse-10b"]
        self.assertEqual(r["repository"], "lynxbase/lynxdb")
        self.assertEqual(r["suite"], "searchbench")
        self.assertNotIn("revision", r)
        self.assertEqual(r["scale"], {"key": "10b", "rows": 10000000000})
        self.assertEqual(r["system"], {"key": "clickhouse", "name": "ClickHouse", "version": "26.8.2.7",
                                       "tags": ["C++", "column-oriented", "ClickHouse"]})
        self.assertEqual(r["date"], "2026-09-17")
        self.assertEqual(r["environment"], {
            "name": "32vcpu-128gb", "cores": 32, "memoryBytes": 137438953472, "arch": "amd64",
            "os": "linux", "osVersion": "Ubuntu 24.04.4 LTS", "note": "GCP n2-standard-32, 3 TB pd-ssd"})
        self.assertEqual(r["source"], {
            "kind": "import", "format": "nsop",
            "url": "https://github.com/serenedb/searchbench/blob/main/clickhouse/results/clickhouse_otel_logs_10b.json",
            "scripts": "https://github.com/serenedb/searchbench/tree/main/clickhouse",
            "license": "Apache-2.0", "original": "original.json"})
        self.assertEqual(r["load"], {"seconds": 4054.769})
        self.assertEqual(r["storage"], {"bytes": 1801826790194})
        self.assertEqual(r["status"], "ok")

    def test_two_dialects_are_two_systems(self):
        r = self.results["elasticsearch-esql-1b"]
        self.assertEqual((r["system"]["key"], r["system"]["name"]), ("elasticsearch-esql", "Elasticsearch (esql)"))
        # The esql run shares the index the dsl run built: its load record is
        # the engine's default one.
        self.assertEqual(r["load"], {"seconds": 11911.485})
        base = "elasticsearch_esql_otel_logs_1b"
        self.assertEqual(os.path.basename(convert.queries_file(os.path.join(UPSTREAM, "elastic"), base)), "queries.esql")

    def test_cold_and_hot(self):
        self.assertEqual(self.queries("clickhouse-10b")["q01"], {"key": "q01", "cold": [2.431], "hot": [0.268, 0.347]})

    def test_unsupported_row(self):
        q = self.queries("victorialogs-1b")["q13"]
        self.assertEqual(q["cold"] + q["hot"], [None, None, None])
        self.assertEqual(q["error"], "not supported by VictoriaLogs: match_phrase with slop: LogsQL has no proximity/slop operator")
        self.assertEqual(self.queries("clickhouse-10b")["q13"]["error"],
                         "not supported by ClickHouse: prox -- not expressible on ClickHouse text index")

    def test_capped_tries_are_failed_attempts(self):
        q = self.queries("clickhouse-10b")
        # [118.102, 60, 60]: the hot tries hit the 60 s cap.
        self.assertEqual(q["q26"], {"key": "q26", "cold": [118.102], "hot": [None, None]})
        # [180, 60, 60]: the cold try hit the 180 s cold cap, the others were not run.
        self.assertEqual(q["q88"]["cold"] + q["q88"]["hot"], [None, None, None])
        self.assertEqual(q["q88"]["error"], "timed out: every try hit the published run's cap (cold 180 s, hot 60 s)")
        # [60, 27.666, 28.63]: a capped cold try, then two hot times.
        self.assertEqual(self.queries("manticore-1b")["q54"], {"key": "q54", "cold": [None], "hot": [27.666, 28.63]})
        self.assertIn("cap", self.results["clickhouse-10b"]["notes"])
        self.assertNotIn("notes", self.results["victorialogs-1b"])

    def test_query_without_a_row(self):
        q = self.queries("opensearch-1b")
        self.assertEqual(q["q84"], {"key": "q84", "error": "the published result has no row for this query"})
        self.assertEqual(len(self.results["opensearch-1b"]["queries"]), 7)

    def test_undeclared_scale_and_existing_output_are_refused(self):
        out = tempfile.mkdtemp(prefix="searchbench-convert-")
        try:
            decl = os.path.join(out, "nsop.yaml")
            with open(DECLARATION, encoding="utf-8") as fh:
                text = fh.read().replace("      - key: 10b\n        rows: 1e10\n", "")
            with open(decl, "w", encoding="utf-8") as fh:
                fh.write(text)
            f = os.path.join(UPSTREAM, FILES["clickhouse-10b"])
            self.assertEqual(convert.main(["--declaration", decl, "--out", out, f]), 1)
            self.assertFalse(os.path.exists(os.path.join(out, "clickhouse-10b")))
            f = os.path.join(UPSTREAM, FILES["victorialogs-1b"])
            self.assertEqual(convert.main(["--declaration", decl, "--out", out, f]), 0)
            self.assertEqual(convert.main(["--declaration", decl, "--out", out, f]), 1)
        finally:
            shutil.rmtree(out)

    @unittest.skipIf(shutil.which("nsop") is None, "nsop is not on PATH")
    def test_nsop_suite_check(self):
        paths = [os.path.join(self.out, name, "result.json") for name in FILES]
        p = subprocess.run(["nsop", "suite", "check"] + paths, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
