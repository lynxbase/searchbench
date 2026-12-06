SELECT count() FROM otel_logs WHERE position(lower(Body), 'conn') > 0 AND arrayExists(x -> startsWith(x, 'conn'), tokens(lower(Body), 'splitByNonAlpha'));
