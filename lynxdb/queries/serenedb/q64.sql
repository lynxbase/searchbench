SELECT date_trunc('minute', Timestamp::TIMESTAMP_NS) AS minute, count(*) AS cnt FROM otel_logs_idx WHERE Body @@ ts_any(['error', 'failed', 'charge']) GROUP BY minute ORDER BY minute;
