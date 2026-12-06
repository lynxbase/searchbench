SELECT SeverityText, count() AS cnt FROM otel_logs WHERE ServiceName = 'frontend' AND hasToken(Body, 'failed') GROUP BY SeverityText ORDER BY cnt DESC;
