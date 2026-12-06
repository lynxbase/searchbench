SELECT SeverityText, count(*) AS cnt FROM otel_logs_idx WHERE ServiceName = 'frontend' AND Body @@ 'failed' GROUP BY SeverityText ORDER BY cnt DESC;
