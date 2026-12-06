SELECT count(*) FROM otel_logs_idx WHERE Body @@ ts_phrase('post', 'to', 'email', 'service', 'expected', '200', 'got', '500');
