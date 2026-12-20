import time, numpy as np
from smbus2 import SMBus
from ahrs.filters import EKF
from ahrs import Quaternion

class IMU:
    """MPU6050 driver with gyroscope calibration and EKF orientation.

    Importing this file has no side effects: the bus is only opened when an IMU is created.
    Pass your own `bus` (any object with write_byte_data / read_i2c_block_data) to test without hardware.
    """
    ADDR = 0x68                                     # I2C address of the MPU6050

    def __init__(self, Hz=100, bus=None):
        self.Hz     = Hz                            # Sampling frequency in Hz
        self.dt     = 1.0 / Hz                      # Time step for the filter
        self.bus    = bus or SMBus(1)               # I2C bus object
        self.ekf    = EKF(frequency=Hz)             # Extended Kalman Filter for the orientation
        self.bias   = np.zeros(3)                   # Gyroscope bias (rad/s)

    def start(self):
        self.bus.write_byte_data(self.ADDR, 0x6B, 0)    # Wake up the MPU6050
        self.calibrate_gyroscope()
        return self

    def read(self):
        # Read accelerometer (g) and gyroscope (rad/s) data, without bias correction
        accel = np.frombuffer(bytes(self.bus.read_i2c_block_data(self.ADDR, 0x3B, 6)), '>i2') / 16384.0
        gyro  = np.radians(np.frombuffer(bytes(self.bus.read_i2c_block_data(self.ADDR, 0x43, 6)), '>i2') / 131.0)
        return accel, gyro

    def calibrate_gyroscope(self):
        # Averages 500 samples while the sensor is stationary. Restarts if the sensor moves during calibration.
        print("Calibrating gyroscope - keep the sensor still...")
        time.sleep(1)                                                               # Let the sensor settle
        samples = []                                                                # List of gyroscope samples
        while len(samples) < 500:                                                   # 5 seconds of samples at 100 Hz
            samples.append(self.read()[1])                                          # Read the gyroscope data and store it
            time.sleep(self.dt)                                                     # Wait for the next time step
            if len(samples) > 20 and np.std(samples, axis=0).max() > np.radians(1): # Noise above 1 deg/s means it moved (checked after 20 samples)
                print("Warning: sensor moved during calibration, bias may be inaccurate. Restarting calibration...")
                samples = []                                                        # Throw away the samples and start again
        print("Calibration done.")
        self.bias = np.mean(samples, axis=0)

    def stream(self):
        # Generator yielding (t, accel, q) at a fixed rate: time in s since the first sample, accel in g, orientation quaternion (wxyz).
        q   = Quaternion()                                                          # Orientation estimate
        t0  = time.perf_counter()
        nxt = t0 + self.dt                                                          # Next time step
        while True:
            delay = nxt - time.perf_counter()
            if delay > 0:
                time.sleep(delay)                                                   # Don't spin the CPU while waiting
            nxt += self.dt
            accel, gyro = self.read()
            q = self.ekf.update(q, gyr=gyro - self.bias, acc=accel)                 # Remove the gyro bias, update the orientation
            yield time.perf_counter() - t0, accel, q
