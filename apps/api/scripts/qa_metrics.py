"""QA-only telemetry. No prompts, responses, API keys, URLs or exception messages are retained."""
from collections import Counter
from threading import Lock
from time import perf_counter


def field(obj, name):
    return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)


def token_count(obj, name):
    n = field(obj, name)
    return n if type(n) is int and n >= 0 else None


class Metrics:
    def __init__(self, limit, error_type):
        self.limit, self.error_type = limit, error_type
        self.calls = []
        self.attempts = 0
        self.denied = 0
        self.lock = Lock()

    def wrap(self, client, stage):
        return MeasuredClient(client, self, stage)

    def create(self, stage, send, **kwargs):
        with self.lock:
            if self.attempts >= self.limit:
                self.denied += 1
                raise self.error_type('QA response call budget exhausted.')
            self.attempts += 1
        start = perf_counter()
        row = {'adapter': stage, 'status': 'error', 'input_tokens': None, 'output_tokens': None}
        try:
            response = send(**kwargs)
            status = field(response, 'status')
            row['status'] = status if status in ('completed','incomplete','failed','cancelled','queued','in_progress') else 'unknown'
            usage = field(response, 'usage')
            row['input_tokens'] = token_count(usage, 'input_tokens')
            row['output_tokens'] = token_count(usage, 'output_tokens')
            return response
        finally:
            row['seconds'] = round(perf_counter() - start, 4)
            with self.lock:
                self.calls.append(row)

    def summary(self):
        rows = list(self.calls)
        known = [r for r in rows if r['input_tokens'] is not None and r['output_tokens'] is not None]
        return {'response_attempts': self.attempts, 'response_denied': self.denied,
                'usage_known_calls': len(known), 'usage_missing_calls': len(rows)-len(known),
                'input_tokens_known': sum(r['input_tokens'] for r in known),
                'output_tokens_known': sum(r['output_tokens'] for r in known),
                'llm_seconds': round(sum(r['seconds'] for r in rows),4),
                'status_counts': dict(Counter(r['status'] for r in rows)), 'calls': rows}


class MeasuredClient:
    def __init__(self, client, metrics, stage):
        self.client = client
        self.responses = MeasuredResponses(client.responses, metrics, stage)

    def close(self):
        self.client.close()


class MeasuredResponses:
    def __init__(self, responses, metrics, stage):
        self.responses, self.metrics, self.stage = responses, metrics, stage

    def create(self, **kwargs):
        return self.metrics.create(self.stage, self.responses.create, **kwargs)


def estimate_cost(summary, input_rate, output_rate):
    """User-supplied USD per million tokens. Not actual billed cost (cache/gateway fees unknown)."""
    if input_rate is None or output_rate is None or summary['usage_missing_calls']:
        return None
    return round((summary['input_tokens_known'] * input_rate + summary['output_tokens_known'] * output_rate)/1_000_000, 8)
