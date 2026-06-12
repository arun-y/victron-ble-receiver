from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


_ENV_PATTERN = re.compile(r"\$\{([^}:]+)(?::-(.*?))?\}")


def _expand_env(value: Any) -> Any:
    if isinstance(value, str):
        return _ENV_PATTERN.sub(
            lambda match: os.getenv(
                match.group(1),
                match.group(2) if match.group(2) is not None else match.group(0),
            ),
            value,
        )
    if isinstance(value, list):
        return [_expand_env(item) for item in value]
    if isinstance(value, dict):
        return {key: _expand_env(item) for key, item in value.items()}
    return value


def normalize_address(address: str) -> str:
    return address.strip().lower()


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug or "victron_device"


@dataclass(frozen=True)
class DeviceConfig:
    name: str
    address: str
    advertisement_key: str

    @property
    def normalized_address(self) -> str:
        return normalize_address(self.address)

    @property
    def slug(self) -> str:
        return slugify(self.name or self.normalized_address.replace(":", ""))


@dataclass(frozen=True)
class MqttConfig:
    host: str
    port: int = 1883
    username: str | None = None
    password: str | None = None
    client_id: str = "victron-ble-receiver"
    base_topic: str = "victron_ble"
    tls: bool = False
    keepalive: int = 60

    @property
    def availability_topic(self) -> str:
        return f"{self.base_topic}/bridge/status"


@dataclass(frozen=True)
class HomeAssistantConfig:
    discovery: bool = True
    discovery_prefix: str = "homeassistant"
    expire_after_seconds: int = 300


@dataclass(frozen=True)
class ScanConfig:
    adapter: str | None = None
    deduplicate_cache_size: int = 1000


@dataclass(frozen=True)
class BridgeConfig:
    devices: tuple[DeviceConfig, ...]
    mqtt: MqttConfig
    home_assistant: HomeAssistantConfig = field(default_factory=HomeAssistantConfig)
    scan: ScanConfig = field(default_factory=ScanConfig)
    log_level: str = "INFO"


def load_config(path: str | Path) -> BridgeConfig:
    config_path = Path(path)
    with config_path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    raw = _expand_env(raw)
    return parse_config(raw)


def parse_config(raw: dict[str, Any]) -> BridgeConfig:
    mqtt_raw = raw.get("mqtt") or {}
    devices_raw = raw.get("devices") or []
    ha_raw = raw.get("home_assistant") or {}
    scan_raw = raw.get("scan") or {}

    if not mqtt_raw.get("host"):
        raise ValueError("mqtt.host is required")
    if not devices_raw:
        raise ValueError("at least one Victron device must be configured")

    devices = tuple(_parse_device(index, device) for index, device in enumerate(devices_raw))
    duplicate_addresses = _duplicates(device.normalized_address for device in devices)
    if duplicate_addresses:
        raise ValueError(
            "duplicate Victron device address entries: "
            + ", ".join(sorted(duplicate_addresses))
        )

    return BridgeConfig(
        devices=devices,
        mqtt=MqttConfig(
            host=str(mqtt_raw["host"]),
            port=int(mqtt_raw.get("port", 1883)),
            username=_optional_str(mqtt_raw.get("username")),
            password=_optional_str(mqtt_raw.get("password")),
            client_id=str(mqtt_raw.get("client_id", "victron-ble-receiver")),
            base_topic=str(mqtt_raw.get("base_topic", "victron_ble")).strip("/"),
            tls=bool(mqtt_raw.get("tls", False)),
            keepalive=int(mqtt_raw.get("keepalive", 60)),
        ),
        home_assistant=HomeAssistantConfig(
            discovery=bool(ha_raw.get("discovery", True)),
            discovery_prefix=str(ha_raw.get("discovery_prefix", "homeassistant")).strip("/"),
            expire_after_seconds=int(ha_raw.get("expire_after_seconds", 300)),
        ),
        scan=ScanConfig(
            adapter=_optional_str(scan_raw.get("adapter")),
            deduplicate_cache_size=int(scan_raw.get("deduplicate_cache_size", 1000)),
        ),
        log_level=str(raw.get("log_level", "INFO")).upper(),
    )


def _parse_device(index: int, raw: dict[str, Any]) -> DeviceConfig:
    try:
        address = str(raw["address"])
        advertisement_key = str(raw["advertisement_key"])
    except KeyError as exc:
        raise ValueError(f"devices[{index}].{exc.args[0]} is required") from exc

    if not _looks_like_hex(advertisement_key):
        raise ValueError(f"devices[{index}].advertisement_key must be a hex string")

    name = str(raw.get("name") or address)
    return DeviceConfig(
        name=name,
        address=normalize_address(address),
        advertisement_key=advertisement_key.strip().lower(),
    )


def _looks_like_hex(value: str) -> bool:
    value = value.strip()
    return bool(value) and len(value) % 2 == 0 and all(
        character in "0123456789abcdefABCDEF" for character in value
    )


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    value = str(value)
    return value if value else None


def _duplicates(values: Any) -> set[str]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    return duplicates

