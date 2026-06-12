import unittest

from victron_ble_receiver.config import (
    DeviceConfig,
    HomeAssistantConfig,
    MqttConfig,
)
from victron_ble_receiver.home_assistant import discovery_messages


class HomeAssistantDiscoveryTests(unittest.TestCase):
    def test_generates_smartsolar_sensor_discovery(self):
        device = DeviceConfig(
            name="SmartSolar MPPT",
            address="aa:bb:cc:dd:ee:ff",
            advertisement_key="00112233445566778899aabbccddeeff",
        )
        messages = discovery_messages(
            device=device,
            state={
                "rssi": -60,
                "payload": {
                    "battery_voltage": 13.4,
                    "solar_power": 42,
                },
            },
            mqtt=MqttConfig(host="homeassistant.local"),
            home_assistant=HomeAssistantConfig(),
        )

        topics = {topic for topic, _ in messages}
        self.assertIn(
            "homeassistant/sensor/smartsolar_mppt_battery_voltage/config",
            topics,
        )
        self.assertIn("homeassistant/sensor/smartsolar_mppt_rssi/config", topics)

        battery_config = dict(messages)[
            "homeassistant/sensor/smartsolar_mppt_battery_voltage/config"
        ]
        self.assertEqual(battery_config["device_class"], "voltage")
        self.assertEqual(battery_config["state_topic"], "victron_ble/smartsolar_mppt/state")
        self.assertEqual(
            battery_config["value_template"],
            "{{ value_json.payload.battery_voltage }}",
        )


if __name__ == "__main__":
    unittest.main()

