SELECT count() FROM otel_logs WHERE hasAllTokens(Body, ['failed', 'charge', 'card', 'cache']);
