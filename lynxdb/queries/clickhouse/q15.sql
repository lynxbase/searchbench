SELECT count() FROM otel_logs WHERE matchPhrase(Body, 'failed to place order') AND hasToken(Body, 'charge');
