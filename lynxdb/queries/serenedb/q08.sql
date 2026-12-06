SELECT count(*) FROM otel_logs_idx WHERE Body @@ ts_any(['payment', 'exception', 'refused', 'send', 'confirmation', 'email', 'expected', 'deadline']);
