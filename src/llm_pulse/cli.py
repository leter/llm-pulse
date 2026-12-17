"""Unified CLI entrypoint for llm-pulse (web server + terminal TUI)."""

from __future__ import annotations

import argparse
import sys

from llm_pulse import __version__


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="llm-pulse",
        description="Zero-config real-time monitor for local LLM servers (vLLM, SGLang, llama.cpp, Strata, Ollama) and Linux GPUs.",
    )
    parser.add_argument("--version", action="version", version=f"llm-pulse {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_serve = sub.add_parser("serve", help="Run the web dashboard & JSON telemetry server (default)")
    p_serve.add_argument("--bind", default=None, help="Bind address (default: 127.0.0.1 or LLM_PULSE_BIND)")
    p_serve.add_argument("--port", type=int, default=None, help="Bind port (default: 3001 or LLM_PULSE_PORT)")
    p_serve.add_argument(
        "--allow-cidr",
        action="append",
        default=None,
        help="Allowed client CIDR (repeatable, e.g. --allow-cidr 192.168.1.0/24; loopback always allowed)",
    )
    p_serve.add_argument(
        "--extra-url",
        action="append",
        default=None,
        help="Additional LLM server URL to monitor (repeatable, e.g. --extra-url http://10.0.0.5:8000)",
    )

    p_tui = sub.add_parser("tui", help="Open the interactive Strata-style terminal monitor")
    p_tui.add_argument("--api", default=None, help="Monitor API URL (default: http://127.0.0.1:3001/api/metrics)")
    p_tui.add_argument("--lang", choices=("zh", "en"), default="zh", help="Display language (default: zh)")
    p_tui.add_argument("--once", action="store_true", help="Render one frame and exit")

    args = parser.parse_args(argv)

    if args.command == "tui":
        from llm_pulse.tui import run_tui  # noqa: PLC0415

        run_tui(api=args.api, lang=args.lang, once=args.once)
        return

    from llm_pulse.server import run_server  # noqa: PLC0415

    run_server(
        bind_host=getattr(args, "bind", None),
        bind_port=getattr(args, "port", None),
        allow_cidrs=getattr(args, "allow_cidr", None),
        extra_urls=getattr(args, "extra_url", None),
    )


def main_tui() -> None:
    """Direct entrypoint for `llm-pulse-tui`."""
    main(["tui", *sys.argv[1:]])


if __name__ == "__main__":
    main()
