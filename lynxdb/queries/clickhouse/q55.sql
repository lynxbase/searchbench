SELECT SeverityText, count() AS cnt FROM otel_logs WHERE hasToken(Body, 'charge') GROUP BY SeverityText ORDER BY cnt DESC;
