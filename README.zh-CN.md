# LLM Pulse

**零配置、极简直观的本机 LLM 与 Linux 单/多 GPU 实时监控（Web + 终端 TUI 双形态）——原生适配 NVIDIA DGX Spark（GB10 / Blackwell / ARM64 统一内存）与常规独立 NVIDIA 显卡。**

[English](README.md) · 简体中文

![LLM Pulse 中文实时监控界面（NVIDIA DGX Spark GB10 实拍）](docs/screenshot-zh.png)

<details>
<summary>预览：英文界面（按 L 或点击右上角 中 / EN 一键切换）</summary>

![LLM Pulse English Dashboard](docs/screenshot-en.png)

</details>

## 核心特点

- **原生兼容 NVIDIA DGX Spark（GB10）与多卡独显**：自动识别 **统一内存架构**（DGX Spark GB10、Grace Blackwell、GH200，完美解决 `nvidia-smi` 显存显示 `Not Supported` 的问题）与 **单卡 / 多卡独立显存 GPU**（RTX 20/30/40/50、A100、H100、L40S，支持聚合与 `G` 键逐卡切换），同时支持 `ARM64` 与 `x86_64`。
- **零配置全自动发现 + 按需待机感知**：通过 `/proc/net/tcp{,6}` 扫描本机监听端口（无需 root、无需挂载 `docker.sock`），自动识别宿主机与 Docker 映射引擎；记忆最近 7 天出现过的按需冷启模型（如语音/OCR 服务）并在顶部弱化提示待机状态，支持通用 OpenAI `/v1/models` 兜底发现。
- **多推理后端 + 首字延迟 TTFT**：自动识别 **vLLM**、**SGLang**、**llama.cpp（`llama-server`）**、**Strata**、**Ollama** 及通用 **OpenAI 兼容服务**，实时展示生成/预填充 `tok/s`、5 分钟滚动 **TTFT（P50 / P95）**、KV 缓存、前缀缓存命中率、投机解码倍率及并发推理记录。
- **极简单屏暗黑风格**：容量类指标采用一目了然的横向实心/空心分段仪表格，搭配流动波形状态条与实时吞吐柱图，无需部署 Prometheus / Grafana，网页与终端 TUI（适配 `80×24`）一屏直看。
- **持久化 Token 账本、按天趋势与 CSV/JSON 导出（SQLite）**：按小时自动落盘记录输入、缓存复用与输出 Token，优雅停机不丢数据；支持 **今日 / 昨日 / 7天 / 30天 / 全部 / 自定义区间**、**按模型统计 / 按天趋势** 切换，以及一键导出 `CSV` / `JSON`（`/api/usage/export`）。
- **克制的阈值告警 + 可选 Webhook**：GPU 温度、KV 饱和度、内存高压持续 10 秒或引擎意外掉线时弹出可关闭告警条，可选配置 Webhook 异步推送。
- **中英文一键切换 & 极致轻量安全**：后台常驻仅 ~30 MiB 内存，内置离线自托管 `JetBrains Mono` 字体，默认仅监听 `127.0.0.1`，支持内网网段白名单。

## 支持的硬件与推理引擎

| 类别 | 支持范围 |
| --- | --- |
| **统一内存平台** | NVIDIA DGX Spark（**GB10 / Blackwell / ARM64**）、NVIDIA GH200 / Grace Hopper |
| **独立显卡** | 单卡及多卡 NVIDIA GeForce RTX 20 / 30 / 40 / 50 系列、A100 / H100 / L40S（基于 NVML） |
| **推理引擎** | **vLLM**、**SGLang**、**llama.cpp**（`--metrics`）、**Strata**、**Ollama**、通用 **OpenAI `/v1/models`** |
| **系统与架构** | Linux `x86_64` 与 `arm64`（`aarch64`），Python 3.10+ |

---

## 快速安装

### 方式一：`pipx` / `pip` 安装（推荐）

```bash
pipx install git+https://github.com/leter/llm-pulse.git
# 或
pip install git+https://github.com/leter/llm-pulse.git
```

启动网页监控（默认 `http://127.0.0.1:3001/`）：

```bash
llm-pulse serve
```

打开终端 TUI：

```bash
llm-pulse tui            # 默认中文，运行中按 L 切英文
llm-pulse tui --lang en
```

### 方式二：Linux 一键安装脚本（自动配置 `systemd --user` 开机自启）

```bash
curl -fsSL https://raw.githubusercontent.com/leter/llm-pulse/main/install.sh | bash
```

一键卸载：

```bash
curl -fsSL https://raw.githubusercontent.com/leter/llm-pulse/main/install.sh | bash -s -- --uninstall
```

### 方式三：Docker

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

## 常用配置

常用网络项（`--bind`、`--port`、`--allow-cidr`、`--extra-url`）支持命令行参数（`llm-pulse serve --help`），下表全部配置均支持通过环境变量指定：

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `LLM_PULSE_BIND` | `127.0.0.1` | 监听地址（局域网访问设为 `0.0.0.0`） |
| `LLM_PULSE_PORT` | `3001` | 监听端口 |
| `LLM_PULSE_ALLOWED_CIDRS` | `127.0.0.0/8,::1/128` | 允许访问的来源网段（例如追加 `192.168.1.0/24`） |
| `LLM_PULSE_EXTRA_URLS` | *(空)* | 额外监控远端或高位端口实例（逗号分隔） |
| `LLM_PULSE_DATA_DIR` | `~/.local/share/llm-pulse` | 持久化 Token SQLite 账本目录（`usage.db`） |
| `LLM_PULSE_POLL_INTERVAL` | `1.0` | 指标采集间隔（秒） |
| `LLM_PULSE_DISCOVERY_INTERVAL` | `5.0` | 本机端口自动发现间隔（秒） |
| `LLM_PULSE_ALERT_TEMP_C` | `83` | GPU 温度持续（10s）告警阈值（°C） |
| `LLM_PULSE_ALERT_KV_PCT` | `90` | KV 缓存持续（10s）饱和告警阈值（%） |
| `LLM_PULSE_ALERT_MEM_PCT` | `95` | 内存持续（10s）高压告警阈值（%） |
| `LLM_PULSE_WEBHOOK_URL` | *(空)* | 可选 HTTP(S) Webhook 告警推送地址（支持温度/显存/引擎掉线） |

## 快捷键（网页 & 终端通用）

- `1–9`：切换监控模型
- `G`：切换 GPU（多卡主机）
- `T`：切换 Token 统计周期（`今日 / 昨日 / 7天 / 30天 / 全部`）
- `M`：切换右下表格（`实时推理 / 按模型统计 / 按天趋势`）
- `Space`：暂停 / 继续刷新
- `r`：立即刷新
- `L`：切换中 / 英文
- `q`：退出终端 TUI

## 开源协议

[MIT](LICENSE)
