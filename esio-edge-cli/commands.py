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


DOMAINS = ["config", "processor", "historian", "device", "cloud", "help", "exit"]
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
  cloud status                          Cloud connectivity + pending data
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

    "cloud": """\
[bold cyan]cloud commands[/bold cyan]

  cloud status     Show cloud connectivity and pending outbound data

  [yellow]Output covers two planes:[/yellow]
    Data plane    — MQTT connection to cloud broker, SpB messages pending
    Control plane — ZMQ connection to cloud proxy, registration state""",

    "cloud.status": """\
[bold cyan]cloud status[/bold cyan]

  Shows the state of both cloud communication channels:

  DATA PLANE (SpB/MQTT)
    mqtt_connected       Is the edge connected to the cloud MQTT broker?
    pending_count        SpB messages queued but not yet published
    pending_by_type      Breakdown by message type (NBIRTH, DBIRTH, DDATA, ...)
    oldest_pending_age   How long the oldest message has been waiting

  CONTROL PLANE (ZMQ)
    zmq_connected        Is the edge connected to the cloud ZMQ proxy?
    registration_state   unregistered | pending | registered | claimed
    last_heartbeat       Seconds since last heartbeat was sent to proxy

  [yellow]Examples:[/yellow]
    cloud status
    cloud status -?""",

    # ── Resource-level help (config <resource> -?) ────────────────────────────

    "config.driver": """\
[bold cyan]config driver[/bold cyan]

  Drivers hold the low-level connection parameters for a field device.

  config driver list
  config driver show   <name>
  config driver define <name> [key=value ...]
  config driver remove <name>

  [yellow]Common parameters:[/yellow]
    host=<ip>          IP address of the device (Modbus TCP)
    port=<port>        TCP port  (default 502 for Modbus)
    device_address=<ip>  IP of BACnet device
    local_address=0.0.0.0  Local bind address for BACnet

  [yellow]Examples:[/yellow]
    config driver define modbus_drv host=192.168.1.10 port=502
    config driver define bacnet_drv device_address=192.168.1.20 local_address=0.0.0.0
    config driver show modbus_drv
    config driver remove old_drv""",

    "config.protocol": """\
[bold cyan]config protocol[/bold cyan]

  Protocols hold protocol-level settings (framing, unit ID, etc.).

  config protocol list
  config protocol show   <name>
  config protocol define <name> [key=value ...]
  config protocol remove <name>

  [yellow]Common parameters:[/yellow]
    unit=<1-247>       Modbus device/unit ID (default 1)
    method=rtu|ascii   Modbus serial framing (default rtu)
    device_id=<int>    BACnet device instance number
    local_device_id=<int>  Our BACnet device instance (default 599)
    read_timeout=<s>   BACnet read timeout in seconds (default 10)
    write_priority=<1-16>  BACnet write priority (default 8)

  [yellow]Examples:[/yellow]
    config protocol define modbus_proto unit=1
    config protocol define bacnet_proto device_id=1001 local_device_id=599 read_timeout=10""",

    "config.channel": """\
[bold cyan]config channel[/bold cyan]

  Channels bind a processor type + driver + protocol into a named connection.
  Opening a channel starts the processor and connects to the field device.

  config channel list
  config channel show   <name>
  config channel define <name> [key=value ...]
  config channel remove <name>

  [yellow]Top-level fields (not put in parameters):[/yellow]
    enabled=true|false    Start the processor on boot (default false)
    processor=<type>      Processor type: mock | modbus_tcp | modbus_serial | iot | json_iot | bacnet
    driver=<name>         Driver entity name
    protocol=<name>       Protocol entity name

  [yellow]All other key=value pairs go into parameters (passed to processor.open()).[/yellow]

  [yellow]Examples:[/yellow]
    config channel define MOCK_CH processor=mock enabled=true
    config channel define MB_CH processor=modbus_tcp driver=mb_drv unit=1 enabled=true
    config channel define BACNET_CH processor=bacnet device_address=192.168.1.10 \\
        device_id=1001 local_device_id=599 enabled=true
    config channel define IOT_CH processor=iot host=mosquitto port=1883 prefix=sensors enabled=true
    config channel show MB_CH
    config channel remove OLD_CH""",

    "config.source": """\
[bold cyan]config source[/bold cyan]

  A source is a logical field device — one source per device instance.
  Sources belong to a channel and contain tags.

  config source list
  config source show   <name>
  config source define <name> [key=value ...]
  config source remove <name>

  [yellow]Top-level fields:[/yellow]
    enabled=true|false    Include in scheduled scanning (default false)
    channel=<name>        Channel this source reads from
    prototype=<name>      Optional: inherit tag definitions from a prototype

  [yellow]Scheduling parameters (in parameters dict):[/yellow]
    scan_rate=<ms>        How often to scan, milliseconds (e.g. 5000 = 5s)
    report_rate=<ms>      How often to report to cloud (e.g. 60000 = 1min)
    report_on_scan=true   Report immediately on each scan instead of on schedule

  [yellow]Examples:[/yellow]
    config source define PUMP_01 channel=MB_CH enabled=true scan_rate=5000 report_rate=60000
    config source define AHU_01 channel=BACNET_CH enabled=true scan_rate=10000
    config source show PUMP_01""",

    "config.tag": """\
[bold cyan]config tag[/bold cyan]

  Tags are the individual data points within a source (one per field device register/object).

  config tag list  <source>
  config tag show  <source> <tag>
  config tag define <source> [key=value ...]
  config tag remove <source> <tag>

  [yellow]Parameters:[/yellow]
    name=<str>          Tag name (required)
    address=<str>       Protocol address:
                          Modbus:  0-based register index (e.g. 0, 2, 4)
                          BACnet:  object:instance[:property]  (e.g. analogInput:1, analogValue:1:presentValue)
                          IoT:     MQTT topic suffix  (e.g. sensors/temperature)
    type=<str>          Data type: 32float | 64float | 16int | 16uint | 32int | 32uint | bool | string
    engunit=<str>       Engineering unit label: F | C | psi | % | RPM | inH2O | etc.
    default_value=<str> Value shown in BIRTH before first read
    scan_rate=<ms>      Override source scan rate for this tag
    report_rate=<ms>    Override source report rate for this tag
    is_readonly=true    Tag cannot be written
    is_writeonly=true   Tag cannot be read

  [yellow]Examples:[/yellow]
    config tag define PUMP_01 name=Discharge address=0 type=32float engunit=psi default_value=0.0
    config tag define AHU_01 name=SupplyAirTemp address=analogInput:1 type=32float engunit=F
    config tag define SENSOR_01 name=Temp address=sensors/temperature type=32float engunit=C
    config tag show PUMP_01 Discharge
    config tag remove PUMP_01 OldTag""",

    "config.settings": """\
[bold cyan]config settings[/bold cyan]

  Node settings are persistent runtime parameters stored in SQLite.
  Env vars provide the initial defaults; SQLite is authoritative after first boot.

  config settings show
  config settings set <field> <value>

  [yellow]Configurable fields:[/yellow]
    historian_retention_days   How many days to keep historian data (default 30)
    spb_mqtt_host              Cloud MQTT broker hostname
    spb_mqtt_port              Cloud MQTT broker port (default 1883)
    spb_mqtt_auth_strategy     none | username_password | tls | tls_mutual
    spb_mqtt_username          MQTT username
    spb_mqtt_password          MQTT password (not shown in show output)
    zmq_proxy_host             Cloud ZMQ proxy hostname
    zmq_proxy_port             Cloud ZMQ proxy port (default 5555)

  [yellow]Examples:[/yellow]
    config settings show
    config settings set historian_retention_days 60
    config settings set spb_mqtt_host mqtt.edgestack.io
    config settings set spb_mqtt_port 8883
    config settings set spb_mqtt_auth_strategy tls_mutual""",

    "processor.pull": """\
[bold cyan]processor pull[/bold cyan]

  Reads current values from all tags in a source via the configured processor.
  Without --save: values are shown but NOT written to historian or reported to cloud.
  With --save: fires DATA_COLLECTED → historian write + alarm evaluation + cloud report.

  processor pull <source>
  processor pull <source> --save

  [yellow]Examples:[/yellow]
    processor pull PUMP_01              # review values safely
    processor pull PUMP_01 --save       # read and commit to historian
    processor pull AHU_01 --save        # BACnet device read + historian""",

    "processor.write": """\
[bold cyan]processor write[/bold cyan]

  Writes a value to a field device tag, then immediately reads it back.
  The confirmed readback value is written to historian and reported to cloud
  regardless of schedule settings (write-verify-publish cycle).

  processor write <source> <tag> <value>

  [yellow]Examples:[/yellow]
    processor write PUMP_01 Setpoint 72.0
    processor write AHU_01 FanSpeed 80.0
    processor write PUMP_01 Enable true""",

    "historian.list": """\
[bold cyan]historian list[/bold cyan]

  Shows recent measurements for all tags in a source, newest first.

  historian list <source> [--limit N]

  [yellow]Examples:[/yellow]
    historian list PUMP_01
    historian list PUMP_01 --limit 50
    historian list AHU_01 --limit 5""",

    "historian.show": """\
[bold cyan]historian show[/bold cyan]

  Shows historical values for a single tag, newest first.

  historian show <source> <tag> [--limit N]

  [yellow]Examples:[/yellow]
    historian show PUMP_01 Discharge
    historian show PUMP_01 Discharge --limit 100
    historian show AHU_01 SupplyAirTemp --limit 20""",
}

# Flags that request help for the current command
_HELP_FLAGS = {"-?", "-h", "--help", "?"}


def _is_help_request(tokens: list[str]) -> bool:
    """True if any token is a help flag."""
    return any(t in _HELP_FLAGS for t in tokens)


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
        if _is_help_request(tokens[2:]) or action in _HELP_FLAGS:
            return {"type": "help", "topic": f"historian.{action}" if action not in _HELP_FLAGS else "historian"}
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
        if _is_help_request(tokens[1:]):
            return {"type": "help", "topic": "device"}
        return {"type": "http", "domain": "device", "action": tokens[1].lower(), "args": {}}

    # ── cloud ─────────────────────────────────────────────────────────────────
    if cmd == "cloud" and len(tokens) >= 2:
        action = tokens[1].lower()
        if action in _HELP_FLAGS:
            return {"type": "help", "topic": "cloud"}
        if _is_help_request(tokens[2:]):
            sub = f"cloud.{action}"
            return {"type": "help", "topic": sub if sub in HELP_TEXT else "cloud"}
        return {"type": "http", "domain": "cloud", "resource": None,
                "action": action, "args": {}}
    if cmd == "cloud":
        return {"type": "help", "topic": "cloud"}

    # ── processor ─────────────────────────────────────────────────────────────
    if cmd == "processor" and len(tokens) >= 2:
        action = tokens[1].lower()
        # Help flags: processor -?  or  processor pull -?  or  processor write --help
        if action in _HELP_FLAGS:
            return {"type": "help", "topic": "processor"}
        if _is_help_request(tokens[2:]):
            sub = f"processor.{action}"
            return {"type": "help", "topic": sub if sub in HELP_TEXT else "processor"}
        if action == "pull" and len(tokens) >= 3:
            return {"type": "http", "domain": "processor", "action": "pull",
                    "args": {"source": tokens[2], "save": "--save" in tokens[3:]}}
        if action == "write" and len(tokens) >= 5:
            return {"type": "http", "domain": "processor", "action": "write",
                    "args": {"source": tokens[2], "tag": tokens[3], "value": tokens[4]}}
        return {"type": "error", "message": "Usage: processor pull <source> [--save] | processor write <source> <tag> <value>"}

    # ── config ────────────────────────────────────────────────────────────────
    if cmd == "config" and len(tokens) >= 2:
        resource = tokens[1].lower()
        # config -? or config driver -? style
        if resource in _HELP_FLAGS or _is_help_request(tokens[1:2]):
            return {"type": "help", "topic": "config"}
        if len(tokens) >= 3:
            action = tokens[2].lower()
        else:
            return {"type": "help", "topic": "config"}
        # config driver -? or config driver list -?
        if action in _HELP_FLAGS or _is_help_request(tokens[2:]):
            topic = f"config.{resource}"
            return {"type": "help", "topic": topic if topic in HELP_TEXT else "config"}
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
