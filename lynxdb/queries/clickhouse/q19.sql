SELECT count() FROM otel_logs WHERE position(lower(Body), 'che') > 0 AND arrayExists(x -> match(x, '^c.che$'), tokens(lower(Body), 'splitByNonAlpha'));
