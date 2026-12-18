from __future__ import annotations

# Secrets
"""Environment configuration and lazy provider registration."""

import os as os
import re as re
from pathlib import Path as Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SECRETS_FILE = PROJECT_ROOT / ".env"
_ENV_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def load_project_secrets(path: Path = DEFAULT_SECRETS_FILE) -> bool:
    """Load simple ``KEY=VALUE`` entries without overriding the process environment.

    Direct Python entry points use the same ``.env`` configuration as the launcher.
    Values are treated as data; shell substitutions are not evaluated.
    """
    if not path.is_file():
        return False

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if not _ENV_KEY.fullmatch(key):
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        os.environ.setdefault(key, value)
    return True


# Catalog policy
"""Leaderboard status of catalog cells, independent of user connection YAMLs.

Per-model settings no external source supplies (routes, measured context accounting) are
declared by each API's driver class as ``model_defaults``; a model's wire options are its YAML's
provider_options. The native output limit is the connection YAML's; only the generic litellm API,
whose model ids are LiteLLM's own, takes an undeclared one from LiteLLM's bundled model map (see
litellm_output_limit). reasoning_effort is the connection YAML's value, passed through for the
driver or provider to accept or reject. Pricing is not inferred here; unreported cost remains
unknown.
"""

CATALOG_POLICY = {
    # JEV is a text-only choice model, and its scores are not pooled with the screenshot
    # leaderboard.
    ("jev_decisions", "typesafe/jev-1.13"): {
        "benchmark_eligible": False,
        "comparison_scope": "experimental_system",
    },
    # Candidate enumeration and composition are a system-level policy.
    ("openai_decisions", "openai/gpt-6-luna-decisions"): {
        "benchmark_eligible": False,
        "comparison_scope": "experimental_system",
    },
}


# Model definitions
"""One connection schema for every built-in model and user model."""

import re as re
from copy import deepcopy as deepcopy
from pathlib import Path as Path
from urllib.parse import urlsplit as urlsplit

import yaml

from functools import lru_cache

from realtime_framework.entity.config import merge_streaming_settings
from realtime_framework.entity.context_policy import ContextLayers, layer_error, resolve_context

# The removed context_preset, refused wherever it is set.
CONTEXT_PRESET_REMOVED = (
    "context_preset was removed; set the model's context settings in a context section "
    "(kimi_k3 was context: {reasoning_replay: true}); see docs/reference.md"
)


_LITELLM = "realtime_framework.providers.litellm:"

# The adapter_type of a ModelConfig is one of these keys, each naming its driver class
# ("package.module:Class"), imported when the API is first looked up (loading the catalog looks
# up every API a model YAML names), or an external driver (below).
# The class declares the API's capabilities, deployment, compat flags and per-model defaults;
# adding a protocol means adding a driver module and one row here.
APIS = {
    "litellm": _LITELLM + "DirectLiteLLMDriver",
    "chat_completions": _LITELLM + "ChatCompletionsDriver",
    "openrouter": _LITELLM + "OpenRouterDriver",
    "anthropic_messages": _LITELLM + "AnthropicMessagesDriver",
    "moonshot": _LITELLM + "MoonshotDriver",
    "openai_realtime": "realtime_framework.providers.openai.realtime:OpenAIRealtimeDriver",
    "gemini_live": "realtime_framework.providers.gemini.live:GeminiLiveDriver",
    # OpenRouter Decisions API (choice questions), wall clock only.
    "jev_decisions": "realtime_framework.providers.jev.decisions:JevDecisionsClient",
    # OpenAI Decisions models through OpenRouter's Decisions API, wall clock only.
    "openai_decisions": "realtime_framework.providers.openai.decisions:OpenAIDecisionsClient",
}
DEFAULT_EFFORTS = ["provider_default", "none", "minimal", "low", "medium", "high", "xhigh", "max"]
# A model YAML may instead name a driver class kept outside the repository, as endpoint.api
# "package.module:Class"; registered names contain no colon.
_EXTERNAL_DRIVER = re.compile(
    r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*:[A-Za-z_][A-Za-z0-9_]*"
)


def is_external_driver(api) -> bool:
    """Whether an API names an external driver class ("package.module:Class")."""
    return isinstance(api, str) and _EXTERNAL_DRIVER.fullmatch(api) is not None


def api_reasoning_efforts(api: str) -> list[str]:
    """Effort labels an API accepts; model-specific support is left to the driver and provider.

    `fixed` records a model whose reasoning is not configurable, so no setting is sent.
    """
    if adapter_class(api).capabilities.accepts_reasoning_effort:
        return [*DEFAULT_EFFORTS, "fixed"]
    return ["fixed"]


@lru_cache(maxsize=1)
def _litellm_model_map() -> dict:
    """LiteLLM's bundled model map, read from the pinned package's own file, so the limits read
    here stay fixed by the locked version.

    Locating that file imports litellm (importlib.resources imports the package), which
    import_litellm does first, so that importing it neither loads a .env nor fetches a map.
    """
    import json
    from importlib.resources import files

    from realtime_framework.providers.litellm import import_litellm

    try:
        import_litellm()
        text = files("litellm").joinpath("model_prices_and_context_window_backup.json").read_text()
    except (ModuleNotFoundError, FileNotFoundError):
        return {}
    return json.loads(text)


def litellm_output_limit(api: str, model: str) -> int | None:
    """Return LiteLLM's max_output_tokens for an API's model id, or None when unlisted."""
    provider = adapter_class(api).deployment.litellm_provider
    if provider is None:
        return None
    if not provider:
        provider = model.partition("/")[0]
    model_map = _litellm_model_map()
    for name in (model if model.startswith(provider + "/") else f"{provider}/{model}", model):
        info = model_map.get(name)
        if isinstance(info, dict) and info.get("litellm_provider") == provider:
            limit = info.get("max_output_tokens")
            if type(limit) is int and limit > 0:
                return limit
    return None


def resolve_output_limit(definition: dict, declared: int | None = None) -> None:
    """Set the native output limit: the endpoint's declaration, else LiteLLM's map for an API
    whose deployment names a LiteLLM provider (the generic litellm API)."""
    if declared is not None:
        definition["native_output_limit"] = declared
        definition["native_output_limit_source"] = "endpoint"
        return
    limit = litellm_output_limit(definition["adapter_type"], definition["model_name"])
    if limit is not None:
        definition["native_output_limit"] = limit
        definition["native_output_limit_source"] = "litellm"


def validate_connection(connection):
    if not isinstance(connection, dict):
        raise ValueError("endpoint must be a mapping")  # noqa: TRY004
    settings = dict(connection)
    allowed = {
        "api", "model", "base_url", "api_key_env", "stream", "include_usage",
        "revision", "upstream_provider", "native_output_limit",
    }
    unknown = set(settings) - allowed
    if unknown:
        raise ValueError(f"Unknown endpoint fields: {sorted(unknown)}; keep API keys in .env")
    if "model" not in settings:
        raise ValueError("endpoint requires model")
    for name, value in settings.items():
        if name in {"stream", "include_usage"}:
            if type(value) is not bool:
                raise ValueError(f"endpoint.{name} must be true or false")
        elif name == "native_output_limit":
            if type(value) is not int or value <= 0:
                raise ValueError("endpoint.native_output_limit must be a positive integer")
        elif not isinstance(value, str) or not value.strip() or any(c in value for c in "\n\r\t\0"):
            raise ValueError(f"endpoint.{name} must be a nonempty single-line string")
    api = settings.get("api", "chat_completions")
    if is_external_driver(api):
        # A framework class is reached by its registered name, which keeps the name's rules.
        module = api.partition(":")[0]
        if module.partition(".")[0] == "realtime_framework":
            names = [name for name, target in APIS.items() if target == api]
            use = f"endpoint.api: {names[0]}" if names else f"one of {list(APIS)}"
            raise ValueError(f"endpoint.api {api!r} is a framework class; use {use}")
    elif ":" in api:
        raise ValueError(
            f'endpoint.api {api!r} is neither a registered API nor a "package.module:Class" target'
        )
    elif api not in APIS:
        raise ValueError(f"endpoint.api must be one of {list(APIS)}")
    if api == "litellm" and not all(settings["model"].partition("/")[::2]):
        raise ValueError("LiteLLM models use provider/model-id names")
    if api == "chat_completions" and "base_url" not in settings:
        raise ValueError("endpoint.base_url is required for chat_completions")
    if "base_url" in settings:
        url = urlsplit(settings["base_url"])
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError(
                "endpoint.base_url must be an HTTP(S) API prefix without credentials"
            )
        settings["base_url"] = settings["base_url"].rstrip("/")
    if not re.fullmatch(
        r"[A-Za-z_][A-Za-z0-9_]*", settings.get("api_key_env", "OPENAI_API_KEY")
    ):
        raise ValueError("endpoint.api_key_env must name an environment variable")
    if api != "chat_completions" and {"stream", "include_usage"} & settings.keys():
        raise ValueError("stream/include_usage are transport options for chat_completions only")
    # Where the deployment requires one, it may come from the driver's model_defaults instead
    # (_load_entries).
    if (
        "upstream_provider" in settings
        and not adapter_class(api).deployment.requires_upstream_provider
    ):
        raise ValueError(f"The {api} API takes no upstream_provider")
    return settings


def bridge_definition(key):
    """Placeholder entry for the launcher's inline-endpoint keys (remote-vlm, litellm-vlm)."""
    api = "litellm" if key == "litellm-vlm" else "chat_completions"
    deployment = adapter_class(api).deployment
    return {
        "key": key,
        "family": deployment.family,
        "provider": deployment.provider,
        "adapter_type": api,
        "model_name": key,
        "key_env": deployment.key_env,
        "reasoning_efforts": api_reasoning_efforts(api),
        "defaults": {
            "temperature_policy": "provider_default",
            "reasoning_effort": "provider_default",
        },
    }


# Presets whose external driver package is not installed here, by model name: the reason a run of
# one is refused. Such a preset (a submitter's, merged for review) leaves every other model usable.
NOT_INSTALLED: dict[str, str] = {}


def _driver_not_installed(api) -> bool:
    from importlib.util import find_spec

    return is_external_driver(api) and find_spec(api.partition(":")[0].partition(".")[0]) is None


def not_installed_hint(key: str) -> str:
    """The reason a model name is unknown because its external driver is not installed, or ''."""
    reason = NOT_INSTALLED.get(key)
    return f" ({reason})" if reason else ""


def load_definitions(directory):
    result = []
    seen = {"remote-vlm", "litellm-vlm"}
    for filename, value in [
        (p.name, yaml.safe_load(p.read_text())) for p in sorted(Path(directory).glob("*.yaml"))
    ]:
        if not isinstance(value, dict):
            raise ValueError(f"{filename}: model definition must be a mapping")  # noqa: TRY004
        if "context_preset" in value:
            raise ValueError(f"{filename}: {CONTEXT_PRESET_REMOVED}")
        if (
            set(value) - {
                "endpoint", "reasoning_effort", "reasoning_efforts", "provider_options",
                "context", "streaming",
            }
            or "endpoint" not in value
        ):
            raise ValueError(
                f"{filename}: use an endpoint block, plus optional reasoning_effort, "
                "reasoning_efforts, provider_options, context and streaming"
            )
        key = Path(filename).stem
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", key) or key in seen:
            raise ValueError(f"{filename}: invalid, duplicate or reserved model name {key!r}")
        seen.add(key)
        settings = validate_connection(value["endpoint"])
        definition = bridge_definition("remote-vlm")
        definition.update(key=key)
        api = settings.get("api", "chat_completions")
        if _driver_not_installed(api):
            NOT_INSTALLED[key] = (
                f"{filename}: its external driver {api!r} is not installed; install its package "
                "into this environment (uv pip install -e /path/to/the-driver)"
            )
            continue
        try:
            driver = adapter_class(api)
        except ValueError as exc:  # an external driver that cannot be imported or is incomplete
            raise ValueError(f"{filename}: endpoint.api {exc}") from exc
        model_defaults = driver.model_defaults.get(settings["model"])
        profile = {} if model_defaults is None else {"defaults": deepcopy(model_defaults)}
        profile.update(CATALOG_POLICY.get((api, settings["model"]), {}))
        definition.update(
            adapter_type=api,
            family=driver.deployment.family,
            provider=driver.deployment.provider,
            model_name=settings["model"],
            api_base_url=settings.get("base_url"),
            key_env=settings.get("api_key_env", driver.deployment.key_env),
            reasoning_efforts=api_reasoning_efforts(api),
            **profile,
        )
        resolve_output_limit(definition, settings.get("native_output_limit"))
        definition.setdefault("defaults", {})
        definition["defaults"].setdefault("temperature_policy", "provider_default")
        definition["defaults"]["model_revision"] = settings.get("revision")
        if api == "chat_completions":
            definition["defaults"]["chat_stream"] = settings.get("stream", True)
            if "include_usage" in settings:
                definition["defaults"]["chat_include_usage"] = settings["include_usage"]
        if "upstream_provider" in settings:
            definition["defaults"]["upstream_provider"] = settings["upstream_provider"]
        if "provider_options" in value:
            # Checked against the driver's compat before the run (providers/preflight.py
            # check_provider_options), as options that come another way are.
            if not driver.compat.provider_options:
                raise ValueError(f"{filename}: the {api} API takes no provider_options")
            if not isinstance(value["provider_options"], dict):
                raise ValueError(f"{filename}: provider_options must be a mapping")
            if "history_format" in value["provider_options"]:
                raise ValueError(
                    f"{filename}: provider_options.history_format was removed; set "
                    "tool_call_history in the context section instead (context: "
                    "{tool_call_history: tool_transcript})"
                )
            definition["defaults"]["provider_options"] = dict(value["provider_options"])
        if "reasoning_efforts" in value:
            # The efforts this model takes, some of its API's: a model may reject a setting its
            # API sends.
            narrowed = value["reasoning_efforts"]
            if (
                not isinstance(narrowed, list)
                or not narrowed
                or any(effort not in definition["reasoning_efforts"] for effort in narrowed)
                or len(set(narrowed)) != len(narrowed)
            ):
                raise ValueError(
                    f"{filename}: reasoning_efforts must be distinct values among "
                    f"{definition['reasoning_efforts']}"
                )
            definition["reasoning_efforts"] = narrowed
        effort = value.get(
            "reasoning_effort",
            "provider_default" if driver.capabilities.accepts_reasoning_effort else "fixed",
        )
        if not isinstance(effort, str) or effort not in definition["reasoning_efforts"]:
            raise ValueError(
                f"{filename}: reasoning_effort must be one of {definition['reasoning_efforts']}"
            )
        definition["defaults"]["reasoning_effort"] = effort
        # Nor may the driver's model_defaults name one (merged above).
        defaults = definition["defaults"]
        if "context_preset" in defaults:
            raise ValueError(f"{filename}: {CONTEXT_PRESET_REMOVED}")
        if "context" in value:
            # The settings a model may set, those that apply to its API (resolve_context).
            error = layer_error("model", api, value["context"])
            if error:
                raise ValueError(f"{filename}: context {error}")
            definition["context"] = dict(value["context"])
        if "streaming" in value:
            defaults["streaming"] = _streaming_settings(filename, api, driver, value["streaming"])
        result.append((filename, definition))
    return result


def _streaming_settings(filename: str, api: str, driver: type, settings) -> dict:
    """A model YAML's streaming settings: some of the keys its driver's streaming_settings
    declares, each a positive integer. Merged over the driver's, a sliding window that names both
    thresholds keeps fewer tokens than set it off (google.genai SlidingWindow.target_tokens)."""
    declared = getattr(driver, "streaming_settings", None)
    if declared is None:
        raise ValueError(f"{filename}: the {api} API takes no streaming settings")
    if not isinstance(settings, dict):
        raise ValueError(f"{filename}: streaming must be a mapping")  # noqa: TRY004
    unknown = set(settings) - set(declared)
    if unknown:
        raise ValueError(
            f"{filename}: unknown streaming settings {sorted(unknown)}; the {api} API takes "
            f"{sorted(declared)}"
        )
    for name, setting in settings.items():
        if type(setting) is not int or setting <= 0:
            raise ValueError(f"{filename}: streaming.{name} must be a positive integer")
    merged = merge_streaming_settings(driver, settings)
    if (
        {"compression_target_tokens", "compression_trigger_tokens"} <= merged.keys()
        and merged["compression_target_tokens"] >= merged["compression_trigger_tokens"]
    ):
        raise ValueError(
            f"{filename}: streaming.compression_target_tokens must be below "
            "compression_trigger_tokens"
        )
    return dict(settings)


# Factory
"""Lazy driver resolution: the one lookup of an API's driver class, registered or external.

Only the selected implementation is imported, so optional SDKs never affect other APIs.
"""

import inspect as inspect
from importlib import import_module as import_module

from realtime_framework.entity.model import (
    ChoiceClient,
    Compat,
    Deployment,
    ModelEncoder,
    RealtimeCapabilities,
    SessionEncoder,
    StatelessEncoder,
    interface_methods,
)

_DRIVER_DECLARATIONS = (
    ("capabilities", RealtimeCapabilities),
    ("deployment", Deployment),
    ("compat", Compat),
    ("model_defaults", dict),
)
# What the native-streaming agent pushes frames and asks for replies with
# (harnesses/streaming/agent.py).
_STREAMING_METHODS = ("push_frame", "request_reply")


def adapter_class(adapter_type: str) -> type[ModelEncoder]:
    """Resolve one driver without importing unrelated provider stacks."""
    if adapter_type in APIS:
        return _driver_class(APIS[adapter_type])
    if is_external_driver(adapter_type):
        return _external_class(adapter_type)
    raise ValueError(f"Unknown adapter type: {adapter_type!r}")


def _driver_class(target: str) -> type:
    module_name, class_name = target.split(":", 1)
    implementation = getattr(import_module(module_name), class_name)
    if not isinstance(implementation, type):
        raise TypeError(f"Registered driver {target!r} is not a class")
    return implementation


def _external_class(target: str) -> type:
    """Import an external driver from the current environment and check its declarations."""
    module_name, _, class_name = target.partition(":")
    try:
        module = import_module(module_name)
    except ImportError as exc:
        raise ValueError(
            f"{target!r}: cannot import module {module_name!r}: {type(exc).__name__}: {exc}"
        ) from exc
    if not hasattr(module, class_name):
        raise ValueError(f"{target!r}: module {module_name!r} has no attribute {class_name!r}")
    driver = getattr(module, class_name)
    if not isinstance(driver, type):
        raise ValueError(f"{target!r} is not a class")  # noqa: TRY004
    _check_driver(target, driver)
    return driver


def _check_driver(target: str, driver: type) -> None:
    """Check that a driver class has what the catalog, the pre-run checks, the harness and the
    runtime read from it, and takes what the harness builds it with; registered drivers meet the
    same contract."""
    # The runtime manages a SessionEncoder's session and only aborts a StatelessEncoder
    # (harnesses/default/context.py RealtimeRuntime): a driver is exactly one of them.
    stateless, session = issubclass(driver, StatelessEncoder), issubclass(driver, SessionEncoder)
    if not stateless and not session:
        raise ValueError(
            f"{target!r} is not a model encoder: subclass StatelessEncoder or SessionEncoder"
        )
    if stateless and session:
        raise ValueError(f"{target!r} subclasses both StatelessEncoder and SessionEncoder")
    interface = SessionEncoder if session else StatelessEncoder
    missing = [name for name in interface_methods(interface) if name in driver.__abstractmethods__]
    if missing:
        raise ValueError(f"{target!r} is not a model encoder: missing {', '.join(missing)}")
    try:
        inspect.signature(driver).bind(None, clock=None)
    except TypeError as exc:
        raise ValueError(
            f"{target!r} cannot be built as {driver.__name__}(config, clock=clock): {exc}"
        ) from None
    for name, kind in _DRIVER_DECLARATIONS:
        if not isinstance(getattr(driver, name, None), kind):
            declaration = f"a {kind.__name__} class attribute"
            raise ValueError(f"{target!r} declares no {name} ({declaration})")  # noqa: TRY004
    if "streaming" in driver.capabilities.interaction_modes:
        # The native-streaming agent builds it so (harnesses/streaming/agent.py).
        try:
            inspect.signature(driver).bind(None, clock=None, streaming=True)
        except TypeError as exc:
            raise ValueError(
                f"{target!r} declares streaming but cannot be built as "
                f"{driver.__name__}(config, clock=clock, streaming=True): {exc}"
            ) from None
        if not isinstance(getattr(driver, "streaming_settings", None), dict):
            raise ValueError(
                f"{target!r} declares streaming but no streaming_settings (a dict class attribute)"
            )
        # Held to what a model YAML's are, which replace them.
        _streaming_settings(repr(target), target, driver, driver.streaming_settings)
        for method in _STREAMING_METHODS:
            if not callable(getattr(driver, method, None)):
                raise ValueError(  # noqa: TRY004
                    f"{target!r} declares streaming but has no {method}()"
                )
    if driver.capabilities.action_channel == "choice":
        for method in interface_methods(ChoiceClient):
            if not callable(getattr(driver, method, None)):
                raise ValueError(  # noqa: TRY004
                    f"{target!r} declares the choice action channel but has no {method}()"
                )
    if session and hasattr(driver, "request_context_status"):
        raise ValueError(
            f"{target!r} has request_context_status() on a session encoder, whose context the "
            "runtime cannot archive"
        )


# Catalog
"""Load model connection YAMLs and resolve API facts from the driver classes.

Every file in configs/models uses the same endpoint schema. Its filename is the
catalog identifier. Users configure connections, reasoning effort and the efforts a model takes,
wire options (provider_options) and the model's context settings; the drivers' model_defaults add
what no YAML states. The loader imports the driver module of each API it reads, an external
driver's included, with what those modules import (the OpenAI SDK, websockets and Pillow among
them), and reading LiteLLM's model map imports litellm (_litellm_model_map). The Gemini SDK is
imported only when its driver is constructed.
"""

import difflib as difflib
import sys as sys
from dataclasses import dataclass as dataclass
from dataclasses import field as field
from typing import Optional as Optional
from realtime_framework.entity.config import ModelConfig


# All maintained runs omit temperature and use the provider default.
TEMPERATURE_POLICIES = frozenset({"provider_default"})
# The connection YAMLs, the user's own (external drivers included) beside the built-in presets.
MODELS_DIR = PROJECT_ROOT / "configs" / "models"


from realtime_framework.entity.model import ModelSpec as ModelEntry


# --- the catalog ------------------------------------------------------------
def _load_entries() -> list[ModelEntry]:
    """Load the shared connection schema; filenames are model identifiers."""
    import sys as sys
    from pathlib import Path as Path

    root = Path(__file__).resolve().parents[2]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    out: list[ModelEntry] = []
    definitions = load_definitions(MODELS_DIR)
    definitions += [
        (key, bridge_definition(key)) for key in ("remote-vlm", "litellm-vlm")
    ]
    for _fname, d in definitions:
        d = dict(d)
        defaults = dict(d.get("defaults") or {})
        if "max_output_tokens" in defaults:
            raise ValueError(
                f"{_fname}: max_output_tokens was removed; benchmark output is governed by B"
            )
        if "native_output_limit" in defaults:
            raise ValueError(f"{_fname}: native_output_limit must be top-level capability metadata")
        if "temperature" in defaults:
            raise ValueError(
                f"{_fname}: temperature must be omitted; all models use the provider default"
            )
        reasoning_efforts = d.get("reasoning_efforts")
        if (
            not isinstance(reasoning_efforts, list)
            or not reasoning_efforts
            or any(not isinstance(value, str) or not value for value in reasoning_efforts)
            or len(set(reasoning_efforts)) != len(reasoning_efforts)
        ):
            raise ValueError(
                f"{_fname}: reasoning_efforts must be a non-empty list of unique strings"
            )
        default_effort = defaults.get("reasoning_effort")
        if default_effort not in reasoning_efforts:
            raise ValueError(
                f"{_fname}: defaults.reasoning_effort={default_effort!r} is not in "
                f"reasoning_efforts={reasoning_efforts!r}"
            )
        d["reasoning_efforts"] = tuple(reasoning_efforts)
        temperature_policy = defaults.get("temperature_policy")
        if temperature_policy not in TEMPERATURE_POLICIES:
            raise ValueError(
                f"{_fname}: defaults.temperature_policy must be one of "
                f"{sorted(TEMPERATURE_POLICIES)}"
            )
        defaults["temperature"] = None
        upstream_provider = defaults.get("upstream_provider")
        api = d["adapter_type"]
        if adapter_class(api).deployment.requires_upstream_provider:
            if not isinstance(upstream_provider, str) or not upstream_provider.strip():
                raise ValueError(f"{_fname}: the {api} API requires endpoint.upstream_provider")
            defaults["upstream_provider"] = upstream_provider.strip()
        elif upstream_provider is not None:
            raise ValueError(f"{_fname}: the {api} API takes no upstream_provider")
        d["defaults"] = defaults
        d["python_env"] = os.environ.get("REALTIMEBENCH_PYTHON") or sys.executable
        # Bridge keys are placeholders; the trial launcher supplies the actual endpoint.
        if d["key"] == "remote-vlm":
            d["key_env"] = os.environ.get("STREAM_CHAT_API_KEY_ENV", d["key_env"])
            d["model_name"] = os.environ.get("BENCHMARK_MODEL") or d["model_name"]
            d["api_base_url"] = os.environ.get("BENCHMARK_BASE_URL") or None
        if d["key"] == "litellm-vlm":
            d["key_env"] = os.environ.get("BENCHMARK_LITELLM_KEY_ENV") or None
            d["model_name"] = os.environ.get("BENCHMARK_LITELLM_MODEL") or d["model_name"]
            d["api_base_url"] = os.environ.get("BENCHMARK_LITELLM_API_BASE") or None
        if d["key"] in {"remote-vlm", "litellm-vlm"}:
            resolve_output_limit(d)
        out.append(ModelEntry(**d))
    return out


from collections.abc import Mapping
from functools import lru_cache


@lru_cache(maxsize=1)
def _catalog_entries():
    # Resolve endpoint overrides and secrets before the first model lookup.
    return {entry.key: entry for entry in _load_entries()}


class _LazyCatalog(Mapping):
    def __getitem__(self, key):
        return _catalog_entries()[key]

    def __iter__(self):
        return iter(_catalog_entries())

    def __len__(self):
        return len(_catalog_entries())


CATALOG = _LazyCatalog()


# --- helper API the rest of the codebase consumes ---------------------------
def get(key: str) -> ModelEntry:
    """Look up a catalog entry by key. Raises KeyError with a 'did you mean' hint."""
    if key in CATALOG:
        return CATALOG[key]
    if key in NOT_INSTALLED:
        raise KeyError(NOT_INSTALLED[key])
    hint = difflib.get_close_matches(key, CATALOG.keys(), n=3)
    suffix = f" — did you mean {hint}?" if hint else f" — known keys: {sorted(CATALOG)}"
    raise KeyError(f"unknown model key {key!r}{suffix}")


def has(key: str) -> bool:
    return key in CATALOG


def keys(family: Optional[str] = None, provider: Optional[str] = None) -> list[str]:
    """List catalog keys, optionally filtered by family and/or provider (insertion order)."""
    out = []
    for e in CATALOG.values():
        if e.key in {"remote-vlm", "litellm-vlm"}:
            continue
        if family is not None and e.family != family:
            continue
        if provider is not None and e.provider != provider:
            continue
        out.append(e.key)
    return out


def vendor(key: str) -> str:
    """Return who makes the entry's model: its model id prefix, else its API's vendor."""
    entry = get(key)
    if "/" in entry.model_name:
        return entry.model_name.split("/", 1)[0]
    return adapter_class(entry.adapter_type).deployment.vendor or entry.provider


def python_env(key: str) -> str:
    """Return the Python interpreter configured for model subprocesses."""
    return get(key).python_env


def benchmark_eligible(key: str) -> bool:
    """Whether a catalog cell may run in the maintained leaderboard workflow."""
    return bool(get(key).benchmark_eligible)


def reasoning_efforts(key: str) -> tuple[str, ...]:
    """Return the model-native reasoning effort values accepted by a catalog entry."""
    return get(key).reasoning_efforts


def validate_reasoning_effort(key: str, value: str) -> str:
    """Return a supported model-native effort value or raise a model-specific error."""
    supported = reasoning_efforts(key)
    if value not in supported:
        raise ValueError(f"{key} reasoning_effort must be one of {list(supported)}, got {value!r}")
    return value


def to_model_config(key: str, *, context: ContextLayers | None = None, **overrides) -> ModelConfig:
    """Build a ModelConfig for a catalog key, layering: entry.defaults < overrides.

    The context settings are resolved once from the defaults file, the experiment file of
    ``context``, the model's YAML and the command line of ``context``, in that order
    (resolve_context).

    Runtime overrides such as fps win over entry defaults. Provider-default temperature
    and each entry's upstream provider are
    fixed capability/transport metadata. The native output limit is model capability metadata rather
    than a run budget. adapter_type/model_name/api_base_url come from the entry; api_key stays None
    (each adapter resolves its own key_env at backend setup).
    """
    e = get(key)
    context = context or ContextLayers()
    if "temperature" in overrides:
        raise ValueError("temperature must be omitted; all models use the provider default")
    if "temperature_policy" in overrides:
        raise ValueError("temperature_policy is fixed by the catalog entry")
    if "upstream_provider" in overrides:
        raise ValueError("upstream_provider is fixed by the catalog entry")
    if "native_output_limit" in overrides:
        raise ValueError("native_output_limit is endpoint capability metadata, not a run override")
    fields = {**e.defaults, **overrides}
    if key == "litellm-vlm":
        fields["model_revision"] = os.environ.get("BENCHMARK_MODEL_REVISION") or None
    fields["api_key_env"] = e.key_env
    if fields.get("reasoning_effort") == "provider_default":
        fields["reasoning_effort"] = None
    if e.adapter_type == "chat_completions":
        if key == "remote-vlm":
            fields["model_revision"] = os.environ.get("BENCHMARK_MODEL_REVISION") or None
        for field in (
            "context_window_tokens",
            "context_counter",
            "context_image_tokens",
            "context_reserve_tokens",
        ):
            value = os.environ.get("BENCHMARK_" + field.upper())
            if value:
                fields[field] = value
        for field, env_name in (
            ("chat_stream", "STREAM_CHAT_STREAM"),
            ("chat_include_usage", "STREAM_CHAT_INCLUDE_USAGE"),
        ):
            if key == "remote-vlm" and env_name in os.environ:
                if os.environ[env_name] not in {"0", "1"}:
                    raise ValueError(f"{env_name} must be 0 or 1")
                fields[field] = os.environ[env_name] == "1"
    fields.setdefault("native_output_limit", e.native_output_limit)
    fields.setdefault("native_output_limit_source", e.native_output_limit_source)
    return ModelConfig(
        adapter_type=e.adapter_type,
        model_name=e.model_name,
        api_base_url=e.api_base_url,
        context=resolve_context(
            e.adapter_type,
            e.model_name,
            experiment=context.experiment,
            experiment_file=context.experiment_file,
            model_layer=e.context,
            run=context.run,
        ),
        **fields,
    )
