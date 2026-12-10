"""Floor-plan constrained particle filtering."""
from dataclasses import asdict, dataclass
from math import radians

import numpy as np

from shared.floorplan import FEATURES, STAIRS, WALL


@dataclass(frozen=True)
class Estimate:
    x: float
    y: float
    floor: int
    heading_rad: float

    def as_dict(self):
        return asdict(self)


def systematic_resample(weights, rng):
    positions = (np.arange(len(weights)) + rng.random()) / len(weights)
    cdf = np.cumsum(weights)
    cdf[-1] = 1.0
    return np.searchsorted(cdf, positions, side='right')


class ParticleFilter:
    def __init__(self, plan, config):
        self.plan = plan
        self.cfg = config['filter']
        self.rng = np.random.default_rng(config['seed'])
        start = config['start']
        center = np.array([start['x'], start['y']])
        self.n = self.cfg['particles']
        self.floor = start['floor']
        self.heading = radians(start['heading_deg'])
        self.last_heading = self.heading
        self.xy = center + self.rng.normal(0, self.cfg['position_init_m'], (self.n, 2))
        layer = plan.layers[self.floor]
        if layer.codes(center) == WALL:
            raise ValueError('Start pose must be on a walkable pixel')
        self.xy[layer.crosses(np.broadcast_to(center, self.xy.shape), self.xy)] = center
        self.headings = self.heading + self.rng.normal(
            0, radians(self.cfg['heading_init_deg']), self.n)
        self.strides = np.full(self.n, config['pdr']['stride_m'])
        self.weights = np.full(self.n, 1 / self.n)
        self.prior = np.array([0] + [self.cfg['priors'][name] for name in FEATURES[1:]])
        self.position = center

    def update(self, step):
        self.headings += step.heading - self.last_heading
        self.last_heading = step.heading
        self.headings += self.rng.normal(0, radians(self.cfg['heading_noise_deg']), self.n)
        strides = np.maximum(self.cfg['min_stride_m'],
                             step.length + self.rng.normal(0, self.cfg['stride_noise_m'], self.n))
        direction = np.column_stack((np.cos(self.headings), np.sin(self.headings)))
        proposed = self.xy + strides[:, None] * direction
        layer = self.plan.layers[self.floor]
        weights = self.weights * self.prior[layer.codes(proposed)]
        weights[layer.crosses(self.xy, proposed)] = 0
        total = weights.sum()
        if total > 0:
            survives = weights > 0
            self.xy[survives] = proposed[survives]
            self.strides[survives] = strides[survives]
            self.weights = weights / total
        self._estimate()
        if 1 / np.dot(self.weights, self.weights) < self.cfg['resample_fraction'] * self.n:
            self._resample()
        return self.estimate()

    def _resample(self):
        chosen = systematic_resample(self.weights, self.rng)
        self.xy = self.xy[chosen]
        self.headings = self.headings[chosen]
        self.strides = self.strides[chosen]
        self.weights.fill(1 / self.n)

    def switch_floor(self, target):
        if abs(target - self.floor) != 1 or target not in self.plan.layers:
            return False
        source, destination = (self.plan.layers[f] for f in (self.floor, target))
        consistent = (source.codes(self.xy) == STAIRS) & (destination.codes(self.xy) == STAIRS)
        weights = self.weights * consistent
        if weights.sum() == 0:
            return False
        self.weights = weights / weights.sum()
        self._resample()
        self.floor = target
        self.position = self.xy[0].copy()
        self._estimate()
        return True

    def _estimate(self):
        weights = self.weights
        bins = np.floor(self.xy / self.cfg['mode_bin_m']).astype(int)
        unique, index = np.unique(bins, axis=0, return_inverse=True)
        mass = np.bincount(index, weights=weights)
        dominant = np.argmax(mass)
        distances = np.linalg.norm(unique - unique[dominant], axis=1) * self.cfg['mode_bin_m']
        if np.any((mass >= self.cfg['mode_min_mass'])
                  & (distances >= self.cfg['mode_separation_m'])):
            weights = weights * (index == dominant)
        estimate = np.average(self.xy, axis=0, weights=weights)
        layer = self.plan.layers[self.floor]
        if layer.crosses([self.position], [estimate])[0]:
            if layer.codes(estimate) == WALL:
                by_feature = np.bincount(layer.codes(self.xy), weights=weights,
                                         minlength=len(FEATURES))
                estimate = layer.nearest(estimate, np.argmax(by_feature), self.position)
            else:
                estimate = self.position
        self.position = estimate
        self.heading = float(np.arctan2(np.dot(weights, np.sin(self.headings)),
                                       np.dot(weights, np.cos(self.headings))))

    def estimate(self):
        return Estimate(*map(float, self.position), self.floor, self.heading)
