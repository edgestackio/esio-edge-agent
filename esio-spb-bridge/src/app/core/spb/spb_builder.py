"""
SpBBuilder — wraps esio-spb-builder for constructing SpB packets.

All SpB message construction goes through this class.
Never use esio-spb-builder directly in routes or services.
"""
from typing import Any, Optional
from esio_spb_builder import (
    NBirthPacket, DBirthPacket, NDataPacket, DDataPacket,
    NDeathPacket, DDeathPacket, MetricDefinition, MetricDataType,
    SparkplugBProtocol,
)
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)

# Map es-gateway type strings to MetricDataType
_TYPE_MAP = {
    "32float": MetricDataType.Float,
    "float":   MetricDataType.Float,
    "double":  MetricDataType.Double,
    "int32":   MetricDataType.Int32,
    "int64":   MetricDataType.Int64,
    "uint32":  MetricDataType.UInt32,
    "uint64":  MetricDataType.UInt64,
    "bool":    MetricDataType.Boolean,
    "boolean": MetricDataType.Boolean,
    "string":  MetricDataType.String,
    "text":    MetricDataType.String,
}


def _metric_type(type_str: Optional[str]) -> int:
    return _TYPE_MAP.get((type_str or "").lower(), MetricDataType.Float)


def _coerce_value(value: Any, type_str: Optional[str]) -> Any:
    t = (type_str or "").lower()
    if value is None:
        return 0.0
    try:
        if t in ("bool", "boolean"):
            return bool(value)
        if t in ("int32", "int64", "uint32", "uint64"):
            return int(float(value))
        return float(value)
    except (ValueError, TypeError):
        return value


def _build_metrics(tags: list) -> list[MetricDefinition]:
    metrics = []
    for tag in tags:
        alias = tag.get("spb_alias") or tag.get("id") or 0
        value = None
        measurements = tag.get("measurements", [])
        if measurements:
            value = measurements[-1].get("cooked")
        if value is None:
            value = tag.get("value", tag.get("default_value"))
        type_str = tag.get("type")
        metrics.append(MetricDefinition(
            name=tag.get("name", ""),
            alias=int(alias),
            data_type=_metric_type(type_str),
            value=_coerce_value(value, type_str),
        ))
    return metrics


class SpBBuilder:
    def __init__(self, group_id: str, node_id: str):
        self.group_id = group_id
        self.node_id = node_id

    def nbirth(self, sources: list) -> tuple[str, bytes]:
        """Build NBIRTH covering all sources."""
        all_metrics = []
        for source in sources:
            all_metrics.extend(_build_metrics(source.get("tags", [])))
        if not all_metrics:
            all_metrics = [MetricDefinition(name="Node Control/Rebirth", alias=0,
                                            data_type=MetricDataType.Boolean, value=False)]
        packet = NBirthPacket(group=self.group_id, node=self.node_id, metrics=all_metrics)
        return packet.topic, packet.serialize()

    def dbirth(self, source: dict) -> tuple[str, bytes]:
        """Build DBIRTH for a single source/device."""
        metrics = _build_metrics(source.get("tags", []))
        if not metrics:
            metrics = [MetricDefinition(name="Properties/Online", alias=0,
                                        data_type=MetricDataType.Boolean, value=True)]
        packet = DBirthPacket(group=self.group_id, node=self.node_id,
                              device=source.get("name", ""), metrics=metrics)
        return packet.topic, packet.serialize()

    def ndata(self, tags: list) -> tuple[str, bytes]:
        metrics = _build_metrics(tags)
        packet = NDataPacket(group=self.group_id, node=self.node_id, metrics=metrics)
        return packet.topic, packet.serialize()

    def ddata(self, device_name: str, tags: list) -> tuple[str, bytes]:
        metrics = _build_metrics(tags)
        packet = DDataPacket(group=self.group_id, node=self.node_id,
                             device=device_name, metrics=metrics)
        return packet.topic, packet.serialize()

    def ndeath(self) -> tuple[str, bytes]:
        packet = NDeathPacket(group=self.group_id, node=self.node_id)
        return packet.topic, packet.serialize()

    def ddeath(self, device_name: str) -> tuple[str, bytes]:
        packet = DDeathPacket(group=self.group_id, node=self.node_id, device=device_name)
        return packet.topic, packet.serialize()

    def parse_cmd(self, payload_bytes: bytes) -> list[dict]:
        """Parse incoming NCMD/DCMD protobuf payload into list of {name, alias, value}."""
        proto = SparkplugBProtocol()
        pb_payload = proto.get_command_payload()
        pb_payload.ParseFromString(payload_bytes)
        metrics = []
        for m in pb_payload.metrics:
            value = self._extract_proto_value(m)
            metrics.append({"name": m.name, "alias": m.alias, "value": value})
        return metrics

    @staticmethod
    def _extract_proto_value(metric) -> Any:
        for field in ("float_value", "double_value", "int_value", "long_value",
                      "uint_value", "ulong_value", "boolean_value", "string_value"):
            try:
                if metric.HasField(field):
                    return getattr(metric, field)
            except Exception:
                pass
        return None

    def ncmd_topic(self) -> str:
        # esio-spb-builder lowercases group_id in all packet topic constructions;
        # subscribe topics must match to avoid EMQX ACL denials.
        return f"spBv1.0/{self.group_id.lower()}/NCMD/{self.node_id}"

    def dcmd_topic_prefix(self) -> str:
        return f"spBv1.0/{self.group_id.lower()}/DCMD/{self.node_id}/"
