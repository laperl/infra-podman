"""LiteLLM, the gateway of AI models (phase 4, R66, docs/services/litellm.md).

Three filters, used by roles/litellm and tested by tests/unit/test_litellm.py:

- litellm_problems: what is wrong with one instance of litellm_instances, given the model
  servers of its machine (litellm_model_servers). An empty list when it is fine.
- litellm_secret_env: the secrets the container gets as environment variables, each one
  {var, entry}: its master key, the key of every model server its models use and the keys
  of its external providers. LiteLLM reads its keys only from the environment (SPEC 4.5).
- litellm_config: its config.yaml, as a dictionary. Its models in LiteLLM's own format, with
  api_base and api_key written here from the model server or the provider key: never in the
  inventory (docs/services/litellm.md, section 5.2). What security needs is fixed here and
  cannot be overridden by the *_settings_extra of the instance.

The trust boundary is the instance (R66): one with keys of external providers is external,
and every model of it is called ext-...; one without them is local, only talks to model
servers, and cannot have a way out to everything.
"""
from __future__ import annotations

import ipaddress
import re
from collections.abc import Mapping, Sequence

INSTANCE_KEYS = {
    "name", "image", "networking", "models", "keys", "guardrails", "log_level", "request_timeout",
    "graceful_shutdown", "workers", "memory", "cpus", "pids_limit", "metrics",
    "start_mode",
    "litellm_settings_extra", "router_settings_extra", "general_settings_extra",
}
SERVER_KEYS = {"name", "host", "port", "secret", "path"}
MODEL_KEYS = {"model_name", "litellm_params", "model_info", "server", "key"}
# What the role writes and the inventory never does (section 5.2 of the page).
ROLE_PARAMS = {"api_base", "api_key"}
# What security needs: fixed by the role, refused in *_settings_extra (section 5.3).
FIXED = {
    "general_settings": {"master_key", "trusted_proxy_ranges", "database_url", "store_model_in_db"},
    "litellm_settings": {"turn_off_message_logging", "json_logs"},
    "router_settings": set(),
}
EXTERNAL_PREFIX = "ext-"
MASTER_VAR = "LITELLM_MASTER_KEY"
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
# The labels that say who calls, dropped from every metric when metrics are on: the dashboard
# shows models and instances, not clients (section 6). Names from the metric tables of
# https://docs.litellm.ai/docs/proxy/prometheus; an unknown one stops LiteLLM at start.
CALLER_LABELS = [
    "end_user", "hashed_api_key", "api_key_alias", "team", "team_alias", "user", "user_email",
    "client_ip", "user_agent",
]
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
ENTRY_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
VAR_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
PATH_RE = re.compile(r"^(/[A-Za-z0-9._-]+)*/?$")


def _is_list(value) -> bool:
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes))


def _server_var(name: str) -> str:
    """The environment variable with the key of a model server: vllm-qwen, LITELLM_SERVER_VLLM_QWEN_KEY."""
    return "LITELLM_SERVER_" + re.sub(r"[^A-Z0-9]", "_", str(name).upper()) + "_KEY"


def _servers_by_name(servers) -> dict:
    if not _is_list(servers):
        return {}
    return {str(s.get("name")): s for s in servers if isinstance(s, Mapping)}


def server_problems(servers) -> list[str]:
    """What is wrong with litellm_model_servers of a machine."""
    if not _is_list(servers):
        return ["litellm_model_servers is a list"]
    problems = []
    names = []
    for index, server in enumerate(servers):
        where = f"litellm_model_servers[{index}]"
        if not isinstance(server, Mapping):
            problems.append(f"{where} is not a mapping")
            continue
        extra = sorted(set(server) - SERVER_KEYS)
        if extra:
            problems.append(f"{where}: unknown key {', '.join(extra)} (allowed: {', '.join(sorted(SERVER_KEYS))})")
        name = str(server.get("name", ""))
        names.append(name)
        if not NAME_RE.match(name):
            problems.append(f"{where}: name ^[a-z][a-z0-9-]{{0,30}}$, like vllm-qwen")
        try:
            address = ipaddress.ip_address(str(server.get("host", "")))
            if address.version != 4:
                raise ValueError
        except ValueError:
            problems.append(f"{where}: host an IPv4 address, like 172.17.0.1 (the Docker bridge, section 3)")
        port = server.get("port")
        if isinstance(port, bool) or not str(port).isdigit() or not 0 < int(port) < 65536:
            problems.append(f"{where}: port a number from 1 to 65535")
        if not ENTRY_RE.match(str(server.get("secret", ""))):
            problems.append(f"{where}: secret the name of its entry in infra_secrets, like vllm-qwen-api-key")
        if not PATH_RE.match(str(server.get("path", "/v1"))):
            problems.append(f"{where}: path like /v1")
    duplicated = sorted({n for n in names if names.count(n) > 1})
    if duplicated:
        problems.append(f"litellm_model_servers: repeated name {', '.join(duplicated)}")
    return problems


def _extra_problems(item: Mapping) -> list[str]:
    problems = []
    for section, fixed in FIXED.items():
        key = f"{section}_extra"
        extra = item.get(key, {})
        if not isinstance(extra, Mapping):
            problems.append(f"{key} is a mapping")
            continue
        refused = sorted(set(extra) & fixed)
        if refused:
            problems.append(f"{key} cannot set {', '.join(refused)}: the role fixes it (docs/services/litellm.md, 5.3)")
    callbacks = item.get("litellm_settings_extra", {}).get("callbacks", []) \
        if isinstance(item.get("litellm_settings_extra", {}), Mapping) else []
    if not _is_list(callbacks):
        problems.append("litellm_settings_extra.callbacks is a list")
    return problems


def _model_problems(item: Mapping, servers: dict, external: bool) -> list[str]:
    models = item.get("models")
    if not _is_list(models) or not models:
        return ["models is a list with at least one model (docs/services/litellm.md, 5.2)"]
    keys = item.get("keys", {}) if isinstance(item.get("keys", {}), Mapping) else {}
    problems = []
    names = []
    for index, model in enumerate(models):
        where = f"models[{index}]"
        if not isinstance(model, Mapping):
            problems.append(f"{where} is not a mapping")
            continue
        name = str(model.get("model_name", ""))
        names.append(name)
        where = f"model {name or index}"
        extra = sorted(set(model) - MODEL_KEYS)
        if extra:
            problems.append(f"{where}: unknown key {', '.join(extra)} (allowed: {', '.join(sorted(MODEL_KEYS))})")
        if not name.strip():
            problems.append(f"{where}: model_name is required")
        params = model.get("litellm_params")
        if not isinstance(params, Mapping) or not str(params.get("model", "")).strip():
            problems.append(f"{where}: litellm_params with at least model:")
        elif set(params) & ROLE_PARAMS:
            problems.append(f"{where}: never {' or '.join(sorted(set(params) & ROLE_PARAMS))} in the inventory: "
                            "write server: (a model server) or key: (a provider key), the role adds them")
        if "model_info" in model and not isinstance(model["model_info"], Mapping):
            problems.append(f"{where}: model_info is a mapping")
        has_server, has_key = "server" in model, "key" in model
        if has_server == has_key:
            problems.append(f"{where}: exactly one of server: (a model server of the machine) or key: (a provider key)")
        elif has_server:
            if str(model["server"]) not in servers:
                problems.append(f"{where}: server {model['server']} is not in litellm_model_servers of this machine")
            if external:
                problems.append(f"{where}: an external instance (with keys:) only has external models, "
                                "the local ones go to the local instance (R66)")
        else:
            if str(model["key"]) not in keys:
                problems.append(f"{where}: key {model['key']} is not in keys: of the instance")
        if external and not name.startswith(EXTERNAL_PREFIX):
            problems.append(f"{where}: in an external instance every model is called {EXTERNAL_PREFIX}... (R66)")
        if not external and name.startswith(EXTERNAL_PREFIX):
            problems.append(f"{where}: {EXTERNAL_PREFIX}... says the model leaves the machine; this instance is local")
    duplicated = sorted({n for n in names if names.count(n) > 1})
    if duplicated:
        problems.append(f"models: repeated model_name {', '.join(duplicated)}")
    return problems


def litellm_problems(item, servers, guardrails=None) -> list[str]:
    """What is wrong with one instance; an empty list when it is fine.

    item: the instance of litellm_instances. servers: litellm_model_servers of its machine.
    guardrails: litellm_guardrails, the filters the role knows by name.
    """
    if not isinstance(item, Mapping):
        return ["the instance is not a mapping"]
    problems = []
    extra = sorted(set(item) - INSTANCE_KEYS)
    if extra:
        problems.append(f"unknown key {', '.join(extra)} (allowed: {', '.join(sorted(INSTANCE_KEYS))})")
    problems += server_problems(servers)
    by_name = _servers_by_name(servers)
    keys = item.get("keys", {})
    if not isinstance(keys, Mapping):
        problems.append("keys is a mapping: <environment variable>: <entry in infra_secrets>")
        keys = {}
    for var, entry in keys.items():
        if not VAR_RE.match(str(var)) or str(var) == MASTER_VAR or str(var).startswith("LITELLM_"):
            problems.append(f"keys: {var} must be an environment variable like OPENROUTER_API_KEY, not LITELLM_...")
        if not ENTRY_RE.match(str(entry)):
            problems.append(f"keys: {entry} must be the name of an entry in infra_secrets")
    external = len(keys) > 0
    problems += _model_problems(item, by_name, external)
    egress = (item.get("networking") or {}).get("egress", False) if isinstance(item.get("networking"), Mapping) else False
    if not external and egress is True:
        problems.append("a local instance (without keys:) cannot have egress: true: give it only its model servers, "
                        "like egress: [\"172.17.0.1/32\"] (R66)")
    if _is_list(egress):
        nets = []
        for value in egress:
            try:
                nets.append(ipaddress.ip_network(str(value), strict=False))
            except ValueError:
                pass  # reported by egress_problems
        for name in sorted(litellm_used_servers(item)):
            server = by_name.get(name)
            if not server:
                continue
            try:
                host = ipaddress.ip_address(str(server.get("host")))
            except ValueError:
                continue
            if not any(host in net for net in nets):
                problems.append(f"its model server {name} ({host}) is not in networking.egress: it could not reach it")
    if not external and egress is False:
        problems.append("networking.egress is required: the addresses of its model servers, like [\"172.17.0.1/32\"]")
    names = item.get("guardrails", [])
    if not _is_list(names):
        problems.append("guardrails is a list of names, like [personal-data]")
    else:
        known = set(guardrails or {})
        unknown = [str(n) for n in names if str(n) not in known]
        if unknown:
            problems.append(f"guardrails: unknown {', '.join(unknown)} (known: {', '.join(sorted(known)) or 'none'})")
    if str(item.get("log_level", "INFO")) not in LOG_LEVELS:
        problems.append(f"log_level one of {', '.join(LOG_LEVELS)}")
    for key, default in (("request_timeout", 600), ("graceful_shutdown", 60), ("workers", 1)):
        value = item.get(key, default)
        if isinstance(value, bool) or not str(value).isdigit() or int(value) < 1:
            problems.append(f"{key} a whole number above 0")
    if not isinstance(item.get("metrics", True), bool):
        problems.append("metrics is true or false")
    problems += _extra_problems(item)
    return problems


def litellm_used_servers(item) -> set[str]:
    """The names of the model servers the models of an instance use."""
    models = item.get("models", []) if isinstance(item, Mapping) else []
    return {str(m["server"]) for m in models if isinstance(m, Mapping) and "server" in m} if _is_list(models) else set()


def litellm_secret_env(item, servers, master_entry) -> list[dict]:
    """The secrets of the container, each {var, entry}: the master key, the key of each model
    server it uses and each provider key. entry is the name in infra_secrets, without the
    environment."""
    by_name = _servers_by_name(servers)
    found = [{"var": MASTER_VAR, "entry": str(master_entry)}]
    for name in sorted(litellm_used_servers(item)):
        if name in by_name:
            found.append({"var": _server_var(name), "entry": str(by_name[name]["secret"])})
    for var, entry in sorted((item.get("keys") or {}).items()):
        found.append({"var": str(var), "entry": str(entry)})
    return found


def _model(model: Mapping, servers: dict) -> dict:
    params = dict(model["litellm_params"])
    if "server" in model:
        server = servers[str(model["server"])]
        path = str(server.get("path", "/v1")).rstrip("/")
        params["api_base"] = f"http://{server['host']}:{int(server['port'])}{path}"
        params["api_key"] = f"os.environ/{_server_var(model['server'])}"
    else:
        params["api_key"] = f"os.environ/{model['key']}"
    out = {"model_name": str(model["model_name"]), "litellm_params": params}
    if "model_info" in model:
        out["model_info"] = dict(model["model_info"])
    return out


def litellm_config(item, servers, guardrails, request_timeout, metrics) -> dict:
    """The config.yaml of one instance (https://docs.litellm.ai/docs/proxy/configs).

    Only for an instance without problems (litellm_problems). guardrails: litellm_guardrails.
    """
    by_name = _servers_by_name(servers)
    litellm_settings = dict(item.get("litellm_settings_extra") or {})
    callbacks = list(litellm_settings.pop("callbacks", []) or [])
    if metrics:
        callbacks.append("prometheus")
        litellm_settings["prometheus_exclude_labels"] = list(CALLER_LABELS)
    if callbacks:
        litellm_settings["callbacks"] = callbacks
    litellm_settings.update({
        "request_timeout": int(request_timeout),
        # No prompt or answer to any logging destination (section 4).
        "turn_off_message_logging": True,
        "json_logs": True,
    })
    general_settings = dict(item.get("general_settings_extra") or {})
    general_settings.update({
        "master_key": f"os.environ/{MASTER_VAR}",
        # tailscale serve forwards TCP: no proxy sends headers with the client (section 4).
        "trusted_proxy_ranges": [],
    })
    config = {
        "model_list": [_model(m, by_name) for m in item["models"]],
        "litellm_settings": litellm_settings,
        "general_settings": general_settings,
    }
    router_settings = dict(item.get("router_settings_extra") or {})
    if router_settings:
        config["router_settings"] = router_settings
    names = list(item.get("guardrails") or [])
    if names:
        config["guardrails"] = [
            {"guardrail_name": str(n), "litellm_params": dict(guardrails[str(n)])} for n in names
        ]
    return config


def litellm_probe_url(server) -> dict:
    """{name, url} of a model server: the list of models of its API, which any OpenAI-compatible
    server has; asked from inside the container of LiteLLM (roles/litellm/tasks/main.yml)."""
    path = str(server.get("path", "/v1")).rstrip("/")
    return {"name": str(server["name"]), "url": f"http://{server['host']}:{int(server['port'])}{path}/models"}


class FilterModule:
    def filters(self):
        return {
            "litellm_problems": litellm_problems,
            "litellm_secret_env": litellm_secret_env,
            "litellm_config": litellm_config,
            "litellm_used_servers": lambda item: sorted(litellm_used_servers(item)),
            "litellm_probe_url": litellm_probe_url,
        }
