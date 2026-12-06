SELECT count(*) FROM otel_logs_idx WHERE Body @@ ts_all(['failed', 'send', 'order', 'confirmation', 'email', 'service', 'expected', 'post']);
