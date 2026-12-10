"""Trace a floor plan and enter known dimensions in meters."""
import tkinter as tk
from math import dist
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

from shared.config import load, parser
from shared.floorplan import FEATURES, raster
from offline.map_drawing import DEFAULT_PALETTE, export


class Editor:
    def __init__(self, root, config):
        self.root, self.config = root, config
        self.source = self.image = self.entry = None
        self.dimensions, self.areas, self.points = [], [], []
        self.palette = DEFAULT_PALETTE.copy()
        self.mode = tk.StringVar(value='Measure')
        self.feature = tk.StringVar(value='room')
        self.heading = tk.StringVar(value=str(config['start']['heading_deg']))
        root.title('FP-PDR · Floor plan editor')
        root.geometry('1040x680')
        panel = ttk.Frame(root, padding=16)
        panel.pack(side='left', fill='y')
        ttk.Button(panel, text='Open plan…', command=self.open_plan).pack(fill='x')
        ttk.Separator(panel).pack(fill='x', pady=12)
        for mode in ('Measure', 'Trace area', 'Place entry'):
            ttk.Radiobutton(panel, text=mode, value=mode, variable=self.mode,
                            command=self.reset_points).pack(anchor='w')
        self.hint = tk.StringVar()
        ttk.Label(panel, textvariable=self.hint, wraplength=190).pack(anchor='w', pady=8)
        self.swatches = {}
        for name in FEATURES:
            row = ttk.Frame(panel)
            row.pack(fill='x', pady=1)
            ttk.Radiobutton(row, text=name.title(), variable=self.feature, value=name,
                            command=self.select_feature).pack(side='left')
            self.swatches[name] = tk.Button(row, width=3, bg=self.palette[name],
                                            command=lambda n=name: self.pick_color(n))
            self.swatches[name].pack(side='right')
        ttk.Button(panel, text='Finish area', command=self.finish).pack(fill='x', pady=(8, 2))
        ttk.Button(panel, text='Undo', command=self.undo).pack(fill='x')
        ttk.Label(panel, text='Entry heading (degrees)').pack(anchor='w', pady=(12, 0))
        ttk.Entry(panel, textvariable=self.heading, width=10).pack(anchor='w')
        ttk.Button(panel, text='Save tracker project…', command=self.save).pack(fill='x', pady=12)
        self.canvas = tk.Canvas(root, background='#28323a', highlightthickness=0)
        self.canvas.pack(side='right', fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda _: self.render())
        self.canvas.bind('<Button-1>', self.click)
        root.bind('<Escape>', lambda _: self.reset_points())
        self.history = []
        self.reset_points()
        layer = config['floors'][config['start']['floor']]
        if 'drawing' in layer:
            drawing = layer['drawing']
            self.load_image(drawing['source'])
            self.areas, self.dimensions = drawing['areas'], drawing['dimensions']
            self.entry = drawing['entry']
            self.history = ([('measure', None)] * len(self.dimensions)
                            + [('area', None)] * len(self.areas) + [('entry', None)])
            self.palette.update(layer['colors'])
            for name, button in self.swatches.items():
                button.configure(bg=self.palette[name])
            self.render()

    def load_image(self, path):
        self.image = raster(path).convert('RGB')
        self.source = Path(path)

    def open_plan(self):
        path = filedialog.askopenfilename(filetypes=[('Floor plans', '*.png *.jpg *.jpeg *.svg *.dxf'),
                                                     ('All files', '*')])
        if not path:
            return
        if self.source and not messagebox.askyesno('Open plan', 'Replace the current drawing?'):
            return
        try:
            self.load_image(path)
        except Exception as exc:
            messagebox.showerror('Open plan', str(exc))
            return
        self.dimensions, self.areas, self.history, self.entry = [], [], [], None
        self.mode.set('Measure')
        self.reset_points()

    def reset_points(self):
        self.points = []
        hints = {'Measure': 'Click both ends of a known length, then enter meters.',
                 'Trace area': 'Click around the boundary, then choose Finish area.',
                 'Place entry': 'Click the starting point inside a traced area.'}
        self.hint.set(hints[self.mode.get()])
        self.render()

    def select_feature(self):
        self.mode.set('Trace area')
        self.reset_points()

    def pick_color(self, name):
        color = colorchooser.askcolor(self.palette[name], title=f'{name.title()} color')[1]
        if color:
            self.palette[name] = color
            self.swatches[name].configure(bg=color)
            self.render()

    def render(self):
        canvas = self.canvas
        canvas.delete('all')
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if self.image is None:
            canvas.create_text(w/2, h/2, text='Open a floor plan to begin', fill='white')
            return
        zoom = min(w / self.image.width, h / self.image.height)
        size = tuple(max(1, round(v * zoom)) for v in self.image.size)
        self.sx, self.sy = size[0] / self.image.width, size[1] / self.image.height
        self.left, self.top = (w-size[0])/2, (h-size[1])/2
        if getattr(self, 'cached', None) != (self.image, size):
            self.preview = ImageTk.PhotoImage(self.image.resize(size, Image.Resampling.LANCZOS))
            self.cached = self.image, size
        canvas.create_image(self.left, self.top, anchor='nw', image=self.preview)

        def screen(point):
            return self.left + point[0]*self.sx, self.top + point[1]*self.sy

        for feature, points in self.areas:
            canvas.create_polygon(*[screen(p) for p in points], fill=self.palette[feature],
                                  stipple='gray50', outline=self.palette[feature])
        for a, b, meters in self.dimensions:
            x, y = screen(a)
            u, v = screen(b)
            canvas.create_line(x, y, u, v, fill='#d65c00', width=3, arrow='both')
            text = canvas.create_text((x+u)/2, (y+v)/2, text=f'{meters:g} m', fill='white')
            bg = canvas.create_rectangle(canvas.bbox(text), fill='#663100', outline='')
            canvas.tag_lower(bg, text)
        if self.entry is not None:
            x, y = screen(self.entry)
            canvas.create_oval(x-5, y-5, x+5, y+5, fill='gold', outline='black')
        coords = [screen(p) for p in self.points]
        if len(coords) > 1:
            canvas.create_line(*coords, fill='#e45700', width=2)
        for x, y in coords:
            canvas.create_oval(x-3, y-3, x+3, y+3, fill='white', outline='black')

    def click(self, event):
        if self.image is None:
            return
        point = ((event.x-self.left)/self.sx, (event.y-self.top)/self.sy)
        if not (0 <= point[0] < self.image.width and 0 <= point[1] < self.image.height):
            return
        mode = self.mode.get()
        if mode == 'Place entry':
            self.history.append(('entry', self.entry))
            self.entry = point
        elif mode == 'Measure' and self.points:
            if dist(self.points[0], point) == 0:
                return
            meters = simpledialog.askfloat('Known distance', 'Distance in meters:', parent=self.root,
                                           minvalue=0.000001)
            if meters is not None:
                self.dimensions.append((self.points[0], point, meters))
                self.history.append(('measure', None))
            self.points = []
        else:
            self.points.append(point)
        self.render()

    def finish(self):
        if self.mode.get() != 'Trace area' or len(self.points) < 3:
            messagebox.showinfo('Trace area', 'Select Trace area and mark at least three corners.')
            return
        self.areas.append((self.feature.get(), self.points))
        self.history.append(('area', None))
        self.reset_points()

    def undo(self):
        if self.points:
            self.points.pop()
        elif self.history:
            kind, previous = self.history.pop()
            if kind == 'entry':
                self.entry = previous
            elif kind == 'area':
                self.areas.pop()
            else:
                self.dimensions.pop()
        self.render()

    def save(self):
        if self.source is None or self.points:
            messagebox.showinfo('Save project', 'Open a plan and finish or cancel the current mark.')
            return
        folder = filedialog.asksaveasfilename(title='Name a new project folder')
        if not folder:
            return
        try:
            path = export(folder, self.config, self.source, self.image.size, self.dimensions,
                          self.areas, self.palette, self.entry, float(self.heading.get()))
        except (ValueError, OSError) as exc:
            messagebox.showerror('Save project', str(exc))
            return
        messagebox.showinfo('Tracker project saved', str(path))


if __name__ == '__main__':
    args = parser(__doc__).parse_args()
    root = tk.Tk()
    Editor(root, load(args.config))
    root.mainloop()
