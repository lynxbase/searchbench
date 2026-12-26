SELECT ScopeName, count(*) AS cnt FROM otel_logs_idx WHERE Body @@ ts_levenshtein('connection', 1) GROUP BY ScopeName ORDER BY cnt DESC LIMIT 20;
