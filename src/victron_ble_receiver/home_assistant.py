from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .config import DeviceConfig, HomeAssistantConfig, MqttConfig, slugify


@dataclass(frozen=True)
class EntityDescription:
    name: str
    component: str = "sensor"
    unit: str | None = None
    device_class: str | None = None
    state_class: str | None = "measurement"
    icon: str | None = None


ENTITY_DESCRIPTIONS: dict[str, EntityDescription] = {
    "battery_voltage": EntityDescription("Battery voltage", unit="V", device_class="voltage"),
    "voltage": EntityDescription("Voltage", unit="V", device_class="voltage"),
    "starter_battery_voltage": EntityDescription(
        "Starter battery voltage", unit="V", device_class="voltage"
    ),
    "battery_charging_current": EntityDescription(
        "Battery charging current", unit="A", device_class="current"
    ),
    "current": EntityDescription("Current", unit="A", device_class="current"),
    "external_device_load": EntityDescription(
        "External device load", unit="A", device_class="current"
    ),
    "solar_power": EntityDescription("Solar power", unit="W", device_class="power"),
    "charging_power": EntityDescription("Charging power", unit="W", device_class="power"),
    "load_power": EntityDescription("Load power", unit="W", device_class="power"),
    "yield_today": EntityDescription(
        "Yield today", unit="Wh", device_class="energy", state_class="total_increasing"
    ),
    "yield_yesterday": EntityDescription(
        "Yield yesterday", unit="Wh", device_class="energy", state_class="total"
    ),
    "consumed_ah": EntityDescription("Consumed amp hours", unit="Ah"),
    "soc": EntityDescription("State of charge", unit="%", device_class="battery"),
    "temperature": EntityDescription("Temperature", unit="\u00b0C", device_class="temperature"),
    "remaining_mins": EntityDescription(
        "Remaining time", unit="min", device_class="duration"
    ),
    "charge_state": EntityDescription("Charge state", state_class=None, icon="mdi:battery-sync"),
    "charger_error": EntityDescription(
        "Charger error", state_class=None, icon="mdi:alert-circle-outline"
    ),
    "aux_mode": EntityDescription("Aux mode", state_class=None),
    "rssi": EntityDescription("RSSI", unit="dBm", device_class="signal_strength"),
}


def discovery_messages(
    device: DeviceConfig,
    state: dict[str, Any],
    mqtt: MqttConfig,
    home_assistant: HomeAssistantConfig,
) -> list[tuple[str, dict[str, Any]]]:
    messages: list[tuple[str, dict[str, Any]]] = []
    payload = state.get("payload") or {}

    for key, value in sorted(payload.items()):
        messages.append(
            _discovery_message(
                device=device,
                metric=key,
                value=value,
                value_template=f"{{{{ value_json.payload.{key} }}}}",
                mqtt=mqtt,
                home_assistant=home_assistant,
            )
        )

    if state.get("rssi") is not None:
        messages.append(
            _discovery_message(
                device=device,
                metric="rssi",
                value=state["rssi"],
                value_template="{{ value_json.rssi }}",
                mqtt=mqtt,
                home_assistant=home_assistant,
            )
        )

    return messages


def _discovery_message(
    device: DeviceConfig,
    metric: str,
    value: Any,
    value_template: str,
    mqtt: MqttConfig,
    home_assistant: HomeAssistantConfig,
) -> tuple[str, dict[str, Any]]:
    description = ENTITY_DESCRIPTIONS.get(
        metric, EntityDescription(_humanize(metric), state_class=_state_class_for(value))
    )
    component = "binary_sensor" if isinstance(value, bool) else description.component
    object_id = f"{device.slug}_{slugify(metric)}"
    topic = f"{home_assistant.discovery_prefix}/{component}/{object_id}/config"
    config: dict[str, Any] = {
        "name": description.name,
        "unique_id": object_id,
        "object_id": object_id,
        "state_topic": f"{mqtt.base_topic}/{device.slug}/state",
        "availability_topic": mqtt.availability_topic,
        "device": {
            "identifiers": [f"victron_ble_{device.normalized_address.replace(':', '')}"],
            "connections": [["mac", device.normalized_address]],
            "manufacturer": "Victron Energy",
            "model": "Instant Readout BLE",
            "name": device.name,
        },
    }

    if component == "binary_sensor":
        config["payload_on"] = "ON"
        config["payload_off"] = "OFF"
        config["value_template"] = (
            f"{{{{ 'ON' if value_json.payload.{metric} else 'OFF' }}}}"
        )
    else:
        config["value_template"] = value_template

    if description.unit:
        config["unit_of_measurement"] = description.unit
    if description.device_class:
        config["device_class"] = description.device_class
    if description.state_class and component == "sensor":
        config["state_class"] = description.state_class
    if description.icon:
        config["icon"] = description.icon
    if home_assistant.expire_after_seconds > 0:
        config["expire_after"] = home_assistant.expire_after_seconds

    return topic, config


def _humanize(metric: str) -> str:
    return metric.replace("_", " ").capitalize()


def _state_class_for(value: Any) -> str | None:
    return "measurement" if isinstance(value, int | float) and not isinstance(value, bool) else None

