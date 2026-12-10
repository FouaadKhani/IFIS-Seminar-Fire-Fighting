"""Replay a sensor CSV and compare map-based tracking with raw PDR."""
import csv
import json
from dataclasses import fields
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from shared.config import load, parser
from shared.floorplan import FloorPlan
from shared.pdr import Sample
from shared.tracking import Tracker


def replay(log, plan, config):
    tracker = Tracker(plan, config, measure=True)
    start = config['start']
    raw = np.array([start['x'], start['y']], dtype=float)
    estimates, baseline, truth, headings, transitions = [], [], [], [], []
    count = 0
    rssi_count = 0
    peers = set()
    previous = start['floor']
    with open(log, newline='') as source:
        rows = csv.DictReader(source)
        has_truth = {'x', 'y', 'floor'} <= set(rows.fieldnames or [])
        for row in rows:
            sample = Sample(*(float(row[field.name]) for field in fields(Sample)))
            for reading in json.loads(row.get('rssi') or '[]'):
                rssi_count += 1
                peers.add(reading['peer'])
            step, estimate = tracker.update(sample)
            if step:
                count += 1
                raw += step.length * np.array([np.cos(step.heading), np.sin(step.heading)])
            if estimate.floor != previous:
                transitions.append((sample.t, previous, estimate.floor))
                previous = estimate.floor
            estimates.append((estimate.x, estimate.y, estimate.floor))
            baseline.append(raw.copy())
            if has_truth:
                truth.append(tuple(float(row[key]) for key in ('x', 'y', 'floor')))
            if row.get('heading_rad'):
                headings.append((tracker.pdr.heading, float(row['heading_rad'])))
    if not estimates:
        raise ValueError('Sensor log contains no samples')
    print(f'Detected steps: {count}' + (f", ground truth: {row['step_count']}"
                                       if row.get('step_count') else ''))
    print(f'{rssi_count} RSSI readings from {len(peers)} peers')
    if headings:
        estimated, expected = headings[-1]
        error = np.rad2deg((estimated - expected + np.pi) % (2 * np.pi) - np.pi)
        print(f'Final gyro heading error: {error:+.2f} degrees')
    print(f'Floor transitions (time, from, to): {transitions}')
    if tracker.step_times_ms:
        times = np.asarray(tracker.step_times_ms)
        print(f'Filter update ({tracker.filter.n} particles): mean {times.mean():.2f} ms, '
              f'p95 {np.percentile(times, 95):.2f} ms, max {times.max():.2f} ms')
    estimates, baseline, truth = map(np.asarray, (estimates, baseline, truth))
    if len(truth):
        for name, xy in (('PDR', baseline), ('FP-PDR', estimates[:, :2])):
            error = np.linalg.norm(xy - truth[:, :2], axis=1)
            print(f'{name} horizontal error: mean {error.mean():.2f} m, '
                  f'p95 {np.percentile(error, 95):.2f} m')
        print(f'Floor agreement: {np.mean(estimates[:, 2] == truth[:, 2]):.1%}')
    return estimates, baseline, truth


def plot(plan, estimates, baseline, truth, output):
    figure, axes = plt.subplots(len(plan.layers), 1, figsize=(9, 4 * len(plan.layers)),
                               squeeze=False, layout='constrained')
    for axis, (floor, layer) in zip(axes[:, 0], sorted(plan.layers.items())):
        x, y = layer.origin
        rows, cols = layer.grid.shape
        axis.imshow(layer.rgb, extent=(x, x + cols * layer.scale, y, y + rows * layer.scale))
        axis.set(title=f'Floor {floor}', xlabel='x (m)', ylabel='y (m)')
        on_floor = estimates[:, 2] == floor
        for xy, mask, label, style in (
                (estimates, on_floor, 'FP-PDR', '-'),
                (baseline, truth[:, 2] == floor if len(truth) else on_floor, 'PDR', '--')):
            axis.plot(*np.where(mask[:, None], xy[:, :2], np.nan).T, style, label=label)
        if len(truth):
            axis.plot(*np.where((truth[:, 2] == floor)[:, None], truth[:, :2], np.nan).T,
                      ':', label='Ground truth')
        axis.legend()
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=150)
    plt.close(figure)


def main():
    cli = parser(__doc__)
    cli.add_argument('log', nargs='?', default='build/live.csv')
    cli.add_argument('--plot', type=Path, default=Path('build/trajectory.png'))
    args = cli.parse_args()
    config = load(args.config)
    plan = FloorPlan(config)
    plot(plan, *replay(args.log, plan, config), args.plot)
    print(f'Trajectory plot: {args.plot}')


if __name__ == '__main__':
    main()
