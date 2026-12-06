SELECT count(*) FROM otel_logs_idx WHERE Body @@ ts_phrase('failed', 'to', 'place', 'order') AND Body @@ 'charge';
