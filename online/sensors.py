"""I²C adapter for the MPU6050."""
from contextlib import ExitStack
from math import radians
from struct import unpack
from time import monotonic

from shared.pdr import Sample


class PiSensors:
    def __init__(self, settings):
        self.settings = settings
        self.resources = ExitStack()

    def __enter__(self):
        from smbus2 import SMBus

        bus = self.settings['i2c_bus']
        self.address = self.settings['mpu6050_address']
        with ExitStack() as setup:
            self.imu = setup.enter_context(SMBus(bus))
            # Wake up and select ±2 g and ±250 degrees/s.
            for register, value in ((0x6B, 0), (0x1B, 0), (0x1C, 0)):
                self.imu.write_byte_data(self.address, register, value)
            self.resources = setup.pop_all()
        return self

    def __exit__(self, *exc):
        return self.resources.__exit__(*exc)

    def read(self, epoch):
        raw = self.imu.read_i2c_block_data(self.address, 0x3B, 14)
        ax, ay, az, _, gx, gy, gz = unpack('>7h', bytes(raw))
        t = monotonic() - epoch
        accel = tuple(value * 9.80665 / 16384 for value in (ax, ay, az))
        gyro = tuple(radians(value / 131) for value in (gx, gy, gz))
        gx, gy, gz = gyro
        return Sample(t, *accel, gx, gy, gz * self.settings['gyro_z_sign'])
