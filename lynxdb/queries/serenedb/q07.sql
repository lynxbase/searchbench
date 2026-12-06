SELECT count(*) FROM otel_logs_idx WHERE Body @@ ts_any(['connection', 'request', 'conversion', 'post']);
