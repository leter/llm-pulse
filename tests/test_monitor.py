"""Regression and parser unit tests for llm-pulse."""

from __future__ import annotations

import json
import time
from pathlib import Path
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


def test_burst_rate_consistency_and_tui_markup_safety(monkeypatch, tmp_path) -> None:
    col = server.TelemetryCollector(usage_db_path=tmp_path / "usage.db")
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
    monkeypatch.setattr(col, "_discover_if_due", lambda _now, **_kw: {})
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


def test_usage_store_flush_rollback_no_double_count(tmp_path) -> None:
    from datetime import datetime

    db = tmp_path / "retry.db"
    store = server.UsageStore(db)
    now = datetime.now().replace(minute=0, second=0, microsecond=0).timestamp()

    # Record two distinct rows; inject a SQLite trigger that aborts on the second row
    store.record(wall_ts=now, model="model-a", backend="vllm", prompt=10, compute_prompt=10, cached=0, output=10)
    store.record(wall_ts=now, model="model-b", backend="vllm", prompt=10, compute_prompt=10, cached=0, output=10)
    assert store._conn is not None
    store._conn.execute(
        "CREATE TRIGGER fail_model_b BEFORE INSERT ON hourly_usage "
        "WHEN NEW.model = 'model-b' BEGIN SELECT RAISE(ABORT, 'simulated failure'); END;"
    )
    store._conn.commit()

    # First flush fails mid-batch; must roll back model-a instead of leaving it uncommitted
    store.flush(force=True)
    assert len(store._pending) == 2

    # Remove fault and retry flush: total must be 20 prompt + 20 output = 40 (never 60)
    store._conn.execute("DROP TRIGGER fail_model_b")
    store._conn.commit()
    store.flush(force=True)
    assert len(store._pending) == 0

    tot = store.summary()["periods"]["today"]
    assert tot["prompt"] == 20
    assert tot["output"] == 20
    assert tot["total"] == 40
    store.close()


def test_vllm_cached_token_accounting_prefers_prompt_tokens_cached(monkeypatch, tmp_path) -> None:
    col = server.TelemetryCollector(usage_db_path=tmp_path / "cached.db")
    monkeypatch.setattr(col, "_discover_if_due", lambda _now, **_kw: {})
    col._discovered["http://127.0.0.1:8001"] = {
        "id": "vllm:8001:http://127.0.0.1:8001",
        "backend": "vllm",
        "url": "http://127.0.0.1:8001",
        "port": 8001,
        "fallback_name": "qwen4",
        "misses": 0,
    }
    # Simulate prefix_cache_hits updating 1 poll BEFORE prompt_tokens_total, while prompt_tokens_cached_total stays synced
    raw_texts = [
        """
vllm:num_requests_running{model_name="qwen4"} 1
vllm:prompt_tokens_total{model_name="qwen4"} 100
vllm:prompt_tokens_by_source_total{model_name="qwen4",source="local_compute"} 100
vllm:prompt_tokens_cached_total{model_name="qwen4"} 0
vllm:generation_tokens_total{model_name="qwen4"} 10
vllm:prefix_cache_queries_total{model_name="qwen4"} 200
vllm:prefix_cache_hits_total{model_name="qwen4"} 80
""",
        """
vllm:num_requests_running{model_name="qwen4"} 1
vllm:prompt_tokens_total{model_name="qwen4"} 200
vllm:prompt_tokens_by_source_total{model_name="qwen4",source="local_compute"} 120
vllm:prompt_tokens_cached_total{model_name="qwen4"} 80
vllm:generation_tokens_total{model_name="qwen4"} 30
vllm:prefix_cache_queries_total{model_name="qwen4"} 200
vllm:prefix_cache_hits_total{model_name="qwen4"} 80
""",
    ]
    idx = {"i": 0}
    monkeypatch.setattr(
        server,
        "scrape_known_endpoint",
        lambda _op, _u, _b: server.parse_vllm_text(raw_texts[idx["i"]]),
    )
    col.sample_once()
    idx["i"] = 1
    snap = col.sample_once()

    today = snap["usage"]["periods"]["today"]
    assert today["prompt"] == 100
    assert today["compute"] == 20
    assert today["cached"] == 80
    assert today["output"] == 20
    col.close()


def test_sglang_hit_rate_gauge_does_not_invent_cached_tokens(monkeypatch, tmp_path) -> None:
    col = server.TelemetryCollector(usage_db_path=tmp_path / "sglang.db")
    monkeypatch.setattr(col, "_discover_if_due", lambda _now, **_kw: {})
    col._discovered["http://127.0.0.1:8005"] = {
        "id": "sglang:8005:http://127.0.0.1:8005",
        "backend": "sglang",
        "url": "http://127.0.0.1:8005",
        "port": 8005,
        "fallback_name": "ds",
        "misses": 0,
    }
    texts = [
        'sglang:num_running_reqs{model_name="ds"} 1\n'
        'sglang:prompt_tokens_total{model_name="ds"} 100\n'
        'sglang:generation_tokens_total{model_name="ds"} 50\n'
        'sglang:cache_hit_rate{model_name="ds"} 0.10\n',
        'sglang:num_running_reqs{model_name="ds"} 1\n'
        'sglang:prompt_tokens_total{model_name="ds"} 100\n'
        'sglang:generation_tokens_total{model_name="ds"} 60\n'
        'sglang:cache_hit_rate{model_name="ds"} 0.40\n',
    ]
    idx = {"i": 0}
    monkeypatch.setattr(
        server,
        "scrape_known_endpoint",
        lambda _op, _u, _b: server.parse_sglang_text(texts[idx["i"]]),
    )
    col.sample_once()
    idx["i"] = 1
    snap = col.sample_once()

    assert snap["engines"][0]["prefix_hit_pct"] == 40.0
    today = snap["usage"]["periods"]["today"]
    assert today["cached"] == 0
    assert today["output"] == 10
    col.close()


def test_date_validation_strata_safety_and_ipv6_decode(monkeypatch) -> None:
    assert server._is_valid_iso_date("2026-02-28") is True
    assert server._is_valid_iso_date("2026-02-30") is False
    assert server._is_valid_iso_date("2026-13-01") is False

    bad_payload = json.dumps(
        {
            "schema_version": 1,
            "model": "not-a-dict",
            "work": {"active": "NaN", "queued": None},
            "rates": {"answer_tok_s": "inf", "output_tokens_server_counter": -5},
            "kv": "bad",
        }
    ).encode("utf-8")
    monkeypatch.setattr(server, "_http_get", lambda *_a, **_kw: (200, "application/json", bad_payload))
    parsed = server.scrape_strata(None, "http://127.0.0.1:9999")  # type: ignore[arg-type]
    assert parsed is not None
    assert parsed["model_name"] == "strata"
    assert parsed["running"] == 0
    assert parsed["direct_gen_tps"] is None

    assert server._decode_proc_ipv6("00000000000000000000000000000000") == "[::1]"
    assert server._decode_proc_ipv6("00000000000000000000000001000000") == "[::1]"
    assert server._decode_proc_ipv6("0000000000000000FFFF00000100007F") == "127.0.0.1"


def test_burst_concurrency_and_ollama_loaded_state(monkeypatch, tmp_path) -> None:
    col = server.TelemetryCollector(usage_db_path=tmp_path / "burst.db")
    monkeypatch.setattr(col, "_discover_if_due", lambda _now, **_kw: {})
    col._discovered["http://127.0.0.1:8001"] = {
        "id": "vllm:8001:http://127.0.0.1:8001",
        "backend": "vllm",
        "url": "http://127.0.0.1:8001",
        "port": 8001,
        "fallback_name": "qwen4",
        "misses": 0,
    }
    col._discovered["http://127.0.0.1:11434"] = {
        "id": "ollama:11434:http://127.0.0.1:11434",
        "backend": "ollama",
        "url": "http://127.0.0.1:11434",
        "port": 11434,
        "fallback_name": "llama3",
        "misses": 0,
    }
    steps = [
        {"running": 4, "prompt_total": 100.0, "gen_total": 10.0},
        {"running": 4, "prompt_total": 200.0, "gen_total": 50.0},
        {"running": 0, "prompt_total": 200.0, "gen_total": 50.0},
    ]
    idx = {"i": 0}

    def fake_scrape(_op, url, backend):
        if backend == "ollama":
            return {"backend": "ollama", "model_name": "llama3", "running": 1, "waiting": 0, "supports_tps": False}
        s = steps[idx["i"]]
        return {
            "backend": "vllm",
            "model_name": "qwen4",
            "running": s["running"],
            "waiting": 0,
            "kv_ratio": 0.1,
            "prompt_total": s["prompt_total"],
            "local_compute_prompt": s["prompt_total"],
            "cached_prompt_total": 0.0,
            "gen_total": s["gen_total"],
            "supports_tps": True,
        }

    monkeypatch.setattr(server, "scrape_known_endpoint", fake_scrape)
    col.sample_once()
    idx["i"] = 1
    snap1 = col.sample_once()
    assert snap1["recent_bursts"][0]["concurrency"] == 4
    ollama_eng = next(e for e in snap1["engines"] if e["backend"] == "ollama")
    assert ollama_eng["state"] == "Loaded"

    # Immediately dropping running to 0 inside the 1.5s grace window must clear live concurrency while keeping peak
    idx["i"] = 2
    snap2 = col.sample_once()
    assert snap2["recent_bursts"][0]["status"] == "Live"
    assert snap2["recent_bursts"][0]["concurrency"] == 0
    assert snap2["recent_bursts"][0]["peak_concurrency"] == 4
    col.close()


def test_tui_fallback_in_memory_and_compact_80x24() -> None:
    client = tui.SourceClient("http://127.0.0.1:19999/api/metrics", allow_local_fallback=True)
    fb = client._get_fallback()
    assert str(fb._usage._db_path) == ":memory:"
    client.close()

    snap = {
        "host": "dgx-spark",
        "poll_interval_s": 1.0,
        "gpu": {"available": True, "name": "NVIDIA GB10", "util_pct": 92.0, "temp_c": 68.0, "power_w": 45.2, "clock_sm_mhz": 2400, "compute_procs": 3},
        "memory": {"is_unified": True, "used_gib": 97.1, "total_gib": 122.0, "avail_gib": 24.9, "pct": 79.6, "compute_gib": 81.4, "compute_total_gib": 122.0, "compute_pct": 66.7},
        "cpu": {"pct": 8.0, "cores": 20},
        "disk": {"read_mibs": 0.0, "write_mibs": 0.2},
        "aggregate": {"gen_tps": 164.0, "prefill_tps": 0.0, "engines_online": 3},
        "usage": {
            "periods": {"today": {"total": 1730000, "output": 23600, "prompt": 1700000, "cached": 1350000}},
            "by_model": {"today": [{"model": "qwen4-mbx-nvfp4", "prompt": 1700000, "cached": 1350000, "output": 23600, "total": 1730000}]},
        },
        "engines": [
            {"id": "v1", "backend": "vllm", "url": "http://127.0.0.1:8001", "model_name": "qwen4-mbx-nvfp4", "state": "Generating", "running": 4, "waiting": 0, "kv_pct": 16.0, "gen_tps": 164.0, "prefill_tps": 0.0, "prompt_total": 40390000, "gen_total": 607400, "prefix_queries": 40000000, "prefix_hits": 36760000, "prefix_hit_pct": 91.9, "spec_active": True, "spec_per_draft": 1.54, "spec_accept_pct": 30.0, "supports_tps": True, "history": {"gen_tps": [120, 150, 164], "prefill_tps": [0, 0, 0], "kv_pct": [15, 16, 16]}},
            {"id": "v2", "backend": "vllm", "url": "http://127.0.0.1:8002", "model_name": "ocr-mineru", "state": "Idle", "running": 0, "waiting": 0, "kv_pct": 0.0, "gen_tps": 0.0, "prefill_tps": 0.0, "prompt_total": 0, "gen_total": 0, "supports_tps": True, "history": {"gen_tps": [0], "prefill_tps": [0], "kv_pct": [0]}},
            {"id": "v3", "backend": "vllm", "url": "http://127.0.0.1:8003", "model_name": "ocr-paddle", "state": "Idle", "running": 0, "waiting": 0, "kv_pct": 0.0, "gen_tps": 0.0, "prefill_tps": 0.0, "prompt_total": 0, "gen_total": 0, "supports_tps": True, "history": {"gen_tps": [0], "prefill_tps": [0], "kv_pct": [0]}},
        ],
        "recent_bursts": [
            {"time": "16:20:01", "model": "qwen4-mbx-nvfp4", "status": "Live", "concurrency": 4, "prompt": 1600000, "reused": 1300000, "output": 77600, "tok_s": 123.6, "duration_s": 628.0},
            {"time": "16:10:01", "model": "qwen4-mbx-nvfp4", "status": "Done", "concurrency": 2, "prompt": 84300, "reused": 70000, "output": 602, "tok_s": 31.7, "duration_s": 19.0},
            {"time": "16:00:01", "model": "qwen4-mbx-nvfp4", "status": "Done", "concurrency": 1, "prompt": 50400, "reused": 40000, "output": 400, "tok_s": 50.0, "duration_s": 8.0},
            {"time": "15:50:01", "model": "qwen4-mbx-nvfp4", "status": "Done", "concurrency": 1, "prompt": 25300, "reused": 20000, "output": 891, "tok_s": 63.6, "duration_s": 14.0},
        ],
        "history": {"gpu_util": [90, 92], "gpu_temp": [66, 68], "gpu_power": [44, 45], "mem_pct": [79, 80], "cpu_pct": [6, 8], "disk_total": [0.1, 0.2]},
    }
    for lang in ("zh", "en"):
        console = Console(record=True, width=80, height=24)
        console.print(tui.build_view(snap, "v1", False, "API", tui.DEFAULT_API, None, 80, 24, 0, lang))
        lines = console.export_text().splitlines()
        assert len(lines) <= 24, f"{lang} rendered {len(lines)} lines at 80x24"


def test_ttft_histogram_quantile_and_vllm_parsing() -> None:
    text = """
vllm:prompt_tokens_total{model_name="qwen4",engine="0"} 1000
vllm:generation_tokens_total{model_name="qwen4",engine="0"} 250
vllm:time_to_first_token_seconds_bucket{le="0.1",model_name="qwen4",engine="0"} 20
vllm:time_to_first_token_seconds_bucket{le="0.25",model_name="qwen4",engine="0"} 200
vllm:time_to_first_token_seconds_bucket{le="0.5",model_name="qwen4",engine="0"} 600
vllm:time_to_first_token_seconds_bucket{le="1.0",model_name="qwen4",engine="0"} 900
vllm:time_to_first_token_seconds_bucket{le="2.5",model_name="qwen4",engine="0"} 960
vllm:time_to_first_token_seconds_bucket{le="+Inf",model_name="qwen4",engine="0"} 1000
"""
    parsed = server.parse_vllm_text(text)
    assert parsed is not None
    b = parsed["ttft_buckets"]
    assert b is not None
    p50 = server._histogram_quantile(b, 0.50)
    p95 = server._histogram_quantile(b, 0.95)
    assert p50 is not None and 0.40 <= p50 <= 0.48
    assert p95 is not None and 2.1 <= p95 <= 2.4


def test_generic_openai_models_probe_and_standby_persistence(monkeypatch, tmp_path) -> None:
    payload = json.dumps({"object": "list", "data": [{"id": "whisper-large-v3"}]}).encode("utf-8")
    monkeypatch.setattr(server, "_http_get_ex", lambda *_a, **_kw: (200, "application/json", payload))
    oa = server.scrape_openai_models(None, "http://127.0.0.1:8005")  # type: ignore[arg-type]
    assert isinstance(oa, dict)
    assert oa["backend"] == "openai"
    assert oa["model_name"] == "whisper-large-v3"
    assert oa["supports_tps"] is False

    monkeypatch.setattr(server, "_http_get_ex", lambda *_a, **_kw: (401, "application/json", b"{}"))
    assert server.scrape_openai_models(None, "http://127.0.0.1:4000") == "auth_rejected"

    db = tmp_path / "standby.db"
    st = server.UsageStore(db)
    now = time.time()
    st.upsert_known_engine("http://127.0.0.1:8005", "vllm", "qwen3-asr", now)
    st.close()

    st2 = server.UsageStore(db)
    known = st2.load_known_engines()
    assert "http://127.0.0.1:8005" in known
    assert known["http://127.0.0.1:8005"]["model_name"] == "qwen3-asr"
    st2.close()


def test_csv_export_formula_sanitization_and_daily_summary(tmp_path) -> None:
    from datetime import datetime

    store = server.UsageStore(tmp_path / "exp.db")
    now = datetime.now().replace(minute=0, second=0, microsecond=0).timestamp()
    store.record(wall_ts=now, model="=evil_model", backend="vllm", prompt=500, compute_prompt=100, cached=400, output=50)
    summ = store.summary()
    assert len(summ["daily"]["today"]) == 1
    assert summ["daily"]["today"][0]["total"] == 550

    res = store.query_range(None, None)
    csv_models = server._format_usage_csv(res, view="models").decode("utf-8-sig")
    assert "'=evil_model,500,100,400,50,550" in csv_models
    assert "TOTAL,500,100,400,50,550" in csv_models

    csv_daily = server._format_usage_csv(res, view="daily").decode("utf-8-sig")
    assert "day,prompt_tokens,compute_prompt_tokens,cached_tokens,output_tokens,total_tokens" in csv_daily
    store.close()


def test_alert_manager_sustained_threshold_and_engine_offline() -> None:
    mgr = server.AlertManager(webhook_url=None)
    gpu_hot = {"temp_c": 85.0}
    # At t=0: starts tracking, does not fire yet
    a0 = mgr.evaluate(host="h1", now_mono=100.0, now_wall=1000.0, gpu=gpu_hot, mem_pct=50.0, engines=[])
    assert a0 == []
    # At t=11s: sustained >= 10s -> fires
    a1 = mgr.evaluate(host="h1", now_mono=111.0, now_wall=1011.0, gpu=gpu_hot, mem_pct=50.0, engines=[])
    assert len(a1) == 1 and a1[0]["code"] == "gpu_temp"
    # Recovery clears alert immediately
    a2 = mgr.evaluate(host="h1", now_mono=112.0, now_wall=1012.0, gpu={"temp_c": 70.0}, mem_pct=50.0, engines=[])
    assert a2 == []

    # Engine offline transient alert
    mgr.notify_engine_offline("http://127.0.0.1:8005", "qwen3-asr", 120.0, 1020.0, "h1")
    a3 = mgr.evaluate(host="h1", now_mono=125.0, now_wall=1025.0, gpu={"temp_c": 70.0}, mem_pct=50.0, engines=[])
    assert len(a3) == 1 and a3[0]["code"] == "engine_offline"
    mgr.clear_engine_offline("http://127.0.0.1:8005")
    a4 = mgr.evaluate(host="h1", now_mono=126.0, now_wall=1026.0, gpu={"temp_c": 70.0}, mem_pct=50.0, engines=[])
    assert a4 == []


def test_tui_daily_mode_standby_and_multi_gpu_render() -> None:
    snap = {
        "host": "rig",
        "poll_interval_s": 1.0,
        "gpu": {
            "available": True,
            "name": "2× RTX 4090",
            "gpu_count": 2,
            "is_unified": False,
            "util_pct": 65.0,
            "temp_c": 72.0,
            "power_w": 420.0,
            "power_limit_w": 900.0,
            "clock_sm_mhz": 2520,
            "compute_procs": 2,
            "gpus": [
                {"index": 0, "name": "RTX 4090", "is_unified": False, "util_pct": 80.0, "temp_c": 72.0, "power_w": 240.0, "power_limit_w": 450.0, "clock_sm_mhz": 2520, "vram_used_gib": 18.0, "vram_total_gib": 24.0, "compute_mem_gib": 18.0, "compute_procs": 1},
                {"index": 1, "name": "RTX 4090", "is_unified": False, "util_pct": 50.0, "temp_c": 65.0, "power_w": 180.0, "power_limit_w": 450.0, "clock_sm_mhz": 2400, "vram_used_gib": 12.0, "vram_total_gib": 24.0, "compute_mem_gib": 12.0, "compute_procs": 1},
            ],
        },
        "memory": {"is_unified": False, "used_gib": 32.0, "total_gib": 128.0, "avail_gib": 96.0, "pct": 25.0, "compute_gib": 30.0, "compute_total_gib": 48.0, "compute_pct": 62.5},
        "cpu": {"pct": 12.0, "cores": 32},
        "disk": {"read_mibs": 0.0, "write_mibs": 0.0},
        "aggregate": {"gen_tps": 90.0, "prefill_tps": 0.0, "engines_online": 1},
        "usage": {
            "periods": {"7d": {"total": 250000, "output": 50000, "prompt": 200000, "cached": 120000}},
            "by_model": {"7d": []},
            "daily": {"7d": [{"day": "2026-12-18", "prompt": 200000, "cached": 120000, "output": 50000, "total": 250000}]},
        },
        "engines": [
            {"id": "v1", "backend": "vllm", "url": "http://127.0.0.1:8001", "model_name": "qwen4", "state": "Generating", "running": 2, "waiting": 0, "kv_pct": 20.0, "gen_tps": 90.0, "prefill_tps": 0.0, "prompt_total": 1000, "gen_total": 500, "prefix_queries": 1000, "prefix_hits": 800, "prefix_hit_pct": 80.0, "ttft_p50_ms": 320, "ttft_p95_ms": 810, "supports_tps": True, "history": {"gen_tps": [90.0], "prefill_tps": [0.0], "kv_pct": [20.0]}},
        ],
        "standby_engines": [{"url": "http://127.0.0.1:8005", "backend": "vllm", "model_name": "qwen3-asr", "last_seen_ts": time.time()}],
        "alerts": [{"id": "gpu_temp", "code": "gpu_temp", "level": "warn", "message_zh": "温度提醒", "message_en": "Temp warn"}],
        "recent_bursts": [],
        "history": {"gpu_util": [65.0], "gpu_temp": [72.0], "gpu_power": [420.0], "mem_pct": [62.5], "cpu_pct": [12.0], "disk_total": [0.0]},
    }
    console = Console(record=True, width=120, height=32)
    console.print(tui.build_view(snap, "v1", False, "API", tui.DEFAULT_API, None, 120, 32, 0, "zh", "7d", "daily", 0))
    txt = console.export_text()
    assert "qwen3-asr (待机)" in txt
    assert "TTFT 320ms" in txt
    assert "[G0]" in txt
    assert "18.0/24 GiB" in txt
    assert "30.0/48" not in txt
    assert "120.0K" in txt
    assert "2026-12-18" in txt
    assert "温度提醒" in txt

    # Compact 80x24 must still surface alerts without overflowing 24 lines
    compact = Console(record=True, width=80, height=24)
    compact.print(tui.build_view(snap, "v1", False, "API", tui.DEFAULT_API, None, 80, 24, 0, "zh", "7d", "daily", 0))
    ctext = compact.export_text()
    assert "▲1" in ctext
    assert len(ctext.splitlines()) <= 24


def test_rolling_ttft_expires_and_sglang_hit_flag(monkeypatch, tmp_path) -> None:
    col = server.TelemetryCollector(usage_db_path=tmp_path / "ttft.db")
    monkeypatch.setattr(col, "_discover_if_due", lambda _now, **_kw: {})
    col._discovered["http://127.0.0.1:8001"] = {
        "id": "vllm:8001:http://127.0.0.1:8001",
        "backend": "vllm",
        "url": "http://127.0.0.1:8001",
        "port": 8001,
        "fallback_name": "qwen4",
        "misses": 0,
    }
    col._discovered["http://127.0.0.1:8005"] = {
        "id": "sglang:8005:http://127.0.0.1:8005",
        "backend": "sglang",
        "url": "http://127.0.0.1:8005",
        "port": 8005,
        "fallback_name": "ds",
        "misses": 0,
    }
    now = {"t": 1000.0}
    monkeypatch.setattr(server.time, "monotonic", lambda: now["t"])
    vllm_samples = [
        'vllm:prompt_tokens_total{model_name="qwen4"} 100\n'
        'vllm:generation_tokens_total{model_name="qwen4"} 10\n'
        'vllm:time_to_first_token_seconds_bucket{le="0.5",model_name="qwen4"} 10\n'
        'vllm:time_to_first_token_seconds_bucket{le="+Inf",model_name="qwen4"} 10\n',
        'vllm:prompt_tokens_total{model_name="qwen4"} 200\n'
        'vllm:generation_tokens_total{model_name="qwen4"} 20\n'
        'vllm:time_to_first_token_seconds_bucket{le="0.5",model_name="qwen4"} 20\n'
        'vllm:time_to_first_token_seconds_bucket{le="+Inf",model_name="qwen4"} 20\n',
    ]
    sg_text = (
        'sglang:num_running_reqs{model_name="ds"} 1\n'
        'sglang:prompt_tokens_total{model_name="ds"} 100\n'
        'sglang:generation_tokens_total{model_name="ds"} 50\n'
        'sglang:cache_hit_rate{model_name="ds"} 0.72\n'
    )
    step = {"i": 0}

    def fake_scrape(_op, _u, backend):
        if backend == "sglang":
            return server.parse_sglang_text(sg_text)
        return server.parse_vllm_text(vllm_samples[step["i"]])

    monkeypatch.setattr(server, "scrape_known_endpoint", fake_scrape)

    # t=1000: baseline only -> no rolling delta yet
    snap0 = col.sample_once()
    e_sg = next(e for e in snap0["engines"] if e["backend"] == "sglang")
    assert e_sg["has_prefix_hit_pct"] is True
    assert e_sg["prefix_hit_pct"] == 72.0

    # t=1005: 10 new requests arrive -> rolling TTFT populated
    now["t"] = 1005.0
    step["i"] = 1
    snap1 = col.sample_once()
    e_v1 = next(e for e in snap1["engines"] if e["backend"] == "vllm")
    assert e_v1["ttft_p50_ms"] is not None

    # t=1310 (>300s later) with no new requests -> rolling TTFT expires to None
    now["t"] = 1310.0
    snap2 = col.sample_once()
    e_v2 = next(e for e in snap2["engines"] if e["backend"] == "vllm")
    assert e_v2["ttft_p50_ms"] is None
    col.close()


def test_openai_running_zero_and_native_upgrade(monkeypatch, tmp_path) -> None:
    col = server.TelemetryCollector(usage_db_path=tmp_path / "upg.db")
    monkeypatch.setattr(server, "scan_local_listening_urls", lambda _p: ["http://127.0.0.1:8009"])
    monkeypatch.setattr(server, "EXTRA_URLS", [])

    # First discovery: only /v1/models is available -> classified as openai with running=0
    oa_body = json.dumps({"object": "list", "data": [{"id": "whisper-v3"}, {"id": "kokoro"}]}).encode("utf-8")
    monkeypatch.setattr(server, "_probe_native_telemetry", lambda _op, _u: None)
    monkeypatch.setattr(server, "_http_get_ex", lambda *_a, **_kw: (200, "application/json", oa_body))
    now = {"t": 100.0}
    monkeypatch.setattr(server.time, "monotonic", lambda: now["t"])

    snap1 = col.sample_once()
    assert len(snap1["engines"]) == 1
    assert snap1["engines"][0]["backend"] == "openai"
    assert snap1["engines"][0]["running"] == 0
    assert snap1["engines"][0]["state"] == "Loaded"

    # 35s later: native vLLM /metrics becomes available -> upgrades automatically
    now["t"] = 135.0
    vllm_parsed = server.parse_vllm_text(
        'vllm:prompt_tokens_total{model_name="qwen3-asr"} 10\n'
        'vllm:generation_tokens_total{model_name="qwen3-asr"} 5\n'
    )
    assert vllm_parsed is not None
    monkeypatch.setattr(server, "_probe_native_telemetry", lambda _op, _u: ("vllm", vllm_parsed))
    snap2 = col.sample_once()
    assert snap2["engines"][0]["backend"] == "vllm"
    assert snap2["engines"][0]["supports_tps"] is True
    col.close()


def test_nvml_single_device_failure_preserves_healthy_gpu(monkeypatch) -> None:
    class FakeUtil:
        gpu = 77

    class FakeMem:
        used = 12 * 1024 ** 3
        total = 24 * 1024 ** 3

    class FakeNvml:
        NVML_TEMPERATURE_GPU = 0
        NVML_CLOCK_SM = 0

        @staticmethod
        def nvmlDeviceGetUtilizationRates(h):
            if h == "bad":
                raise RuntimeError("NVML_ERROR_GPU_IS_LOST")
            return FakeUtil()

        @staticmethod
        def nvmlDeviceGetMemoryInfo(_h):
            return FakeMem()

        @staticmethod
        def nvmlDeviceGetTemperature(_h, _t):
            return 64

        @staticmethod
        def nvmlDeviceGetPowerUsage(_h):
            return 150000

        @staticmethod
        def nvmlDeviceGetEnforcedPowerLimit(_h):
            return 450000

        @staticmethod
        def nvmlDeviceGetClockInfo(_h, _c):
            return 2500

        @staticmethod
        def nvmlDeviceGetComputeRunningProcesses(_h):
            return []

    monkeypatch.setattr(server, "pynvml", FakeNvml)
    reader = server.NvmlReader.__new__(server.NvmlReader)
    reader._initialized = True
    reader._handles = [(0, "ok", "RTX 4090"), (1, "bad", "RTX 4090")]
    reader._name = "2× RTX 4090"
    reader._next_retry_mono = 0.0
    reader._backoff_s = 1.0

    out = reader.read()
    assert out["available"] is True
    assert out["gpu_count"] == 1
    assert out["util_pct"] == 77.0
    assert out["vram_used_gib"] == 12.0


def test_sample_once_interrupts_immediately_on_stop_evt(monkeypatch, tmp_path) -> None:
    import threading

    col = server.TelemetryCollector(usage_db_path=tmp_path / "stop.db")
    monkeypatch.setattr(col, "_discover_if_due", lambda _now, **_kw: {})
    col._discovered["http://127.0.0.1:8001"] = {
        "id": "vllm:8001:http://127.0.0.1:8001",
        "backend": "vllm",
        "url": "http://127.0.0.1:8001",
        "port": 8001,
        "fallback_name": "qwen4",
        "misses": 0,
    }
    called = {"n": 0}

    def fake_scrape(*_a, **_kw):
        called["n"] += 1
        return None

    monkeypatch.setattr(server, "scrape_known_endpoint", fake_scrape)
    stop_evt = threading.Event()
    stop_evt.set()
    col.sample_once(stop_evt=stop_evt)
    assert called["n"] == 0
    col.close()
