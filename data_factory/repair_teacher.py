"""Disabled-by-default paid repair staging, outside Runtime and normal search.

No Client or credential is required to inspect configuration. Only stage() may
construct a Client, after every explicit budget/permission check. Interrupted
reservations stay spent and are not automatically retried.
"""
import copy
import fcntl
from decimal import Decimal
import os
from .common.schema import ROOT, digest, parse, validate
from .common.client import Client
from .repair_queue import RepairQueue
from .teacher_schema import exploration_schema


class PaidRepairBlocked(RuntimeError):
    pass


class DeepSeekFlashRepair:
    def __init__(self, store, config=None):
        self.store = store
        self.config = copy.deepcopy(config if config is not None else
            parse((ROOT / 'configs/repair_teacher_v013.json').read_text()))
        validate('repair_teacher_v013', self.config)
        self.fingerprint = digest(self.config)

    def status(self):
        c = self.config
        reasons = []
        for key in ('enabled', 'network_enabled', 'paid_provider_enabled'):
            if c[key] is not True:
                reasons.append(key + ' is disabled')
        if c['max_repair_calls'] <= 0 or c['reservation_per_call'] <= 0 or c['max_paid_budget'] < c['reservation_per_call']:
            reasons.append('positive call and conservative paid budgets are required')
        if c['global_max_total_calls'] <= 0 or c['global_max_paid_budget'] < c['reservation_per_call']:
            reasons.append('explicit shared-ledger call and paid caps are required')
        if not c['currency']:
            reasons.append('operator must specify reservation currency')
        for key in ('model_env', 'base_url_env', 'api_key_env'):
            # Only presence is reported. Environment values never enter status or Store.
            if not os.environ.get(c['provider'][key]):
                reasons.append(key + ' is not configured')
        return dict(status='BLOCKED' if reasons else 'READY', reasons=reasons,
                    network_calls=0, automatic_fallback=False)

    def stage(self, item_id, *, operation_id, operator_enabled=False, execution_ready=False):
        """Explicit repair request; save candidate only, never merge or execute it."""
        if not isinstance(operation_id, str) or not operation_id or len(operation_id) > 256:
            raise PaidRepairBlocked('nonempty bounded repair operation ID required')
        if not operator_enabled:
            raise PaidRepairBlocked('explicit operator repair opt-in required')
        status = self.status()
        if status['status'] != 'READY':
            raise PaidRepairBlocked('; '.join(status['reasons']))
        if not execution_ready:
            raise PaidRepairBlocked('operator must confirm task execution prerequisites before paid repair')
        queue = RepairQueue(self.store)
        item = queue.item(item_id)
        if item['category'] not in {'MODEL_ERROR', 'PROTOCOL_ERROR'}:
            raise PaidRepairBlocked('configuration/infra/UNKNOWN items do not trigger paid model repair')
        if item['mode'] != 'real':
            raise PaidRepairBlocked('mock/synthetic/operator replay failures do not trigger paid repair')
        packet = queue.public_packet(item_id)
        resolved = {key: os.environ.get(self.config['provider'][key + '_env'], '') for key in ('model', 'base_url')}
        scope = digest([self.fingerprint, resolved, item_id, operation_id])
        record_id = 'paid-repair:' + scope
        lock = self.store.root / 'paid-repair.lock'
        with lock.open('a+') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            done = self.store.get('raw', record_id + ':result')
            if done:
                return done
            if self.store.get('raw', record_id + ':reservation'):
                raise PaidRepairBlocked('repair was reserved/interrupted; inspect evidence, do not automatically resample')
            reservations = [row for row in self.store.records('raw') if row.get('kind') == 'paid-repair-reservation']
            c = self.config
            if any(row['currency'] != c['currency'] for row in reservations):
                raise PaidRepairBlocked('reservation currencies cannot be mixed')
            if len(reservations) >= c['max_repair_calls'] or sum((Decimal(str(row['reserved'])) for row in reservations), Decimal(0)) + Decimal(str(c['reservation_per_call'])) > Decimal(str(c['max_paid_budget'])):
                raise PaidRepairBlocked('repair-specific paid budget exhausted')
            self.store.append('raw', record_id + ':reservation', dict(kind='paid-repair-reservation',
                scope=scope, item_id=item_id, reserved=c['reservation_per_call'], currency=c['currency'],
                actual_cost=None, execution_readiness='operator-attested; not execution evidence', input_ref=self.store.artifact(packet), training_eligible=False))
            provider = dict(c['provider'], **resolved, paid=True, response_mode='json', temperature=0,
                            max_output_tokens=c['max_output_tokens'], max_cost_per_call=c['reservation_per_call'])
            client = Client(dict(providers={'repair': provider}, routing={'high_level_decomposition': 'repair'},
                network_enabled=True, paid_provider_enabled=True, max_retries=0,
                max_total_calls=c['global_max_total_calls'], max_paid_budget=c['global_max_paid_budget'],
                timeout_seconds=c['timeout_seconds'], versions={'repair_adapter': self.fingerprint}), self.store)
            visible = dict(repair=packet, exploration=dict(tools=[], history=[],
                response_schema=exploration_schema([], allow_suggestions=True)))
            response = client.request('high_level_decomposition', 'teacher_exploration_v012', visible, sample_id=scope)
            output = response['data']
            # Keep the received proposal before ingest or candidate staging can fail.
            response_ref = self.store.artifact(response)
            self.store.append('raw', record_id + ':response', dict(response_ref=response_ref, training_eligible=False))
            if output['kind'] == 'primitive_suggestion':
                from .teacher_suggestions import stage_suggestion
                staged = stage_suggestion(self.store, output, scope=scope, occurrence_id=scope,
                    visible=packet['visible'], failure_ids=[item['failure_id']])
                candidate = queue.add_static_observation(item_id, staged, operation_id='paid-suggestion:' + scope)
            else:
                candidate = queue.add_candidate(item_id, output, operation_id='paid:' + scope,
                                                origin='deepseek-flash-paid-unverified')
            result = dict(kind='paid-repair-result', item_id=item_id, scope=scope,
                response_ref=response_ref, candidate_event_id=candidate['event_id'],
                submitted=False, verified=False, actual_cost=None, training_eligible=False)
            self.store.append('raw', record_id + ':result', result)
            return result
