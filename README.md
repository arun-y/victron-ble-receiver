# victron-ble-receiver

Bridge Victron Energy SmartSolar MPPT Instant Readout Bluetooth Low Energy
advertisements into MQTT for Home Assistant.

The service runs well on a Raspberry Pi or other Linux host with Bluetooth and
network access to your Home Assistant MQTT broker. It listens for Victron BLE
advertisements, decrypts the configured devices with their VictronConnect
advertisement keys, publishes a JSON state topic, and publishes Home Assistant
MQTT discovery entities.

> Home Assistant also has a native Victron BLE integration. This bridge is useful
> when Bluetooth reception is better on a separate host, when you already use
> MQTT for remote sites, or when Home Assistant does not have direct Bluetooth
> access to the charger.

## Supported data

The bridge uses the maintained [`victron_ble`](https://github.com/keshavdv/victron-ble)
parser library. For SmartSolar / BlueSolar MPPT chargers, Home Assistant
discovery is created for the values exposed by the Victron Instant Readout
payload, including:

- battery voltage
- battery charging current
- charge state
- charger error
- yield today
- solar power
- external device load
- BLE RSSI

Other Victron Instant Readout devices supported by `victron_ble` can also be
configured; their decoded payload fields are published dynamically.

## Requirements

- Python 3.11+
- Linux with BlueZ Bluetooth support
- A Victron device with **Instant Readout via Bluetooth** enabled
- The per-device Victron advertisement key
- An MQTT broker configured in Home Assistant, such as the Mosquitto add-on

On Debian or Raspberry Pi OS, install the Bluetooth system packages first:

```bash
sudo apt update
sudo apt install -y bluetooth bluez python3-venv
```

## Get the Victron advertisement key

1. Open the VictronConnect app.
2. Connect to the SmartSolar MPPT charger.
3. Open **Settings**.
4. Open **Product info**.
5. Enable **Instant Readout via Bluetooth**.
6. Select **Show** next to Instant Readout details.
7. Copy the MAC address and advertisement key.

If a phone or laptop is actively connected to the charger in VictronConnect, BLE
advertisements can stop temporarily. Disconnect VictronConnect while running the
bridge.

## Install

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install .
```

## Configure

Copy the example file:

```bash
cp config.example.yaml config.yaml
```

Edit `config.yaml`:

```yaml
mqtt:
  host: homeassistant.local
  port: 1883
  username: mqtt-user
  password: mqtt-password
  base_topic: victron_ble

devices:
  - name: SmartSolar MPPT
    address: AA:BB:CC:DD:EE:FF
    advertisement_key: 00112233445566778899aabbccddeeff
```

You can also keep secrets out of the file:

```bash
export MQTT_USERNAME=mqtt-user
export MQTT_PASSWORD=mqtt-password
export VICTRON_SMARTSOLAR_KEY=00112233445566778899aabbccddeeff
victron-ble-receiver --config config.yaml
```

## Run

```bash
victron-ble-receiver --config config.yaml
```

With the default config, the bridge publishes:

- bridge availability: `victron_ble/bridge/status`
- device state: `victron_ble/<device_slug>/state`
- Home Assistant discovery: `homeassistant/<component>/<object_id>/config`

Example state payload:

```json
{
  "address": "aa:bb:cc:dd:ee:ff",
  "last_seen": "2026-06-12T19:23:00+00:00",
  "name": "SmartSolar MPPT",
  "payload": {
    "battery_charging_current": 2.1,
    "battery_voltage": 13.42,
    "charge_state": "bulk",
    "charger_error": "no_error",
    "external_device_load": 0.0,
    "solar_power": 42,
    "yield_today": 180
  },
  "rssi": -61
}
```

Home Assistant should create the MQTT entities automatically when MQTT discovery
is enabled. Look under **Settings -> Devices & services -> MQTT**.

## Run as a systemd service

Create `/etc/systemd/system/victron-ble-receiver.service`:

```ini
[Unit]
Description=Victron BLE to MQTT receiver
After=bluetooth.target network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/victron-ble-receiver
EnvironmentFile=-/opt/victron-ble-receiver/.env
ExecStart=/opt/victron-ble-receiver/.venv/bin/victron-ble-receiver --config /opt/victron-ble-receiver/config.yaml
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Then enable it:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now victron-ble-receiver
journalctl -u victron-ble-receiver -f
```

## Troubleshooting

- Confirm Bluetooth is working: `bluetoothctl show`.
- Confirm the charger has Instant Readout enabled in VictronConnect.
- Disconnect VictronConnect while testing the bridge.
- Make sure the configured address matches the address shown by VictronConnect.
- Use `--log-level DEBUG` to see ignored unconfigured Victron advertisements.
- Subscribe to MQTT for raw output:

  ```bash
  mosquitto_sub -h homeassistant.local -t 'victron_ble/#' -t 'homeassistant/#' -v
  ```
