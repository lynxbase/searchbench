SELECT count() FROM otel_logs WHERE position(lower(Body), 'tion') > 0 AND arrayExists(x -> endsWith(x, 'tion'), tokens(lower(Body), 'splitByNonAlpha'));
