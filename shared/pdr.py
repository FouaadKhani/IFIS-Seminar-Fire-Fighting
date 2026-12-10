"""Step detection and bias-corrected gyro integration."""
from collections import deque
from dataclasses import dataclass
from math import exp, radians

import numpy as np


@dataclass(frozen=True)
class Sample:
    t: float
    ax: float
    ay: float
    az: float
    gx: float
    gy: float
    gz: float


@dataclass(frozen=True)
class Step:
    t: float
    heading: float
    length: float


class PDR:
    def __init__(self, config):
        self.settings = config['pdr']
        self.heading = radians(config['start']['heading_deg'])
        self.history = deque()
        self.bias = np.zeros(3)
        self.gravity_vector = None
        self.last_t = None
        self.last_step = -np.inf
        self.filtered = self.settings['gravity']
        self.previous = None
        self.rising = False

    def update(self, sample):
        cfg = self.settings
        dt = 0 if self.last_t is None else sample.t - self.last_t
        if self.last_t is not None and dt <= 0:
            raise ValueError('Sensor timestamps must strictly increase')
        self.last_t = sample.t
        acceleration = np.array([sample.ax, sample.ay, sample.az])
        magnitude = np.linalg.norm(acceleration)
        gyro = np.array([sample.gx, sample.gy, sample.gz])
        self.history.append((sample.t, magnitude, *gyro))
        window = cfg['stationary_window_s']
        # At rest the accelerometer reads up in the sensor frame. Smoothing
        # suppresses the acceleration peaks that we use separately for steps.
        if magnitude > 0:
            if self.gravity_vector is None:
                self.gravity_vector = acceleration.copy()
            else:
                tau = cfg.get('tilt_lowpass_s', window)
                self.gravity_vector += (1 - exp(-dt / tau)) * (acceleration - self.gravity_vector)
        while len(self.history) > 1 and self.history[1][0] <= sample.t - window:
            self.history.popleft()
        stationary = False
        if sample.t - self.history[0][0] >= window:
            data = np.asarray(self.history)
            variance = data[:, 1:].var(axis=0)
            mean_gyro = data[:, 2:].mean(axis=0)
            stationary = (variance[0] < cfg['stationary_accel_var']
                          and variance[1:].max() < cfg['stationary_gyro_var']
                          and np.linalg.norm(mean_gyro) < cfg['stationary_gyro_max'])
            if stationary:
                self.bias += (1 - exp(-dt / cfg['bias_time_s'])) * (mean_gyro - self.bias)
        if not stationary and self.gravity_vector is not None:
            norm = np.linalg.norm(self.gravity_vector)
            if norm > 0:
                up = self.gravity_vector / norm
                self.heading += float(np.dot(gyro - self.bias, up)) * dt
        self.filtered += (1 - exp(-dt / cfg['accel_lowpass_s'])) * (magnitude - self.filtered)
        peak = self.previous
        rising = peak is not None and self.filtered > peak[1]
        step = None
        if (peak is not None and self.rising and not rising and not stationary
                and peak[1] > cfg['gravity'] + cfg['peak_mps2']
                and peak[0] - self.last_step >= cfg['min_step_s']):
            self.last_step = peak[0]
            step = Step(peak[0], peak[2], cfg['stride_m'])
        self.previous = (sample.t, self.filtered, self.heading)
        self.rising = rising
        return step
