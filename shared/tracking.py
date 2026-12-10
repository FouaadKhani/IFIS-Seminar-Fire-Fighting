"""Shared live and replay pipeline."""
from time import perf_counter_ns

from shared.particle_filter import ParticleFilter
from shared.pdr import PDR


class Tracker:
    # Timing is collected only during replay.
    def __init__(self, plan, config, measure=False):
        self.pdr = PDR(config)
        self.filter = ParticleFilter(plan, config)
        self.step_times_ms = []
        self.measure = measure

    def update(self, sample):
        step = self.pdr.update(sample)
        if step is not None:
            start = perf_counter_ns()
            self.filter.update(step)
            if self.measure:
                self.step_times_ms.append((perf_counter_ns() - start) / 1e6)
        return step, self.filter.estimate()
