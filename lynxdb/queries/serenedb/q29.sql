SELECT count(*) FROM otel_logs_idx WHERE Body @@ ts_any(['error', 'failed']) AND NOT Body @@ 'charge';
