SELECT count() FROM otel_logs WHERE hasAllTokens(Body, ['failed', 'send', 'order', 'confirmation', 'email', 'service', 'expected', 'post']);
