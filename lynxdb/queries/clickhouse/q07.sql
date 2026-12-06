SELECT count() FROM otel_logs WHERE hasAnyTokens(Body, ['connection', 'request', 'conversion', 'post']);
