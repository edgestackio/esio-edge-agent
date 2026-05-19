"""
Rich-based output formatter for esio-edge-cli.
"""
from typing import Any, Optional
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

console = Console()


def print_help(topic: str = None) -> None:
    from commands import HELP_TEXT
    content = HELP_TEXT.get(topic, HELP_TEXT[None])
    if topic:
        title = f"help: {topic}"
    else:
        title = "Edge CLI — Help"
    console.print(Panel(content, title=title, border_style="cyan",
                         box=box.ROUNDED, padding=(0, 1)))


def print_result(cmd: dict, result: dict) -> None:
    status = result.get("status", 0)
    data = result.get("data", {})

    if status == 204:
        console.print("[green]Done.[/green]")
        return

    if status == 404:
        detail = data.get("detail", data) if isinstance(data, dict) else data
        console.print(f"[yellow]Not found:[/yellow] {detail}")
        return

    if status >= 400:
        detail = data.get("detail") or data.get("error") or str(data)
        console.print(f"[red]Error {status}:[/red] {detail}")
        return

    domain = cmd.get("domain", "")
    action = cmd.get("action", "")

    # ── Processor pull ───────────────────────────────────────────────────────
    if domain == "processor" and action == "pull":
        _print_pull(data)
        return

    # ── Historian ────────────────────────────────────────────────────────────
    if domain == "historian":
        _print_historian(data, cmd)
        return

    # ── Device status ────────────────────────────────────────────────────────
    if domain == "device":
        _print_device(data)
        return

    # ── Cloud status ──────────────────────────────────────────────────────────
    if domain == "cloud" and action == "status":
        _print_cloud_status(data)
        return

    # ── Generic ──────────────────────────────────────────────────────────────
    if isinstance(data, list):
        _print_list(data)
    elif isinstance(data, dict):
        _print_dict(data)
    else:
        console.print(str(data))


def _print_pull(data: dict) -> None:
    source = data.get("source", "?")
    channel = data.get("channel", "?")
    tags = data.get("tags", [])
    written = data.get("written_to_historian", False)
    count = data.get("measurement_count", 0)

    console.print(f"[dim]Source:[/dim] [cyan]{source}[/cyan]  "
                  f"[dim]Channel:[/dim] [cyan]{channel}[/cyan]")

    t = Table(box=box.SIMPLE, show_header=True, header_style="bold")
    t.add_column("TAG", style="cyan")
    t.add_column("VALUE", justify="right")
    t.add_column("QUALITY", justify="right")
    t.add_column("ENGUNIT")
    t.add_column("ERRORS", style="red")

    for tag in tags:
        msrs = tag.get("measurements", [])
        if msrs:
            m = msrs[-1]
            cooked = m.get("cooked")
            value = str(round(float(cooked), 4)) if cooked is not None else "—"
            quality = f"{m.get('quality', 0):.2f}"
        else:
            value, quality = "—", "0.00"
        errors = ", ".join(tag.get("errors", [])) or ""
        t.add_row(tag.get("name", ""), value, quality,
                  tag.get("engunit") or "", errors)

    console.print(t)
    if written:
        console.print(f"[green]✓ Written to historian[/green] ({count} measurements)")
    else:
        console.print("[dim]✗ Not saved to historian  (use --save to write to historian)[/dim]")


def _print_historian(data: dict, cmd: dict) -> None:
    entries = data.get("entries", [])
    count = data.get("count", 0)
    source = data.get("source", cmd.get("args", {}).get("source", ""))
    tag = data.get("tag") or cmd.get("args", {}).get("tag")

    title = f"Historian: [cyan]{source}[/cyan]"
    if tag:
        title += f" / [cyan]{tag}[/cyan]"
    title += f"  ({count} records)"
    console.print(title)

    if not entries:
        console.print("[dim]  (no data)[/dim]")
        return

    t = Table(box=box.SIMPLE, show_header=True, header_style="bold")
    t.add_column("TAG", style="cyan")
    t.add_column("COLLECTED")
    t.add_column("COOKED", justify="right")
    t.add_column("RAW", justify="right")
    t.add_column("QUALITY", justify="right")

    for e in entries:
        collected = str(e.get("collected", ""))[:19].replace("T", " ")
        cooked = e.get("cooked")
        raw = e.get("raw")
        t.add_row(
            e.get("tag_name", ""),
            collected,
            str(round(float(cooked), 4)) if cooked is not None else "—",
            str(round(float(raw), 4)) if raw is not None else "—",
            f"{e.get('quality', 0):.2f}" if e.get("quality") is not None else "—",
        )
    console.print(t)


def _print_device(data: dict) -> None:
    t = Table(box=box.SIMPLE, show_header=False)
    t.add_column("Key", style="dim")
    t.add_column("Value", style="cyan")
    for k, v in data.items():
        t.add_row(str(k), str(v))
    console.print(t)


def _fmt_age(seconds: Optional[int]) -> str:
    if seconds is None:
        return "—"
    if seconds < 60:
        return f"{seconds}s ago"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60}s ago"
    h = seconds // 3600
    m = (seconds % 3600) // 60
    return f"{h}h {m}m ago"


def _print_cloud_status(data: dict) -> None:
    dp = data.get("data_plane", {})
    cp = data.get("control_plane", {})

    # ── Data plane ────────────────────────────────────────────────────────────
    console.print("\n  [bold]DATA PLANE[/bold]  (SpB / MQTT)")
    console.print("  " + "─" * 52)

    if dp.get("error"):
        console.print(f"  [red]✗ esio-spb-bridge unreachable:[/red] {dp['error']}")
    else:
        connected = dp.get("mqtt_connected", False)
        icon = "[green]✓[/green]" if connected else "[red]✗[/red]"
        state = "connected" if connected else "disconnected"
        console.print(f"  MQTT broker     {icon} {state}")

        count = dp.get("pending_count", 0)
        if count == 0:
            console.print(f"  Pending msgs    [green]0[/green]  — data flowing normally")
        else:
            console.print(f"  Pending msgs    [yellow]{count}[/yellow]")
            for msg_type, n in sorted(dp.get("pending_by_type", {}).items()):
                console.print(f"    {msg_type:<12} {n}")
            age = dp.get("oldest_pending_age_seconds")
            age_str = _fmt_age(age)
            console.print(f"  Oldest msg      {age_str}")
            if not connected:
                console.print(f"  [dim]→ Will replay FIFO when MQTT reconnects[/dim]")

    # ── Control plane ─────────────────────────────────────────────────────────
    console.print("\n  [bold]CONTROL PLANE[/bold]  (ZMQ / Registration)")
    console.print("  " + "─" * 52)

    if cp.get("error"):
        console.print(f"  [red]✗ esio-edge-registration unreachable:[/red] {cp['error']}")
    else:
        connected = cp.get("zmq_connected", False)
        icon = "[green]✓[/green]" if connected else "[red]✗[/red]"
        state = "connected" if connected else "disconnected"
        console.print(f"  ZMQ proxy       {icon} {state}")

        reg_state = cp.get("registration_state", "unregistered")
        state_color = "green" if reg_state == "claimed" else \
                      "yellow" if reg_state in ("registered", "pending") else "red"
        console.print(f"  Registration    [{state_color}]{reg_state}[/{state_color}]")

        hb = cp.get("last_heartbeat_seconds_ago")
        hb_str = _fmt_age(hb) if hb is not None else "never"
        console.print(f"  Last heartbeat  {hb_str}")

    console.print()


def _print_list(items: list) -> None:
    if not items:
        console.print("[dim](empty)[/dim]")
        return
    if isinstance(items[0], dict):
        keys = list(items[0].keys())[:6]
        t = Table(box=box.SIMPLE, show_header=True, header_style="bold")
        for k in keys:
            t.add_column(k.upper().replace("_", " "))
        for item in items:
            t.add_row(*[str(item.get(k, "")) for k in keys])
        console.print(t)
    else:
        for item in items:
            console.print(f"  {item}")


def _print_dict(data: dict) -> None:
    t = Table(box=box.SIMPLE, show_header=False)
    t.add_column("Field", style="dim")
    t.add_column("Value")
    for k, v in data.items():
        if not k.startswith("_"):
            t.add_row(str(k), str(v))
    console.print(t)


def print_error(msg: str) -> None:
    console.print(f"[red]{msg}[/red]")


def print_warning(msg: str) -> None:
    console.print(f"[yellow]{msg}[/yellow]")


def print_connected(url: str, health: dict) -> None:
    status = health.get("status", "unknown") if health else "unreachable"
    color = "green" if status == "healthy" else "yellow"
    console.print(
        f"[bold]Edge CLI[/bold]  →  [cyan]{url}[/cyan]  "
        f"[[{color}]{status}[/{color}]]"
    )
    console.print("[dim]Type 'help' for commands, 'exit' to quit.[/dim]\n")


def print_disconnected(url: str) -> None:
    console.print(f"[yellow]⚠ Cannot reach esio-edge-core at {url}[/yellow]")
    console.print("[dim]Commands will fail until the service is available.[/dim]\n")
