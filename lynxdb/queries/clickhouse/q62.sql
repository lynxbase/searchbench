SELECT toStartOfMinute(Timestamp) AS minute, count() AS cnt FROM otel_logs WHERE hasAllTokens(Body, ['failed', 'order']) GROUP BY minute ORDER BY minute;
