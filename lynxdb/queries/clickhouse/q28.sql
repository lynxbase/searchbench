SELECT count() FROM otel_logs WHERE hasToken(Body, 'error') AND NOT hasToken(Body, 'cache');
