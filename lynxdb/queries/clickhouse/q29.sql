SELECT count() FROM otel_logs WHERE hasAnyTokens(Body, ['error', 'failed']) AND NOT hasToken(Body, 'charge');
