SELECT count(*) FROM otel_logs_idx WHERE Body @@ (ts_phrase('failed') ## 2 ## 'order');
