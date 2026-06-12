from __future__ import annotations

import asyncio
import inspect
import logging
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from bleak import BleakScanner
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
from victron_ble.devices import Device, detect_device_type

from .config import BridgeConfig, DeviceConfig, normalize_address
from .mqtt import MqttPublisher


VICTRON_COMPANY_ID = 0x02E1
INSTANT_READOUT_PREFIX = b"\x10"

logger = logging.getLogger(__name__)


class VictronBleMqttBridge:
    def __init__(self, config: BridgeConfig, publisher: MqttPublisher | None = None) -> None:
        self._config = config
        self._publisher = publisher or MqttPublisher(config)
        self._devices_by_address = {
            device.normalized_address: device for device in config.devices
        }
        self._parsers: dict[str, Device] = {}
        self._seen_data: set[bytes] = set()
        self._logged_unknown_addresses: set[str] = set()

    async def run(self, stop_event: asyncio.Event) -> None:
        scanner_kwargs: dict[str, Any] = {}
        if self._config.scan.adapter:
            scanner_kwargs["adapter"] = self._config.scan.adapter

        scanner = BleakScanner(
            detection_callback=self._handle_advertisement,
            **scanner_kwargs,
        )
        self._publisher.connect()
        logger.info("Starting BLE scan for %s configured device(s)", len(self._config.devices))
        await scanner.start()
        try:
            await stop_event.wait()
        finally:
            logger.info("Stopping BLE scan")
            await scanner.stop()
            self._publisher.close()

    def _handle_advertisement(
        self,
        ble_device: BLEDevice,
        advertisement: AdvertisementData,
    ) -> None:
        raw_data = advertisement.manufacturer_data.get(VICTRON_COMPANY_ID)
        if not raw_data or not raw_data.startswith(INSTANT_READOUT_PREFIX):
            return
        if raw_data in self._seen_data:
            return

        self._remember_seen_data(raw_data)
        address = normalize_address(ble_device.address)
        device_config = self._devices_by_address.get(address)
        if not device_config:
            self._log_unknown_device_once(address, ble_device.name)
            return

        try:
            state = self._decode_state(device_config, ble_device, advertisement, raw_data)
        except Exception:
            logger.exception("Failed to decode advertisement from %s", address)
            return

        self._publisher.publish_state(device_config, state)
        logger.debug("Published state for %s", address)

    def _decode_state(
        self,
        device_config: DeviceConfig,
        ble_device: BLEDevice,
        advertisement: AdvertisementData,
        raw_data: bytes,
    ) -> dict[str, Any]:
        parser = self._parser_for(device_config, raw_data)
        parsed = parser.parse(raw_data)
        return {
            "address": normalize_address(ble_device.address),
            "name": device_config.name or ble_device.name,
            "rssi": advertisement.rssi,
            "last_seen": datetime.now(UTC).isoformat(),
            "payload": serialize_device_data(parsed),
        }

    def _parser_for(self, device_config: DeviceConfig, raw_data: bytes) -> Device:
        parser = self._parsers.get(device_config.normalized_address)
        if parser:
            return parser

        device_type = detect_device_type(raw_data)
        if not device_type:
            raise ValueError("could not identify Victron device type")

        parser = device_type(device_config.advertisement_key)
        self._parsers[device_config.normalized_address] = parser
        logger.info(
            "Detected %s for %s",
            device_type.__name__,
            device_config.normalized_address,
        )
        return parser

    def _remember_seen_data(self, raw_data: bytes) -> None:
        if len(self._seen_data) >= self._config.scan.deduplicate_cache_size:
            self._seen_data.clear()
        self._seen_data.add(raw_data)

    def _log_unknown_device_once(self, address: str, name: str | None) -> None:
        if address in self._logged_unknown_addresses:
            return
        self._logged_unknown_addresses.add(address)
        logger.info("Ignoring unconfigured Victron BLE device %s (%s)", address, name or "unknown")


def serialize_device_data(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return {key: _serialize(item) for key, item in value.items() if item is not None}

    payload: dict[str, Any] = {}
    for name, method in inspect.getmembers(value, predicate=inspect.ismethod):
        if not name.startswith("get_"):
            continue
        item = method()
        if item is not None:
            payload[name[4:]] = _serialize(item)
    return payload


def _serialize(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.name.lower()
    if isinstance(value, dict):
        return {key: _serialize(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_serialize(item) for item in value]
    return value

