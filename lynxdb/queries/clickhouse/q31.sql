SELECT count() FROM otel_logs WHERE ServiceName = 'frontend' AND hasToken(Body, 'failed') AND Timestamp BETWEEN '2025-09-23 00:00:00' AND '2025-09-23 06:00:00';
