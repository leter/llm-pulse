#!/usr/bin/env python3
"""Strata-style minimalist terminal monitor for NVIDIA GB10 + vLLM (ZH/EN bilingual).

Connects to the local ai-monitor server by default so Web and TUI share rolling
sparklines and recent burst history. Lazy-imports the local collector only when
the default local API is unreachable (never silently falls back for custom URLs).
"""

from __future__ import annotations

import argparse
import json
import re
import select
import sys
import termios
import threading
import time
import tty
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from rich import box
from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

DEFAULT_API = "http://127.0.0.1:3001/api/metrics"
MAX_API_BYTES = 2 * 1024 * 1024
CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")

GREEN = "#1fd195"
AMBER = "#e6a84c"
RED = "#ee6a6a"
TEXT = "#eff4f7"
MUTED = "#98aab7"
DIM = "#607280"
BORDER = "#34434f"
SPARK_CHARS = "▁▂▃▄▅▆▇█"

COPY = {
    "zh": {
        "brand": "LLM ",
        "overview": "实时监控  ",
        "no_engine": "无在线 vLLM 引擎",
        "no_engine_desc": "未检测到运行中的 vLLM 引擎",
        "paused": "已暂停",
        "offline": "离线",
        "stale": "过期",
        "badge_live": "[实时]",
        "badge_paused": "[已暂停]",
        "badge_offline": "[离线]",
        "badge_stale": "[陈旧]",
        "model_state": "模型状态  ",
        "states": {"Idle": "空闲", "Reading": "读取中", "Generating": "生成中", "Queued": "排队中", "Offline": "离线"},
        "burst_st": {"Live": "进行中", "Done": "完成", "Lost": "中断", "Reset": "重置"},
        "run_meta": "运行 {r} · 排队 {q} · 输出 {o}",
        "cards": {
            "speed": "生成速度",
            "gpu": "GPU 负载",
            "mem": "统一内存",
            "temp": "GPU 温度",
            "power": "实时功耗",
            "cache": "缓存与投机",
            "cpu": "CPU 负载",
            "disk": "磁盘读写",
        },
        "speed_sub": "预填充 {pre:.1f} · 总计 {all:.1f}",
        "mem_sub_proc": "GPU 分配 {gib:.1f} GiB ({n} 进程)",
        "mem_sub_avail": "可用 {gib:.1f} GiB",
        "temp_sub": "核心频率 {mhz} MHz",
        "power_sub": "统一内存架构",
        "cache_hit": "{pct:.1f} % 命中",
        "cache_kv": "KV {pct:.1f} %",
        "cache_spec": "累计投机 {m:.2f}x ({p:.0f}%)",
        "cache_pfx": "累计命中 {h}/{q}",
        "cpu_sub": "{c} 核 · {h}",
        "disk_sub": "写入 {w:.1f} MiB/s",
        "bar_kv": "KV 缓存  ",
        "bar_kv_stat": "{pct:.1f}%  运行 {r}",
        "bar_ai": "GPU 计算占用  ",
        "bar_ram": "系统统一内存  ",
        "tbl_bursts": "最近推理记录（估算）",
        "tbl_engines": "在线引擎",
        "cols_bursts": ("时间", "模型", "状态", "输入", "输出", "速度", "耗时"),
        "cols_engines": ("模型", "状态", "速度", "输入", "输出", "KV"),
        "footer_keys": "1-3 切模型   Space 暂停   r 刷新   L 切语言   q 退出",
        "footer_src": "数据源: {src} · {url}",
        "na": "不可用",
        "retry_hint": "r 重试   q 退出",
    },
    "en": {
        "brand": "LLM ",
        "overview": "Pulse  ",
        "no_engine": "No vLLM online",
        "no_engine_desc": "No active vLLM engine",
        "paused": "Paused",
        "offline": "Offline",
        "stale": "Stale",
        "badge_live": "[LIVE]",
        "badge_paused": "[PAUSED]",
        "badge_offline": "[OFFLINE]",
        "badge_stale": "[STALE]",
        "model_state": "Model state  ",
        "states": {"Idle": "Idle", "Reading": "Prefill", "Generating": "Generating", "Queued": "Queued", "Offline": "Offline"},
        "burst_st": {"Live": "Live", "Done": "Done", "Lost": "Lost", "Reset": "Reset"},
        "run_meta": "Run {r} · Q {q} · Out {o}",
        "cards": {
            "speed": "Decode Speed",
            "gpu": "GPU Load",
            "mem": "Unified Mem",
            "temp": "GPU Temp",
            "power": "Power Draw",
            "cache": "Cache & Spec",
            "cpu": "CPU Load",
            "disk": "Disk I/O",
        },
        "speed_sub": "prefill {pre:.1f} · total {all:.1f}",
        "mem_sub_proc": "GPU alloc {gib:.1f} GiB ({n})",
        "mem_sub_avail": "avail {gib:.1f} GiB",
        "temp_sub": "SM clock {mhz} MHz",
        "power_sub": "Unified memory SoC",
        "cache_hit": "{pct:.1f} % hit",
        "cache_kv": "KV {pct:.1f} %",
        "cache_spec": "cum. spec {m:.2f}x ({p:.0f}%)",
        "cache_pfx": "cum. {h}/{q}",
        "cpu_sub": "{c} cores · {h}",
        "disk_sub": "write {w:.1f} MiB/s",
        "bar_kv": "KV Cache  ",
        "bar_kv_stat": "{pct:.1f}%  run {r}",
        "bar_ai": "GPU Compute  ",
        "bar_ram": "Unified RAM  ",
        "tbl_bursts": "Recent bursts (est.)",
        "tbl_engines": "Active engines",
        "cols_bursts": ("TIME", "MODEL", "ST", "IN", "OUT", "TOK/S", "DUR"),
        "cols_engines": ("MODEL", "STATE", "TOK/S", "IN", "OUT", "KV"),
        "footer_keys": "1-3 model   Space pause   r refresh   L lang   q quit",
        "footer_src": "src: {src} · {url}",
        "na": "N/A",
        "retry_hint": "r retry   q quit",
    },
}


def clean(val: Any, limit: int = 48) -> str:
    return CTRL_RE.sub("", str(val or "")).strip()[:limit]


def fmt_num(n: float | int | None) -> str:
    if n is None:
        return "0"
    n = float(n)
    if n >= 1e6:
        return f"{n / 1e6:.2f}M"
    if n >= 1e4:
        return f"{n / 1e3:.1f}K"
    return f"{int(round(n)):,}"


def seg_bar(pct: float, width: int = 34, color: str = GREEN, indeterminate: bool = False, phase: int = 0) -> Text:
    width = max(8, width)
    t = Text()
    if indeterminate:
        span = max(3, width // 7)
        head = phase % width
        for i in range(width):
            dist = (i - head + width) % width
            t.append("█" if dist < span else "░", style=color if dist < span else DIM)
        return t
    pct = max(0.0, min(100.0, pct))
    filled = int(round(pct / 100.0 * width))
    if filled > 0:
        t.append("█" * filled, style=color)
    if width - filled > 0:
        t.append("░" * (width - filled), style=DIM)
    return t


def sparkline(values: list[float], width: int = 20, fixed_max: float = 0.0, color: str = GREEN) -> Text:
    width = max(8, width)
    arr = list(values[-width:]) if values else []
    if len(arr) < width:
        arr = [0.0] * (width - len(arr)) + arr
    hi = fixed_max if fixed_max > 0 else max([1.0, *arr])
    t = Text()
    for v in arr:
        if v <= 0:
            t.append("▁", style=DIM)
        else:
            idx = min(len(SPARK_CHARS) - 1, max(0, int((v / hi) * (len(SPARK_CHARS) - 1) + 0.35)))
            t.append(SPARK_CHARS[idx], style=color)
    return t


def metric_card(
    title: str,
    value: str,
    subtitle: str,
    series: list[float],
    *,
    fixed_max: float = 0.0,
    color: str = GREEN,
    spark_width: int = 20,
    compact: bool = False,
) -> Panel:
    rows: list[Any] = [
        Text(value, style=f"bold {TEXT}", no_wrap=True, overflow="ellipsis"),
        Text(subtitle, style=MUTED, no_wrap=True, overflow="ellipsis"),
    ]
    if not compact:
        rows.append(Text(""))
    rows.append(sparkline(series, width=spark_width, fixed_max=fixed_max, color=color))
    return Panel(
        Group(*rows),
        title=Text(title, style=MUTED),
        title_align="left",
        box=box.ROUNDED,
        border_style=BORDER,
        padding=(0, 1),
        height=5 if compact else 6,
    )


def derive_web_root(api_url: str) -> str:
    p = urllib.parse.urlsplit(api_url)
    if p.scheme and p.netloc:
        return f"{p.scheme}://{p.netloc}"
    return api_url


def build_view(
    data: dict[str, Any] | None,
    selected_id: str | None,
    paused: bool,
    source_label: str,
    api_url: str,
    error_msg: str | None,
    term_w: int,
    term_h: int,
    phase: int,
    lang: str = "zh",
) -> Group:
    c = COPY.get(lang, COPY["zh"])
    compact = term_h < 30

    if data is None:
        return Group(
            Text.assemble((c["brand"] + c["overview"], f"bold {GREEN}"), (c["badge_offline"], f"bold {RED}")),
            Rule(style=BORDER),
            Text(clean(error_msg or f"Cannot reach {api_url}", 120), style=RED),
            Text(c["retry_hint"], style=MUTED),
        )

    engines = data.get("engines") or []
    eng = next((e for e in engines if e.get("id") == selected_id), None)
    if eng is None and engines:
        eng = next((e for e in engines if e.get("role") == "main"), engines[0])

    # Header line 1
    hdr = Table.grid(expand=True)
    hdr.add_column(justify="left", ratio=3)
    hdr.add_column(justify="right", ratio=1)

    left_h = Text()
    left_h.append(c["brand"], style=f"bold {GREEN}")
    left_h.append(c["overview"], style=GREEN)
    if eng:
        btag = clean(eng.get("backend") or "llm", 12)
        left_h.append(f"{btag} · {clean(eng['url'], 32)}", style=f"bold {TEXT}")
        left_h.append("   ", style=TEXT)
        left_h.append(clean(eng["model_name"], 30), style=f"bold {TEXT}")
    else:
        left_h.append(c["no_engine"], style=f"bold {TEXT}")

    state = eng["state"] if eng else "Offline"
    st_label = c["states"].get(state, state)
    right_h = Text()
    if paused:
        right_h.append(f"● {c['paused']}   ", style=AMBER)
        right_h.append(c["badge_paused"], style=f"bold {AMBER}")
    elif error_msg:
        right_h.append(f"● {c['offline']}   ", style=RED)
        right_h.append(c["badge_offline"], style=f"bold {RED}")
    elif data.get("stale"):
        right_h.append(f"● {c['stale']} ({data.get('collector_age_s', 0):.0f}s)   ", style=RED)
        right_h.append(c["badge_stale"], style=f"bold {RED}")
    else:
        if state == "Generating":
            right_h.append(f"● {st_label} · {eng['gen_tps']:.1f} tok/s   ", style=GREEN)
        elif state == "Reading":
            right_h.append(f"● {st_label} · {eng.get('prefill_tps', 0.0):.1f} tok/s   ", style=GREEN)
        elif state == "Queued":
            right_h.append(f"● {st_label} ({eng['waiting']})   ", style=AMBER)
        else:
            right_h.append(f"● {st_label}   ", style=MUTED)
        right_h.append(c["badge_live"], style=f"bold {GREEN}")

    hdr.add_row(left_h, right_h)

    # Header line 2: model tabs
    tabs = Text()
    for idx, e in enumerate(engines, 1):
        label = f"{idx} {clean(e.get('model_name'), 26)}"
        if eng and e["id"] == eng["id"]:
            tabs.append(f"[{label}]", style=f"bold {GREEN}")
        else:
            tabs.append(label, style=MUTED)
        tabs.append("   ")

    # Model state bar
    st_row = Table.grid(expand=True)
    st_row.add_column(justify="left", ratio=2)
    st_row.add_column(justify="right", ratio=1)

    st_left = Text()
    st_left.append(c["model_state"], style=f"bold {GREEN}")
    for key in ("Idle", "Reading", "Generating", "Queued"):
        lbl = c["states"][key]
        if key == state:
            st_left.append(f"[{lbl}]  ", style=f"bold {GREEN}")
        else:
            st_left.append(f"{lbl}  ", style=DIM)

    st_right = Text(
        c["run_meta"].format(r=eng["running"], q=eng["waiting"], o=fmt_num(eng["gen_total"]))
        if eng
        else c["no_engine_desc"],
        style=MUTED,
        no_wrap=True,
    )
    st_row.add_row(st_left, st_right)

    bar_w = max(30, min(116, term_w - 4))
    kv_pct = float(eng["kv_pct"]) if eng else 0.0
    is_busy = state in ("Generating", "Reading")
    state_bar = seg_bar(
        kv_pct,
        width=bar_w,
        color=AMBER if kv_pct >= 85 else GREEN,
        indeterminate=(is_busy and kv_pct < 2.0),
        phase=phase,
    )

    # 4x2 cards grid
    hist = data.get("history") or {}
    eh = eng.get("history") if eng else {"gen_tps": [], "prefill_tps": [], "kv_pct": []}
    gpu = data.get("gpu") or {}
    mem = data.get("memory") or {}
    cpu = data.get("cpu") or {}
    disk = data.get("disk") or {}
    agg = data.get("aggregate") or {}

    spark_w = max(12, min(26, (term_w - 22) // 4))

    temp = gpu.get("temp_c")
    temp_color = RED if (temp is not None and temp >= 80) else AMBER

    if eng:
        cache_val = (
            c["cache_hit"].format(pct=eng["prefix_hit_pct"])
            if eng.get("prefix_queries", 0) > 0
            else c["cache_kv"].format(pct=kv_pct)
        )
        cache_sub = (
            c["cache_spec"].format(m=eng["spec_per_draft"], p=eng["spec_accept_pct"])
            if eng.get("spec_active")
            else c["cache_pfx"].format(h=fmt_num(eng.get("prefix_hits")), q=fmt_num(eng.get("prefix_queries")))
        )
    else:
        cache_val, cache_sub = "--", c["no_engine"]

    compute_gib = mem.get("compute_gib")
    mem_sub = (
        c["mem_sub_proc"].format(gib=compute_gib, n=gpu.get("compute_procs", 0))
        if compute_gib is not None
        else c["mem_sub_avail"].format(gib=mem.get("avail_gib", 0.0))
    )

    cards = c["cards"]
    grid = Table.grid(expand=True, padding=(0, 1))
    for _ in range(4):
        grid.add_column(ratio=1)

    grid.add_row(
        metric_card(
            cards["speed"],
            f"{(eng['gen_tps'] if eng else 0.0):.1f} tok/s",
            c["speed_sub"].format(pre=(eng.get("prefill_tps", 0.0) if eng else 0.0), all=agg.get("gen_tps", 0.0)),
            eh.get("gen_tps", []),
            spark_width=spark_w,
            compact=compact,
        ),
        metric_card(
            cards["gpu"],
            f"{int(round(gpu.get('util_pct') or 0))} %" if gpu.get("available", True) else c["na"],
            clean(gpu.get("name") or "NVIDIA GB10", 24),
            hist.get("gpu_util", []),
            fixed_max=100.0,
            spark_width=spark_w,
            compact=compact,
        ),
        metric_card(
            cards["mem"],
            f"{mem.get('used_gib', 0.0):.1f} / {mem.get('total_gib', 0.0):.0f} GiB",
            mem_sub,
            hist.get("mem_pct", []),
            fixed_max=100.0,
            spark_width=spark_w,
            compact=compact,
        ),
        metric_card(
            cards["temp"],
            f"{int(round(temp))} °C" if temp is not None else c["na"],
            c["temp_sub"].format(mhz=gpu["clock_sm_mhz"]) if gpu.get("clock_sm_mhz") else "NVIDIA GB10",
            hist.get("gpu_temp", []),
            fixed_max=95.0,
            color=temp_color,
            spark_width=spark_w,
            compact=compact,
        ),
    )
    grid.add_row(
        metric_card(
            cards["power"],
            f"{gpu['power_w']:.1f} W" if gpu.get("power_w") is not None else c["na"],
            c["power_sub"],
            hist.get("gpu_power", []),
            fixed_max=140.0,
            spark_width=spark_w,
            compact=compact,
        ),
        metric_card(
            cards["cache"],
            cache_val,
            cache_sub,
            eh.get("kv_pct", []),
            fixed_max=100.0,
            spark_width=spark_w,
            compact=compact,
        ),
        metric_card(
            cards["cpu"],
            f"{int(round(cpu.get('pct') or 0))} %",
            c["cpu_sub"].format(c=cpu.get("cores", 20), h=clean(data.get("host", "gb10"), 16)),
            hist.get("cpu_pct", []),
            fixed_max=100.0,
            spark_width=spark_w,
            compact=compact,
        ),
        metric_card(
            cards["disk"],
            f"{disk.get('read_mibs', 0.0):.1f} MiB/s",
            c["disk_sub"].format(w=disk.get("write_mibs", 0.0)),
            hist.get("disk_total", []),
            spark_width=spark_w,
            compact=compact,
        ),
    )

    # Bottom split
    left_bar_w = max(20, min(40, int(term_w * 0.34)))
    compute_pct = mem.get("compute_pct")
    ram_pct = float(mem.get("pct", 0.0))

    bar_items: list[Any] = [
        Text.assemble(
            (c["bar_kv"], f"bold {GREEN}"),
            (c["bar_kv_stat"].format(pct=kv_pct, r=eng["running"] if eng else 0), MUTED),
        ),
        seg_bar(kv_pct, width=left_bar_w, color=AMBER if kv_pct >= 85 else GREEN),
    ]
    if not compact:
        bar_items.append(Text(""))
    bar_items.extend([
        Text.assemble(
            (c["bar_ai"], f"bold {TEXT}"),
            (
                f"{compute_gib:.1f}/{mem.get('total_gib', 0.0):.0f} GiB ({compute_pct:.0f}%)"
                if (compute_gib is not None and compute_pct is not None)
                else c["na"],
                MUTED,
            ),
        ),
        seg_bar(float(compute_pct or 0.0), width=left_bar_w, color=GREEN),
    ])
    if not compact:
        bar_items.append(Text(""))
    bar_items.extend([
        Text.assemble(
            (c["bar_ram"], f"bold {TEXT}"),
            (f"{mem.get('used_gib', 0.0):.1f}/{mem.get('total_gib', 0.0):.0f} GiB ({ram_pct:.0f}%)", MUTED),
        ),
        seg_bar(ram_pct, width=left_bar_w, color=AMBER if ram_pct >= 90 else GREEN),
    ])
    left_bars = Group(*bar_items)

    recent = data.get("recent_bursts") or []
    max_rows = 4 if compact else 6
    if recent:
        rtbl = Table(box=None, padding=(0, 1), expand=True, show_edge=False)
        justs = ("left", "left", "left", "right", "right", "right", "right")
        for col, just in zip(c["cols_bursts"], justs):
            rtbl.add_column(col, justify=just, style=TEXT, header_style=DIM, no_wrap=True)
        for r in recent[:max_rows]:
            raw_st = clean(r.get("status"), 8)
            st_disp = c["burst_st"].get(raw_st, raw_st)
            st_style = f"bold {AMBER}" if raw_st == "Live" else (GREEN if raw_st == "Done" else RED)
            rtbl.add_row(
                Text(clean(r.get("time"), 10), style=TEXT),
                Text(clean(r.get("model"), 18), style=TEXT),
                Text(st_disp, style=st_style),
                Text(fmt_num(r.get("prompt")), style=TEXT),
                Text(fmt_num(r.get("output")), style=TEXT),
                Text(f"{float(r.get('tok_s') or 0.0):.1f}", style=TEXT),
                Text(f"{float(r.get('duration_s') or 0.0):.1f}s", style=TEXT),
            )
        right_panel = Group(Text(c["tbl_bursts"], style=f"bold {GREEN}"), rtbl)
    else:
        etbl = Table(box=None, padding=(0, 1), expand=True, show_edge=False)
        justs = ("left", "left", "right", "right", "right", "right")
        for col, just in zip(c["cols_engines"], justs):
            etbl.add_column(col, justify=just, style=TEXT, header_style=DIM, no_wrap=True)
        for e in engines[:max_rows]:
            raw_st = clean(e.get("state"), 12)
            st_disp = c["states"].get(raw_st, raw_st)
            st_style = AMBER if raw_st in ("Generating", "Reading") else (GREEN if raw_st == "Idle" else MUTED)
            etbl.add_row(
                Text(clean(e.get("model_name"), 18), style=TEXT),
                Text(st_disp, style=st_style),
                Text(f"{float(e.get('gen_tps') or 0.0):.1f}", style=TEXT),
                Text(fmt_num(e.get("prompt_total")), style=TEXT),
                Text(fmt_num(e.get("gen_total")), style=TEXT),
                Text(f"{float(e.get('kv_pct') or 0.0):.0f}%", style=TEXT),
            )
        right_panel = Group(Text(c["tbl_engines"], style=f"bold {GREEN}"), etbl)

    bottom = Table.grid(expand=True, padding=(0, 2))
    bottom.add_column(ratio=10)
    bottom.add_column(ratio=14)
    bottom.add_row(left_bars, right_panel)

    footer = Text()
    footer.append(c["footer_keys"], style=MUTED)
    footer.append("   |   ", style=DIM)
    footer.append(c["footer_src"].format(src=source_label, url=derive_web_root(api_url)), style=DIM)

    parts: list[Any] = [hdr, tabs, Rule(style=BORDER), st_row, state_bar]
    if not compact:
        parts.append(Text(""))
    parts.append(grid)
    if not compact:
        parts.append(Text(""))
    parts.extend([bottom, Rule(style=BORDER), footer])
    return Group(*parts)


class SourceClient:
    def __init__(self, api_url: str, allow_local_fallback: bool) -> None:
        self.api_url = api_url
        self.allow_local_fallback = allow_local_fallback
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._fallback: Any = None
        self.source_label = "API"

    def _get_fallback(self) -> Any:
        if self._fallback is None:
            from llm_pulse import server as mon_server  # noqa: PLC0415

            self._fallback = mon_server.TelemetryCollector()
        return self._fallback

    def close(self) -> None:
        if self._fallback is not None:
            self._fallback.close()

    def fetch(self, warm_pair: bool = False) -> tuple[dict[str, Any] | None, str | None]:
        req = urllib.request.Request(self.api_url, headers={"Accept": "application/json"})
        try:
            with self._opener.open(req, timeout=0.9) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status}")
                raw = resp.read(MAX_API_BYTES + 1)
                if len(raw) > MAX_API_BYTES:
                    raise RuntimeError("API payload exceeds limit")
                data = json.loads(raw.decode("utf-8"))
                self.source_label = "API"
                return data, None
        except Exception as exc:
            if not self.allow_local_fallback:
                self.source_label = "API (down)"
                return None, f"API unreachable ({self.api_url}): {exc}"
            col = self._get_fallback()
            self.source_label = "Local"
            col.sample_once()
            if warm_pair:
                time.sleep(0.5)
                col.sample_once()
            snap, _, _ = col.get_snapshot_with_freshness()
            return snap, None


def run_tui(*, api: str | None = None, lang: str = "zh", once: bool = False) -> None:
    api_url = api or DEFAULT_API
    allow_fallback = api_url == DEFAULT_API
    client = SourceClient(api_url, allow_local_fallback=allow_fallback)
    console = Console()

    if once:
        try:
            data, err = client.fetch(warm_pair=True)
            console.print(
                build_view(data, None, False, client.source_label, api_url, err, console.width, console.height, 0, lang)
            )
        finally:
            client.close()
        return

    state_lock = threading.Lock()
    shared: dict[str, Any] = {
        "data": None,
        "error": None,
        "source": client.source_label,
        "seq": 0,
        "paused": False,
    }
    stop_evt = threading.Event()
    wake_evt = threading.Event()

    init_data, init_err = client.fetch(warm_pair=False)
    shared["data"] = init_data
    shared["error"] = init_err
    shared["source"] = client.source_label
    shared["seq"] = 1

    def poller() -> None:
        while not stop_evt.is_set():
            wake_evt.wait(1.0)
            wake_evt.clear()
            if stop_evt.is_set():
                break
            with state_lock:
                if shared["paused"]:
                    continue
            d, e = client.fetch(warm_pair=False)
            with state_lock:
                if not shared["paused"]:
                    if d is not None:
                        shared["data"] = d
                    shared["error"] = e
                    shared["source"] = client.source_label
                    shared["seq"] += 1

    worker = threading.Thread(target=poller, daemon=True)
    worker.start()

    selected_id: str | None = None
    last_seq = shared["seq"]
    last_size = (console.width, console.height)
    phase = 0

    fd = sys.stdin.fileno()
    is_tty = sys.stdin.isatty()
    old_settings = termios.tcgetattr(fd) if is_tty else None

    try:
        if is_tty:
            tty.setcbreak(fd)
        with Live(
            build_view(
                shared["data"],
                selected_id,
                False,
                shared["source"],
                api_url,
                shared["error"],
                console.width,
                console.height,
                phase,
                lang,
            ),
            console=console,
            screen=True,
            auto_refresh=False,
        ) as live:
            live.refresh()
            while True:
                dirty = False
                if is_tty and select.select([sys.stdin], [], [], 0.08)[0]:
                    ch = sys.stdin.read(1)
                    if ch in ("q", "Q", "\x03"):
                        break
                    if ch == " ":
                        with state_lock:
                            shared["paused"] = not shared["paused"]
                        if not shared["paused"]:
                            wake_evt.set()
                        dirty = True
                    elif ch in ("r", "R"):
                        with state_lock:
                            shared["paused"] = False
                        wake_evt.set()
                        dirty = True
                    elif ch in ("l", "L"):
                        lang = "en" if lang == "zh" else "zh"
                        dirty = True
                    elif ch.isdigit() and ch != "0":
                        idx = int(ch) - 1
                        with state_lock:
                            engines = (shared["data"] or {}).get("engines") or []
                        if 0 <= idx < len(engines):
                            selected_id = engines[idx]["id"]
                            dirty = True
                else:
                    time.sleep(0.05)

                cur_size = (console.width, console.height)
                with state_lock:
                    cur_seq = shared["seq"]
                    snap = shared["data"]
                    err = shared["error"]
                    src = shared["source"]
                    paused = shared["paused"]

                if cur_seq != last_seq or cur_size != last_size or dirty:
                    if cur_seq != last_seq:
                        phase += 3
                        last_seq = cur_seq
                    last_size = cur_size
                    live.update(
                        build_view(snap, selected_id, paused, src, api_url, err, cur_size[0], cur_size[1], phase, lang),
                        refresh=True,
                    )
    except KeyboardInterrupt:
        pass
    finally:
        stop_evt.set()
        wake_evt.set()
        if old_settings is not None:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
        client.close()


def main() -> None:
    p = argparse.ArgumentParser(prog="llm-pulse-tui", description="Strata-style local LLM live monitor")
    p.add_argument("--api", default=DEFAULT_API, help="Monitor API URL")
    p.add_argument("--lang", choices=("zh", "en"), default="zh", help="Display language (default: zh)")
    p.add_argument("--once", action="store_true", help="Render one frame and exit")
    args = p.parse_args()
    run_tui(api=args.api, lang=args.lang, once=args.once)


if __name__ == "__main__":
    main()
