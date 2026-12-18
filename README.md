# LLM Pulse

**Zero-config, minimalist real-time Web + TUI monitor for local LLM servers (`vLLM`, `SGLang`, `llama.cpp`, `Strata`, `Ollama`, and OpenAI-compatible `/v1/models` endpoints) and Linux single/multi-GPUs — built and tested on NVIDIA DGX Spark (GB10 / Blackwell / ARM64 unified memory) and discrete NVIDIA GPUs.**

English · [简体中文](README.zh-CN.md)

![LLM Pulse English Dashboard on NVIDIA DGX Spark GB10](docs/screenshot-en.png)

<details>
<summary>Preview: Chinese UI (press L or click EN / 中 anytime to switch)</summary>

![LLM Pulse Chinese Dashboard Live Generation](docs/screenshot-zh.png)

</details>

## Why LLM Pulse?

- **Built for NVIDIA DGX Spark (GB10) & multi-GPU rigs** — automatically detects **unified memory architectures** (NVIDIA DGX Spark GB10, Grace Blackwell, GH200 where `nvidia-smi` reports `Memory-Usage: Not Supported`) and **single/multi discrete VRAM GPUs** (GeForce RTX 20/30/40/50, A100, H100, L40S) with aggregate + per-GPU switching (`G`), on both `linux/arm64` and `linux/x86_64`.
- **Zero-config auto-discovery + standby awareness** — scans local listening ports via `/proc/net/tcp{,6}` (no root, no `docker.sock` required) across host processes and Docker containers; remembers recently seen on-demand models (e.g., ASR/OCR engines) as subtle standby chips for 7 days and upgrades generic OpenAI `/v1/models` services automatically if native `/metrics` appears.
- **Multi-backend LLM telemetry & TTFT** — live decode/prefill `tok/s`, rolling 5-minute **TTFT (P50 / P95)**, KV cache usage, prefix cache hit rate, speculative decoding acceptance, and live request bursts across **vLLM**, **SGLang**, **llama.cpp (`llama-server`)**, **Strata**, **Ollama**, and generic **OpenAI-compatible** servers.
- **Strata-inspired single-screen minimalism** — crisp horizontal segmented `0–100%` capacity gauges, flowing wavy status bar, and live throughput sparklines — no Prometheus, no Grafana, no clutter. Fits on one screen in both browser and terminal TUI (`80×24` ready).
- **Persistent token ledger, daily trends & CSV/JSON export (SQLite)** — tracks hourly prompt, cached, and output tokens across restarts; switch between **Today / Yesterday / 7D / 30D / All / Custom date range**, view **By Model** or **Daily Trend** tables, and export via `CSV` / `JSON` (`/api/usage/export`).
- **Threshold alerts & optional Webhook** — restrained alert banner for sustained GPU temperature, KV saturation, high memory pressure, or engine drops, with optional non-blocking webhook notifications.
- **Instant EN / ZH bilingual toggle & offline-ready** — ~30 MiB RAM footprint, self-hosted `JetBrains Mono` variable fonts, strict CSP, loopback-only by default with CIDR allowlist.

## Supported Hardware & Engines

| Category | Supported |
| --- | --- |
| **Unified Memory SoCs** | NVIDIA DGX Spark (**GB10 / Blackwell / ARM64**), NVIDIA GH200 / Grace Hopper |
| **Discrete GPUs** | Single & Multi-GPU NVIDIA GeForce RTX 20 / 30 / 40 / 50, A100 / H100 / L40S (via NVML) |
| **Inference Engines** | **vLLM**, **SGLang**, **llama.cpp** (`llama-server --metrics`), **Strata**, **Ollama**, generic **OpenAI `/v1/models`** |
| **OS / Architecture** | Linux `x86_64` and `arm64` (`aarch64`), Python 3.10+ |

---

## Quick Start

### Option 1: Install via `pipx` / `pip`

```bash
# Install directly from GitHub
pipx install git+https://github.com/leter/llm-pulse.git

# Or with pip
pip install git+https://github.com/leter/llm-pulse.git
```

Start the web dashboard (default `http://127.0.0.1:3001/?lang=en`):

```bash
llm-pulse serve
```

Open the interactive terminal TUI:

```bash
llm-pulse tui --lang en   # press L anytime to switch EN / ZH
llm-pulse tui             # Chinese default
```

### Option 2: One-line Linux installer (with `systemd --user` auto-start)

```bash
curl -fsSL https://raw.githubusercontent.com/leter/llm-pulse/main/install.sh | bash
```

Uninstall cleanly:

```bash
curl -fsSL https://raw.githubusercontent.com/leter/llm-pulse/main/install.sh | bash -s -- --uninstall
```

### Option 3: Docker

```bash
docker build -t llm-pulse .
docker run -d --name llm-pulse \
  --network=host --gpus all \
  -v llm-pulse-data:/data \
  -e LLM_PULSE_BIND=0.0.0.0 \
  -e LLM_PULSE_PORT=3001 \
  -e LLM_PULSE_ALLOWED_CIDRS=127.0.0.0/8,::1/128,192.168.1.0/24 \
  llm-pulse
```

---

## Configuration

Core network options (`--bind`, `--port`, `--allow-cidr`, `--extra-url`) can be passed via CLI flags (`llm-pulse serve --help`); all settings below can be configured via environment variables:

| Env Var | Default | Description |
| --- | --- | --- |
| `LLM_PULSE_BIND` | `127.0.0.1` | Bind host (`0.0.0.0` for LAN access) |
| `LLM_PULSE_PORT` | `3001` | HTTP port |
| `LLM_PULSE_ALLOWED_CIDRS` | `127.0.0.0/8,::1/128` | Comma-separated client IP allowlist (e.g. add `192.168.1.0/24` for trusted LAN) |
| `LLM_PULSE_EXTRA_URLS` | *(empty)* | Extra remote or custom-port endpoints (e.g. `http://10.0.0.5:8000`) |
| `LLM_PULSE_DATA_DIR` | `~/.local/share/llm-pulse` | Directory storing persistent SQLite token ledger (`usage.db`) |
| `LLM_PULSE_POLL_INTERVAL` | `1.0` | Telemetry poll interval in seconds |
| `LLM_PULSE_DISCOVERY_INTERVAL` | `5.0` | Local port discovery interval in seconds |
| `LLM_PULSE_ALERT_TEMP_C` | `83` | Sustained (10s) GPU temperature alert threshold (°C) |
| `LLM_PULSE_ALERT_KV_PCT` | `90` | Sustained (10s) KV cache saturation alert threshold (%) |
| `LLM_PULSE_ALERT_MEM_PCT` | `95` | Sustained (10s) memory pressure alert threshold (%) |
| `LLM_PULSE_WEBHOOK_URL` | *(empty)* | Optional HTTP(S) webhook URL for threshold / engine-offline alerts |

## Keyboard Shortcuts (Web & TUI)

- `1–9` — Switch focused model / engine
- `G` — Switch focused GPU (on multi-GPU machines)
- `T` — Cycle token usage period (`Today / Yesterday / 7D / 30D / All`)
- `M` — Cycle bottom-right table (`Live Bursts / By Model / Daily Trend`)
- `Space` — Pause / resume polling
- `r` — Refresh immediately
- `L` — Toggle English / Chinese
- `q` — Quit TUI

## License

[MIT](LICENSE)
