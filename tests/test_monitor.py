"""Regression and parser unit tests for llm-pulse."""

from __future__ import annotations

import time
from rich.console import Console

from llm_pulse import server, tui


def test_parse_vllm_and_multi_replica_kv() -> None:
    text = """
vllm:num_requests_running{model_name="qwen4",engine="0"} 1
vllm:num_requests_running{model_name="qwen4",engine="1"} 2
vllm:num_requests_waiting{model_name="qwen4",engine="0"} 0
vllm:kv_cache_usage_perc{model_name="qwen4",engine="0"} 0.60
vllm:kv_cache_usage_perc{model_name="qwen4",engine="1"} 0.55
vllm:prompt_tokens_total{model_name="qwen4",engine="0"} 1000
vllm:prompt_tokens_by_source_total{model_name="qwen4",engine="0",source="local_compute"} 300
vllm:prompt_tokens_by_source_total{model_name="qwen4",engine="0",source="local_cache_hit"} 700
vllm:generation_tokens_total{model_name="qwen4",engine="0"} 250
vllm:prefix_cache_queries_total{model_name="qwen4",engine="0"} 1000
vllm:prefix_cache_hits_total{model_name="qwen4",engine="0"} 700
"""
    parsed = server.parse_vllm_text(text)
    assert parsed is not None
    assert parsed["backend"] == "vllm"
    assert parsed["model_name"] == "qwen4"
    assert parsed["running"] == 3
    # Must take max across replicas (0.60), never sum to 1.15
    assert parsed["kv_ratio"] == 0.60
    assert parsed["local_compute_prompt"] == 300.0


def test_parse_vllm_rejects_incomplete_or_non_finite() -> None:
    assert server.parse_vllm_text("<html>not metrics</html>") is None
    assert server.parse_vllm_text('vllm:prompt_tokens_total 100\nvllm:generation_tokens_total Inf\n') is None


def test_parse_sglang_and_llamacpp() -> None:
    sg = server.parse_sglang_text(
        'sglang:num_running_reqs{model_name="deepseek"} 2\n'
        'sglang:num_queue_reqs{model_name="deepseek"} 1\n'
        'sglang:token_usage{model_name="deepseek"} 0.42\n'
        'sglang:prompt_tokens_total{model_name="deepseek"} 5000\n'
        'sglang:cached_tokens_total{model_name="deepseek"} 3500\n'
        'sglang:generation_tokens_total{model_name="deepseek"} 1200\n'
    )
    assert sg is not None
    assert sg["backend"] == "sglang"
    assert sg["model_name"] == "deepseek"
    assert sg["local_compute_prompt"] == 1500.0

    lc = server.parse_llamacpp_text(
        "llamacpp:prompt_tokens_total 4000\n"
        "llamacpp:tokens_predicted_total 900\n"
        "llamacpp:requests_processing 1\n"
        "llamacpp:requests_deferred 0\n"
        "llamacpp:kv_cache_usage_ratio 0.35\n"
    )
    assert lc is not None
    assert lc["backend"] == "llamacpp"
    assert lc["running"] == 1
    assert abs(lc["kv_ratio"] - 0.35) < 1e-6


def test_burst_rate_consistency_and_tui_markup_safety(monkeypatch) -> None:
    col = server.TelemetryCollector()
    samples = [
        {
            "backend": "vllm",
            "model_name": "test[/]",
            "running": 0,
            "waiting": 0,
            "kv_ratio": 0.0,
            "prompt_total": 100.0,
            "local_compute_prompt": 50.0,
            "gen_total": 100.0,
            "prefix_queries": 100.0,
            "prefix_hits": 50.0,
            "spec_drafts": 0.0,
            "spec_draft_tokens": 0.0,
            "spec_accepted": 0.0,
            "supports_tps": True,
        },
        {
            "backend": "vllm",
            "model_name": "test[/]",
            "running": 1,
            "waiting": 0,
            "kv_ratio": 0.25,
            "prompt_total": 150.0,
            "local_compute_prompt": 60.0,
            "gen_total": 120.0,
            "prefix_queries": 150.0,
            "prefix_hits": 90.0,
            "spec_drafts": 0.0,
            "spec_draft_tokens": 0.0,
            "spec_accepted": 0.0,
            "supports_tps": True,
        },
    ]
    state = {"i": 0}
    monkeypatch.setattr(col, "_discover_if_due", lambda _now: {})
    col._discovered["http://127.0.0.1:8001"] = {
        "id": "vllm:8001:http://127.0.0.1:8001",
        "backend": "vllm",
        "url": "http://127.0.0.1:8001",
        "port": 8001,
        "fallback_name": "test[/]",
        "misses": 0,
    }
    monkeypatch.setattr(server, "scrape_known_endpoint", lambda _op, _u, _b: samples[state["i"]])

    col.sample_once()
    time.sleep(0.5)
    state["i"] = 1
    snap = col.sample_once()

    # 20 tokens over ~0.5s -> ~40 tok/s (not inflated to 100/200)
    live_tps = snap["recent_bursts"][0]["tok_s"]
    assert 30.0 <= live_tps <= 50.0

    # Ensure Rich markup brackets in model name never crash TUI
    console = Console(record=True, width=100, height=26)
    console.print(tui.build_view(snap, None, False, "API", tui.DEFAULT_API, None, 100, 26, 0, "zh"))
    assert "test[/]" in console.export_text()
    col.close()


def test_usage_store_persistence_and_periods(tmp_path) -> None:
    from datetime import datetime, timedelta

    db = tmp_path / "usage.db"
    store = server.UsageStore(db)
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    yest = now - timedelta(days=1)
    old = now - timedelta(days=10)

    store.record(wall_ts=now.timestamp(), model="qwen4", backend="vllm", prompt=1000, compute_prompt=200, cached=800, output=300)
    store.record(wall_ts=yest.timestamp(), model="qwen4", backend="vllm", prompt=2000, compute_prompt=500, cached=1500, output=400)
    store.record(wall_ts=old.timestamp(), model="ocr", backend="vllm", prompt=500, compute_prompt=500, cached=0, output=100)

    # Live in-memory overlay works before flush
    s0 = store.summary()
    assert s0["periods"]["today"]["output"] == 300
    assert s0["periods"]["today"]["total"] == 1300
    assert s0["periods"]["yesterday"]["output"] == 400
    assert s0["periods"]["7d"]["total"] == 3700
    assert s0["periods"]["30d"]["total"] == 4300
    store.close()

    # Reopen from SQLite and verify persistence + custom date range
    store2 = server.UsageStore(db)
    s1 = store2.summary()
    assert s1["periods"]["today"]["total"] == 1300
    assert s1["periods"]["yesterday"]["total"] == 2400
    assert s1["periods"]["all"]["total"] == 4300
    custom = store2.query_range(yest.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%d"))
    assert custom["totals"]["total"] == 3700
    assert len(custom["by_model"]) == 1 and custom["by_model"][0]["model"] == "qwen4"
    store2.close()
