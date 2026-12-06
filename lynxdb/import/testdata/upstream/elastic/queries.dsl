-- Q01 task=count filter=term freq=hi
{"query":{"match":{"Body":"error"}},"size":0,"track_total_hits":true}
-- Q02 task=count filter=term freq=lo
{"query":{"match":{"Body":"payment"}},"size":0,"track_total_hits":true}
-- Q13 task=count filter=phrase,proximity freq=hi (failed within 2 of order)
{"query":{"match_phrase":{"Body":{"query":"failed order","slop":2}}},"size":0,"track_total_hits":true}
-- Q26 task=count filter=like freq=hi (suffix wildcard %tion)
{"query":{"wildcard":{"Body":"*tion"}},"size":0,"track_total_hits":true}
-- Q54 task=group_by filter=or freq=hi (key=SeverityText, ordered)
{"query":{"match":{"Body":{"query":"error failed","operator":"or"}}},"size":0,"aggs":{"by_sev":{"terms":{"field":"SeverityText","size":100,"order":{"_count":"desc"}}}}}
-- Q84 task=join filter=term freq=hi (frontend 'failed' traces that also involve payment)
FROM otel_logs | WHERE ServiceName == "frontend" AND MATCH(Body, "failed") | LOOKUP JOIN trace_lookup ON TraceId | WHERE has_payment == true | STATS BY TraceId | STATS traces = COUNT(*)
-- Q88 task=join filter=and freq=hi (failed&order traces that also involve cart)
FROM otel_logs | WHERE MATCH(Body, "failed order", {"operator": "and"}) | LOOKUP JOIN trace_lookup ON TraceId | WHERE has_cart == true | STATS BY TraceId | STATS traces = COUNT(*)
