SELECT count() FROM otel_logs WHERE matchPhrase(Body, 'post to email service expected 200 got 500');
