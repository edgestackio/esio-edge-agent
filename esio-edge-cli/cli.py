#!/usr/bin/env python3
"""
esio-edge-cli — interactive REPL for esio-edge-core management.

Usage:
  python cli.py [--url http://localhost:8000]
  CORE_URL=http://192.168.1.10:8000 python cli.py
"""
import sys
import os
import argparse

# Load .env from workspace root if present
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'), override=False)
except ImportError:
    pass

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.history import FileHistory
from prompt_toolkit.styles import Style
from prompt_toolkit.formatted_text import HTML

import commands
import client as http_client
import formatter


PROMPT_STYLE = Style.from_dict({
    "prompt": "ansicyan bold",
})

COMPLETER = WordCompleter(
    [
        "config", "processor", "historian", "device", "help", "exit", "quit",
        # config resources
        "driver", "protocol", "channel", "source", "tag", "prototype",
        "processor-type", "settings",
        # actions
        "list", "show", "define", "remove", "set",
        # processor
        "pull", "write", "--save",
        # historian
        "--limit",
        # device
        "status",
    ],
    ignore_case=True,
    sentence=True,
)


def make_session() -> PromptSession:
    history_file = os.path.expanduser("~/.esio_edge_cli_history")
    return PromptSession(
        history=FileHistory(history_file),
        completer=COMPLETER,
        style=PROMPT_STYLE,
        complete_while_typing=False,
    )


def run(core_url: str) -> None:
    cli = http_client.EdgeClient(core_url=core_url)
    session = make_session()

    # Check connectivity
    health = cli.health()
    if health:
        formatter.print_connected(core_url, health)
    else:
        formatter.print_disconnected(core_url)

    while True:
        try:
            line = session.prompt(HTML("<prompt>> </prompt> "))
        except KeyboardInterrupt:
            continue
        except EOFError:
            formatter.console.print("\n[dim]Goodbye.[/dim]")
            break

        if not line.strip():
            continue

        cmd = commands.parse(line)
        if cmd is None:
            continue

        cmd_type = cmd.get("type")

        if cmd_type == "exit":
            formatter.console.print("[dim]Goodbye.[/dim]")
            break

        if cmd_type == "help":
            formatter.print_help(cmd.get("topic"))
            continue

        if cmd_type == "error":
            formatter.print_error(cmd.get("message", "Unknown error"))
            continue

        if cmd_type == "http":
            result = cli.call(cmd)
            formatter.print_result(cmd, result)
            continue

        formatter.print_error(f"Unhandled command type: {cmd_type}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="esio-edge-cli — interactive edge management terminal",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n  python cli.py\n  python cli.py --url http://192.168.1.10:8000\n  CORE_URL=http://localhost:8080 python cli.py",
    )
    parser.add_argument(
        "--url", "-u",
        default=os.getenv("CORE_URL", "http://localhost:8000"),
        help="esio-edge-core URL (default: $CORE_URL or http://localhost:8000)",
    )
    args = parser.parse_args()
    run(core_url=args.url)


if __name__ == "__main__":
    main()
