import numpy as np

G = 9.80665                                     # Gravity (m/s^2)

class PDR:
    """Pedestrian dead reckoning: step detection + step length + heading -> 2D position.

    Feed it one sample at a time with update(). It returns the step length when a step was
    detected in that sample (and moves `pos` along the current heading), otherwise None.
    Position is in metres, x = heading 0 deg, y = heading +90 deg.
    """

    def __init__(self, Hz=100, fc=3.0, threshold=0.8, min_step_time=0.3, K=0.45):
        self.dt         = 1.0 / Hz
        self.alpha      = self.dt / (self.dt + 1.0 / (2 * np.pi * fc))      # Low-pass coefficient (walking is ~1-3 Hz, the rest is noise)
        self.beta       = self.dt / (self.dt + 1.0 / (2 * np.pi * 0.2))     # Slow average used to remove gravity and accelerometer offset
        self.threshold  = threshold                                         # Minimum vertical peak height to count as a step (m/s^2)
        self.min_step   = min_step_time                                     # Minimum time between two steps (s)
        self.K          = K                                                 # Weinberg step length constant, calibrate by walking a known distance
        self.lp1 = self.lp2 = 0.0                                           # Low-pass filter states
        self.mean = None                                                    # Slow average, set from the first sample
        self.prev = [0.0, 0.0]                                              # Last two filtered samples, to find peaks
        self.t = 0.0                                                        # Time (s)
        self.t_step = -np.inf                                               # Time of the last step
        self.a_max, self.a_min = -np.inf, np.inf                            # Vertical acceleration extremes since the last step
        self.pos = np.zeros(2)                                              # Position (m)
        self.steps = 0                                                      # Step count

    def update(self, q, accel):
        self.t += self.dt
        a = (q.to_DCM() @ accel)[2] * G                                     # Vertical acceleration (m/s^2): DCM maps sensor -> world in ahrs, so any sensor orientation works
        if self.mean is None:
            self.mean = a                                                   # Start from the first reading instead of 0, otherwise start-up looks like a step
        self.mean += self.beta * (a - self.mean)                            # Track the slowly changing average (gravity + offset)
        a -= self.mean
        self.lp1 += self.alpha * (a - self.lp1)                             # Two cascaded low-pass filters
        self.lp2 += self.alpha * (self.lp1 - self.lp2)
        self.a_max, self.a_min = max(self.a_max, self.lp2), min(self.a_min, self.lp2)

        step = None
        older, last = self.prev                                             # The two previous filtered samples (oldest first)
        if last > older and last >= self.lp2 and last > self.threshold and self.t - self.t_step > self.min_step:
            step = self.K * (self.a_max - self.a_min) ** 0.25               # Local maximum above threshold = a step. Weinberg model: L = K * (a_max - a_min)^(1/4)
            yaw = q.to_angles()[2]                                          # Heading (rad)
            self.pos += step * np.array([np.cos(yaw), np.sin(yaw)])         # Advance one step along the heading
            self.t_step = self.t
            self.steps += 1
            self.a_max, self.a_min = -np.inf, np.inf
        self.prev = [last, self.lp2]
        return step
