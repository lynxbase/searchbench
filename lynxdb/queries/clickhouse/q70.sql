SELECT Timestamp, ServiceName, SeverityText, Body FROM otel_logs WHERE hasToken(Body, 'error') AND Timestamp BETWEEN '2025-09-23 00:00:00' AND '2025-09-23 06:00:00' ORDER BY Timestamp DESC LIMIT 100;
