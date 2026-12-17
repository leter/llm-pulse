# LLM Pulse

**Minimalist, zero-config real-time Web + TUI monitor for local LLM servers and Linux GPUs.**

English · [简体中文](README.zh-CN.md)

![LLM Pulse Dashboard](docs/screenshot-zh.png)

## Why LLM Pulse?

- **Zero-config auto-discovery** — scans local listening ports via `/proc/net/tcp{,6}` (no root, no `docker.sock` required) to discover both host processes and Docker-mapped containers automatically.
- **Multi-backend support** — auto-detects **vLLM**, **SGLang**, **llama.cpp**, **Strata**, and **Ollama**.
- **Strata-inspired single-screen UI** — zero cluttered tabs or Grafana noise; shows live decode/prefill `tok/s`, KV cache, prefix cache hit rate, speculative decoding, GPU load/temp/power, unified or discrete memory, CPU, disk I/O, and recent burst throughput on one crisp screen.
- **Built-in bilingual toggle (ZH / EN)** — press `L` or click `中 / EN` in both the Web UI and terminal TUI.
- **Unified & discrete GPU ready** — tested on **NVIDIA DGX Spark (GB10, ARM64 unified memory)** as well as discrete NVIDIA GPUs (`x86_64` / `arm64`).
- **Tiny footprint** — ~30 MiB memory, self-hosted `JetBrains Mono` fonts (works 100% offline in LAN), strict CSP, loopback-only by default.

---

## Quick Start

### Option 1: Install via `pip` / `pipx` / `uvx`

```bash
# Install directly from GitHub
pipx install git+https://github.com/leter/llm-pulse.git

# Or with pip
pip install git+https://github.com/leter/llm-pulse.git
```

Start the web dashboard (default `http://127.0.0.1:3001/`):

```bash
llm-pulse serve
```

Open the interactive terminal TUI:

```bash
llm-pulse tui          # Chinese by default, press L to toggle English
llm-pulse tui --lang en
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
  -e LLM_PULSE_BIND=0.0.0.0 \
  -e LLM_PULSE_PORT=3001 \
  -e LLM_PULSE_ALLOWED_CIDRS=127.0.0.0/8,::1/128,192.168.1.0/24 \
  llm-pulse
```

---

## Configuration

All settings can be passed via CLI flags (`llm-pulse serve --help`) or environment variables:

| Env Var | Default | Description |
| --- | --- | --- |
| `LLM_PULSE_BIND` | `127.0.0.1` | Bind host (`0.0.0.0` for LAN access) |
| `LLM_PULSE_PORT` | `3001` | HTTP port |
| `LLM_PULSE_ALLOWED_CIDRS` | `127.0.0.0/8,::1/128` | Comma-separated client IP allowlist (e.g. add `192.168.1.0/24` for trusted LAN) |
| `LLM_PULSE_EXTRA_URLS` | *(empty)* | Extra remote or custom-port endpoints (e.g. `http://10.0.0.5:8000`) |
| `LLM_PULSE_POLL_INTERVAL` | `1.0` | Telemetry poll interval in seconds |
| `LLM_PULSE_DISCOVERY_INTERVAL` | `5.0` | Local port discovery interval in seconds |

## Keyboard Shortcuts (Web & TUI)

- `1–9` — Switch focused model / engine
- `Space` — Pause / resume polling
- `r` — Refresh immediately
- `L` — Toggle Chinese / English
- `q` — Quit TUI

## License

[MIT](LICENSE)
