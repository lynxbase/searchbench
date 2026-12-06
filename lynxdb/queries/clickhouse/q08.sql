SELECT count() FROM otel_logs WHERE hasAnyTokens(Body, ['payment', 'exception', 'refused', 'send', 'confirmation', 'email', 'expected', 'deadline']);
