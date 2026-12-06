SELECT count() FROM otel_logs WHERE position(lower(Body), 'ord') > 0 AND arrayExists(x -> match(x, '^ord.*$'), tokens(lower(Body), 'splitByNonAlpha'));
