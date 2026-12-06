SELECT Timestamp, ServiceName, SeverityText, Body FROM otel_logs_idx WHERE ServiceName = 'cart' AND Timestamp BETWEEN TIMESTAMP '2025-09-23 00:00:00' AND TIMESTAMP '2025-09-23 00:30:00' LIMIT 100;
