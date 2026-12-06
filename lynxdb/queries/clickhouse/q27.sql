SELECT count() FROM otel_logs WHERE position(lower(Body), 'nnec') > 0 AND arrayExists(x -> position(x, 'nnec') > 0, tokens(lower(Body), 'splitByNonAlpha'));
