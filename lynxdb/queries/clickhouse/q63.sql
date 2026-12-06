SELECT toStartOfMinute(Timestamp) AS minute, count() AS cnt FROM otel_logs WHERE matchPhrase(Body, 'failed to place order') GROUP BY minute ORDER BY minute;
