"""Advertise this helmet and receive timestamped RSSI from other helmet nodes."""
from contextlib import asynccontextmanager
from time import monotonic

DEFAULT_SERVICE = '5530628e-25a8-4a0f-94e5-448a4af7c9d1'


class PeerReadings:
    def __init__(self, epoch, service):
        self.epoch = epoch
        self.service = service.lower()
        self.pending = []

    def receive(self, device, advertisement):
        if self.service not in [uuid.lower() for uuid in advertisement.service_uuids]:
            return
        # 127 is the Bluetooth "RSSI unavailable" value.
        if advertisement.rssi is None or advertisement.rssi == 127:
            return
        self.pending.append(dict(t=monotonic() - self.epoch, peer=device.address,
                                 rssi_dbm=advertisement.rssi))

    def drain(self):
        batch, self.pending = self.pending, []
        return batch


@asynccontextmanager
async def peer_radio(settings, epoch):
    from bleak import BleakScanner
    from dbus_fast import BusType, PropertyAccess
    from dbus_fast.aio import MessageBus
    from dbus_fast.service import ServiceInterface, dbus_property, method

    service = settings.get('service_uuid', DEFAULT_SERVICE).lower()
    adapter = settings.get('adapter', 'hci0')
    readings = PeerReadings(epoch, service)

    class Advertisement(ServiceInterface):
        @dbus_property(access=PropertyAccess.READ)
        def Type(self) -> 's':
            return 'peripheral'

        @dbus_property(access=PropertyAccess.READ)
        def ServiceUUIDs(self) -> 'as':
            return [service]

        @method()
        def Release(self):
            pass

    bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
    try:
        adapter_path = f'/org/bluez/{adapter}'
        info = await bus.introspect('org.bluez', adapter_path)
        proxy = bus.get_proxy_object('org.bluez', adapter_path, info)
        manager = proxy.get_interface('org.bluez.LEAdvertisingManager1')
        path = '/org/fppdr/advertisement'
        bus.export(path, Advertisement('org.bluez.LEAdvertisement1'))
        await manager.call_register_advertisement(path, {})
        try:
            async with BleakScanner(readings.receive, service_uuids=[service],
                                    bluez={'adapter': adapter, 'filters': {'DuplicateData': True}}):
                yield readings
        finally:
            await manager.call_unregister_advertisement(path)
    finally:
        bus.disconnect()
