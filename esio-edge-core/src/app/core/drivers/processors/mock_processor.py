"""
MockProcessor — generates random values for testing and development.
Supports runtime control to modify the min/max range per tag.
"""
import time
import random
from typing import Any
from app.core.drivers.processors.processor import Processor
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class MockProcessor(Processor):
    """Generates random float values within a configurable range."""

    DEFAULT_MIN = 0.0
    DEFAULT_MAX = 100.0

    def __init__(self):
        self._min = self.DEFAULT_MIN
        self._max = self.DEFAULT_MAX
        self._opened = False
        self._parameters: dict = {}

    def open(self, parameters: dict) -> None:
        self._parameters = parameters or {}
        self._min = float(self._parameters.get("min", self.DEFAULT_MIN))
        self._max = float(self._parameters.get("max", self.DEFAULT_MAX))
        self._opened = True
        log.info("MockProcessor opened", min=self._min, max=self._max)

    def close(self) -> None:
        self._opened = False
        log.info("MockProcessor closed")

    def shutdown(self) -> None:
        log.info("MockProcessor shutdown")

    def read(self, tags: list) -> list:
        now_ms = int(time.time() * 1000)
        for tag in tags:
            tag_min = float(tag.get("parameters", {}).get("min", self._min))
            tag_max = float(tag.get("parameters", {}).get("max", self._max))
            value = round(random.uniform(tag_min, tag_max), 4)
            tag["measurements"] = [{
                "raw": value,
                "cooked": value,
                "collected": now_ms,
                "quality": 1.0,
                "text": None,
            }]
            tag["errors"] = []
        return tags

    def write(self, tags: list) -> list:
        for tag in tags:
            value = tag.get("value")
            log.debug("MockProcessor write", tag=tag.get("name"), value=value)
            tag["errors"] = []
        return tags

    def control(self, parameters: dict) -> dict:
        if "min" in parameters:
            self._min = float(parameters["min"])
        if "max" in parameters:
            self._max = float(parameters["max"])
        log.info("MockProcessor control applied", min=self._min, max=self._max)
        return {"min": self._min, "max": self._max}
