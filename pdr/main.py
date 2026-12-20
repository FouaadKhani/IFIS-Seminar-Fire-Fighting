import numpy as np
import rerun as rr
from imu import IMU
from pdr import PDR

def init():
    # Start the viewer, open and calibrate the sensor, create the PDR. Returns (sensor, pdr).
    #rr.init("pdr")                                                         # Initialize the Rerun SDK without opening a viewer (use with the line below)
    #rr.connect_grpc("rerun+http://192.168.178.67:9876/proxy")              # Send to a viewer running on another PC at this IP
    rr.init("pdr", spawn=True)                                              # Open the viewer on the Pi's own screen
    sensor  = IMU().start()                                                 # Open the bus, wake the sensor, calibrate the gyroscope (keep it still)
    return sensor, PDR(Hz=sensor.Hz)

def main():
    sensor, pdr = init()
    path    = [pdr.pos.copy()]                                              # Trajectory for plotting
    rr.log("pdr/position", rr.Points2D([pdr.pos], radii=0.1))               # Show the start point right away
    for t, accel, q in sensor.stream():                                     # Orientation yaw drifts: the MPU6050 has no magnetometer
        length = pdr.update(q, accel)                                       # Step length if a step was detected, else None
        rr.set_time("t", duration=t)
        for name, angle in zip(("roll", "pitch", "yaw"), np.degrees(q.to_angles())):
            rr.log(f"angles/{name}", rr.Scalars(angle))                     # Orientation in degrees, same plots as the old imu.py demo
        rr.log("pdr/signal", rr.Scalars(pdr.lp2))                          # Filtered vertical acceleration (m/s^2): a step is a peak above pdr.threshold
        if length is None:
            continue
        path.append(pdr.pos.copy())
        rr.log("pdr/path", rr.LineStrips2D([path]))
        rr.log("pdr/position", rr.Points2D([pdr.pos], radii=0.1))
        rr.log("pdr/step_length", rr.Scalars(length))
        print(f"Step {pdr.steps}: length {length:.2f} m, position ({pdr.pos[0]:.2f}, {pdr.pos[1]:.2f}) m")

if __name__ == "__main__":                                                  # Only run when the file is started directly
    main()
