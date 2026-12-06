SELECT SeverityText, count(*) AS cnt FROM otel_logs_idx WHERE Body @@ ts_all(['failed', 'order']) GROUP BY SeverityText;
