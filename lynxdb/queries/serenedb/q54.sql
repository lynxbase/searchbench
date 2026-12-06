SELECT SeverityText, count(*) AS cnt FROM otel_logs_idx WHERE Body @@ ts_any(['error', 'failed']) GROUP BY SeverityText ORDER BY cnt DESC;
