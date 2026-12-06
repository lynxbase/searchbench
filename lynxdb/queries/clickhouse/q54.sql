SELECT SeverityText, count() AS cnt FROM otel_logs WHERE hasAnyTokens(Body, ['error', 'failed']) GROUP BY SeverityText ORDER BY cnt DESC;
