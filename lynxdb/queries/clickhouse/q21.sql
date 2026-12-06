SELECT count() FROM otel_logs WHERE position(lower(Body), 'charg') > 0 AND arrayExists(x -> startsWith(x, 'charg'), tokens(lower(Body), 'splitByNonAlpha'));
