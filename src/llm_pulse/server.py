#!/usr/bin/env python3
"""Lightweight Linux + Multi-Engine LLM real-time telemetry server.

Zero-config dynamic discovery via /proc/net/tcp{,6} (no root, no docker.sock):
automatically discovers local host & Docker port-mapped LLM servers across:
  - vLLM        (/metrics: vllm:*)
  - SGLang      (/metrics: sglang:*)
  - llama.cpp   (/metrics: llamacpp:*)
  - Strata      (/v1/telemetry: schema_version=1)
  - Ollama      (/api/ps)
Plus optional MONITOR_EXTRA_URLS for remote/custom endpoints.

Hardware telemetry auto-adapts between unified-memory SoCs (NVIDIA GB10 / GH200)
and discrete NVIDIA GPUs (RTX / A100 / H100) as well as CPU-only hosts.
"""

from __future__ import annotations

import atexit
import ipaddress
import json
import math
import os
import re
import signal
import socket
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from datetime import date, datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

try:
    import pynvml  # type: ignore[import-untyped]
except Exception:
    pynvml = None

BIND_HOST = os.environ.get("LLM_PULSE_BIND", os.environ.get("MONITOR_BIND", "127.0.0.1"))
BIND_PORT = int(os.environ.get("LLM_PULSE_PORT", os.environ.get("MONITOR_PORT", "3001")))


def _parse_float_env(name: str, fallback_name: str, default: float, lo: float, hi: float) -> float:
    raw = os.environ.get(name, os.environ.get(fallback_name, str(default)))
    try:
        val = float(raw)
    except ValueError:
        return default
    if not math.isfinite(val) or val < lo or val > hi:
        return default
    return val


POLL_INTERVAL = _parse_float_env("LLM_PULSE_POLL_INTERVAL", "MONITOR_POLL_INTERVAL", 1.0, 0.25, 60.0)
DISCOVERY_INTERVAL = _parse_float_env("LLM_PULSE_DISCOVERY_INTERVAL", "MONITOR_DISCOVERY_INTERVAL", 5.0, 2.0, 120.0)
NEGATIVE_CACHE_TTL = 60.0
AUTH_NEGATIVE_CACHE_TTL = 3600.0  # avoid spamming 401 logs on auth-protected gateways like LiteLLM
HISTORY_LEN = 28
MAX_METRICS_BYTES = 4 * 1024 * 1024
MAX_CONCURRENT_REQUESTS = 16
REQUEST_TIMEOUT_S = 5.0
MAX_DISCOVERED_ENGINES = 16
SCAN_PORT_MIN = 1024
SCAN_PORT_MAX = 32767  # exclude Linux ephemeral/internal IPC range (32768-60999)

_DEFAULT_CIDRS = "127.0.0.0/8,::1/128"


def _parse_allowed_networks(raw: str) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    nets: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            nets.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            pass
    if not nets:
        nets = [ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("::1/128")]
    return nets


ALLOWED_NETWORKS = _parse_allowed_networks(
    os.environ.get("LLM_PULSE_ALLOWED_CIDRS", os.environ.get("MONITOR_ALLOWED_CIDRS", _DEFAULT_CIDRS))
)


def _parse_extra_urls(raw: str | None = None) -> list[str]:
    if raw is None:
        raw = os.environ.get("LLM_PULSE_EXTRA_URLS", os.environ.get("MONITOR_EXTRA_URLS", ""))
    out: list[str] = []
    for item in raw.split(","):
        u = item.strip().rstrip("/")
        if not u:
            continue
        p = urllib.parse.urlsplit(u)
        if p.scheme in ("http", "https") and p.hostname:
            base = f"{p.scheme}://{p.netloc}"
            if base not in out:
                out.append(base)
    return out


EXTRA_URLS = _parse_extra_urls()

PROM_LINE_RE = re.compile(
    r'^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{([^}]*)\})?\s+([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)$'
)
LABEL_KV_RE = re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)="((?:\\.|[^"\\])*)"')
DISK_DEV_RE = re.compile(r'^(nvme\d+n\d+|sd[a-z]+|vd[a-z]+)$')
CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")

BASE_DIR = Path(__file__).resolve().parent / "static"
INDEX_HTML = BASE_DIR / "index.html"
APP_JS = BASE_DIR / "app.js"
FONTS_DIR = BASE_DIR / "fonts"
ALLOWED_FONTS = {
    "jetbrains-mono-latin.woff2",
    "jetbrains-mono-latin-ext.woff2",
}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
USAGE_FLUSH_INTERVAL_S = 10.0


def _default_usage_db_path() -> Path:
    custom = os.environ.get("LLM_PULSE_DATA_DIR", os.environ.get("MONITOR_DATA_DIR", "")).strip()
    if custom:
        return Path(custom).expanduser() / "usage.db"
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else (Path.home() / ".local" / "share")
    return base / "llm-pulse" / "usage.db"

CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "img-src 'self' data:; "
    "base-uri 'none'; "
    "frame-ancestors 'none'"
)


def _clean_label(value: Any, limit: int = 80) -> str:
    return CTRL_RE.sub("", str(value or "")).strip()[:limit]


def _parse_labels(raw: str | None) -> dict[str, str]:
    if not raw:
        return {}
    out: dict[str, str] = {}
    for k, v in LABEL_KV_RE.findall(raw):
        out[k] = v.replace('\\"', '"').replace("\\\\", "\\")
    return out


def _http_get_ex(
    opener: urllib.request.OpenerDirector,
    url: str,
    *,
    accept: str = "*/*",
    timeout: float = 0.6,
    max_bytes: int = MAX_METRICS_BYTES,
) -> tuple[int, str, bytes] | str | None:
    """Returns (status, content_type, body), 'timeout' on non-HTTP hang, or None on HTTP/conn error."""
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "gb10-monitor/1.0"})
    try:
        with opener.open(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type", "")
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                return None
            return resp.status, ctype, raw
    except urllib.error.HTTPError as e:
        return e.code, "", b""
    except (TimeoutError, socket.timeout):
        return "timeout"
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            return "timeout"
        return None
    except Exception:
        return None


def _http_get(
    opener: urllib.request.OpenerDirector,
    url: str,
    *,
    accept: str = "*/*",
    timeout: float = 0.6,
    max_bytes: int = MAX_METRICS_BYTES,
) -> tuple[int, str, bytes] | None:
    res = _http_get_ex(opener, url, accept=accept, timeout=timeout, max_bytes=max_bytes)
    if not isinstance(res, tuple) or res[0] != 200:
        return None
    return res


def _decode_proc_ipv4(hex_addr: str) -> str:
    try:
        raw = bytes.fromhex(hex_addr)
        if len(raw) != 4:
            return "127.0.0.1"
        ip = socket.inet_ntop(socket.AF_INET, raw[::-1])
        return "127.0.0.1" if ip == "0.0.0.0" else ip
    except Exception:
        return "127.0.0.1"


def _decode_proc_ipv6(hex_addr: str) -> str | None:
    try:
        if len(hex_addr) != 32:
            return None
        words = [int(hex_addr[i : i + 8], 16) for i in range(0, 32, 8)]
        raw = b"".join(w.to_bytes(4, sys.byteorder) for w in words)
        addr = ipaddress.IPv6Address(raw)
        if addr.ipv4_mapped is not None:
            ip4 = str(addr.ipv4_mapped)
            return "127.0.0.1" if ip4 == "0.0.0.0" else ip4
        if addr.is_unspecified or addr.is_loopback:
            return "[::1]"
        if addr.is_link_local:
            return None
        return f"[{addr}]"
    except Exception:
        return None


def _is_valid_iso_date(value: str) -> bool:
    if not DATE_RE.match(value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _finite_float(val: Any, default: float = 0.0) -> float:
    if isinstance(val, bool) or val is None:
        return default
    try:
        f = float(val)
    except (TypeError, ValueError):
        return default
    return f if math.isfinite(f) and f >= 0.0 else default


def _finite_opt_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) and f >= 0.0 else None


def _safe_int(val: Any, default: int = 0) -> int:
    return int(round(_finite_float(val, float(default))))


def scan_local_listening_urls(exclude_port: int) -> list[str]:
    """Read /proc/net/tcp{,6} (no root, no docker.sock) for local listening ports."""
    v4_by_port: dict[int, str] = {}
    v6_by_port: dict[int, str] = {}

    # IPv4 sockets
    try:
        with open("/proc/net/tcp", "r", encoding="utf-8") as f:
            for line in f.readlines()[1:]:
                parts = line.split()
                if len(parts) < 4 or parts[3] != "0A":  # TCP_LISTEN
                    continue
                ip_hex, port_hex = parts[1].split(":")
                port = int(port_hex, 16)
                if port == exclude_port or not (SCAN_PORT_MIN <= port <= SCAN_PORT_MAX):
                    continue
                host = _decode_proc_ipv4(ip_hex)
                # Prefer loopback when a port binds both 127.0.0.1 and a LAN IP
                if port not in v4_by_port or host == "127.0.0.1":
                    v4_by_port[port] = host
    except Exception:
        pass

    # IPv6 sockets (dual-stack :: and IPv6-only listeners)
    try:
        with open("/proc/net/tcp6", "r", encoding="utf-8") as f:
            for line in f.readlines()[1:]:
                parts = line.split()
                if len(parts) < 4 or parts[3] != "0A":
                    continue
                ip_hex, port_hex = parts[1].split(":")
                port = int(port_hex, 16)
                if port == exclude_port or not (SCAN_PORT_MIN <= port <= SCAN_PORT_MAX):
                    continue
                host = _decode_proc_ipv6(ip_hex)
                if host is None:
                    continue
                if port not in v6_by_port or host in ("[::1]", "127.0.0.1"):
                    v6_by_port[port] = host
    except Exception:
        pass

    urls: list[str] = []
    for p in sorted(set(v4_by_port) | set(v6_by_port)):
        if p in v4_by_port:
            v4_url = f"http://{v4_by_port[p]}:{p}"
            urls.append(v4_url)
            v6_host = v6_by_port.get(p)
            if v6_host and v6_host not in ("[::1]", "127.0.0.1", v4_by_port[p]):
                urls.append(f"http://{v6_host}:{p}")
        else:
            urls.append(f"http://{v6_by_port[p]}:{p}")
    return urls


# ---------------------------------------------------------------------------
# Multi-backend metric parsers (vLLM, SGLang, llama.cpp, Strata, Ollama)
# ---------------------------------------------------------------------------


def parse_vllm_text(text: str) -> dict[str, Any] | None:
    wanted = {
        "vllm:num_requests_running",
        "vllm:num_requests_waiting",
        "vllm:kv_cache_usage_perc",
        "vllm:prompt_tokens_total",
        "vllm:prompt_tokens_cached_total",
        "vllm:prompt_tokens_by_source_total",
        "vllm:generation_tokens_total",
        "vllm:prefix_cache_queries_total",
        "vllm:prefix_cache_hits_total",
        "vllm:spec_decode_num_drafts_total",
        "vllm:spec_decode_num_draft_tokens_total",
        "vllm:spec_decode_num_accepted_tokens_total",
        "vllm:request_success_total",
    }
    sums: dict[str, float] = {}
    kv_per_replica: dict[tuple[str, str], float] = {}
    local_compute_prompt: float | None = None
    local_cache_hit_prompt: float | None = None
    finished_ok = 0.0
    finished_other = 0.0
    model_names: list[str] = []
    seen: set[str] = set()

    for line in text.splitlines():
        if not line or line[0] == "#" or not line.startswith("vllm:"):
            continue
        m = PROM_LINE_RE.match(line)
        if not m:
            continue
        name, raw_labels, raw_val = m.groups()
        if name not in wanted:
            continue
        try:
            val = float(raw_val)
        except ValueError:
            continue
        if not math.isfinite(val) or val < 0.0:
            continue

        labels = _parse_labels(raw_labels)
        mname = labels.get("model_name")
        if mname:
            cm = _clean_label(mname)
            if cm and cm not in model_names:
                model_names.append(cm)

        seen.add(name)
        if name == "vllm:kv_cache_usage_perc":
            rk = (labels.get("model_name", ""), labels.get("engine", "0"))
            kv_per_replica[rk] = min(1.0, val)
        elif name == "vllm:prompt_tokens_by_source_total":
            src = labels.get("source")
            if src == "local_compute":
                local_compute_prompt = (local_compute_prompt or 0.0) + val
            elif src == "local_cache_hit":
                local_cache_hit_prompt = (local_cache_hit_prompt or 0.0) + val
        elif name == "vllm:request_success_total":
            if labels.get("finished_reason", "") in ("stop", "length"):
                finished_ok += val
            else:
                finished_other += val
        else:
            sums[name] = sums.get(name, 0.0) + val

    if "vllm:prompt_tokens_total" not in seen or "vllm:generation_tokens_total" not in seen:
        return None

    cached_prompt_total: float | None = None
    if "vllm:prompt_tokens_cached_total" in seen:
        cached_prompt_total = sums.get("vllm:prompt_tokens_cached_total", 0.0)
    elif local_cache_hit_prompt is not None:
        cached_prompt_total = local_cache_hit_prompt

    return {
        "backend": "vllm",
        "model_name": model_names[0] if model_names else None,
        "running": int(round(sums.get("vllm:num_requests_running", 0.0))),
        "waiting": int(round(sums.get("vllm:num_requests_waiting", 0.0))),
        "kv_ratio": max(kv_per_replica.values()) if kv_per_replica else 0.0,
        "prompt_total": sums.get("vllm:prompt_tokens_total", 0.0),
        "local_compute_prompt": local_compute_prompt,
        "cached_prompt_total": cached_prompt_total,
        "gen_total": sums.get("vllm:generation_tokens_total", 0.0),
        "prefix_queries": sums.get("vllm:prefix_cache_queries_total", 0.0),
        "prefix_hits": sums.get("vllm:prefix_cache_hits_total", 0.0),
        "spec_drafts": sums.get("vllm:spec_decode_num_drafts_total", 0.0),
        "spec_draft_tokens": sums.get("vllm:spec_decode_num_draft_tokens_total", 0.0),
        "spec_accepted": sums.get("vllm:spec_decode_num_accepted_tokens_total", 0.0),
        "finished_ok": finished_ok,
        "finished_other": finished_other,
        "supports_tps": True,
    }


def parse_sglang_text(text: str) -> dict[str, Any] | None:
    wanted = {
        "sglang:num_running_reqs",
        "sglang:num_queue_reqs",
        "sglang:token_usage",
        "sglang:prompt_tokens_total",
        "sglang:generation_tokens_total",
        "sglang:cached_tokens_total",
        "sglang:cache_hit_rate",
    }
    sums: dict[str, float] = {}
    kv_vals: list[float] = []
    hit_rates: list[float] = []
    model_names: list[str] = []
    seen: set[str] = set()

    for line in text.splitlines():
        if not line or line[0] == "#" or not line.startswith("sglang:"):
            continue
        m = PROM_LINE_RE.match(line)
        if not m:
            continue
        name, raw_labels, raw_val = m.groups()
        if name not in wanted:
            continue
        try:
            val = float(raw_val)
        except ValueError:
            continue
        if not math.isfinite(val) or val < 0.0:
            continue
        labels = _parse_labels(raw_labels)
        mname = labels.get("model_name")
        if mname:
            cm = _clean_label(mname)
            if cm and cm not in model_names:
                model_names.append(cm)
        seen.add(name)
        if name == "sglang:token_usage":
            kv_vals.append(min(1.0, val))
        elif name == "sglang:cache_hit_rate":
            hit_rates.append(min(1.0, val))
        else:
            sums[name] = sums.get(name, 0.0) + val

    if not ({"sglang:generation_tokens_total", "sglang:num_running_reqs"} & seen):
        return None

    prompt_tot = sums.get("sglang:prompt_tokens_total", 0.0)
    has_cached_counter = "sglang:cached_tokens_total" in seen
    cached_tot = sums.get("sglang:cached_tokens_total", 0.0)
    return {
        "backend": "sglang",
        "model_name": model_names[0] if model_names else None,
        "running": int(round(sums.get("sglang:num_running_reqs", 0.0))),
        "waiting": int(round(sums.get("sglang:num_queue_reqs", 0.0))),
        "kv_ratio": max(kv_vals) if kv_vals else 0.0,
        "prompt_total": prompt_tot,
        "local_compute_prompt": max(0.0, prompt_tot - cached_tot) if has_cached_counter else None,
        "cached_prompt_total": cached_tot if has_cached_counter else None,
        "gen_total": sums.get("sglang:generation_tokens_total", 0.0),
        "prefix_queries": prompt_tot if has_cached_counter else 0.0,
        "prefix_hits": cached_tot if has_cached_counter else 0.0,
        "direct_prefix_hit_pct": round(hit_rates[0] * 100.0, 1) if (not has_cached_counter and hit_rates) else None,
        "spec_drafts": 0.0,
        "spec_draft_tokens": 0.0,
        "spec_accepted": 0.0,
        "finished_ok": 0.0,
        "finished_other": 0.0,
        "supports_tps": True,
    }


def parse_llamacpp_text(text: str) -> dict[str, Any] | None:
    wanted = {
        "llamacpp:prompt_tokens_total",
        "llamacpp:tokens_predicted_total",
        "llamacpp:requests_processing",
        "llamacpp:requests_deferred",
        "llamacpp:kv_cache_usage_ratio",
    }
    sums: dict[str, float] = {}
    kv_vals: list[float] = []
    seen: set[str] = set()

    for line in text.splitlines():
        if not line or line[0] == "#" or not line.startswith("llamacpp:"):
            continue
        m = PROM_LINE_RE.match(line)
        if not m:
            continue
        name, _, raw_val = m.groups()
        if name not in wanted:
            continue
        try:
            val = float(raw_val)
        except ValueError:
            continue
        if not math.isfinite(val) or val < 0.0:
            continue
        seen.add(name)
        if name == "llamacpp:kv_cache_usage_ratio":
            kv_vals.append(min(1.0, val))
        else:
            sums[name] = sums.get(name, 0.0) + val

    if not ({"llamacpp:tokens_predicted_total", "llamacpp:prompt_tokens_total"} & seen):
        return None

    return {
        "backend": "llamacpp",
        "model_name": None,
        "running": int(round(sums.get("llamacpp:requests_processing", 0.0))),
        "waiting": int(round(sums.get("llamacpp:requests_deferred", 0.0))),
        "kv_ratio": max(kv_vals) if kv_vals else 0.0,
        "prompt_total": sums.get("llamacpp:prompt_tokens_total", 0.0),
        "local_compute_prompt": None,
        "gen_total": sums.get("llamacpp:tokens_predicted_total", 0.0),
        "prefix_queries": 0.0,
        "prefix_hits": 0.0,
        "spec_drafts": 0.0,
        "spec_draft_tokens": 0.0,
        "spec_accepted": 0.0,
        "finished_ok": 0.0,
        "finished_other": 0.0,
        "supports_tps": True,
    }


def _fetch_openai_model_name(opener: urllib.request.OpenerDirector, url: str) -> str | None:
    res = _http_get(opener, f"{url}/v1/models", accept="application/json", timeout=0.45, max_bytes=256 * 1024)
    if res is None or res[0] != 200:
        return None
    try:
        data = json.loads(res[2].decode("utf-8"))
        items = data.get("data") if isinstance(data, dict) else None
        if isinstance(items, list) and items and isinstance(items[0], dict):
            mid = items[0].get("id")
            if isinstance(mid, str) and mid.strip():
                return _clean_label(Path(mid).name if "/" in mid else mid, 48)
    except Exception:
        return None
    return None


def scrape_strata(opener: urllib.request.OpenerDirector, url: str) -> dict[str, Any] | None:
    res = _http_get(opener, f"{url}/v1/telemetry", accept="application/json", timeout=0.6, max_bytes=1024 * 1024)
    if res is None or res[0] != 200 or "json" not in res[1].lower():
        return None
    try:
        data = json.loads(res[2].decode("utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        return None
    model = data.get("model")
    work = data.get("work")
    rates = data.get("rates")
    kv = data.get("kv")
    if not isinstance(model, dict):
        model = {}
    if not isinstance(work, dict):
        work = {}
    if not isinstance(rates, dict):
        rates = {}
    if not isinstance(kv, dict):
        kv = {}
    mname = _clean_label(model.get("id") or model.get("name") or "strata", 48) or "strata"
    out_cnt = _finite_float(rates.get("output_tokens_server_counter"), 0.0)
    in_cnt = _finite_float(rates.get("prompt_tokens_server_counter"), 0.0)
    kv_fill = _finite_float(kv.get("fill_ratio"), 0.0)
    return {
        "backend": "strata",
        "model_name": mname,
        "running": _safe_int(work.get("active"), 0),
        "waiting": _safe_int(work.get("queued"), 0),
        "kv_ratio": max(0.0, min(1.0, kv_fill)),
        "prompt_total": in_cnt,
        "local_compute_prompt": None,
        "cached_prompt_total": None,
        "gen_total": out_cnt,
        "prefix_queries": 0.0,
        "prefix_hits": 0.0,
        "spec_drafts": 0.0,
        "spec_draft_tokens": 0.0,
        "spec_accepted": 0.0,
        "finished_ok": 0.0,
        "finished_other": 0.0,
        "direct_gen_tps": _finite_opt_float(rates.get("answer_tok_s")),
        "direct_prefill_tps": _finite_opt_float(rates.get("prefill_tok_s")),
        "supports_tps": True,
    }


def scrape_ollama(opener: urllib.request.OpenerDirector, url: str) -> dict[str, Any] | None:
    res = _http_get(opener, f"{url}/api/ps", accept="application/json", timeout=0.5, max_bytes=256 * 1024)
    if res is None or res[0] != 200 or "json" not in res[1].lower():
        return None
    try:
        data = json.loads(res[2].decode("utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("models"), list):
        return None
    models = data["models"]
    names = [_clean_label(m.get("name") or m.get("model"), 32) for m in models if isinstance(m, dict)]
    names = [n for n in names if n]
    label = names[0] if len(names) == 1 else (f"ollama ({len(names)} models)" if names else "ollama (idle)")
    return {
        "backend": "ollama",
        "model_name": label,
        "running": len(names),
        "waiting": 0,
        "kv_ratio": 0.0,
        "prompt_total": 0.0,
        "local_compute_prompt": None,
        "gen_total": 0.0,
        "prefix_queries": 0.0,
        "prefix_hits": 0.0,
        "spec_drafts": 0.0,
        "spec_draft_tokens": 0.0,
        "spec_accepted": 0.0,
        "finished_ok": 0.0,
        "finished_other": 0.0,
        "supports_tps": False,
    }


def probe_endpoint(opener: urllib.request.OpenerDirector, url: str) -> tuple[str, dict[str, Any]] | str | None:
    """Identify whether a local/remote URL hosts a supported LLM server.

    Returns (backend, parsed), 'auth_rejected' on 401/403 (to cache longer), or None.
    """
    res = _http_get_ex(opener, f"{url}/metrics", accept="text/plain", timeout=0.35)
    # Non-HTTP binary socket (e.g. ZMQ/TLS/database) timed out or refused: don't probe further paths
    if res is None or res == "timeout":
        return None
    if isinstance(res, tuple) and res[0] in (401, 403):
        return "auth_rejected"
    if isinstance(res, tuple) and res[0] == 200:
        text = res[2].decode("utf-8", errors="replace")
        for parser in (parse_vllm_text, parse_sglang_text, parse_llamacpp_text):
            parsed = parser(text)
            if parsed is not None:
                if not parsed["model_name"]:
                    parsed["model_name"] = _fetch_openai_model_name(opener, url)
                return parsed["backend"], parsed

    st = scrape_strata(opener, url)
    if st is not None:
        return "strata", st

    ver = _http_get(opener, f"{url}/api/version", accept="application/json", timeout=0.35, max_bytes=4096)
    if ver is not None and "json" in ver[1].lower():
        try:
            vj = json.loads(ver[2].decode("utf-8"))
            if isinstance(vj, dict) and isinstance(vj.get("version"), str):
                ol = scrape_ollama(opener, url)
                if ol is not None:
                    return "ollama", ol
        except Exception:
            pass

    return None


def scrape_known_endpoint(
    opener: urllib.request.OpenerDirector, url: str, backend: str
) -> dict[str, Any] | None:
    if backend in ("vllm", "sglang", "llamacpp"):
        res = _http_get(opener, f"{url}/metrics", accept="text/plain", timeout=0.8)
        if res is None or res[0] != 200:
            return None
        text = res[2].decode("utf-8", errors="replace")
        if backend == "vllm":
            return parse_vllm_text(text)
        if backend == "sglang":
            return parse_sglang_text(text)
        return parse_llamacpp_text(text)
    if backend == "strata":
        return scrape_strata(opener, url)
    if backend == "ollama":
        return scrape_ollama(opener, url)
    return None


# ---------------------------------------------------------------------------
# System / Hardware readers
# ---------------------------------------------------------------------------


def read_meminfo() -> dict[str, float]:
    info: dict[str, int] = {}
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2:
                    info[parts[0].rstrip(":")] = int(parts[1]) * 1024
    except Exception:
        return {"total_gib": 0.0, "used_gib": 0.0, "avail_gib": 0.0, "pct": 0.0}
    total = info.get("MemTotal", 0)
    avail = info.get("MemAvailable", info.get("MemFree", 0))
    used = max(0, total - avail)
    gib = 1024 ** 3
    return {
        "total_gib": round(total / gib, 2),
        "used_gib": round(used / gib, 2),
        "avail_gib": round(avail / gib, 2),
        "pct": round((used / total * 100.0) if total > 0 else 0.0, 1),
    }


def read_cpu_ticks() -> tuple[int, int]:
    try:
        with open("/proc/stat", "r", encoding="utf-8") as f:
            first = f.readline().split()
        if not first or first[0] != "cpu":
            return 0, 0
        nums = [int(x) for x in first[1:9]]
        if len(nums) < 4:
            return 0, 0
        idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
        total = sum(nums)
        return idle, total
    except Exception:
        return 0, 0


def read_disk_sectors() -> tuple[int, int]:
    r_sec = 0
    w_sec = 0
    try:
        with open("/proc/diskstats", "r", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 14:
                    continue
                if DISK_DEV_RE.match(parts[2]):
                    r_sec += int(parts[5])
                    w_sec += int(parts[9])
    except Exception:
        pass
    return r_sec, w_sec


class NvmlReader:
    """Balanced NVML reader supporting both discrete VRAM GPUs and unified-memory SoCs."""

    def __init__(self) -> None:
        self._initialized = False
        self._handle: Any = None
        self._name = "No NVIDIA GPU"
        self._next_retry_mono = 0.0
        self._backoff_s = 1.0
        self._ensure_handle()
        atexit.register(self.close)

    def _ensure_handle(self) -> None:
        if pynvml is None:
            return
        now = time.monotonic()
        if self._handle is not None or now < self._next_retry_mono:
            return
        try:
            if not self._initialized:
                pynvml.nvmlInit()
                self._initialized = True
            self._handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            raw_name = pynvml.nvmlDeviceGetName(self._handle)
            self._name = _clean_label(
                raw_name.decode("utf-8", errors="replace") if isinstance(raw_name, bytes) else str(raw_name),
                64,
            )
            self._backoff_s = 1.0
        except Exception:
            self._handle = None
            self._next_retry_mono = now + self._backoff_s
            self._backoff_s = min(30.0, self._backoff_s * 2.0)

    def close(self) -> None:
        if self._initialized and pynvml is not None:
            try:
                pynvml.nvmlShutdown()
            except Exception:
                pass
            self._initialized = False
            self._handle = None

    def read(self) -> dict[str, Any]:
        self._ensure_handle()
        if self._handle is None or pynvml is None:
            return {
                "name": self._name,
                "available": False,
                "is_unified": False,
                "util_pct": 0.0,
                "temp_c": None,
                "power_w": None,
                "power_limit_w": None,
                "clock_sm_mhz": None,
                "vram_used_gib": None,
                "vram_total_gib": None,
                "compute_mem_gib": None,
                "compute_procs": 0,
            }

        h = self._handle
        fatal_err = False

        def _try(fn: Any, *args: Any, critical: bool = False) -> Any:
            nonlocal fatal_err
            try:
                return fn(*args)
            except Exception as e:
                if critical or "GPU_IS_LOST" in str(e) or "UNINITIALIZED" in str(e):
                    fatal_err = True
                return None

        util = _try(pynvml.nvmlDeviceGetUtilizationRates, h, critical=True)
        if fatal_err:
            self._handle = None
            self._next_retry_mono = time.monotonic() + self._backoff_s
            self._backoff_s = min(30.0, self._backoff_s * 2.0)
            return {
                "name": self._name,
                "available": False,
                "is_unified": False,
                "util_pct": 0.0,
                "temp_c": None,
                "power_w": None,
                "power_limit_w": None,
                "clock_sm_mhz": None,
                "vram_used_gib": None,
                "vram_total_gib": None,
                "compute_mem_gib": None,
                "compute_procs": 0,
            }

        mem_info = _try(pynvml.nvmlDeviceGetMemoryInfo, h)
        is_unified = mem_info is None
        vram_used_gib = round(mem_info.used / (1024 ** 3), 2) if mem_info is not None else None
        vram_total_gib = round(mem_info.total / (1024 ** 3), 2) if mem_info is not None else None

        temp = _try(pynvml.nvmlDeviceGetTemperature, h, pynvml.NVML_TEMPERATURE_GPU)
        power_mw = _try(pynvml.nvmlDeviceGetPowerUsage, h)
        limit_mw = _try(pynvml.nvmlDeviceGetEnforcedPowerLimit, h)
        sm_mhz = _try(pynvml.nvmlDeviceGetClockInfo, h, pynvml.NVML_CLOCK_SM)
        procs = _try(pynvml.nvmlDeviceGetComputeRunningProcesses, h)

        compute_mem_gib: float | None = None
        compute_procs = 0
        if procs is not None:
            compute_procs = len(procs)
            known_bytes = [
                int(getattr(p, "usedGpuMemory", 0))
                for p in procs
                if getattr(p, "usedGpuMemory", None) not in (None, 0)
            ]
            if compute_procs == 0:
                compute_mem_gib = 0.0
            elif known_bytes:
                compute_mem_gib = round(sum(known_bytes) / (1024 ** 3), 2)

        return {
            "name": self._name,
            "available": True,
            "is_unified": is_unified,
            "util_pct": float(util.gpu) if util is not None else 0.0,
            "temp_c": float(temp) if temp is not None else None,
            "power_w": round(power_mw / 1000.0, 1) if power_mw is not None else None,
            "power_limit_w": round(limit_mw / 1000.0, 0) if limit_mw is not None else None,
            "clock_sm_mhz": int(sm_mhz) if sm_mhz is not None else None,
            "vram_used_gib": vram_used_gib,
            "vram_total_gib": vram_total_gib,
            "compute_mem_gib": compute_mem_gib,
            "compute_procs": compute_procs,
        }


class UsageStore:
    """Crash-safe SQLite hourly token usage ledger with in-memory live overlay.

    Records verified positive token deltas per (day, hour, model, backend) in local
    time, flushes to SQLite every ~10s and on close(), and merges unflushed deltas
    into queries so Today / Yesterday / 7d / 30d / All / Custom ranges stay live
    with minimal disk writes.
    """

    def __init__(self, db_path: Path | None = None) -> None:
        self._lock = threading.Lock()
        self._db_path = db_path if db_path is not None else _default_usage_db_path()
        self._pending: dict[tuple[str, int, str, str], list[int]] = {}
        self._last_flush_mono = time.monotonic()
        self._conn: sqlite3.Connection | None = None
        self._init_db()
        atexit.register(self.close)

    def _init_db(self) -> None:
        try:
            if str(self._db_path) != ":memory:":
                self._db_path.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.chmod(self._db_path.parent, 0o700)
                except OSError:
                    pass
            conn = sqlite3.connect(str(self._db_path), check_same_thread=False, timeout=5.0)
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS hourly_usage (
                    day TEXT NOT NULL,
                    hour INTEGER NOT NULL,
                    model TEXT NOT NULL,
                    backend TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    compute_prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    cached_tokens INTEGER NOT NULL DEFAULT 0,
                    output_tokens INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (day, hour, model, backend)
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_hourly_usage_day ON hourly_usage(day)")
            conn.commit()
            self._conn = conn
        except Exception as exc:
            print(f"[llm-pulse] usage db fallback to memory: {exc}", file=sys.stderr, flush=True)
            conn = sqlite3.connect(":memory:", check_same_thread=False)
            conn.execute(
                """
                CREATE TABLE hourly_usage (
                    day TEXT NOT NULL,
                    hour INTEGER NOT NULL,
                    model TEXT NOT NULL,
                    backend TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    compute_prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    cached_tokens INTEGER NOT NULL DEFAULT 0,
                    output_tokens INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (day, hour, model, backend)
                )
                """
            )
            self._conn = conn

    def record(
        self,
        *,
        wall_ts: float,
        model: str,
        backend: str,
        prompt: float,
        compute_prompt: float,
        cached: float,
        output: float,
    ) -> None:
        p = max(0, int(round(prompt)))
        cp = max(0, int(round(compute_prompt)))
        ch = max(0, int(round(min(cached, prompt))))
        out = max(0, int(round(output)))
        if p == 0 and out == 0:
            return
        dt = datetime.fromtimestamp(wall_ts)
        key = (dt.strftime("%Y-%m-%d"), dt.hour, _clean_label(model, 80) or "unknown", _clean_label(backend, 24) or "llm")
        with self._lock:
            acc = self._pending.get(key)
            if acc is None:
                self._pending[key] = [p, cp, ch, out]
            else:
                acc[0] += p
                acc[1] += cp
                acc[2] += ch
                acc[3] += out

    def flush(self, *, force: bool = False) -> None:
        now = time.monotonic()
        with self._lock:
            if not self._pending:
                return
            if not force and (now - self._last_flush_mono) < USAGE_FLUSH_INTERVAL_S:
                return
            if self._conn is None:
                return
            batch = [(k[0], k[1], k[2], k[3], v[0], v[1], v[2], v[3]) for k, v in self._pending.items()]
            try:
                self._conn.executemany(
                    """
                    INSERT INTO hourly_usage
                        (day, hour, model, backend, prompt_tokens, compute_prompt_tokens, cached_tokens, output_tokens)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(day, hour, model, backend) DO UPDATE SET
                        prompt_tokens = prompt_tokens + excluded.prompt_tokens,
                        compute_prompt_tokens = compute_prompt_tokens + excluded.compute_prompt_tokens,
                        cached_tokens = cached_tokens + excluded.cached_tokens,
                        output_tokens = output_tokens + excluded.output_tokens
                    """,
                    batch,
                )
                self._conn.commit()
                self._pending.clear()
                self._last_flush_mono = now
            except Exception as exc:
                try:
                    self._conn.rollback()
                except Exception:
                    pass
                print(f"[llm-pulse] usage db flush error: {exc}", file=sys.stderr, flush=True)

    def close(self) -> None:
        self.flush(force=True)
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                except Exception:
                    pass
                self._conn = None

    def query_range(self, start_day: str | None, end_day: str | None) -> dict[str, Any]:
        """Return totals, per-model breakdown, and daily series for [start_day, end_day] inclusive."""
        by_model: dict[str, list[int]] = {}
        by_day: dict[str, list[int]] = {}

        with self._lock:
            if self._conn is not None:
                where: list[str] = []
                params: list[Any] = []
                if start_day is not None:
                    where.append("day >= ?")
                    params.append(start_day)
                if end_day is not None:
                    where.append("day <= ?")
                    params.append(end_day)
                clause = (" WHERE " + " AND ".join(where)) if where else ""
                cur = self._conn.execute(
                    f"""
                    SELECT day, model,
                           SUM(prompt_tokens), SUM(compute_prompt_tokens),
                           SUM(cached_tokens), SUM(output_tokens)
                    FROM hourly_usage{clause}
                    GROUP BY day, model
                    """,
                    params,
                )
                for day_s, model_s, p, cp, ch, out in cur.fetchall():
                    m_acc = by_model.setdefault(model_s, [0, 0, 0, 0])
                    m_acc[0] += int(p or 0)
                    m_acc[1] += int(cp or 0)
                    m_acc[2] += int(ch or 0)
                    m_acc[3] += int(out or 0)
                    d_acc = by_day.setdefault(day_s, [0, 0, 0, 0])
                    d_acc[0] += int(p or 0)
                    d_acc[1] += int(cp or 0)
                    d_acc[2] += int(ch or 0)
                    d_acc[3] += int(out or 0)

            # Merge unflushed live deltas
            for (day_s, _hr, model_s, _bk), vals in self._pending.items():
                if start_day is not None and day_s < start_day:
                    continue
                if end_day is not None and day_s > end_day:
                    continue
                m_acc = by_model.setdefault(model_s, [0, 0, 0, 0])
                d_acc = by_day.setdefault(day_s, [0, 0, 0, 0])
                for i in range(4):
                    m_acc[i] += vals[i]
                    d_acc[i] += vals[i]

        tot_p = sum(v[0] for v in by_model.values())
        tot_cp = sum(v[1] for v in by_model.values())
        tot_ch = sum(v[2] for v in by_model.values())
        tot_out = sum(v[3] for v in by_model.values())

        models_list = [
            {
                "model": m,
                "prompt": v[0],
                "compute": v[1],
                "cached": v[2],
                "output": v[3],
                "total": v[0] + v[3],
            }
            for m, v in sorted(by_model.items(), key=lambda kv: (kv[1][0] + kv[1][3]), reverse=True)
        ]
        daily_list = [
            {
                "day": d,
                "prompt": v[0],
                "compute": v[1],
                "cached": v[2],
                "output": v[3],
                "total": v[0] + v[3],
            }
            for d, v in sorted(by_day.items())
        ]

        return {
            "start_day": start_day,
            "end_day": end_day,
            "totals": {
                "prompt": tot_p,
                "compute": tot_cp,
                "cached": tot_ch,
                "output": tot_out,
                "total": tot_p + tot_out,
            },
            "by_model": models_list,
            "daily": daily_list,
        }

    def resolve_period(self, period: str, today: date | None = None) -> tuple[str | None, str | None]:
        ref = today or date.today()
        if period == "today":
            s = ref.isoformat()
            return s, s
        if period == "yesterday":
            y = (ref - timedelta(days=1)).isoformat()
            return y, y
        if period == "7d":
            return (ref - timedelta(days=6)).isoformat(), ref.isoformat()
        if period == "30d":
            return (ref - timedelta(days=29)).isoformat(), ref.isoformat()
        return None, None

    def summary(self) -> dict[str, Any]:
        today = date.today()
        out_periods: dict[str, Any] = {}
        by_model: dict[str, list[dict[str, Any]]] = {}
        for key in ("today", "yesterday", "7d", "30d", "all"):
            s, e = self.resolve_period(key, today)
            res = self.query_range(s, e)
            out_periods[key] = {
                **res["totals"],
                "start_day": s,
                "end_day": e,
            }
            by_model[key] = res["by_model"]
        return {
            "today_day": today.isoformat(),
            "periods": out_periods,
            "by_model": by_model,
        }


class TelemetryCollector:
    def __init__(self, usage_db_path: Path | None = None) -> None:
        self._lock = threading.Lock()
        self._nvml = NvmlReader()
        self._usage = UsageStore(usage_db_path)
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._cpu_cores = os.cpu_count() or 1
        self._prev_cpu = read_cpu_ticks()
        self._prev_disk = read_disk_sectors()
        self._prev_sys_mono = time.monotonic()

        # Dynamic discovery state: url -> {"backend": str, "label": str, "misses": int}
        self._discovered: dict[str, dict[str, Any]] = {}
        # Negative cache: url -> expire_mono
        self._neg_cache: dict[str, float] = {}
        self._last_discovery_mono: float = 0.0
        self._last_listening_set: set[str] = set()

        self._prev_engine: dict[str, dict[str, Any]] = {}
        self._active_burst: dict[str, dict[str, Any]] = {}
        self._recent_bursts: deque[dict[str, Any]] = deque(maxlen=12)

        self._hist: dict[str, deque[float]] = {
            "gpu_util": deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN),
            "gpu_temp": deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN),
            "gpu_power": deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN),
            "mem_pct": deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN),
            "cpu_pct": deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN),
            "disk_total": deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN),
        }
        self._engine_hist: dict[str, dict[str, deque[float]]] = {}
        self._snapshot: dict[str, Any] = {}
        self._last_success_mono: float = 0.0
        self._last_error_log_mono: float = 0.0

    def close(self) -> None:
        self._usage.close()
        self._nvml.close()

    def query_usage(self, *, period: str | None = None, start_day: str | None = None, end_day: str | None = None) -> dict[str, Any]:
        if start_day is not None or end_day is not None:
            return self._usage.query_range(start_day, end_day)
        s, e = self._usage.resolve_period(period or "today")
        res = self._usage.query_range(s, e)
        res["period"] = period or "today"
        return res

    def _discover_if_due(self, now_mono: float) -> dict[str, dict[str, Any]]:
        """Discover newly opened local listening LLM endpoints + configured extras."""
        if self._last_discovery_mono > 0 and (now_mono - self._last_discovery_mono) < DISCOVERY_INTERVAL:
            return {}
        self._last_discovery_mono = now_mono

        local_urls = scan_local_listening_urls(BIND_PORT)
        current_set = set(local_urls) | set(EXTRA_URLS)

        # Clear negative cache for ports that closed and may later host a different server
        for stale_url in list(self._neg_cache):
            if stale_url not in current_set or now_mono >= self._neg_cache[stale_url]:
                self._neg_cache.pop(stale_url, None)

        # Remove discovered local engines whose port stopped listening
        for url in list(self._discovered):
            if url not in current_set:
                eid = self._discovered[url]["id"]
                if eid in self._active_burst:
                    self._finalize_burst(eid, "Lost")
                self._discovered.pop(url, None)
                self._prev_engine.pop(eid, None)
                self._engine_hist.pop(eid, None)

        self._last_listening_set = current_set
        fresh_samples: dict[str, dict[str, Any]] = {}

        for url in sorted(current_set):
            if url in self._discovered or url in self._neg_cache:
                continue
            if len(self._discovered) >= MAX_DISCOVERED_ENGINES:
                break
            try:
                found = probe_endpoint(self._opener, url)
            except Exception as exc:
                if now_mono - self._last_error_log_mono > 30.0:
                    print(f"[llm-pulse] probe error on {url}: {exc}", file=sys.stderr, flush=True)
                    self._last_error_log_mono = now_mono
                self._neg_cache[url] = now_mono + NEGATIVE_CACHE_TTL
                continue
            if found == "auth_rejected":
                self._neg_cache[url] = now_mono + AUTH_NEGATIVE_CACHE_TTL
                continue
            if found is None or not isinstance(found, tuple):
                self._neg_cache[url] = now_mono + NEGATIVE_CACHE_TTL
                continue
            backend, parsed = found
            port = urllib.parse.urlsplit(url).port or 80
            fallback_name = parsed.get("model_name") or f"{backend}:{port}"
            self._discovered[url] = {
                "id": f"{backend}:{port}:{url}",
                "backend": backend,
                "url": url,
                "port": port,
                "fallback_name": fallback_name,
                "misses": 0,
            }
            fresh_samples[url] = parsed

        return fresh_samples

    def _get_engine_hist(self, eid: str) -> dict[str, deque[float]]:
        if eid not in self._engine_hist:
            self._engine_hist[eid] = {
                "gen_tps": deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN),
                "prefill_tps": deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN),
                "kv_pct": deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN),
            }
        return self._engine_hist[eid]

    def _reset_engine_hist(self, eid: str) -> dict[str, deque[float]]:
        self._engine_hist[eid] = {
            "gen_tps": deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN),
            "prefill_tps": deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN),
            "kv_pct": deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN),
        }
        return self._engine_hist[eid]

    def _finalize_burst(self, eid: str, status: str) -> None:
        burst = self._active_burst.pop(eid, None)
        if not burst:
            return
        if burst["output"] < 1 and burst["prompt"] < 1:
            return
        dur = max(burst["min_dur"], burst["last_active_mono"] - burst["start_mono"])
        self._recent_bursts.appendleft(
            {
                "time": datetime.fromtimestamp(burst["start_wall"]).strftime("%H:%M:%S"),
                "model": burst["model"],
                "engine_id": burst["engine_id"],
                "status": status,
                "concurrency": int(burst.get("peak_running", 1)),
                "peak_concurrency": int(burst.get("peak_running", 1)),
                "prompt": int(round(burst["prompt"])),
                "reused": int(round(min(burst["reused"], burst["prompt"]))),
                "output": int(round(burst["output"])),
                "tok_s": round(burst["output"] / dur, 1),
                "duration_s": round(dur, 1),
            }
        )

    def sample_once(self) -> dict[str, Any]:
        sys_mono = time.monotonic()
        now_wall = time.time()
        sys_dt = max(0.1, sys_mono - self._prev_sys_mono)
        self._prev_sys_mono = sys_mono

        # CPU
        idle, total = read_cpu_ticks()
        p_idle, p_total = self._prev_cpu
        self._prev_cpu = (idle, total)
        d_total = total - p_total
        d_idle = idle - p_idle
        cpu_pct = max(0.0, min(100.0, round(((d_total - d_idle) / d_total * 100.0) if d_total > 0 else 0.0, 1)))

        # Disk I/O
        r_sec, w_sec = read_disk_sectors()
        pr_sec, pw_sec = self._prev_disk
        self._prev_disk = (r_sec, w_sec)
        disk_read_mibs = round(max(0, r_sec - pr_sec) * 512 / (1024 * 1024) / sys_dt, 2)
        disk_write_mibs = round(max(0, w_sec - pw_sec) * 512 / (1024 * 1024) / sys_dt, 2)

        # Memory & GPU (auto-detects unified SoC vs discrete VRAM)
        mem = read_meminfo()
        gpu = self._nvml.read()
        is_unified = gpu["is_unified"] or not gpu["available"]
        if not is_unified and gpu["vram_total_gib"]:
            gpu_mem_used = gpu["vram_used_gib"]
            gpu_mem_total = gpu["vram_total_gib"]
            gpu_mem_pct = round(gpu_mem_used / gpu_mem_total * 100.0, 1) if gpu_mem_used is not None else None
        else:
            gpu_mem_used = gpu["compute_mem_gib"]
            gpu_mem_total = mem["total_gib"]
            gpu_mem_pct = (
                round(gpu_mem_used / gpu_mem_total * 100.0, 1)
                if (gpu_mem_used is not None and gpu_mem_total > 0)
                else None
            )

        self._hist["gpu_util"].append(gpu["util_pct"])
        self._hist["gpu_temp"].append(gpu["temp_c"] or 0.0)
        self._hist["gpu_power"].append(gpu["power_w"] or 0.0)
        self._hist["mem_pct"].append(mem["pct"] if is_unified else (gpu_mem_pct or 0.0))
        self._hist["cpu_pct"].append(cpu_pct)
        self._hist["disk_total"].append(round(disk_read_mibs + disk_write_mibs, 2))

        # Run periodic auto-discovery
        fresh_from_probe = self._discover_if_due(sys_mono)

        engines: list[dict[str, Any]] = []
        total_gen_tps = 0.0
        total_prefill_tps = 0.0

        # Deterministic sort by port ascending
        ordered_targets = sorted(self._discovered.values(), key=lambda x: (x["port"], x["url"]))

        for meta in ordered_targets:
            url = meta["url"]
            eid = meta["id"]
            backend = meta["backend"]
            try:
                raw = fresh_from_probe.get(url)
                if raw is None:
                    raw = scrape_known_endpoint(self._opener, url, backend)
                scrape_mono = time.monotonic()
                scrape_wall = time.time()
            except Exception as exc:
                raw = None
                scrape_mono = time.monotonic()
                scrape_wall = time.time()
                if scrape_mono - self._last_error_log_mono > 30.0:
                    print(f"[gb10-monitor] scrape error on {url}: {exc}", file=sys.stderr, flush=True)
                    self._last_error_log_mono = scrape_mono

            if raw is None:
                meta["misses"] += 1
                if eid in self._active_burst:
                    self._finalize_burst(eid, "Lost")
                if meta["misses"] >= 3:
                    self._discovered.pop(url, None)
                    self._prev_engine.pop(eid, None)
                    self._engine_hist.pop(eid, None)
                continue

            meta["misses"] = 0
            model_name = raw.get("model_name") or meta["fallback_name"]
            if raw.get("model_name"):
                meta["fallback_name"] = raw["model_name"]

            running = int(raw.get("running", 0))
            waiting = int(raw.get("waiting", 0))
            kv_pct = round(float(raw.get("kv_ratio", 0.0)) * 100.0, 1)
            prompt_tot = float(raw.get("prompt_total", 0.0))
            compute_prompt_tot = raw.get("local_compute_prompt")
            cached_prompt_tot = raw.get("cached_prompt_total")
            gen_tot = float(raw.get("gen_total", 0.0))
            pfx_q = float(raw.get("prefix_queries", 0.0))
            pfx_h = float(raw.get("prefix_hits", 0.0))
            spec_drafts = float(raw.get("spec_drafts", 0.0))
            spec_dtok = float(raw.get("spec_draft_tokens", 0.0))
            spec_acc = float(raw.get("spec_accepted", 0.0))
            supports_tps = bool(raw.get("supports_tps", True))

            prev = self._prev_engine.get(eid)
            eh = self._get_engine_hist(eid)

            reset_detected = False
            if prev is not None:
                if (
                    prev["model_name"] != model_name
                    or prompt_tot < prev["prompt"]
                    or gen_tot < prev["gen"]
                    or (
                        compute_prompt_tot is not None
                        and prev["compute_prompt"] is not None
                        and compute_prompt_tot < prev["compute_prompt"]
                    )
                    or (
                        cached_prompt_tot is not None
                        and prev.get("cached_prompt") is not None
                        and cached_prompt_tot < prev["cached_prompt"]
                    )
                ):
                    reset_detected = True
                    if eid in self._active_burst:
                        self._finalize_burst(eid, "Reset")
                    eh = self._reset_engine_hist(eid)

            d_prompt = 0.0
            d_compute_prompt = 0.0
            d_cached = 0.0
            d_gen = 0.0
            engine_dt = POLL_INTERVAL
            prev_mono = scrape_mono - POLL_INTERVAL

            if prev is not None and not reset_detected:
                prev_mono = prev["mono"]
                engine_dt = max(0.1, scrape_mono - prev_mono)
                d_prompt = max(0.0, prompt_tot - prev["prompt"])
                d_gen = max(0.0, gen_tot - prev["gen"])
                has_compute_delta = compute_prompt_tot is not None and prev["compute_prompt"] is not None
                has_cached_delta = cached_prompt_tot is not None and prev.get("cached_prompt") is not None
                if has_compute_delta:
                    d_compute_prompt = max(0.0, compute_prompt_tot - prev["compute_prompt"])
                if has_cached_delta:
                    d_cached = max(0.0, cached_prompt_tot - prev["cached_prompt"])
                elif has_compute_delta:
                    d_cached = max(0.0, d_prompt - d_compute_prompt)
                else:
                    d_cached = max(0.0, pfx_h - prev["pfx_h"])
                if not has_compute_delta:
                    d_compute_prompt = max(0.0, d_prompt - d_cached)

                # Keep accounting components internally consistent with prompt_total
                d_compute_prompt = min(d_compute_prompt, d_prompt)
                d_cached = min(d_cached, max(0.0, d_prompt - d_compute_prompt))

                if supports_tps and (d_prompt > 0.0 or d_gen > 0.0):
                    self._usage.record(
                        wall_ts=scrape_wall,
                        model=model_name,
                        backend=backend,
                        prompt=d_prompt,
                        compute_prompt=d_compute_prompt,
                        cached=d_cached,
                        output=d_gen,
                    )

            self._prev_engine[eid] = {
                "mono": scrape_mono,
                "model_name": model_name,
                "prompt": prompt_tot,
                "compute_prompt": compute_prompt_tot,
                "cached_prompt": cached_prompt_tot,
                "gen": gen_tot,
                "pfx_h": pfx_h,
            }

            if raw.get("direct_gen_tps") is not None:
                gen_tps = round(float(raw["direct_gen_tps"]), 1)
            else:
                gen_tps = round(d_gen / engine_dt, 1)

            if raw.get("direct_prefill_tps") is not None:
                prefill_tps = round(float(raw["direct_prefill_tps"]), 1)
            else:
                prefill_tps = round(d_compute_prompt / engine_dt, 1)

            prompt_tps = round(d_prompt / engine_dt, 1)
            total_gen_tps += gen_tps
            total_prefill_tps += prefill_tps

            eh["gen_tps"].append(gen_tps)
            eh["prefill_tps"].append(prefill_tps)
            eh["kv_pct"].append(kv_pct)

            if not supports_tps:
                state = "Loaded" if running > 0 else "Idle"
            elif gen_tps > 0.0 or (running > 0 and d_compute_prompt == 0 and d_prompt == 0):
                state = "Generating"
            elif prefill_tps > 0.0 or prompt_tps > 0.0 or running > 0:
                state = "Reading"
            elif waiting > 0:
                state = "Queued"
            else:
                state = "Idle"

            # Accurate burst tracking for TPS-capable backends
            if supports_tps:
                burst = self._active_burst.get(eid)
                is_busy = running > 0 or d_gen > 0 or d_prompt > 0
                if is_busy:
                    if burst is None:
                        start_mono = prev_mono if (prev is not None and not reset_detected) else (scrape_mono - engine_dt)
                        start_wall = scrape_wall - max(0.0, scrape_mono - start_mono)
                        burst = {
                            "start_wall": start_wall,
                            "start_mono": start_mono,
                            "last_active_mono": scrape_mono,
                            "min_dur": engine_dt,
                            "model": model_name,
                            "engine_id": eid,
                            "running": max(0, running),
                            "peak_running": max(1, running),
                            "prompt": 0.0,
                            "reused": 0.0,
                            "output": 0.0,
                        }
                        self._active_burst[eid] = burst
                    burst["last_active_mono"] = scrape_mono
                    burst["running"] = max(0, running)
                    burst["peak_running"] = max(burst.get("peak_running", 1), max(1, running))
                    burst["prompt"] += d_prompt
                    burst["reused"] += d_cached
                    burst["output"] += d_gen
                elif burst is not None:
                    burst["running"] = 0
                    if (scrape_mono - burst["last_active_mono"]) >= 1.5:
                        self._finalize_burst(eid, "Done")

            if raw.get("direct_prefix_hit_pct") is not None:
                prefix_hit_pct = round(float(raw["direct_prefix_hit_pct"]), 1)
            else:
                prefix_hit_pct = round((pfx_h / pfx_q * 100.0) if pfx_q > 0 else 0.0, 1)
            spec_active = spec_drafts > 0
            spec_accept_pct = round((spec_acc / spec_dtok * 100.0) if spec_dtok > 0 else 0.0, 1)
            spec_per_draft = round((spec_acc / spec_drafts) if spec_drafts > 0 else 0.0, 2)

            engines.append(
                {
                    "id": eid,
                    "backend": backend,
                    "url": url,
                    "model_name": model_name,
                    "state": state,
                    "running": running,
                    "waiting": waiting,
                    "kv_pct": kv_pct,
                    "gen_tps": gen_tps,
                    "prefill_tps": prefill_tps,
                    "prompt_tps": prompt_tps,
                    "prompt_total": int(round(prompt_tot)),
                    "gen_total": int(round(gen_tot)),
                    "prefix_queries": int(round(pfx_q)),
                    "prefix_hits": int(round(pfx_h)),
                    "prefix_hit_pct": prefix_hit_pct,
                    "spec_active": spec_active,
                    "spec_accept_pct": spec_accept_pct,
                    "spec_per_draft": spec_per_draft,
                    "supports_tps": supports_tps,
                    "history": {
                        "gen_tps": list(eh["gen_tps"]),
                        "prefill_tps": list(eh["prefill_tps"]),
                        "kv_pct": list(eh["kv_pct"]),
                    },
                }
            )

        live_rows: list[dict[str, Any]] = []
        now_done_mono = time.monotonic()
        for burst in self._active_burst.values():
            dur = max(burst["min_dur"], now_done_mono - burst["start_mono"])
            live_rows.append(
                {
                    "time": datetime.fromtimestamp(burst["start_wall"]).strftime("%H:%M:%S"),
                    "model": burst["model"],
                    "engine_id": burst["engine_id"],
                    "status": "Live",
                    "concurrency": int(burst.get("running", 1)),
                    "peak_concurrency": int(burst.get("peak_running", 1)),
                    "prompt": int(round(burst["prompt"])),
                    "reused": int(round(min(burst["reused"], burst["prompt"]))),
                    "output": int(round(burst["output"])),
                    "tok_s": round(burst["output"] / dur, 1),
                    "duration_s": round(dur, 1),
                }
            )
        recent = (live_rows + list(self._recent_bursts))[:8]

        self._usage.flush()
        usage_summary = self._usage.summary()

        snap = {
            "ts": round(now_wall, 3),
            "poll_interval_s": POLL_INTERVAL,
            "host": _clean_label(os.uname().nodename, 64),
            "discovery": {
                "mode": "auto",
                "ports_scanned": len(self._last_listening_set),
                "engines_found": len(engines),
            },
            "gpu": gpu,
            "memory": {
                **mem,
                "is_unified": is_unified,
                "compute_gib": gpu_mem_used,
                "compute_total_gib": gpu_mem_total,
                "compute_pct": gpu_mem_pct,
            },
            "cpu": {
                "pct": cpu_pct,
                "cores": self._cpu_cores,
            },
            "disk": {
                "read_mibs": disk_read_mibs,
                "write_mibs": disk_write_mibs,
            },
            "aggregate": {
                "gen_tps": round(total_gen_tps, 1),
                "prefill_tps": round(total_prefill_tps, 1),
                "engines_online": len(engines),
            },
            "usage": usage_summary,
            "engines": engines,
            "recent_bursts": recent,
            "history": {k: list(v) for k, v in self._hist.items()},
        }
        with self._lock:
            self._snapshot = snap
            self._last_success_mono = now_done_mono
        return snap

    def get_snapshot_with_freshness(self) -> tuple[dict[str, Any], float, bool]:
        with self._lock:
            snap = dict(self._snapshot)
            last_m = self._last_success_mono
        age = max(0.0, time.monotonic() - last_m) if last_m > 0 else 9999.0
        stale = age > max(5.0, POLL_INTERVAL * 3.5)
        snap["collector_age_s"] = round(age, 1)
        snap["stale"] = stale
        return snap, age, stale


def _client_allowed(client_ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(client_ip)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return any(addr in net for net in ALLOWED_NETWORKS)


class BoundedHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseHTTPRequestHandler],
        collector: TelemetryCollector,
    ) -> None:
        self.collector = collector
        self.req_sem = threading.BoundedSemaphore(MAX_CONCURRENT_REQUESTS)
        super().__init__(server_address, handler_cls)

    def process_request(self, request: Any, client_address: Any) -> None:
        if not self.req_sem.acquire(blocking=False):
            try:
                request.settimeout(1.0)
                request.sendall(
                    b"HTTP/1.1 503 Service Unavailable\r\n"
                    b"Content-Type: text/plain; charset=utf-8\r\n"
                    b"Content-Length: 4\r\n"
                    b"Connection: close\r\n\r\nBusy"
                )
            except Exception:
                pass
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.req_sem.release()
            self.shutdown_request(request)
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.req_sem.release()


class Handler(BaseHTTPRequestHandler):
    def setup(self) -> None:
        super().setup()
        self.request.settimeout(REQUEST_TIMEOUT_S)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send(
        self,
        code: int,
        content_type: str,
        body: bytes,
        *,
        cache_control: str = "no-store",
        is_html: bool = False,
        head_only: bool = False,
    ) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if is_html:
            self.send_header("Content-Security-Policy", CSP_HEADER)
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle(head_only=True)

    def do_GET(self) -> None:  # noqa: N802
        self._handle(head_only=False)

    def _handle(self, *, head_only: bool) -> None:
        server: BoundedHTTPServer = self.server  # type: ignore[assignment]
        if not _client_allowed(self.client_address[0]):
            self._send(HTTPStatus.FORBIDDEN, "text/plain; charset=utf-8", b"Forbidden", head_only=head_only)
            return

        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            try:
                body = INDEX_HTML.read_bytes()
            except FileNotFoundError:
                self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"index.html not found", head_only=head_only)
                return
            self._send(HTTPStatus.OK, "text/html; charset=utf-8", body, is_html=True, head_only=head_only)
            return

        if path == "/app.js":
            try:
                body = APP_JS.read_bytes()
            except FileNotFoundError:
                self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"app.js not found", head_only=head_only)
                return
            self._send(HTTPStatus.OK, "application/javascript; charset=utf-8", body, head_only=head_only)
            return

        if path.startswith("/fonts/"):
            fname = path[len("/fonts/"):]
            if fname in ALLOWED_FONTS:
                fpath = FONTS_DIR / fname
                if fpath.is_file():
                    self._send(
                        HTTPStatus.OK,
                        "font/woff2",
                        fpath.read_bytes(),
                        cache_control="public, max-age=86400",
                        head_only=head_only,
                    )
                    return
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Not Found", head_only=head_only)
            return

        if path == "/api/metrics":
            snap, _, _ = server.collector.get_snapshot_with_freshness()
            body = json.dumps(snap, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self._send(HTTPStatus.OK, "application/json; charset=utf-8", body, head_only=head_only)
            return

        if path == "/api/usage":
            qs = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            start_d = (qs.get("from") or [None])[0]
            end_d = (qs.get("to") or [None])[0]
            period = (qs.get("period") or ["today"])[0]
            if start_d is not None or end_d is not None:
                if (start_d and not _is_valid_iso_date(start_d)) or (end_d and not _is_valid_iso_date(end_d)):
                    self._send(HTTPStatus.BAD_REQUEST, "application/json; charset=utf-8", b'{"error":"invalid date, use valid YYYY-MM-DD"}', head_only=head_only)
                    return
                if start_d and end_d and start_d > end_d:
                    self._send(HTTPStatus.BAD_REQUEST, "application/json; charset=utf-8", b'{"error":"from must be <= to"}', head_only=head_only)
                    return
                res = server.collector.query_usage(start_day=start_d, end_day=end_d)
            else:
                if period not in ("today", "yesterday", "7d", "30d", "all"):
                    self._send(HTTPStatus.BAD_REQUEST, "application/json; charset=utf-8", b'{"error":"invalid period"}', head_only=head_only)
                    return
                res = server.collector.query_usage(period=period)
            body = json.dumps(res, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self._send(HTTPStatus.OK, "application/json; charset=utf-8", body, head_only=head_only)
            return

        if path == "/api/health":
            _, age, stale = server.collector.get_snapshot_with_freshness()
            code = HTTPStatus.SERVICE_UNAVAILABLE if stale else HTTPStatus.OK
            payload = {"ok": not stale, "collector_age_s": round(age, 1), "stale": stale}
            body = json.dumps(payload, allow_nan=False).encode("utf-8")
            self._send(code, "application/json; charset=utf-8", body, head_only=head_only)
            return

        self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Not Found", head_only=head_only)


def _poll_loop(collector: TelemetryCollector, stop_evt: threading.Event) -> None:
    next_deadline = time.monotonic()
    last_err_log = 0.0
    while not stop_evt.is_set():
        next_deadline += POLL_INTERVAL
        try:
            collector.sample_once()
        except Exception as exc:
            now = time.monotonic()
            if now - last_err_log > 30.0:
                print(f"[gb10-monitor] poll error: {exc}", file=sys.stderr, flush=True)
                last_err_log = now
        sleep_s = next_deadline - time.monotonic()
        if sleep_s < 0:
            next_deadline = time.monotonic()
            sleep_s = 0.05
        stop_evt.wait(sleep_s)


def run_server(
    *,
    bind_host: str | None = None,
    bind_port: int | None = None,
    allow_cidrs: list[str] | None = None,
    extra_urls: list[str] | None = None,
) -> None:
    global BIND_HOST, BIND_PORT, ALLOWED_NETWORKS, EXTRA_URLS  # noqa: PLW0603
    if bind_host:
        BIND_HOST = bind_host
    if bind_port is not None:
        BIND_PORT = bind_port
    if allow_cidrs:
        merged = [_DEFAULT_CIDRS, *allow_cidrs]
        ALLOWED_NETWORKS = _parse_allowed_networks(",".join(merged))
    if extra_urls:
        for u in _parse_extra_urls(",".join(extra_urls)):
            if u not in EXTRA_URLS:
                EXTRA_URLS.append(u)

    collector = TelemetryCollector()
    stop_evt = threading.Event()
    worker = threading.Thread(target=_poll_loop, args=(collector, stop_evt), daemon=True)
    worker.start()

    srv = BoundedHTTPServer((BIND_HOST, BIND_PORT), Handler, collector)

    def _handle_term(signum: int, _frame: Any) -> None:
        stop_evt.set()
        threading.Thread(target=srv.shutdown, daemon=True).start()

    prev_sigterm = None
    if threading.current_thread() is threading.main_thread():
        prev_sigterm = signal.signal(signal.SIGTERM, _handle_term)

    print(f"LLM Pulse listening on http://{BIND_HOST}:{BIND_PORT} (auto-discovery enabled)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_evt.set()
        worker.join(timeout=3.0)
        srv.server_close()
        collector.close()
        if prev_sigterm is not None:
            signal.signal(signal.SIGTERM, prev_sigterm)


def main() -> None:
    run_server()


if __name__ == "__main__":
    main()
