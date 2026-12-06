SELECT count(DISTINCT a.TraceId) FROM otel_logs a JOIN otel_logs b ON a.TraceId = b.TraceId WHERE a.TraceId != '' AND hasAllTokens(a.Body, ['charge', 'request']) AND b.ServiceName = 'frontend';
