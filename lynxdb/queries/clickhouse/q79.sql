SELECT Timestamp, ServiceName, SeverityText, Body FROM otel_logs WHERE matchPhrase(Body, 'failed to place order') AND Timestamp BETWEEN '2025-09-23 00:00:00' AND '2025-09-23 06:00:00' LIMIT 100;
