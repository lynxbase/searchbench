SELECT count(DISTINCT a.TraceId) FROM otel_logs a JOIN otel_logs b ON a.TraceId = b.TraceId WHERE a.TraceId != '' AND matchPhrase(a.Body, 'failed to place order') AND b.ServiceName = 'payment';
