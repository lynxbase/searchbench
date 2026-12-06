SELECT count() FROM otel_logs WHERE matchPhrase(Body, 'failed to place order') OR hasToken(Body, 'charge');
