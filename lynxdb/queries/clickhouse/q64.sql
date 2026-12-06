SELECT toStartOfMinute(Timestamp) AS minute, count() AS cnt FROM otel_logs WHERE hasAnyTokens(Body, ['error', 'failed', 'charge']) GROUP BY minute ORDER BY minute;
