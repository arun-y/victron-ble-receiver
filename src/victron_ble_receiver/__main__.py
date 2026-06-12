from __future__ import annotations

import argparse
import asyncio
import logging
import signal
from pathlib import Path

from .bridge import VictronBleMqttBridge
from .config import load_config


def main() -> None:
    args = _parse_args()
    config = load_config(args.config)
    logging.basicConfig(
        level=getattr(logging, args.log_level or config.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(_run(config))


async def _run(config) -> None:
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    for signum in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(signum, stop_event.set)
        except NotImplementedError:
            signal.signal(signum, lambda *_: stop_event.set())

    bridge = VictronBleMqttBridge(config)
    await bridge.run(stop_event)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Publish Victron Energy Instant Readout BLE data to MQTT."
    )
    parser.add_argument(
        "-c",
        "--config",
        type=Path,
        default=Path("config.yaml"),
        help="Path to YAML configuration file. Defaults to config.yaml.",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        help="Override the configured log level.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    main()

