SELECT ScopeName, count() AS cnt FROM otel_logs WHERE hasAnyTokens(Body, ['error', 'failed']) GROUP BY ScopeName ORDER BY cnt DESC LIMIT 20;
