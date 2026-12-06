SELECT SeverityText, count() AS cnt FROM otel_logs WHERE hasAllTokens(Body, ['failed', 'order']) GROUP BY SeverityText;
