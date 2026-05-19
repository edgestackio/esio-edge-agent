"""
Command parser for esio-edge-cli.

Syntax:
  config <resource> <action> [name] [key=value ...]
  processor pull <source> [--save]
  processor write <source> <tag> <value>
  historian list <source> [--limit N]
  historian show <source> <tag> [--limit N]
  device status
  config settings show | set <field> <value>
  help [domain]
  exit
"""
from typing import Optional


DOMAINS = ["config", "processor", "historian", "device", "help", "exit"]
CONFIG_RESOURCES = ["driver", "protocol", "channel", "source", "tag",
                    "prototype", "processor-type", "settings", "alarm", "deadband"]
ACTIONS = ["list", "show", "define", "remove", "set", "pull", "write", "status"]

HELP_TEXT = {
    None: """\
[bold cyan]Edge CLI Commands[/bold cyan]

[yellow]Configuration:[/yellow]
  config driver       list | show <name> | define <name> [k=v ...] | remove <name>
  config protocol     list | show <name> | define <name> [k=v ...] | remove <name>
  config channel      list | show <name> | define <name> [k=v ...] | remove <name>
  config source       list | show <name> | define <name> [k=v ...] | remove <name>
  config tag          list <source> | show <source> <tag> | define <source> [k=v ...] | remove <source> <tag>
  config settings     show | set <field> <value>

[yellow]Processor:[/yellow]
  processor pull  <source>                      Read from device (no historian write)
  processor pull  <source> --save               Read + write to historian
  processor write <source> <tag> <value>        Write value to device (triggers readback)

[yellow]Historian:[/yellow]
  historian list  <source> [--limit N]          Recent measurements, all tags (default 10)
  historian show  <source> <tag> [--limit N]    History for one tag (default 10)

[yellow]Device:[/yellow]
  device status                                 Health and processor status

[yellow]Other:[/yellow]
  help [config|processor|historian|device]      Show help for a domain
  exit  |  quit                                  Exit the CLI

[dim]Examples:
  > config source list
  > config channel define MY_CH processor=modbus_tcp host=192.168.1.10 port=502 enabled=true
  > processor pull HVAC_UNIT_01
  > processor pull HVAC_UNIT_01 --save
  > historian show HVAC_UNIT_01 SupplyAirTemp --limit 5
  > processor write HVAC_UNIT_01 Setpoint 72.0[/dim]""",

    "config": """\
[bold cyan]config commands[/bold cyan]

  config <resource> define <name> [key=value ...]
    Key=value pairs after the name become the entity's parameter dict.
    Top-level fields (enabled, processor, driver, protocol, channel) are
    separated from connection parameters automatically.

  [yellow]Examples:[/yellow]
    config driver define modbus_drv host=192.168.1.10 port=502
    config channel define MY_CH processor=modbus_tcp driver=modbus_drv unit=1 enabled=true
    config source define MY_SRC channel=MY_CH enabled=true scan_rate=5000 report_rate=60000
    config tag define MY_SRC name=Temp address=0 type=32float engunit=F
    config settings set historian_retention_days 60
    config channel remove MY_CH""",

    "processor": """\
[bold cyan]processor commands[/bold cyan]

  processor pull <source>          Read current values — does NOT write to historian
  processor pull <source> --save   Read current values AND write to historian
  processor write <source> <tag> <value>
                                   Write value to field device, then read back
                                   and publish confirmed value (write-verify-publish)

  [yellow]Examples:[/yellow]
    processor pull HVAC_UNIT_01
    processor pull HVAC_UNIT_01 --save
    processor write HVAC_UNIT_01 Setpoint 72.0
    processor write HVAC_UNIT_01 FanSpeed 80.0""",

    "historian": """\
[bold cyan]historian commands[/bold cyan]

  historian list <source> [--limit N]        All tags, newest first (default 10)
  historian show <source> <tag> [--limit N]  One tag history (default 10)

  [yellow]Examples:[/yellow]
    historian list HVAC_UNIT_01
    historian list HVAC_UNIT_01 --limit 25
    historian show HVAC_UNIT_01 SupplyAirTemp
    historian show HVAC_UNIT_01 SupplyAirTemp --limit 50""",

    "device": """\
[bold cyan]device commands[/bold cyan]

  device status    Current health, active processors, pending historian entries""",
}


def _parse_kvs(tokens: list[str]) -> dict:
    result = {}
    for token in tokens:
        if "=" in token:
            k, _, v = token.partition("=")
            result[k.strip()] = v.strip()
    return result


def _get_limit(tokens: list[str], default: int = 10) -> int:
    for i, t in enumerate(tokens):
        if t == "--limit" and i + 1 < len(tokens):
            try:
                return int(tokens[i + 1])
            except ValueError:
                pass
        if t.startswith("--limit="):
            try:
                return int(t.split("=", 1)[1])
            except ValueError:
                pass
    return default


def parse(line: str) -> Optional[dict]:
    """Parse a command line into a structured dict. Returns None for empty input."""
    tokens = line.strip().split()
    if not tokens:
        return None

    cmd = tokens[0].lower()

    if cmd in ("exit", "quit"):
        return {"type": "exit"}

    if cmd == "help":
        topic = tokens[1].lower() if len(tokens) > 1 else None
        return {"type": "help", "topic": topic}

    # ── historian ─────────────────────────────────────────────────────────────
    if cmd == "historian" and len(tokens) >= 2:
        action = tokens[1].lower()
        if action == "list" and len(tokens) >= 3:
            return {"type": "http", "domain": "historian", "action": "list",
                    "args": {"source": tokens[2], "limit": _get_limit(tokens[3:])}}
        if action == "show" and len(tokens) >= 4:
            return {"type": "http", "domain": "historian", "action": "show",
                    "args": {"source": tokens[2], "tag": tokens[3],
                             "limit": _get_limit(tokens[4:])}}
        return {"type": "error", "message": "Usage: historian list <source> | historian show <source> <tag>"}

    # ── device ────────────────────────────────────────────────────────────────
    if cmd == "device" and len(tokens) >= 2:
        return {"type": "http", "domain": "device", "action": tokens[1].lower(), "args": {}}

    # ── processor ─────────────────────────────────────────────────────────────
    if cmd == "processor" and len(tokens) >= 2:
        action = tokens[1].lower()
        if action == "pull" and len(tokens) >= 3:
            return {"type": "http", "domain": "processor", "action": "pull",
                    "args": {"source": tokens[2], "save": "--save" in tokens[3:]}}
        if action == "write" and len(tokens) >= 5:
            return {"type": "http", "domain": "processor", "action": "write",
                    "args": {"source": tokens[2], "tag": tokens[3], "value": tokens[4]}}
        return {"type": "error", "message": f"Usage: processor pull <source> [--save] | processor write <source> <tag> <value>"}

    # ── config ────────────────────────────────────────────────────────────────
    if cmd == "config" and len(tokens) >= 3:
        resource = tokens[1].lower()
        action = tokens[2].lower()
        args: dict = {}

        if resource == "tag":
            if action == "list" and len(tokens) >= 4:
                args["source"] = tokens[3]
            elif action in ("show", "remove") and len(tokens) >= 5:
                args["source"] = tokens[3]
                args["name"] = tokens[4]
            elif action == "define" and len(tokens) >= 4:
                args["source"] = tokens[3]
                kvs = _parse_kvs(tokens[4:])
                if kvs:
                    args["body"] = kvs
        elif resource == "settings":
            if action == "set" and len(tokens) >= 5:
                args["body"] = {tokens[3]: tokens[4]}
        else:
            if len(tokens) >= 4:
                args["name"] = tokens[3]
            if action == "define" and len(tokens) >= 5:
                kvs = _parse_kvs(tokens[4:])
                if kvs:
                    TOP_LEVEL = {"enabled", "driver", "protocol", "processor",
                                 "channel", "prototype", "alias", "title", "real_name"}
                    top = {k: v for k, v in kvs.items() if k in TOP_LEVEL}
                    params = {k: v for k, v in kvs.items() if k not in TOP_LEVEL}
                    if params:
                        top["parameters"] = params
                    args["body"] = top

        return {"type": "http", "domain": "config", "resource": resource,
                "action": action, "args": args}

    return {"type": "error", "message": f"Unknown command: '{line.strip()}'. Type 'help'."}
