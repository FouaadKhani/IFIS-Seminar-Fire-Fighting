"""Track a live device and optionally record a replayable sensor log."""
import asyncio
import csv
from contextlib import AsyncExitStack, aclosing
from dataclasses import astuple, fields
import json
from pathlib import Path
import socket
from time import monotonic

from shared.config import load, parser
from shared.floorplan import FloorPlan
from shared.pdr import Sample
from online.peer_radio import peer_radio
from online.sensors import PiSensors
from shared.tracking import Tracker


async def live_frames(config, tracker, log_path=None):
    """Yield every measured sample and its estimate; own hardware for this session."""
    settings = config['live']
    destination = settings['udp']
    async with AsyncExitStack() as resources:
        device = resources.enter_context(PiSensors(settings))
        epoch = monotonic()
        peers = await resources.enter_async_context(peer_radio(settings.get('ble', {}), epoch))
        udp = (resources.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
               if destination else None)
        writer = None
        if log_path:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log = resources.enter_context(log_path.open('x', newline='', buffering=1))
            writer = csv.writer(log)
            writer.writerow([field.name for field in fields(Sample)] + ['rssi'])
        period = 1 / settings['sample_hz']
        deadline = monotonic()
        previous = None
        while True:
            sample = device.read(epoch)
            readings = peers.drain()
            if writer:
                writer.writerow((*astuple(sample), json.dumps(readings, separators=(',', ':'))))
            step, estimate = tracker.update(sample)
            if udp and (readings or step or estimate.floor != previous):
                message = json.dumps({'t': sample.t, **estimate.as_dict(), 'rssi': readings})
                udp.sendto(message.encode(), tuple(destination))
                previous = estimate.floor
            yield sample, step, estimate, readings
            deadline += period
            now = monotonic()
            if deadline <= now:
                deadline = now + period
            await asyncio.sleep(max(0, deadline - monotonic()))


async def main():
    cli = parser(__doc__)
    cli.add_argument('--log', type=Path)
    args = cli.parse_args()
    config = load(args.config)
    tracker = Tracker(FloorPlan(config), config)
    previous = None
    async with aclosing(live_frames(config, tracker, args.log)) as frames:
        async for sample, step, estimate, readings in frames:
            if readings or step or estimate.floor != previous:
                print(json.dumps({'t': sample.t, **estimate.as_dict(), 'rssi': readings}), flush=True)
                previous = estimate.floor


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
