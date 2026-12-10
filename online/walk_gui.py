"""Show the estimated walk on the calibrated floor plan."""
import asyncio
from contextlib import aclosing, suppress
import csv
from dataclasses import fields
import json
from math import cos, degrees, hypot, sin
from pathlib import Path
from time import monotonic
import tkinter as tk

from PIL import Image, ImageTk

from shared.config import load, parser
from shared.floorplan import FloorPlan
from shared.pdr import Sample
from online.run_live import live_frames
from shared.tracking import Tracker


async def recorded_frames(path, tracker):
    start = monotonic()
    first_t = None
    with path.open(newline='') as source:
        rows = csv.DictReader(source)
        for row in rows:
            sample = Sample(*(float(row[f.name]) for f in fields(Sample)))
            if first_t is None:
                first_t = sample.t
            await asyncio.sleep(max(0, start + sample.t - first_t - monotonic()))
            step, estimate = tracker.update(sample)
            yield sample, step, estimate, json.loads(row.get('rssi') or '[]')
    if first_t is None:
        raise ValueError('Recording contains no samples')


class WalkView:
    def __init__(self, root, plan, tracker, source):
        self.tracker = tracker
        estimate = tracker.filter.estimate()
        self.layer = plan.layers[estimate.floor]
        self.image = Image.fromarray(self.layer.rgb)
        self.points = [(estimate.x, estimate.y)]
        self.steps = 0
        self.distance = self.elapsed = 0.0
        self.heading = estimate.heading_rad
        self.radio = 'Awaiting peer'
        self.photo = None
        self.scaled_size = None
        self.visible_points = 0
        self.dirty = True
        self.closed = False
        root.title('Walking tracker')
        root.geometry('960x640')
        root.minsize(640, 440)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.configure(bg='#f0f4f3')
        header = tk.Frame(root, bg='#18352f', padx=22, pady=14)
        header.pack(fill='x')
        tk.Label(header, text='Walking tracker', font=('TkDefaultFont', 18, 'bold'),
                 fg='white', bg='#18352f').pack(side='left')
        self.status = tk.StringVar(value=source)
        tk.Label(header, textvariable=self.status, fg='white', bg='#18352f',
                 wraplength=410, justify='right').pack(side='right')
        body = tk.Frame(root, bg='#f0f4f3', padx=14, pady=14)
        body.pack(fill='both', expand=True)
        sidebar = tk.Frame(body, bg='white', padx=18, pady=12)
        sidebar.pack(side='right', fill='y', padx=(12, 0))
        self.values = {}
        for name in ('Steps', 'Map direction', 'Path length', 'Position (x, y)', 'Elapsed', 'Latest peer RSSI'):
            tk.Label(sidebar, text=name, bg='white', fg='#435c55').pack(anchor='w')
            value = tk.StringVar()
            tk.Label(sidebar, textvariable=value, bg='white', fg='#173930', justify='left',
                     font=('TkDefaultFont', 13, 'bold')).pack(anchor='w', pady=(1, 12))
            self.values[name] = value
        panel = tk.Frame(body, bg='white')
        panel.pack(fill='both', expand=True)
        tk.Label(panel, text=f'Floor {estimate.floor}     •     Estimated path',
                 anchor='w', bg='white', padx=12, pady=8).pack(fill='x')
        self.canvas = tk.Canvas(panel, bg='#e1e8e5', highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', self.resize)

    def close(self):
        self.closed = True

    def resize(self, event):
        self.scaled_size = None
        self.dirty = True

    def accept(self, sample, step, estimate, readings):
        self.elapsed = sample.t
        # Carry the map-corrected step heading forward with subsequent gyro turns.
        self.heading = estimate.heading_rad + self.tracker.pdr.heading - self.tracker.filter.last_heading
        if step:
            self.steps += 1
            x, y = self.points[-1]
            self.distance += hypot(estimate.x - x, estimate.y - y)
            self.points.append((estimate.x, estimate.y))
        if readings:
            latest = readings[-1]
            self.radio = f"{latest['rssi_dbm']} dBm\n{latest['peer']}"
        self.dirty = True

    def draw(self):
        if not self.dirty:
            return
        self.dirty = False
        c = self.canvas
        width, height = c.winfo_width(), c.winfo_height()
        zoom = min(width / self.image.width, height / self.image.height)
        size = tuple(max(1, round(n * zoom)) for n in self.image.size)
        left, bottom = (width-size[0])/2, (height+size[1])/2
        if self.scaled_size != size:
            c.delete('all')
            self.photo = ImageTk.PhotoImage(self.image.resize(size, Image.Resampling.NEAREST))
            c.create_image(left, bottom, anchor='sw', image=self.photo)
            self.visible_points = 0
            self.scaled_size = size

        def screen(point):
            px, py = self.layer.pixels(point)
            return left + px * size[0]/self.image.width, bottom - py * size[1]/self.image.height

        if self.visible_points == 0:
            x, y = screen(self.points[0])
            c.create_rectangle(x-5, y-5, x+5, y+5, fill='white', outline='#244346', width=2)
        for i in range(max(1, self.visible_points), len(self.points)):
            segment = (*screen(self.points[i-1]), *screen(self.points[i]))
            c.create_line(*segment, fill='#193247', width=6)
            c.create_line(*segment, fill='#37cdf5', width=3)
        self.visible_points = len(self.points)
        x, y = screen(self.points[-1])
        dx, dy = cos(self.heading), -sin(self.heading)
        c.delete('walker')
        c.create_polygon(x+14*dx, y+14*dy, x-8*dx-7*dy, y-8*dy+7*dx,
                         x-8*dx+7*dy, y-8*dy-7*dx, fill='#ffb34c',
                         outline='#192e37', width=2, tags='walker')
        angle = degrees(self.heading) % 360
        direction = ('Right', 'Up-right', 'Up', 'Up-left', 'Left', 'Down-left', 'Down', 'Down-right')
        px, py = self.points[-1]
        for name, value in zip(self.values, (str(self.steps), f'{direction[int((angle+22.5)//45)%8]} · {round(angle)%360}°',
                f'{self.distance:.2f} m', f'{px:.2f}, {py:.2f} m',
                f'{int(self.elapsed)//60}:{int(self.elapsed)%60:02}', self.radio)):
            self.values[name].set(value)


async def main():
    cli = parser(__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument('--replay', type=Path, help='Play a recorded sensor CSV')
    group.add_argument('--log', type=Path, help='Record this live walk to a new CSV')
    args = cli.parse_args()
    config = load(args.config)
    plan = FloorPlan(config)
    tracker = Tracker(plan, config)
    root = tk.Tk()
    source = f'Replay · {args.replay.name}' if args.replay else 'Live · MPU6050'
    view = WalkView(root, plan, tracker, 'Opening recording…' if args.replay else 'Connecting to sensors…')

    async def collect():
        frames = (recorded_frames(args.replay, tracker) if args.replay
                  else live_frames(config, tracker, args.log))
        try:
            async with aclosing(frames):
                async for frame in frames:
                    view.status.set(source)
                    view.accept(*frame)
            view.status.set(f'Finished · {args.replay.name}')
        except Exception as error:
            view.status.set(f'Stopped · {error}')

    task = asyncio.create_task(collect())
    try:
        while not view.closed:
            root.update()
            view.draw()
            await asyncio.sleep(0.05)
    finally:
        task.cancel()
        try:
            with suppress(asyncio.CancelledError):
                await task
        finally:
            root.destroy()


if __name__ == '__main__':
    asyncio.run(main())
