"""Common local commands. Live teacher generation is an explicit opt-in mode."""
import argparse
from pathlib import Path

from .common.client import Client
from .common.schema import canonical, digest, parse, prompt, schema
from .common.storage import Store
from .common.teacher_input import TeacherInputError, validate_live_teacher_input

TASKS = {"discover": "project_candidate", "reverse": "reverse_patch",
         "ingest": "primitive_proposal", "teacher": "reasoning_action"}
ROUTES = {"discover": "project_discovery", "reverse": "simple_reverse",
          "ingest": "primitive_normalization", "teacher": "high_level_decomposition"}


def run(command):
    try:
        _run(command)
    except TeacherInputError as error:
        parser_result = {"status": "ERROR", "category": "TeacherInputError", "message": str(error)}
        print(canonical(parser_result))
        raise SystemExit(2) from None
    except (ValueError, OSError, KeyError, TypeError, RuntimeError) as error:
        import sys
        # Schema errors may contain original untrusted values, so return only the class.
        print(canonical({"status": "ERROR", "category": type(error).__name__,
                         "message": "Input/configuration or proposal rejected; inspect controlled artifacts"}))
        sys.exit(2)


def _run(command):
    parser = argparse.ArgumentParser(description=f"Data Factory {command} preparation")
    parser.add_argument("--config", type=Path, default=Path("configs/data_factory.json"))
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path("data"))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", default="job-local")
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--context", choices=["full", "slice"], default="full")
    parser.add_argument("--live", action="store_true", help="explicitly enable configured network teacher requests")
    parser.add_argument('--input-domain',type=Path,help='reviewed task/fixture domain document; reverse static only')
    parser.add_argument('--domain-approval',type=Path,help='explicit external trust root containing approved_domain_digests')
    parser.add_argument('--definition-environment',type=Path,help='reviewed definition environment document; reverse static only')
    parser.add_argument('--environment-approval',type=Path,help='explicit external trust root containing approved_environment_digests')
    args = parser.parse_args()
    if (args.input_domain or args.domain_approval) and (command != 'reverse' or args.live):
        parser.error('input domains require static reverse')
    if bool(args.input_domain) != bool(args.domain_approval):
        parser.error('both domain document and external approval file are required')
    domain = parse(args.input_domain.read_text()) if args.input_domain else None
    approval = parse(args.domain_approval.read_text()) if args.domain_approval else {'approved_domain_digests':[]}
    if not isinstance(approval,dict) or approval.keys() != {'approved_domain_digests'} or not isinstance(approval['approved_domain_digests'],list):
        parser.error('invalid domain approval file')
    domain_approvals = approval['approved_domain_digests']
    if (args.definition_environment or args.environment_approval) and (command != 'reverse' or args.live):
        parser.error('definition environments require static reverse')
    if bool(args.definition_environment) != bool(args.environment_approval):
        parser.error('both environment document and external approval file are required')
    definition_environment = parse(args.definition_environment.read_text()) if args.definition_environment else None
    environment_approval = parse(args.environment_approval.read_text()) if args.environment_approval else {'approved_environment_digests':[]}
    if (not isinstance(environment_approval,dict) or environment_approval.keys() != {'approved_environment_digests'}
            or not isinstance(environment_approval['approved_environment_digests'],list)):
        parser.error('invalid environment approval file')
    environment_approvals = environment_approval['approved_environment_digests']
    if args.limit < 1 or args.limit > 20:
        parser.error("limit must be 1..20 for preparation")
    config = parse(args.config.read_text())
    text = args.input.read_text()
    signature_input = [command, text, config, args.context, args.resume, args.limit, args.live]
    if args.live:
        visible = parse(text)
        if command == "teacher":
            validate_live_teacher_input(visible)
        signature_input.extend([prompt(TASKS[command]), schema(TASKS[command])])
    if command == "reverse" and not args.live:
        from .reverse_translate import semantic_revision
        signature_input.append({"reverse_semantics": semantic_revision()})
    if domain is not None:
        signature_input.append({'input_domain':domain,'domain_approvals':domain_approvals})
    if definition_environment is not None:
        signature_input.append({'definition_environment':definition_environment,'environment_approvals':environment_approvals})
    signature = digest(signature_input)
    if args.dry_run:
        print(canonical({"mode": "DRY_RUN", "job_id": args.resume, "signature": signature,
                         "network_calls": 0, "writes": 0}))
        return
    store = Store(args.root)
    completed = next((row for row in store.records("raw") if row.get("job_signature") == signature), None)
    if completed:
        print(canonical(dict(completed, replay=True)))
        return
    if args.live:
        if command == "discover":
            if not config.get("network_enabled") or config["routing"]["project_discovery"] != "bulk" or config["providers"]["bulk"].get("paid", False):
                raise ValueError("discovery requires enabled free bulk route")
        config = dict(config, network_enabled=True)
        result = Client(config, store).request(ROUTES[command], TASKS[command], visible,
                                               sample_id=f"{args.resume}:{signature}:0")
        store.artifact(result)
        output = {"mode": "live-proposal-only", "proposal": result,
                  "note": "requires local validation/review before merge"}
    elif command == "discover":
        from .discover_projects import discover, query
        data = parse(text)
        search = query(config["discovery"]["goal"])
        record = discover(data, config["discovery"]["goal"], filters=config["discovery"])
        output = {"mode": "metadata-fixture", "query": search,
                  "save": store.save_project_candidate({"record": record})}
    elif command == "reverse":
        from .reverse_translate import reverse
        output = reverse(text, store, context=args.context,input_domain=domain,domain_approvals=domain_approvals,
                         definition_environment=definition_environment,environment_approvals=environment_approvals)
        store.append("reverse", signature, output)
    elif command == "ingest":
        from .primitive_ingest import ingest
        output = ingest(parse(text), store)
    else:
        from .reasoning_teacher import replay
        data = parse(text)
        output = replay(data["task"], data["actions"][:args.limit], store, max_calls=args.limit)
    record = {"job_signature": signature, "job_id": args.resume, "output": output}
    store.append("raw", signature, record)
    print(canonical(record))
