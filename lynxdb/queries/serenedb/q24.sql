SELECT count(*) FROM otel_logs_idx WHERE Body @@ ts_levenshtein('connection', 2) AND Body @@ ts_starts_with('conn');
