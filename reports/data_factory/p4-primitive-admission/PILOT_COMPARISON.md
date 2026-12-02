# 三试点逐项非 PASS 对照

基线为 4e449c0 验收结果；本次使用全新临时 Store，含 API 与 CLI 一致性检查。

## flatten:isolated

非 PASS 6 → 6；coverage 0/7。

| 顺序 | 基线 | 当前 |
|---|---|---|
| 1 | fn:flatten / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:flatten/sym:list_of_lists | fn:flatten / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:flatten/sym:list_of_lists |
| 2 | fn:flatten/op:10:4 / PY.DYNAMIC / UNKNOWN / name_unresolved: name_unresolved: no import/module/builtin binding: dynamic protocol may call, raise or affect shared state | fn:flatten/op:10:4 / PY.DYNAMIC / UNKNOWN / name_unresolved: name_unresolved: no import/module/builtin binding: dynamic protocol may call, raise or affect shared state |
| 3 | fn:flatten/op:10:4 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} | fn:flatten/op:10:4 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} |
| 4 | fn:flatten / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established | fn:flatten / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established |
| 5 | fn:flatten / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks | fn:flatten / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks |
| 6 | None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested | None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested |

## flatten:dependency_imports

非 PASS 6 → 7；coverage 0/7。

| 顺序 | 基线 | 当前 |
|---|---|---|
| 1 | fn:flatten / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:flatten/sym:list_of_lists | fn:flatten / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:flatten/sym:list_of_lists |
| 2 | fn:flatten/op:11:4 / PY.DYNAMIC / UNKNOWN / external_contract_missing: external_contract_missing or frozen_semantics_unsupported; normal-return category known: dynamic protocol may call, raise or affect shared state | fn:flatten/op:11:4 / PRIMITIVE.LOWER / UNKNOWN / itertools.chain.from_iterable: admission pending; no reviewed semantic expansion |
| 3 | fn:flatten/op:11:4 / TYPE.RETURN / UNKNOWN / expected {'named': {'id': 'python.Iterator', 'base': {'unknown': True}}}, observed {'unknown': True} | fn:flatten/op:11:4 / PY.DYNAMIC / UNKNOWN / primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state |
| 4 | fn:flatten / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established | fn:flatten/op:11:4 / TYPE.RETURN / UNKNOWN / expected {'named': {'id': 'python.Iterator', 'base': {'unknown': True}}}, observed {'unknown': True} |
| 5 | fn:flatten / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks | fn:flatten / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established |
| 6 | None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested | fn:flatten / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks |
| 7 | — | None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested |

## chunked:isolated

非 PASS 20 → 20；coverage 0/56。

| 顺序 | 基线 | 当前 |
|---|---|---|
| 1 | fn:chunked / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:chunked/sym:iterable | fn:chunked / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:chunked/sym:iterable |
| 2 | fn:chunked / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:chunked/sym:n | fn:chunked / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:chunked/sym:n |
| 3 | fn:chunked / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:chunked/sym:strict | fn:chunked / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:chunked/sym:strict |
| 4 | fn:chunked/signature-obligation / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: definition-time defaults, omission distinction, or parameter modes need binding support: dynamic protocol may call, raise or affect shared state | fn:chunked/signature-obligation / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: definition-time defaults, omission distinction, or parameter modes need binding support: dynamic protocol may call, raise or affect shared state |
| 5 | fn:chunked/op:20:4 / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: identity/membership operators are absent from frozen OPS: dynamic protocol may call, raise or affect shared state | fn:chunked/op:20:4 / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: identity/membership operators are absent from frozen OPS: dynamic protocol may call, raise or affect shared state |
| 6 | fn:chunked/op:20:4 / PY.DYNAMIC / UNKNOWN / lt: dynamic protocol may call, raise or affect shared state | fn:chunked/op:20:4 / PY.DYNAMIC / UNKNOWN / lt: dynamic protocol may call, raise or affect shared state |
| 7 | fn:chunked/op:20:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state | fn:chunked/op:20:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state |
| 8 | fn:chunked/op:20:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state | fn:chunked/op:20:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state |
| 9 | fn:chunked/op:23:4 / PY.DYNAMIC / UNKNOWN / external_contract_missing: external_contract_missing or frozen_semantics_unsupported; normal-return category known: dynamic protocol may call, raise or affect shared state | fn:chunked/op:23:4 / PY.DYNAMIC / UNKNOWN / external_contract_missing: external_contract_missing or frozen_semantics_unsupported; normal-return category known: dynamic protocol may call, raise or affect shared state |
| 10 | fn:chunked/op:24:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state | fn:chunked/op:24:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state |
| 11 | fn:chunked/op:25:8 / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: identity/membership operators are absent from frozen OPS: dynamic protocol may call, raise or affect shared state | fn:chunked/op:25:8 / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: identity/membership operators are absent from frozen OPS: dynamic protocol may call, raise or affect shared state |
| 12 | fn:chunked/op:25:8 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state | fn:chunked/op:25:8 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state |
| 13 | fn:chunked/op:28:8 / PY.DYNAMIC / UNKNOWN / binding_protocol_gap: nested FunctionDef requires closure/cell and definition-time binding model: dynamic protocol may call, raise or affect shared state | fn:chunked/op:28:8 / PY.DYNAMIC / UNKNOWN / binding_protocol_gap: nested FunctionDef requires closure/cell and definition-time binding model: dynamic protocol may call, raise or affect shared state |
| 14 | fn:chunked/op:34:8 / PY.DYNAMIC / UNKNOWN / external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state | fn:chunked/op:34:8 / PY.DYNAMIC / UNKNOWN / external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state |
| 15 | fn:chunked/op:34:8 / TYPE.RETURN / UNKNOWN / expected {'named': {'id': 'python.Iterator', 'base': {'unknown': True}}}, observed {'unknown': True} | fn:chunked/op:34:8 / TYPE.RETURN / UNKNOWN / expected {'named': {'id': 'python.Iterator', 'base': {'unknown': True}}}, observed {'unknown': True} |
| 16 | fn:chunked/op:36:8 / TYPE.RETURN / UNKNOWN / expected {'named': {'id': 'python.Iterator', 'base': {'unknown': True}}}, observed {'unknown': True} | fn:chunked/op:36:8 / TYPE.RETURN / UNKNOWN / expected {'named': {'id': 'python.Iterator', 'base': {'unknown': True}}}, observed {'unknown': True} |
| 17 | fn:chunked / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established | fn:chunked / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established |
| 18 | fn:chunked/parameter-binding-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence | fn:chunked/parameter-binding-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence |
| 19 | fn:chunked / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks | fn:chunked / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks |
| 20 | None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested | None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested |

## chunked:dependency_imports

非 PASS 24 → 24；coverage 0/56。

| 顺序 | 基线 | 当前 |
|---|---|---|
| 1 | fn:chunked / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:chunked/sym:iterable | fn:chunked / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:chunked/sym:iterable |
| 2 | fn:chunked / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:chunked/sym:n | fn:chunked / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:chunked/sym:n |
| 3 | fn:chunked / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:chunked/sym:strict | fn:chunked / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:chunked/sym:strict |
| 4 | fn:chunked/context-obligation / PY.DYNAMIC / UNKNOWN / environment_or_type_information_missing: unreviewed module initialization/import bindings: dynamic protocol may call, raise or affect shared state | fn:chunked/context-obligation / PY.DYNAMIC / UNKNOWN / environment_or_type_information_missing: unreviewed module initialization/import bindings: dynamic protocol may call, raise or affect shared state |
| 5 | fn:chunked/signature-obligation / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: definition-time defaults, omission distinction, or parameter modes need binding support: dynamic protocol may call, raise or affect shared state | fn:chunked/signature-obligation / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: definition-time defaults, omission distinction, or parameter modes need binding support: dynamic protocol may call, raise or affect shared state |
| 6 | fn:chunked/op:22:4 / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: identity/membership operators are absent from frozen OPS: dynamic protocol may call, raise or affect shared state | fn:chunked/op:22:4 / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: identity/membership operators are absent from frozen OPS: dynamic protocol may call, raise or affect shared state |
| 7 | fn:chunked/op:22:4 / PY.DYNAMIC / UNKNOWN / lt: dynamic protocol may call, raise or affect shared state | fn:chunked/op:22:4 / PY.DYNAMIC / UNKNOWN / lt: dynamic protocol may call, raise or affect shared state |
| 8 | fn:chunked/op:22:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state | fn:chunked/op:22:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state |
| 9 | fn:chunked/op:22:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state | fn:chunked/op:22:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state |
| 10 | fn:chunked/op:23:8 / PY.DYNAMIC / UNKNOWN / exception constructor binding is not established: dynamic protocol may call, raise or affect shared state | fn:chunked/op:23:8 / PY.DYNAMIC / UNKNOWN / exception constructor binding is not established: dynamic protocol may call, raise or affect shared state |
| 11 | fn:chunked/op:25:4 / PY.DYNAMIC / UNKNOWN / name_unresolved: environment_missing: source prelude or imported-object writes unresolved: dynamic protocol may call, raise or affect shared state | fn:chunked/op:25:4 / PY.DYNAMIC / UNKNOWN / name_unresolved: environment_missing: source prelude or imported-object writes unresolved: dynamic protocol may call, raise or affect shared state |
| 12 | fn:chunked/op:26:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state | fn:chunked/op:26:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state |
| 13 | fn:chunked/op:27:8 / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: identity/membership operators are absent from frozen OPS: dynamic protocol may call, raise or affect shared state | fn:chunked/op:27:8 / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: identity/membership operators are absent from frozen OPS: dynamic protocol may call, raise or affect shared state |
| 14 | fn:chunked/op:27:8 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state | fn:chunked/op:27:8 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state |
| 15 | fn:chunked/op:28:12 / PY.DYNAMIC / UNKNOWN / exception constructor binding is not established: dynamic protocol may call, raise or affect shared state | fn:chunked/op:28:12 / PY.DYNAMIC / UNKNOWN / exception constructor binding is not established: dynamic protocol may call, raise or affect shared state |
| 16 | fn:chunked/op:30:8 / PY.DYNAMIC / UNKNOWN / binding_protocol_gap: nested FunctionDef requires closure/cell and definition-time binding model: dynamic protocol may call, raise or affect shared state | fn:chunked/op:30:8 / PY.DYNAMIC / UNKNOWN / binding_protocol_gap: nested FunctionDef requires closure/cell and definition-time binding model: dynamic protocol may call, raise or affect shared state |
| 17 | fn:chunked/op:36:8 / PY.DYNAMIC / UNKNOWN / external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state | fn:chunked/op:36:8 / PY.DYNAMIC / UNKNOWN / external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state |
| 18 | fn:chunked/op:36:8 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} | fn:chunked/op:36:8 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} |
| 19 | fn:chunked/op:38:8 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} | fn:chunked/op:38:8 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} |
| 20 | fn:chunked / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established | fn:chunked / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established |
| 21 | fn:chunked/context-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence | fn:chunked/context-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence |
| 22 | fn:chunked/parameter-binding-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence | fn:chunked/parameter-binding-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence |
| 23 | fn:chunked / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks | fn:chunked / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks |
| 24 | None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested | None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested |

## first:isolated

非 PASS 15 → 15；coverage 0/16。

| 顺序 | 基线 | 当前 |
|---|---|---|
| 1 | fn:first / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:first/sym:iterable | fn:first / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:first/sym:iterable |
| 2 | fn:first / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:first/sym:default | fn:first / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:first/sym:default |
| 3 | fn:first/context-obligation / PY.DYNAMIC / UNKNOWN / environment_or_type_information_missing: definition-time evaluation/environment is not established: dynamic protocol may call, raise or affect shared state | fn:first/context-obligation / PY.DYNAMIC / UNKNOWN / environment_or_type_information_missing: definition-time evaluation/environment is not established: dynamic protocol may call, raise or affect shared state |
| 4 | fn:first/signature-obligation / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: definition-time defaults, omission distinction, or parameter modes need binding support: dynamic protocol may call, raise or affect shared state | fn:first/signature-obligation / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: definition-time defaults, omission distinction, or parameter modes need binding support: dynamic protocol may call, raise or affect shared state |
| 5 | fn:first/op:18:4 / PY.DYNAMIC / UNKNOWN / iteration outside homogeneous exact-int sequence: dynamic protocol may call, raise or affect shared state | fn:first/op:18:4 / PY.DYNAMIC / UNKNOWN / iteration outside homogeneous exact-int sequence: dynamic protocol may call, raise or affect shared state |
| 6 | fn:first/op:19:8 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} | fn:first/op:19:8 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} |
| 7 | fn:first/op:20:4 / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: identity/membership operators are absent from frozen OPS: dynamic protocol may call, raise or affect shared state | fn:first/op:20:4 / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: identity/membership operators are absent from frozen OPS: dynamic protocol may call, raise or affect shared state |
| 8 | fn:first/op:20:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state | fn:first/op:20:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state |
| 9 | fn:first/op:21:8 / PY.DYNAMIC / UNKNOWN / exception constructor binding is not established: dynamic protocol may call, raise or affect shared state | fn:first/op:21:8 / PY.DYNAMIC / UNKNOWN / exception constructor binding is not established: dynamic protocol may call, raise or affect shared state |
| 10 | fn:first/op:25:4 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} | fn:first/op:25:4 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} |
| 11 | fn:first / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established | fn:first / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established |
| 12 | fn:first/context-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence | fn:first/context-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence |
| 13 | fn:first/parameter-binding-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence | fn:first/parameter-binding-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence |
| 14 | fn:first / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks | fn:first / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks |
| 15 | None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested | None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested |

## first:dependency_imports

非 PASS 15 → 15；coverage 0/16。

| 顺序 | 基线 | 当前 |
|---|---|---|
| 1 | fn:first / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:first/sym:iterable | fn:first / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:first/sym:iterable |
| 2 | fn:first / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:first/sym:default | fn:first / TYPE.INPUT / UNKNOWN / no supported exact runtime domain for fn:first/sym:default |
| 3 | fn:first/context-obligation / PY.DYNAMIC / UNKNOWN / environment_or_type_information_missing: unreviewed module initialization/import bindings: dynamic protocol may call, raise or affect shared state | fn:first/context-obligation / PY.DYNAMIC / UNKNOWN / environment_or_type_information_missing: unreviewed module initialization/import bindings: dynamic protocol may call, raise or affect shared state |
| 4 | fn:first/signature-obligation / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: definition-time defaults, omission distinction, or parameter modes need binding support: dynamic protocol may call, raise or affect shared state | fn:first/signature-obligation / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: definition-time defaults, omission distinction, or parameter modes need binding support: dynamic protocol may call, raise or affect shared state |
| 5 | fn:first/op:19:4 / PY.DYNAMIC / UNKNOWN / iteration outside homogeneous exact-int sequence: dynamic protocol may call, raise or affect shared state | fn:first/op:19:4 / PY.DYNAMIC / UNKNOWN / iteration outside homogeneous exact-int sequence: dynamic protocol may call, raise or affect shared state |
| 6 | fn:first/op:20:8 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} | fn:first/op:20:8 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} |
| 7 | fn:first/op:21:4 / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: identity/membership operators are absent from frozen OPS: dynamic protocol may call, raise or affect shared state | fn:first/op:21:4 / PY.DYNAMIC / UNKNOWN / frozen_wire_gap: identity/membership operators are absent from frozen OPS: dynamic protocol may call, raise or affect shared state |
| 8 | fn:first/op:21:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state | fn:first/op:21:4 / PY.DYNAMIC / UNKNOWN / truth test: dynamic protocol may call, raise or affect shared state |
| 9 | fn:first/op:22:8 / PY.DYNAMIC / UNKNOWN / exception constructor binding is not established: dynamic protocol may call, raise or affect shared state | fn:first/op:22:8 / PY.DYNAMIC / UNKNOWN / exception constructor binding is not established: dynamic protocol may call, raise or affect shared state |
| 10 | fn:first/op:26:4 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} | fn:first/op:26:4 / TYPE.RETURN / UNKNOWN / expected {'unknown': True}, observed {'unknown': True} |
| 11 | fn:first / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established | fn:first / EFFECT.BOUNDARY / UNKNOWN / shared-effect upper bound could not be established |
| 12 | fn:first/context-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence | fn:first/context-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence |
| 13 | fn:first/parameter-binding-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence | fn:first/parameter-binding-contract / CONTRACT.REQUIRES / UNKNOWN / requires independent review or evidence |
| 14 | fn:first / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks | fn:first / FUNCTION.LOCAL / UNKNOWN / local binding, control, type, interface and effect checks |
| 15 | None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested | None / EVIDENCE.INDEPENDENT / UNKNOWN / external integration and acceptance evidence is not ingested |
