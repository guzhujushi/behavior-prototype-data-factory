"""Descriptive audited experiment metrics, independent of Scorer and labels."""
from collections import Counter
from .common.schema import digest
from .repair_queue import RepairQueue


def rate(passed, total, **details):
    return dict(numerator=passed, denominator=total, value=passed / total if total else None, **details)


def summarize(store, rows, *, configured_executable_ids):
    """One arm/provenance/ablation per call. NOT_RUN never becomes a failure.

    Shape/Validator rates count unique stored reports, not cached observations.
    Execution/business rates count formal VERIFY actions. Model accuracy cannot
    be inferred from an operator replay, even if execution succeeds.
    """
    cohorts = {(row['arm'], row['provenance'], row['ablation_hash']) for row in rows}
    if len(cohorts) > 1:
        raise ValueError('summarize cohorts separately; provenance/ablations cannot be pooled')
    configured = set(configured_executable_ids)
    if len({row['job'] for row in rows}) != len(rows):
        raise ValueError('duplicate scenario in metric cohort')
    records, scopes, reports, run_ids = {}, set(), {}, set()
    formal_report_refs, precheck_report_refs = set(), set()
    shape_rejections = set()
    model_calls, exploration_reserved, exploration_missing = 0, 0, 0
    known_tokens, reserved_tokens, missing_usage, seconds = 0, 0, 0, 0.0
    measured, success = set(), set()
    money, money_known = 0.0, True
    for row in rows:
        if row.get('status') == 'NOT_RUN':
            continue
        if row['job'] in configured:
            measured.add(row['job'])
        result = row['result']
        run_ids.add(result['run_id'])
        if row['job'] in configured and result.get('business_verified'):
            success.add(row['job'])
        known_tokens += result.get('known_tokens', 0)
        reserved_tokens += result.get('reserved_tokens', 0)
        missing_usage += result.get('missing_usage', 0)
        seconds += result.get('seconds', 0)
        for identifier in row.get('record_ids', []):
            record = store.get('workspace_events', identifier)
            if not record or record.get('sha256') != digest({k: v for k, v in record.items() if k != 'sha256'}):
                raise ValueError('metric evidence record missing/corrupt')
            records[identifier] = record
            counts = record.get('exploration_counts') or {}
            model_calls += counts.get('model_calls', 0)
            exploration_reserved += counts.get('tokens', 0)
            exploration_missing += counts.get('missing_usage', 0)
            cost = record.get('features', {}).get('cost', {})
            if cost.get('money') is None:
                money_known = False
            else:
                money += cost['money']
            event = store.get('raw', 'protocol-proposal:' + identifier) or {}
            if not event.get('validation') and event.get('error_type') in {'ShapeError', 'IdentityError'}:
                shape_rejections.add('formal:' + identifier)
            if event.get('validation'):
                reports[event['validation']['report_ref']] = event['validation']
                formal_report_refs.add(event['validation']['report_ref'])
            scope = (event.get('wire_receipt') or {}).get('scope')
            if scope:
                scopes.add(scope)
            for node in store.read(record['after_ref'])['nodes'].values():
                validation = (node.get('implementation') or {}).get('validation')
                if validation:
                    reports[validation['report_ref']] = validation
                    formal_report_refs.add(validation['report_ref'])
    observations = [record for record in store.records('raw')
                    if record.get('kind') == 'teacher-tool-observation' and record.get('scope') in scopes]
    for observation in observations:
        if (observation['result'].get('error') or {}).get('error_type') in {'ShapeError', 'IdentityError'}:
            shape_rejections.add('tool:' + observation['scope'] + ':' + observation['call']['call_id'])
        data = observation['result'].get('data') or {}
        validation = data.get('validation') or (data.get('preparation') or {}).get('validation')
        if validation:
            reports[validation['report_ref']] = validation
            precheck_report_refs.add(validation['report_ref'])
    shape, validator, business = Counter(), Counter(), Counter()
    for ref, checked in reports.items():
        report = store.read(ref)
        checks = [check for check in report['checks'] if check['rule_id'] == 'SCHEMA']
        if checks:
            shape[checks[-1]['status']] += 1
        validator[checked['gates']['enter_behavior']] += 1
    shape['FAIL'] += len(shape_rejections)
    verification_attempts, executed = 0, 0
    formal_queries, merged_queries, formal_duplicates = 0, 0, 0
    for record in records.values():
        action = record.get('action') or {}
        if action.get('action') == 'VERIFY':
            verification_attempts += 1
            node = store.read(record['after_ref'])['nodes'].get(action['target'], {})
            verification = node.get('verification') or {}
            if record.get('verification_mode') == 'independent-local-cases' and verification.get('executed'):
                executed += 1
                business[verification['status']] += 1
        if action.get('action') in {'REQUIRE', 'CLARIFY'}:
            formal_queries += 1
            merged_queries += record['feedback'].get('information_gain', 0)
            formal_duplicates += bool(record['feedback'].get('duplicate_query'))
    signatures, query_facts = set(), set()
    duplicate_tools, effective_queries, novel_successful_reads = 0, 0, 0
    for observation in observations:
        call, result = observation['call'], observation['result']
        signature = digest([observation['scope'], call['tool'], call['arguments']])
        duplicate_tools += signature in signatures
        novel_successful_reads += bool(signature not in signatures and result['status'] == 'OK'
            and not call['tool'].startswith(('validate_', 'translate_')))
        signatures.add(signature)
        if call['tool'] == 'get_task_fact':
            fact = (result.get('data') or {}).get('observation') or {}
            if fact.get('status') == 'PASS' and fact.get('source') and fact.get('revision'):
                key = digest([observation['scope'], call['arguments'], fact['source'], fact['revision']])
                effective_queries += key not in query_facts
                query_facts.add(key)
    queue = RepairQueue(store)
    repair_items = [item for item in store.records('raw') if item.get('kind') == 'teacher-repair-item'
                    and item['run_id'] in run_ids and item['category'] in {'MODEL_ERROR', 'PROTOCOL_ERROR'}]
    attempted = [item for item in repair_items if any(event['event_type'] == 'CANDIDATE' for event in queue.events(item['item_id']))]
    resolved = sum(any(event['event_type'] == 'RESOLVED' for event in queue.events(item['item_id'])) for item in attempted)
    return dict(version='teacher-harness-0.1.3', status='OBSERVED' if records else 'NOT_RUN',
        cohort=list(next(iter(cohorts))) if cohorts else None,
        coverage=rate(len(measured), len(configured)), task_success=rate(len(success), len(measured)),
        shape_pass=rate(shape['PASS'], sum(shape.values()), counts=dict(shape), scope='unique-Validator-SCHEMA-reports-and-actual-ShapeError-rejections'),
        validator_pass=rate(validator['PASS'], sum(validator.values()), counts=dict(validator)),
        execution_rate=rate(executed, verification_attempts),
        business_pass=rate(business['PASS'], business['PASS'] + business['FAIL'], counts=dict(business)),
        recovery_rate=rate(resolved, len(attempted), eligible_failures=len(repair_items)),
        model_calls=model_calls, tool_cost_units=sum(row['result']['cost']['units'] for row in observations),
        validation_evidence=dict(formal_report_refs=sorted(formal_report_refs), precheck_report_refs=sorted(precheck_report_refs),
            prechecks_create_formal_evidence=False),
        exploration_reserved_tokens=exploration_reserved, exploration_missing_usage=exploration_missing,
        tool_calls=len(observations), duplicate_tool_calls=duplicate_tools,
        novel_successful_tool_reads=novel_successful_reads,
        effective_tool_queries=effective_queries, formal_queries=formal_queries,
        formal_fact_information_gain=merged_queries, duplicate_formal_queries=formal_duplicates,
        known_tokens=known_tokens, reserved_tokens=reserved_tokens, missing_usage=missing_usage,
        measured_seconds=seconds, actual_money=money if money_known and records else None,
        cost_per_success=money / len(success) if money_known and success else None,
        cost_scope='reported-response-money-only; reservations are not invoices',
        retained_failed_and_unverified=True, automatic_negative=False, training_eligible=False)
