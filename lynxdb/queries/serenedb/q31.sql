SELECT count(*) FROM otel_logs_idx WHERE ServiceName = 'frontend' AND Body @@ 'failed' AND Timestamp BETWEEN TIMESTAMP '2025-09-23 00:00:00' AND TIMESTAMP '2025-09-23 06:00:00';
