from __future__ import annotations

import json
import logging
from typing import Any

import paho.mqtt.client as mqtt

from .config import BridgeConfig, DeviceConfig
from .home_assistant import discovery_messages


logger = logging.getLogger(__name__)


class MqttPublisher:
    def __init__(self, config: BridgeConfig) -> None:
        self._config = config
        self._client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=config.mqtt.client_id,
        )
        self._client.enable_logger(logger)
        if config.mqtt.username:
            self._client.username_pw_set(config.mqtt.username, config.mqtt.password)
        if config.mqtt.tls:
            self._client.tls_set()
        self._client.will_set(
            config.mqtt.availability_topic,
            payload="offline",
            qos=1,
            retain=True,
        )
        self._published_discovery: set[tuple[str, str]] = set()

    def connect(self) -> None:
        logger.info(
            "Connecting to MQTT broker %s:%s",
            self._config.mqtt.host,
            self._config.mqtt.port,
        )
        self._client.connect(
            self._config.mqtt.host,
            self._config.mqtt.port,
            self._config.mqtt.keepalive,
        )
        self._client.loop_start()
        self.publish_availability("online")

    def close(self) -> None:
        self.publish_availability("offline")
        self._client.loop_stop()
        self._client.disconnect()

    def publish_availability(self, status: str) -> None:
        self._publish(self._config.mqtt.availability_topic, status, retain=True, qos=1)

    def publish_state(self, device: DeviceConfig, state: dict[str, Any]) -> None:
        if self._config.home_assistant.discovery:
            self._publish_discovery(device, state)

        self._publish(
            f"{self._config.mqtt.base_topic}/{device.slug}/state",
            json.dumps(state, separators=(",", ":"), sort_keys=True),
        )

    def _publish_discovery(self, device: DeviceConfig, state: dict[str, Any]) -> None:
        for topic, payload in discovery_messages(
            device=device,
            state=state,
            mqtt=self._config.mqtt,
            home_assistant=self._config.home_assistant,
        ):
            key = (device.normalized_address, topic)
            if key in self._published_discovery:
                continue
            self._publish(
                topic,
                json.dumps(payload, separators=(",", ":"), sort_keys=True),
                retain=True,
            )
            self._published_discovery.add(key)

    def _publish(
        self,
        topic: str,
        payload: str,
        retain: bool = False,
        qos: int = 0,
    ) -> None:
        result = self._client.publish(topic, payload=payload, qos=qos, retain=retain)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            logger.warning("MQTT publish failed for %s: rc=%s", topic, result.rc)

