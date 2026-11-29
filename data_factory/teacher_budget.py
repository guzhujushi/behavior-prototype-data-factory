"""Store-wide conservative model-attempt reservations outside Runtime."""
import fcntl
from .common.schema import digest


class ModelBudget:
    def __init__(self, store, limit, client=None):
        if type(limit) is not int or limit < 1:
            raise ValueError('positive global model-call budget required')
        self.store, self.limit, self.client = store, limit, client

    def reserve(self, attempt_id):
        """One reservation per producer invocation, including failed requests.

        Client's shared ledger remains the final HTTP guard. Non-Harness callers
        may consume that ledger; check both limits, without double-counting them.
        """
        identity = 'teacher-global-model:' + digest(attempt_id)
        with (self.store.root / 'teacher-global-model.lock').open('a+') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            existing = self.store.get('raw', identity)
            if existing:
                return dict(allowed=False, reason='model attempt already reserved; no automatic resampling', reservation=identity)
            with self.store.connect() as db:
                used = db.execute("SELECT COUNT(*) FROM records WHERE channel='raw' AND id LIKE 'teacher-global-model:%'").fetchone()[0]
                http_used = db.execute('SELECT COUNT(*) FROM ledger').fetchone()[0]
            http_limit = self.client.config.get('max_total_calls', 20) if self.client else None
            if used >= self.limit or (http_limit is not None and http_used >= http_limit):
                return dict(allowed=False, reason='Store-wide model/HTTP budget exhausted; submit DEFER',
                            model_reserved=used, model_limit=self.limit, http_consumed=http_used, http_limit=http_limit)
            record = dict(kind='teacher-global-model-reservation', attempt_id=attempt_id,
                model_reserved=used + 1, model_limit=self.limit, http_consumed_before=http_used,
                http_limit=http_limit, training_eligible=False)
            self.store.append('raw', identity, record)
            return dict(allowed=True, reservation=identity, **record)
