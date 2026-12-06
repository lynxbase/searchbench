SELECT date_trunc('minute', Timestamp::TIMESTAMP_NS) AS minute, count(*) AS cnt FROM otel_logs_idx WHERE Body @@ ts_phrase('failed', 'to', 'place', 'order') GROUP BY minute ORDER BY minute;
