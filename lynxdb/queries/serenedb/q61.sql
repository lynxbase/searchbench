SELECT date_trunc('minute', Timestamp::TIMESTAMP_NS) AS minute, count(*) AS cnt FROM otel_logs_idx WHERE Body @@ 'error' GROUP BY minute ORDER BY minute;
