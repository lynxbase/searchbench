SELECT count(*) FROM otel_logs_idx WHERE Body @@ 'error' AND NOT Body @@ 'cache';
