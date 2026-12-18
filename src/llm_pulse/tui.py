#!/usr/bin/env python3
"""Strata-inspired minimalist terminal monitor for NVIDIA GB10 / Linux GPUs + local LLMs.

Features:
  - Asymmetric 2-tier layout: 3 Hero cards with crisp 3-row box-drawing big digits
    (Decode Speed, GPU Load, Unified/VRAM %) + 5 sleek secondary hardware/cache tiles.
  - Wavy Braille activity bar for live generation + sleek hairline progress bars
    with generous breathing room and exact full-width alignment.
  - Instant ZH / EN toggle (hotkey L), non-blocking background polling, safe Text rendering.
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
TEXT = "#f0f5f8"
MUTED = "#98aab8"
DIM = "#5c6f7e"
TRACK = "#2a3742"
BORDER = "#31404c"
HERO_BORDER = "#3d505e"
SPARK_CHARS = "▁▂▃▄▅▆▇█"
WAVE_CHARS = "⣀⡠⠤⠔⠊⠉⠑⠢⠤⢄"

# Crisp 3-row heavy box-drawing numerals (each glyph has fixed width per row)
BIG_GLYPHS: dict[str, tuple[str, str, str]] = {
    "0": ("┏━┓", "┃ ┃", "┗━┛"),
    "1": ("╺┓ ", " ┃ ", "╺┻╸"),
    "2": ("╺━┓", "┏━┛", "┗━╸"),
    "3": ("╺━┓", " ━┫", "╺━┛"),
    "4": ("╻ ╻", "┗━┫", "  ╹"),
    "5": ("┏━╸", "┗━┓", "╺━┛"),
    "6": ("┏━╸", "┣━┓", "┗━┛"),
    "7": ("━━┓", "  ┃", "  ╹"),
    "8": ("┏━┓", "┣━┫", "┗━┛"),
    "9": ("┏━┓", "┗━┫", "╺━┛"),
    ".": (" ", " ", "▄"),
    "%": ("○╱", "╱ ", "╱○"),
    "-": ("   ", "━━━", "   "),
    " ": (" ", " ", " "),
}

COPY = {
    "zh": {
        "brand": "LLM ",
        "overview": "实时监控  ",
        "no_engine": "无在线 LLM 引擎",
        "no_engine_desc": "自动扫描本机监听端口中...",
        "paused": "已暂停",
        "offline": "离线",
        "stale": "过期",
        "badge_live": "[实时]",
        "badge_paused": "[已暂停]",
        "badge_offline": "[离线]",
        "badge_stale": "[陈旧]",
        "model_state": "模型状态  ",
        "states": {"Idle": "空闲", "Reading": "读取中", "Generating": "生成中", "Queued": "排队中", "Loaded": "已加载", "Offline": "离线"},
        "burst_st": {"Live": "进行中", "Done": "完成", "Lost": "中断", "Reset": "重置"},
        "run_meta": "运行 {r} · 排队 {q} · 输出 {o}",
        "cards": {
            "speed": "生成速度",
            "gpu": "GPU 负载",
            "mem": "统一内存",
            "vram": "显存占用",
            "temp": "GPU 温度",
            "power": "实时功耗",
            "cache": "缓存与投机",
            "cpu": "CPU 负载",
            "disk": "磁盘读写",
        },
        "speed_sub": "预填充 {pre:.1f} · 全部 {all:.1f}",
        "mem_sub_proc": "GPU 分配 {gib:.1f} GiB ({n} 进程)",
        "mem_sub_avail": "可用 {gib:.1f} GiB",
        "temp_sub": "频率 {mhz} MHz",
        "power_sub_unified": "统一内存架构",
        "power_sub_limit": "上限 {lim} W",
        "cache_hit": "{pct:.1f}% 命中",
        "cache_kv": "KV {pct:.1f}%",
        "cache_spec": "投机 {m:.2f}x ({p:.0f}%)",
        "cache_pfx": "命中 {h}/{q}",
        "cache_gauge": "实时命中率",
        "cpu_sub": "{c} 核 · {h}",
        "disk_sub": "写入 {w:.1f} MiB/s",
        "bar_kv": "KV 缓存",
        "bar_kv_meta": "运行 {r}",
        "bar_ai": "GPU 计算占用",
        "bar_vram": "GPU 显存",
        "bar_ram": "系统统一内存",
        "tbl_bursts": "最近推理记录（估算）",
        "tbl_engines": "在线引擎",
        "tbl_usage": "周期 Token 明细",
        "tbl_daily": "按天 Token 趋势",
        "tbl_usage_empty": "该周期暂无记录（新推理将自动落盘累计）",
        "cols_bursts": ("时间", "模型", "状态", "输入", "输出", "速度", "耗时"),
        "cols_engines": ("模型", "状态", "速度", "输入", "输出", "KV"),
        "cols_usage": ("模型", "输入", "缓存", "输出", "总计"),
        "cols_daily": ("日期", "趋势", "输入", "缓存", "输出", "总计"),
        "cols_daily_compact": ("日期", "趋势", "输入", "输出", "总计"),
        "standby": "待机",
        "usage_title": "Token 累计  ",
        "periods": {"today": "今日", "yesterday": "昨日", "7d": "7天", "30d": "30天", "all": "全部"},
        "usage_stats": "总计 {tot} · 输出 {out} · 输入 {inp} · 缓存 {ch}",
        "footer_keys": "1-3 切模型   T 切周期   M 切明细   Space 暂停   L 切语言   q 退出",
        "footer_keys_compact": "1-3 模型  T 周期  M 明细  Space 暂停  L 语言  q 退出",
        "footer_src": "数据源: {src} · {url}",
        "na": "不可用",
        "retry_hint": "r 重试   q 退出",
    },
    "en": {
        "brand": "LLM ",
        "overview": "Pulse  ",
        "no_engine": "No LLM online",
        "no_engine_desc": "Auto-scanning local ports...",
        "paused": "Paused",
        "offline": "Offline",
        "stale": "Stale",
        "badge_live": "[LIVE]",
        "badge_paused": "[PAUSED]",
        "badge_offline": "[OFFLINE]",
        "badge_stale": "[STALE]",
        "model_state": "Model state  ",
        "states": {"Idle": "Idle", "Reading": "Prefill", "Generating": "Generating", "Queued": "Queued", "Loaded": "Loaded", "Offline": "Offline"},
        "burst_st": {"Live": "Live", "Done": "Done", "Lost": "Lost", "Reset": "Reset"},
        "run_meta": "Run {r} · Q {q} · Out {o}",
        "cards": {
            "speed": "Decode Speed",
            "gpu": "GPU Load",
            "mem": "Unified Mem",
            "vram": "GPU VRAM",
            "temp": "GPU Temp",
            "power": "Power Draw",
            "cache": "Cache & Spec",
            "cpu": "CPU Load",
            "disk": "Disk I/O",
        },
        "speed_sub": "prefill {pre:.1f} · all {all:.1f}",
        "mem_sub_proc": "GPU alloc {gib:.1f} GiB ({n})",
        "mem_sub_avail": "avail {gib:.1f} GiB",
        "temp_sub": "SM {mhz} MHz",
        "power_sub_unified": "Unified SoC",
        "power_sub_limit": "limit {lim} W",
        "cache_hit": "{pct:.1f}% hit",
        "cache_kv": "KV {pct:.1f}%",
        "cache_spec": "spec {m:.2f}x ({p:.0f}%)",
        "cache_pfx": "hit {h}/{q}",
        "cache_gauge": "live hit rate",
        "cpu_sub": "{c} cores · {h}",
        "disk_sub": "write {w:.1f} MiB/s",
        "bar_kv": "KV Cache",
        "bar_kv_meta": "run {r}",
        "bar_ai": "GPU Compute",
        "bar_vram": "GPU VRAM",
        "bar_ram": "Unified RAM",
        "tbl_bursts": "Recent bursts (est.)",
        "tbl_engines": "Active engines",
        "tbl_usage": "Usage by model",
        "tbl_daily": "Daily token trend",
        "tbl_usage_empty": "No recorded tokens in this period yet",
        "cols_bursts": ("TIME", "MODEL", "ST", "IN", "OUT", "TOK/S", "DUR"),
        "cols_engines": ("MODEL", "STATE", "TOK/S", "IN", "OUT", "KV"),
        "cols_usage": ("MODEL", "PROMPT", "CACHED", "OUTPUT", "TOTAL"),
        "cols_daily": ("DATE", "TREND", "PROMPT", "CACHED", "OUTPUT", "TOTAL"),
        "cols_daily_compact": ("DATE", "TREND", "PROMPT", "OUTPUT", "TOTAL"),
        "standby": "standby",
        "usage_title": "Token usage  ",
        "periods": {"today": "Today", "yesterday": "Yest", "7d": "7D", "30d": "30D", "all": "All"},
        "usage_stats": "Total {tot} · Out {out} · In {inp} · Cache {ch}",
        "footer_keys": "1-3 model   T period   M breakdown   Space pause   L lang   q quit",
        "footer_keys_compact": "1-3 model  T period  M view  Space pause  L lang  q quit",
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


def render_big_number(
    value_str: str,
    unit: str = "",
    aux: str = "",
    *,
    color: str = TEXT,
) -> Group:
    """Render crisp 3-row heavy box-drawing numerals with unit aligned on row 2/3."""
    lines = ["", "", ""]
    for ch in value_str:
        g = BIG_GLYPHS.get(ch, BIG_GLYPHS[" "])
        for i in range(3):
            if lines[i]:
                lines[i] += " "
            lines[i] += g[i]

    r0 = Text(lines[0], style=f"bold {color}", no_wrap=True, overflow="ellipsis")
    r1 = Text(lines[1], style=f"bold {color}", no_wrap=True, overflow="ellipsis")
    if aux:
        r1.append(f"  {aux}", style=MUTED)
    r2 = Text(lines[2], style=f"bold {color}", no_wrap=True, overflow="ellipsis")
    if unit:
        r2.append(f"  {unit}", style=f"bold {MUTED}")
    return Group(r0, r1, r2)


def wave_bar(pct: float, width: int, *, color: str = GREEN, flowing: bool = False, phase: int = 0) -> Text:
    """Wavy Braille waveform fill + fine hairline track (gives natural optical breathing space)."""
    width = max(10, width)
    pct = max(0.0, min(100.0, pct))
    filled = int(round(pct / 100.0 * width))
    t = Text(no_wrap=True)
    if filled > 0:
        wlen = len(WAVE_CHARS)
        shift = phase if flowing else 0
        wave_str = "".join(WAVE_CHARS[(i + shift) % wlen] for i in range(filled))
        t.append(wave_str, style=f"bold {color}")
    rem = width - filled
    if rem > 0:
        t.append("─" * rem, style=TRACK)
    return t


def sleek_bar(pct: float, width: int, *, color: str = GREEN) -> Text:
    """Refined heavy-line progress bar with glowing endpoint dot + fine track."""
    width = max(10, width)
    pct = max(0.0, min(100.0, pct))
    filled = int(round(pct / 100.0 * width))
    t = Text(no_wrap=True)
    if filled > 0:
        if filled < width:
            t.append("━" * max(0, filled - 1), style=color)
            t.append("●", style=f"bold {color}")
        else:
            t.append("━" * filled, style=color)
    rem = width - filled
    if rem > 0:
        t.append("─" * rem, style=TRACK)
    return t


def sparkline(values: list[float], width: int, fixed_max: float = 0.0, color: str = GREEN) -> Text:
    width = max(8, width)
    arr = list(values[-width:]) if values else []
    if len(arr) < width:
        arr = [0.0] * (width - len(arr)) + arr
    hi = fixed_max if fixed_max > 0 else max([1.0, *arr])
    t = Text(no_wrap=True)
    for v in arr:
        if v <= 0:
            t.append("▁", style=TRACK)
        else:
            idx = min(len(SPARK_CHARS) - 1, max(0, int((v / hi) * (len(SPARK_CHARS) - 1) + 0.35)))
            t.append(SPARK_CHARS[idx], style=color)
    return t


def segment_gauge(pct: float, width: int, color: str = GREEN) -> Text:
    """Horizontal 0-100% segmented capacity meter: solid filled blocks + hollow empty blocks."""
    slots = max(8, width)
    clamped = max(0.0, min(100.0, pct))
    if clamped >= 99.5:
        filled = slots
    elif clamped > 0.0:
        filled = min(slots - 1, max(1, int(round(clamped / 100.0 * slots))))
    else:
        filled = 0
    t = Text(no_wrap=True)
    if filled > 0:
        t.append("▮" * filled, style=color)
    rem = slots - filled
    if rem > 0:
        t.append("▯" * rem, style=TRACK)
    return t


def hero_card(
    title: str,
    big_num: str,
    unit: str,
    aux: str,
    subtitle: str,
    series: list[float],
    *,
    num_color: str = TEXT,
    bar_color: str = GREEN,
    fixed_max: float = 0.0,
    spark_width: int = 28,
    use_big: bool = True,
    gauge_pct: float | None = None,
) -> Panel:
    vis = (
        segment_gauge(gauge_pct, width=spark_width, color=bar_color)
        if gauge_pct is not None
        else sparkline(series, width=spark_width, fixed_max=fixed_max, color=bar_color)
    )
    if use_big:
        body = Group(
            render_big_number(big_num, unit=unit, aux=aux, color=num_color),
            Text(subtitle, style=MUTED, no_wrap=True, overflow="ellipsis"),
            vis,
        )
        height = 7
    else:
        val_line = Text(no_wrap=True, overflow="ellipsis")
        val_line.append(big_num, style=f"bold {num_color}")
        if unit:
            val_line.append(f" {unit}", style=MUTED)
        if aux:
            val_line.append(f"  {aux}", style=MUTED)
        body = Group(
            val_line,
            Text(subtitle, style=MUTED, no_wrap=True, overflow="ellipsis"),
            vis,
        )
        height = 5
    return Panel(
        body,
        title=Text(title, style=f"bold {MUTED}"),
        title_align="left",
        box=box.ROUNDED,
        border_style=HERO_BORDER,
        padding=(0, 1),
        height=height,
    )


def sub_card(
    title: str,
    value: str,
    subtitle: str,
    series: list[float],
    *,
    val_color: str = TEXT,
    bar_color: str = GREEN,
    fixed_max: float = 0.0,
    spark_width: int = 16,
    gauge_pct: float | None = None,
) -> Panel:
    vis = (
        segment_gauge(gauge_pct, width=spark_width, color=bar_color)
        if gauge_pct is not None
        else sparkline(series, width=spark_width, fixed_max=fixed_max, color=bar_color)
    )
    body = Group(
        Text(value, style=f"bold {val_color}", no_wrap=True, overflow="ellipsis"),
        Text(subtitle, style=MUTED, no_wrap=True, overflow="ellipsis"),
        vis,
    )
    return Panel(
        body,
        title=Text(title, style=MUTED),
        title_align="left",
        box=box.ROUNDED,
        border_style=BORDER,
        padding=(0, 1),
        height=5,
    )


def derive_web_root(api_url: str) -> str:
    p = urllib.parse.urlsplit(api_url)
    if p.scheme and p.netloc:
        return f"{p.scheme}://{p.netloc}"
    return api_url


PERIOD_ORDER = ("today", "yesterday", "7d", "30d", "all")
TABLE_MODES = ("live", "models", "daily")


def fmt_ms(ms: Any) -> str:
    if ms is None:
        return "--"
    v = float(ms)
    return f"{v / 1000.0:.2f}s" if v >= 1000.0 else f"{int(round(v))}ms"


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
    period: str = "today",
    table_mode: str = "live",
    selected_gpu_idx: int = -1,
) -> Group:
    c = COPY.get(lang, COPY["zh"])
    use_big = term_w >= 96 and term_h >= 27
    spacious = term_h >= 31
    compact_h = term_h <= 25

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

    # Header line 1 (right column auto-sized with no_wrap so [LIVE]/[实时] never wraps)
    hdr = Table.grid(expand=True)
    hdr.add_column(justify="left", ratio=1, no_wrap=True, overflow="ellipsis")
    hdr.add_column(justify="right", no_wrap=True)

    left_h = Text()
    left_h.append(c["brand"], style=f"bold {GREEN}")
    left_h.append(c["overview"], style=GREEN)
    if eng:
        btag = clean(eng.get("backend") or "llm", 12)
        left_h.append(f"{btag} · {clean(eng['url'], 32)}", style=MUTED)
        left_h.append("   ", style=TEXT)
        left_h.append(clean(eng["model_name"], 30), style=f"bold {TEXT}")
    else:
        left_h.append(c["no_engine"], style=f"bold {TEXT}")

    state = eng["state"] if eng else "Offline"
    st_label = c["states"].get(state, state)
    alerts = data.get("alerts") or []
    right_h = Text()
    if compact_h and alerts:
        is_crit_h = any(a.get("level") == "crit" for a in alerts)
        right_h.append(f"▲{len(alerts)} ", style=f"bold {RED if is_crit_h else AMBER}")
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
        elif state == "Loaded":
            right_h.append(f"● {st_label}   ", style=GREEN)
        else:
            right_h.append(f"● {st_label}   ", style=MUTED)
        right_h.append(c["badge_live"], style=f"bold {GREEN}")

    hdr.add_row(left_h, right_h)

    # Header line 2: model tabs + standby chips
    tabs = Text(no_wrap=True, overflow="ellipsis")
    for idx, e in enumerate(engines, 1):
        label = f"{idx} {clean(e.get('model_name'), 26)}"
        if eng and e["id"] == eng["id"]:
            tabs.append(f"[{label}]", style=f"bold {GREEN}")
        else:
            tabs.append(label, style=MUTED)
        tabs.append("   ")
    for sb in (data.get("standby_engines") or [])[:4]:
        tabs.append(f"○ {clean(sb.get('model_name'), 22)} ({c['standby']})   ", style=DIM)

    # Model state strip + full-width wavy Braille activity bar
    st_row = Table.grid(expand=True)
    st_row.add_column(justify="left", ratio=1, no_wrap=True, overflow="ellipsis")
    st_row.add_column(justify="right", no_wrap=True)

    st_left = Text(no_wrap=True, overflow="ellipsis")
    st_left.append(c["model_state"], style=f"bold {GREEN}")
    for key in ("Idle", "Reading", "Generating", "Queued"):
        lbl = c["states"][key]
        if key == state:
            st_left.append(f"[{lbl}]  ", style=f"bold {GREEN}")
        else:
            st_left.append(f"{lbl}  ", style=DIM)
    if state == "Loaded":
        st_left.append(f"[{c['states']['Loaded']}]  ", style=f"bold {GREEN}")

    if eng:
        meta_s = c["run_meta"].format(r=eng["running"], q=eng["waiting"], o=fmt_num(eng["gen_total"]))
        if eng.get("ttft_p50_ms") is not None and term_w >= 106:
            meta_s += f" · TTFT {fmt_ms(eng['ttft_p50_ms'])}"
    else:
        meta_s = c["no_engine_desc"]
    st_right = Text(meta_s, style=MUTED, no_wrap=True)
    st_row.add_row(st_left, st_right)

    gpu_raw = data.get("gpu") or {}
    gpu_list = gpu_raw.get("gpus") or []
    if 0 <= selected_gpu_idx < len(gpu_list):
        gpu = {**gpu_list[selected_gpu_idx], "available": True, "gpu_count": len(gpu_list), "gpus": gpu_list}
        gpu_tag = f" [G{gpu.get('index', selected_gpu_idx)}]"
    else:
        gpu = gpu_raw
        gpu_tag = f" [ALL·{len(gpu_list)}]" if len(gpu_list) > 1 else ""
    mem = data.get("memory") or {}
    cpu = data.get("cpu") or {}
    disk = data.get("disk") or {}
    agg = data.get("aggregate") or {}
    hist = data.get("history") or {}
    eh = eng.get("history") if eng else {"gen_tps": [], "prefill_tps": [], "kv_pct": []}

    kv_pct = float(eng["kv_pct"]) if eng else 0.0
    is_busy = state in ("Generating", "Reading")
    wave_pct = max(12.0, min(100.0, float(gpu.get("util_pct") or kv_pct or 100.0))) if is_busy else 0.0
    state_bar = wave_bar(
        wave_pct,
        width=max(20, term_w - 2),
        color=AMBER if state == "Queued" else GREEN,
        flowing=(is_busy and not paused),
        phase=phase,
    )

    # Tier 1: 3 Hero Cards (per-column exact inner width so sparklines never clip)
    cards = c["cards"]
    w_speed = max(12, int((term_w - 6) * 12 / 33) - 6)
    w_gpu = max(12, int((term_w - 6) * 10 / 33) - 6)
    w_mem = max(12, int((term_w - 6) * 11 / 33) - 6)
    is_unified = mem.get("is_unified", True)

    tps_val = float(eng["gen_tps"]) if eng else 0.0
    speed_big = f"{tps_val:.1f}" if (not eng or eng.get("supports_tps", True)) else "--"
    speed_unit = "tok/s" if (not eng or eng.get("supports_tps", True)) else ""
    speed_color = GREEN if tps_val > 0 else TEXT

    gpu_avail = gpu.get("available", True)
    gpu_util = int(round(gpu.get("util_pct") or 0))
    gpu_big = f"{gpu_util}%" if gpu_avail else "--"
    gpu_color = GREEN if gpu_util >= 90 else TEXT

    if not is_unified and gpu.get("vram_used_gib") is not None and gpu.get("vram_total_gib"):
        compute_gib = float(gpu["vram_used_gib"])
        compute_total_gib = float(gpu["vram_total_gib"])
        compute_pct = round(compute_gib / compute_total_gib * 100.0, 1) if compute_total_gib > 0 else 0.0
    else:
        compute_gib = mem.get("compute_gib")
        compute_total_gib = mem.get("compute_total_gib") or mem.get("total_gib", 0.0)
        compute_pct = mem.get("compute_pct")
    ram_pct = float(mem.get("pct", 0.0))

    if not is_unified and compute_gib is not None and compute_pct is not None:
        mem_title = cards["vram"]
        mem_big = f"{int(round(compute_pct))}%"
        mem_aux = f"{compute_gib:.1f}/{compute_total_gib:.0f} GiB"
        mem_sub = f"{gpu.get('compute_procs', 0)} CUDA procs"
        mem_color = AMBER if compute_pct >= 90 else TEXT
    else:
        mem_title = cards["mem"]
        mem_big = f"{int(round(ram_pct))}%"
        mem_aux = f"{mem.get('used_gib', 0.0):.1f}/{mem.get('total_gib', 0.0):.0f} GiB"
        mem_sub = (
            c["mem_sub_proc"].format(gib=compute_gib, n=gpu.get("compute_procs", 0))
            if compute_gib is not None
            else c["mem_sub_avail"].format(gib=mem.get("avail_gib", 0.0))
        )
        mem_color = AMBER if ram_pct >= 90 else TEXT

    hero_grid = Table.grid(expand=True, padding=(0, 1))
    hero_grid.add_column(ratio=12)
    hero_grid.add_column(ratio=10)
    hero_grid.add_column(ratio=11)
    hero_grid.add_row(
        hero_card(
            cards["speed"],
            speed_big,
            speed_unit,
            "",
            c["speed_sub"].format(pre=(eng.get("prefill_tps", 0.0) if eng else 0.0), all=agg.get("gen_tps", 0.0)),
            eh.get("gen_tps", []),
            num_color=speed_color,
            bar_color=GREEN,
            spark_width=w_speed,
            use_big=use_big,
        ),
        hero_card(
            cards["gpu"] + gpu_tag,
            gpu_big,
            "",
            "",
            clean(gpu.get("name") or c["na"], 26),
            hist.get("gpu_util", []),
            num_color=gpu_color,
            bar_color=GREEN,
            spark_width=w_gpu,
            use_big=use_big,
            gauge_pct=float(gpu.get("util_pct") or 0.0) if gpu_avail else 0.0,
        ),
        hero_card(
            mem_title,
            mem_big,
            "",
            mem_aux,
            mem_sub,
            hist.get("mem_pct", []),
            num_color=mem_color,
            bar_color=AMBER if ((compute_pct or 0.0) if not is_unified else ram_pct) >= 90 else GREEN,
            spark_width=w_mem,
            use_big=use_big,
            gauge_pct=float(compute_pct) if (not is_unified and compute_pct is not None) else ram_pct,
        ),
    )

    # Tier 2: 5 Compact Secondary Cards (full dynamic width)
    sub_spark_w = max(8, (term_w - 30) // 5)
    temp = gpu.get("temp_c")
    temp_color = RED if (temp is not None and temp >= 80) else AMBER

    if eng:
        has_pfx = bool(eng.get("has_prefix_hit_pct")) or eng.get("prefix_queries", 0) > 0
        cache_val = (
            c["cache_hit"].format(pct=eng["prefix_hit_pct"])
            if has_pfx
            else c["cache_kv"].format(pct=kv_pct)
        )
        cache_gauge_pct = float(eng["prefix_hit_pct"]) if has_pfx else kv_pct
        if eng.get("spec_active"):
            cache_sub = c["cache_spec"].format(m=eng["spec_per_draft"], p=eng["spec_accept_pct"])
        elif eng.get("prefix_queries", 0) > 0:
            cache_sub = c["cache_pfx"].format(h=fmt_num(eng.get("prefix_hits")), q=fmt_num(eng.get("prefix_queries")))
        elif has_pfx:
            cache_sub = c["cache_gauge"]
        else:
            cache_sub = c["cache_pfx"].format(h=0, q=0)
    else:
        cache_val, cache_sub, cache_gauge_pct = "--", c["no_engine"], 0.0

    power_limit = gpu.get("power_limit_w")
    pwr_max = float(power_limit or 140.0)
    power_sub = (
        c["power_sub_limit"].format(lim=int(round(power_limit)))
        if power_limit
        else c["power_sub_unified"]
    )

    sub_grid = Table.grid(expand=True, padding=(0, 1))
    for _ in range(5):
        sub_grid.add_column(ratio=1)
    sub_grid.add_row(
        sub_card(
            cards["temp"],
            f"{int(round(temp))} °C" if temp is not None else c["na"],
            c["temp_sub"].format(mhz=gpu["clock_sm_mhz"]) if gpu.get("clock_sm_mhz") else "NVIDIA",
            hist.get("gpu_temp", []),
            val_color=temp_color if (temp is not None and temp >= 75) else TEXT,
            bar_color=temp_color,
            spark_width=sub_spark_w,
            gauge_pct=(float(temp) / 95.0 * 100.0) if temp is not None else 0.0,
        ),
        sub_card(
            cards["power"],
            f"{gpu['power_w']:.1f} W" if gpu.get("power_w") is not None else c["na"],
            power_sub,
            hist.get("gpu_power", []),
            spark_width=sub_spark_w,
            gauge_pct=(float(gpu["power_w"]) / pwr_max * 100.0) if gpu.get("power_w") is not None else 0.0,
        ),
        sub_card(
            cards["cache"],
            cache_val,
            cache_sub,
            eh.get("kv_pct", []),
            spark_width=sub_spark_w,
            gauge_pct=cache_gauge_pct,
        ),
        sub_card(
            cards["cpu"],
            f"{int(round(cpu.get('pct') or 0))} %",
            c["cpu_sub"].format(c=cpu.get("cores", 20), h=clean(data.get("host", "linux"), 14)),
            hist.get("cpu_pct", []),
            spark_width=sub_spark_w,
            gauge_pct=float(cpu.get("pct") or 0.0),
        ),
        sub_card(
            cards["disk"],
            f"{disk.get('read_mibs', 0.0):.1f} MiB/s",
            c["disk_sub"].format(w=disk.get("write_mibs", 0.0)),
            hist.get("disk_total", []),
            spark_width=sub_spark_w,
        ),
    )

    # Bottom split: left sleek capacity bars + right bursts/engines table
    left_bar_w = max(20, int(term_w * 9 / 24) - 4)

    def _bar_header(label: str, pct_str: str, meta_str: str, label_style: str, pct_style: str) -> Table:
        row = Table.grid(expand=True)
        row.add_column(justify="left", ratio=1, no_wrap=True, overflow="ellipsis")
        row.add_column(justify="right", no_wrap=True)
        row.add_row(
            Text.assemble((label, label_style), ("  ", TEXT), (pct_str, pct_style)),
            Text(meta_str, style=MUTED, no_wrap=True),
        )
        return row

    bar_items: list[Any] = [
        _bar_header(
            c["bar_kv"],
            f"{kv_pct:.1f}%",
            c["bar_kv_meta"].format(r=eng["running"] if eng else 0),
            f"bold {GREEN}",
            f"bold {AMBER if kv_pct >= 85 else GREEN}",
        ),
        sleek_bar(kv_pct, width=left_bar_w, color=AMBER if kv_pct >= 85 else GREEN),
    ]
    if spacious:
        bar_items.append(Text(""))

    ai_label = c["bar_ai"] if is_unified else c["bar_vram"]
    ai_pct_s = f"{compute_pct:.0f}%" if compute_pct is not None else c["na"]
    ai_meta_s = f"{compute_gib:.1f}/{compute_total_gib:.0f} GiB" if compute_gib is not None else ""
    bar_items.extend([
        _bar_header(
            ai_label,
            ai_pct_s,
            ai_meta_s,
            f"bold {TEXT}",
            f"bold {AMBER if (compute_pct or 0) >= 90 else TEXT}",
        ),
        sleek_bar(float(compute_pct or 0.0), width=left_bar_w, color=AMBER if (compute_pct or 0) >= 90 else GREEN),
    ])
    if spacious:
        bar_items.append(Text(""))

    bar_items.extend([
        _bar_header(
            c["bar_ram"],
            f"{ram_pct:.0f}%",
            f"{mem.get('used_gib', 0.0):.1f}/{mem.get('total_gib', 0.0):.0f} GiB",
            f"bold {TEXT}",
            f"bold {AMBER if ram_pct >= 90 else TEXT}",
        ),
        sleek_bar(ram_pct, width=left_bar_w, color=AMBER if ram_pct >= 90 else GREEN),
    ])
    left_bars = Group(*bar_items)

    # Token usage 1-line ledger strip
    usage = data.get("usage") or {}
    u_periods = usage.get("periods") or {}
    u_models = (usage.get("by_model") or {}).get(period) or []
    u_cur = u_periods.get(period) or {}

    usage_row = Table.grid(expand=True)
    usage_row.add_column(justify="left", ratio=1, no_wrap=True, overflow="ellipsis")
    usage_row.add_column(justify="right", no_wrap=True)

    u_left = Text()
    u_left.append(c["usage_title"], style=f"bold {GREEN}")
    for pkey in PERIOD_ORDER:
        plbl = c["periods"][pkey]
        if pkey == period:
            u_left.append(f"[{plbl}] ", style=f"bold {GREEN}")
        else:
            u_left.append(f"{plbl} ", style=DIM)

    u_right = Text()
    u_right.append(
        c["usage_stats"].format(
            tot=fmt_num(u_cur.get("total", 0)),
            out=fmt_num(u_cur.get("output", 0)),
            inp=fmt_num(u_cur.get("prompt", 0)),
            ch=fmt_num(u_cur.get("cached", 0)),
        ),
        style=f"bold {TEXT}",
    )
    usage_row.add_row(u_left, u_right)

    u_daily = (usage.get("daily") or {}).get(period) or []
    recent = data.get("recent_bursts") or []
    max_rows = 6 if spacious else (3 if compact_h else 4)
    if table_mode == "daily":
        show_cached = term_w >= 100
        dtbl = Table(box=None, padding=(0, 1), expand=True, show_edge=False)
        cols = c["cols_daily"] if show_cached else c["cols_daily_compact"]
        justs = ("left", "left", "right", "right", "right", "right") if show_cached else ("left", "left", "right", "right", "right")
        for col, just in zip(cols, justs):
            dtbl.add_column(col, justify=just, style=TEXT, header_style=DIM, no_wrap=True)
        drows = list(reversed(u_daily[-max_rows:]))
        trunc_s = f" · {len(drows)}/{len(u_daily)}d" if len(u_daily) > len(drows) else ""
        title_s = f"{c['tbl_daily']} ({c['periods'].get(period, period)}{trunc_s})"
        if drows:
            max_tot = max(1, *(int(r.get("total") or 0) for r in drows))
            for r in drows:
                tot = int(r.get("total") or 0)
                filled = max(1, int(round(tot / max_tot * 10))) if tot > 0 else 0
                bar = Text("▮" * filled + "▯" * (10 - filled), style=GREEN)
                row_cells: list[Any] = [
                    Text(clean(r.get("day"), 10), style=TEXT),
                    bar,
                    Text(fmt_num(r.get("prompt")), style=TEXT),
                ]
                if show_cached:
                    row_cells.append(Text(fmt_num(r.get("cached")), style=MUTED))
                row_cells.extend([
                    Text(fmt_num(r.get("output")), style=GREEN),
                    Text(fmt_num(tot), style=f"bold {TEXT}"),
                ])
                dtbl.add_row(*row_cells)
            right_panel = Group(Text(title_s, style=f"bold {GREEN}"), dtbl)
        else:
            right_panel = Group(Text(title_s, style=f"bold {GREEN}"), Text(c["tbl_usage_empty"], style=MUTED))
    elif table_mode == "models":
        utbl = Table(box=None, padding=(0, 1), expand=True, show_edge=False)
        justs = ("left", "right", "right", "right", "right")
        for col, just in zip(c["cols_usage"], justs):
            utbl.add_column(col, justify=just, style=TEXT, header_style=DIM, no_wrap=True)
        if u_models:
            for m in u_models[:max_rows]:
                utbl.add_row(
                    Text(clean(m.get("model"), 18), style=TEXT),
                    Text(fmt_num(m.get("prompt")), style=TEXT),
                    Text(fmt_num(m.get("cached")), style=MUTED),
                    Text(fmt_num(m.get("output")), style=GREEN),
                    Text(fmt_num(m.get("total")), style=f"bold {TEXT}"),
                )
            right_panel = Group(
                Text(f"{c['tbl_usage']} ({c['periods'].get(period, period)})", style=f"bold {GREEN}"),
                utbl,
            )
        else:
            right_panel = Group(
                Text(f"{c['tbl_usage']} ({c['periods'].get(period, period)})", style=f"bold {GREEN}"),
                Text(c["tbl_usage_empty"], style=MUTED),
            )
    elif recent:
        rtbl = Table(box=None, padding=(0, 1), expand=True, show_edge=False)
        justs = ("left", "left", "left", "right", "right", "right", "right")
        for col, just in zip(c["cols_bursts"], justs):
            rtbl.add_column(col, justify=just, style=TEXT, header_style=DIM, no_wrap=True)
        for r in recent[:max_rows]:
            raw_st = clean(r.get("status"), 8)
            base_disp = c["burst_st"].get(raw_st, raw_st)
            conc = int(r.get("concurrency") or 1)
            st_disp = f"{base_disp}×{conc}" if conc > 1 else base_disp
            st_style = f"bold {AMBER}" if raw_st == "Live" else (GREEN if raw_st == "Done" else RED)
            rtbl.add_row(
                Text(clean(r.get("time"), 10), style=TEXT),
                Text(clean(r.get("model"), 15), style=TEXT),
                Text(st_disp, style=st_style),
                Text(fmt_num(r.get("prompt")), style=TEXT),
                Text(fmt_num(r.get("output")), style=TEXT),
                Text(f"{float(r.get('tok_s') or 0.0):.1f}", style=f"bold {GREEN}" if raw_st == "Live" else TEXT),
                Text(f"{float(r.get('duration_s') or 0.0):.1f}s", style=MUTED),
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
    bottom.add_column(ratio=9)
    bottom.add_column(ratio=15)
    bottom.add_row(left_bars, right_panel)

    footer = Text(no_wrap=True, overflow="ellipsis")
    if term_w < 100:
        footer.append(c["footer_keys_compact"], style=MUTED)
    else:
        footer.append(c["footer_keys"], style=MUTED)
        footer.append("   |   ", style=DIM)
        footer.append(c["footer_src"].format(src=source_label, url=derive_web_root(api_url)), style=DIM)

    # Deliberate vertical rhythm: breathing space after header rule, state bar, and card tiers
    parts: list[Any] = [hdr, tabs, Rule(style=BORDER)]
    alerts = data.get("alerts") or []
    if alerts and not compact_h:
        is_crit = any(a.get("level") == "crit" for a in alerts)
        msg_k = "message_zh" if lang == "zh" else "message_en"
        a_msg = "  ·  ".join(clean(a.get(msg_k) or a.get("message_en"), 72) for a in alerts[:2])
        parts.append(Text(f"▲ {a_msg}", style=f"bold {RED if is_crit else AMBER}", no_wrap=True, overflow="ellipsis"))
    if spacious:
        parts.append(Text(""))
    parts.extend([st_row, state_bar])
    if not compact_h:
        parts.append(Text(""))
    parts.extend([hero_grid, sub_grid, usage_row])
    if spacious:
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

            self._fallback = mon_server.TelemetryCollector(usage_db_path=Path(":memory:"))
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
    selected_gpu_idx = -1
    period = "today"
    table_mode = "live"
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
                period,
                table_mode,
                selected_gpu_idx,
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
                    elif ch in ("t", "T"):
                        period = PERIOD_ORDER[(PERIOD_ORDER.index(period) + 1) % len(PERIOD_ORDER)]
                        dirty = True
                    elif ch in ("m", "M"):
                        table_mode = TABLE_MODES[(TABLE_MODES.index(table_mode) + 1) % len(TABLE_MODES)]
                        dirty = True
                    elif ch in ("g", "G"):
                        with state_lock:
                            gpus = ((shared["data"] or {}).get("gpu") or {}).get("gpus") or []
                        if len(gpus) > 1:
                            selected_gpu_idx = -1 if selected_gpu_idx >= len(gpus) - 1 else selected_gpu_idx + 1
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
                        phase += 2
                        last_seq = cur_seq
                    last_size = cur_size
                    live.update(
                        build_view(
                            snap,
                            selected_id,
                            paused,
                            src,
                            api_url,
                            err,
                            cur_size[0],
                            cur_size[1],
                            phase,
                            lang,
                            period,
                            table_mode,
                            selected_gpu_idx,
                        ),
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
