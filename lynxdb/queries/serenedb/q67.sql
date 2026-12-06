SELECT SeverityText, ScopeName, count(*) AS cnt FROM otel_logs_idx WHERE Body @@ ts_any(['error', 'failed']) GROUP BY SeverityText, ScopeName ORDER BY cnt DESC LIMIT 20;
