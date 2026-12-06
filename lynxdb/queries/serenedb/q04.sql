SELECT count(*) FROM otel_logs_idx WHERE Body @@ ts_all(['failed', 'charge', 'card', 'cache']);
