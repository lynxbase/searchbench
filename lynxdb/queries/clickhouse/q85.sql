SELECT count(DISTINCT a.TraceId) FROM otel_logs a JOIN otel_logs b ON a.TraceId = b.TraceId WHERE a.TraceId != '' AND hasAnyTokens(a.Body, ['error', 'failed']) AND b.ServiceName = 'payment';
