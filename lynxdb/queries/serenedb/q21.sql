SELECT count(*) FROM otel_logs_idx WHERE Body @@ ts_starts_with('charg');
