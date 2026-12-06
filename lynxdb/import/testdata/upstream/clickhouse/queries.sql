-- Q01 task=count filter=term freq=hi
SELECT count() FROM otel_logs WHERE hasToken(Body, 'error');
-- Q02 task=count filter=term freq=lo
SELECT count() FROM otel_logs WHERE hasToken(Body, 'payment');
-- Q13 task=count filter=phrase,proximity freq=hi (failed within 2 of order)
UNSUPPORTED: prox -- not expressible on ClickHouse text index
-- Q26 task=count filter=like freq=hi (suffix wildcard %tion)
SELECT count() FROM otel_logs WHERE position(lower(Body), 'tion') > 0 AND arrayExists(x -> endsWith(x, 'tion'), tokens(lower(Body), 'splitByNonAlpha'));
-- Q54 task=group_by filter=or freq=hi (key=SeverityText, ordered)
SELECT SeverityText, count() AS cnt FROM otel_logs WHERE hasAnyTokens(Body, ['error', 'failed']) GROUP BY SeverityText ORDER BY cnt DESC;
-- Q84 task=join filter=term freq=hi (frontend 'failed' traces that also involve payment)
SELECT count(DISTINCT a.TraceId) FROM otel_logs a JOIN otel_logs b ON a.TraceId = b.TraceId WHERE a.TraceId != '' AND a.ServiceName = 'frontend' AND hasToken(a.Body, 'failed') AND b.ServiceName = 'payment';
-- Q88 task=join filter=and freq=hi (failed&order traces that also involve cart)
SELECT count(DISTINCT a.TraceId) FROM otel_logs a JOIN otel_logs b ON a.TraceId = b.TraceId WHERE a.TraceId != '' AND hasAllTokens(a.Body, ['failed', 'order']) AND b.ServiceName = 'cart';
