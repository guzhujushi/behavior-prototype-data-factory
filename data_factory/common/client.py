"""OpenAI-compatible Chat Completions transport using httpx.

All response modes use the same local JSON Schema. Credentials stay in memory.
"""
import os
import time
import threading
import contextlib
import fcntl
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .schema import canonical, digest, parse, prompt, schema, validate
from .teacher_input import validate_live_teacher_input

MODES = ("json_schema", "function", "json")
ACTION_TASKS = {"reasoning_action", "workspace_action_v012"}


class ClientError(RuntimeError):
    pass


class Client:
    def __init__(self, config, store, *, transport=None, sleep=time.sleep):
        self.config, self.store, self.transport, self.sleep = config, store, transport, sleep
        self.local_lock = threading.Lock()

    @contextlib.contextmanager
    def endpoint_slot(self, endpoint, credential_env, interval):
        slot = self.store.root / ("endpoint-" + digest([endpoint, credential_env]) + ".lock")
        with slot.open("a+") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            handle.seek(0)
            text = handle.read()
            if text:
                delay = float(text) + interval - time.time()
                if delay > 0:
                    self.sleep(delay)
            try:
                yield
            finally:
                handle.seek(0)
                handle.truncate()
                handle.write(str(time.time()))
                handle.flush()
                fcntl.flock(handle, fcntl.LOCK_UN)

    def request(self, route, task, visible, *, sample_id, dry_run=False, seed=None):
        if not isinstance(sample_id, str) or not sample_id:
            raise ClientError("independent sample ID required")
        if task == "reasoning_action":
            validate_live_teacher_input(visible)
        elif task == "workspace_action_v012":
            validate("workspace_context_v012", visible)
            from .teacher_input import _contains_evaluator_fields
            if _contains_evaluator_fields(visible):
                raise ClientError("evaluator fields present in live workspace input")
        provider_id = self.config["routing"][route]
        provider = self.config["providers"][provider_id]
        spec = schema(task)
        system = prompt(task)
        transport_kind = "http" if self.transport is None else "http_fixture"
        endpoint = provider.get("base_url") or os.environ.get(provider.get("base_url_env", ""), "")
        model = provider.get("model") or os.environ.get(provider.get("model_env", ""), "UNKNOWN")
        signature = {"task": task, "visible": visible, "prompt": system, "schema": spec,
                     "transport": transport_kind,
                     "endpoint": endpoint, "model": model, "sample_id": sample_id,
                     "seed": seed, "generation": {"temperature": provider.get("temperature", 0),
                     "response_mode": provider.get("response_mode", "auto")}, "versions": self.config["versions"], "provider": provider_id}
        from .storage import safe
        safe(signature)
        key = digest(signature)
        if dry_run:
            return {"status": "DRY_RUN", "request_hash": key, "network_calls": 0}
        if not self.config.get("network_enabled", False):
            raise ClientError("network disabled")
        if provider.get("paid", False) and not self.config.get("paid_provider_enabled", False):
            raise ClientError("paid routing requires explicit opt-in")
        with self.store.connect() as db:
            cached = db.execute("SELECT payload FROM cache WHERE key=?", (key,)).fetchone()
        if cached:
            cached_result = parse(cached[0])
            legacy_json = (task in ACTION_TASKS and cached_result.get("attempts", [])
                           and cached_result["attempts"][-1].get("mode") == "json"
                           and not cached_result.get("json_schema_in_prompt"))
            if legacy_json:
                raise ClientError("cached teacher response predates schema-in-prompt; use a new sample ID")
            return dict(cached_result, replay=True)
        parsed_url = urlsplit(endpoint)
        if parsed_url.username or parsed_url.password or parsed_url.query or parsed_url.fragment:
            raise ClientError("endpoint must not contain credentials or query parameters")
        api_key = os.environ.get(provider.get("api_key_env", ""), "")
        if not api_key and not self.config.get("fixture_transport", False):
            raise ClientError("credential missing")
        if not endpoint.startswith("https://") and not self.config.get("fixture_transport", False):
            raise ClientError("HTTPS endpoint required")
        requested_mode = provider.get("response_mode", "auto")
        modes = MODES if requested_mode == "auto" else (requested_mode,)
        if any(mode not in MODES for mode in modes):
            raise ClientError("unsupported response mode")
        attempts = []
        # Persist consumed attempts before HTTP. Crashes never refund budget.
        for mode in modes:
            for retry in range(self.config.get("max_retries", 2) + 1):
                cost = provider.get("max_cost_per_call", 0)
                if provider.get("paid") and cost <= 0:
                    raise ClientError("paid calls require a positive conservative cost reservation")
                with self.store.connect() as db:
                    db.execute("BEGIN IMMEDIATE")
                    calls, spent = db.execute("SELECT COUNT(*), COALESCE(SUM(cost),0) FROM ledger").fetchone()
                    if calls >= self.config.get("max_total_calls", 20):
                        raise ClientError("call budget exhausted")
                    if spent + cost > self.config.get("max_paid_budget", 0):
                        raise ClientError("paid budget exhausted")
                    attempt_number = db.execute(
                        "INSERT INTO ledger(endpoint,cost) VALUES(?,?)", (digest(endpoint), cost)).lastrowid
                body = {"model": model, "messages": [{"role": "system", "content": system},
                                                      {"role": "user", "content": canonical(visible)}],
                        "temperature": provider.get("temperature", 0), "stream": False}
                if seed is not None:
                    body["seed"] = seed
                if mode == "json_schema":
                    body["response_format"] = {"type": "json_schema", "json_schema": {
                        "name": task, "strict": True, "schema": spec}}
                elif mode == "function":
                    body["tools"] = [{"type": "function", "function": {"name": task, "parameters": spec}}]
                    body["tool_choice"] = {"type": "function", "function": {"name": task}}
                else:
                    body["response_format"] = {"type": "json_object"}
                    if task in ACTION_TASKS:
                        body["messages"][0]["content"] += "\nRequired JSON Schema:\n" + canonical(spec)
                started = time.monotonic()
                attempt_id = key + f":attempt:{attempt_number}"
                try:
                    # Per-client serialization is conservative. Budget is shared across processes.
                    with self.local_lock, self.endpoint_slot(endpoint, provider.get("api_key_env", ""),
                                                               provider.get("min_interval_seconds", 0)), httpx.Client(transport=self.transport, timeout=self.config.get("timeout_seconds", 30),
                                                       follow_redirects=False, trust_env=False) as http:
                        response = http.post(endpoint.rstrip("/") + "/chat/completions", json=body,
                                             headers={"Authorization": "Bearer " + api_key})
                    elapsed = time.monotonic() - started
                except httpx.TransportError:
                    attempts.append({"mode": mode, "status": "TIMEOUT"})
                    self.store.append("raw", attempt_id, {"request": signature, "attempt": attempts[-1]})
                    if retry == self.config.get("max_retries", 2):
                        raise ClientError("request timeout") from None
                    self.sleep(min(2 ** retry, 30))
                    continue
                attempts.append({"mode": mode, "status": response.status_code, "seconds": elapsed})
                self.store.append("raw", attempt_id, {"request": signature, "attempt": attempts[-1]})
                if response.status_code in (400, 404, 422) and requested_mode == "auto" and mode != modes[-1]:
                    break
                if response.status_code in (429, 500, 502, 503, 504):
                    if retry == self.config.get("max_retries", 2):
                        raise ClientError("retry budget exhausted")
                    try:
                        delay = max(0, min(float(response.headers.get("Retry-After", 2 ** retry)), 30))
                    except ValueError:
                        delay = min(2 ** retry, 30)
                    self.sleep(delay)
                    continue
                if response.status_code != 200:
                    raise ClientError(f"HTTP {response.status_code}")
                try:
                    raw = response.json()
                    choice = raw["choices"][0]
                    message = choice["message"]
                    if choice.get("finish_reason") not in ("stop", "tool_calls") or message.get("refusal"):
                        raise ValueError("truncated or refused output")
                    if mode == "function":
                        calls = message["tool_calls"]
                        if len(calls) != 1 or calls[0]["function"]["name"] != task:
                            raise ValueError("unexpected tool")
                        content = calls[0]["function"]["arguments"]
                    else:
                        content = message["content"]
                    if not isinstance(content, str):
                        raise ValueError("missing public content")
                    # Save public response even if schema validation subsequently fails.
                    self.store.append("raw", attempt_id + ":public", {"content": content,
                                      "model": raw.get("model", "UNKNOWN"), "usage": raw.get("usage")})
                    data = validate(task, parse(content))
                except (ValueError, KeyError, IndexError, TypeError):
                    raise ClientError("invalid structured response, truncated or refused") from None
                result = {"data": data, "request_hash": key, "sample_id": sample_id,
                          "provider": provider_id, "model": raw.get("model", "UNKNOWN"),
                          "usage": raw.get("usage"), "attempts": attempts, "replay": False,
                          "visible_ref": self.store.artifact(visible), "prompt_sha256": digest(system),
                          "transport": transport_kind}
                if task in ACTION_TASKS and mode == "json":
                    result["json_schema_in_prompt"] = True
                # Persist public output only. Provider reasoning fields are intentionally omitted.
                self.store.append("raw", key + ":result", result)
                with self.store.connect() as db:
                    db.execute("INSERT OR IGNORE INTO cache VALUES(?,?)", (key, canonical(result)))
                return result
        raise ClientError("endpoint has no supported structured mode")
