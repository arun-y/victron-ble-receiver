import unittest

from victron_ble_receiver.config import parse_config


class ConfigTests(unittest.TestCase):
    def test_parse_minimal_config(self):
        config = parse_config(
            {
                "mqtt": {"host": "homeassistant.local"},
                "devices": [
                    {
                        "name": "SmartSolar",
                        "address": "AA:BB:CC:DD:EE:FF",
                        "advertisement_key": "00112233445566778899aabbccddeeff",
                    }
                ],
            }
        )

        self.assertEqual(config.mqtt.host, "homeassistant.local")
        self.assertEqual(config.devices[0].normalized_address, "aa:bb:cc:dd:ee:ff")
        self.assertEqual(config.devices[0].slug, "smartsolar")

    def test_rejects_duplicate_device_addresses(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            parse_config(
                {
                    "mqtt": {"host": "homeassistant.local"},
                    "devices": [
                        {
                            "address": "AA:BB:CC:DD:EE:FF",
                            "advertisement_key": "00",
                        },
                        {
                            "address": "aa:bb:cc:dd:ee:ff",
                            "advertisement_key": "11",
                        },
                    ],
                }
            )


if __name__ == "__main__":
    unittest.main()

