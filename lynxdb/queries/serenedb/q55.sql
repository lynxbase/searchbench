SELECT SeverityText, count(*) AS cnt FROM otel_logs_idx WHERE Body @@ 'charge' GROUP BY SeverityText ORDER BY cnt DESC;
