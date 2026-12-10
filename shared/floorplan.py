"""Compile labeled drawings into metric occupancy grids."""
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor
from scipy.ndimage import distance_transform_edt, label

FEATURES = ('wall', 'corridor', 'room', 'door', 'stairs')
COLORS = ((0, 0, 0), (255, 255, 255), (0, 255, 0), (255, 0, 0), (0, 0, 255))
WALL, CORRIDOR, ROOM, DOOR, STAIRS = range(len(FEATURES))


def raster(path):
    path = Path(path)
    if path.suffix.lower() == '.svg':
        import cairosvg
        return Image.open(BytesIO(cairosvg.svg2png(url=str(path))))
    if path.suffix.lower() == '.dxf':
        import cairosvg
        import ezdxf
        from ezdxf.addons.drawing import Frontend, RenderContext, config, layout, svg

        drawing = ezdxf.readfile(path)
        backend = svg.SVGBackend()
        settings = config.Configuration(color_policy=config.ColorPolicy.COLOR)
        Frontend(RenderContext(drawing), backend, config=settings).draw_layout(drawing.modelspace())
        page = layout.Page(0, 0)
        return Image.open(BytesIO(cairosvg.svg2png(
            bytestring=backend.get_string(page).encode())))
    return Image.open(path)


class Layer:
    def __init__(self, settings, tolerance):
        self.scale = float(settings['meters_per_pixel'])
        self.origin = np.asarray(settings['origin'], dtype=float)
        if self.scale <= 0:
            raise ValueError('meters_per_pixel must be positive')
        colors = ([ImageColor.getrgb(settings['colors'][name]) for name in FEATURES]
                  if 'colors' in settings else COLORS)
        image = raster(settings['image']).convert('RGBA')
        background = Image.new('RGBA', image.size, (*colors[WALL], 255))
        self.rgb = np.asarray(Image.alpha_composite(background, image).convert('RGB'))
        pixels = self.rgb[::-1].astype(np.int16)
        best = np.full(pixels.shape[:2], 256)
        self.grid = np.zeros(pixels.shape[:2], dtype=np.uint8)
        for code, color in enumerate(colors):
            delta = np.max(np.abs(pixels - color), axis=-1)
            match = (delta < best) & (delta <= tolerance)
            best[match] = delta[match]
            self.grid[match] = code
        self.masks = {name: self.grid == code for code, name in enumerate(FEATURES)}
        self.regions, _ = label(~(self.masks['wall'] | self.masks['door']))
        walkable = ~self.masks['wall']
        if not walkable.any():
            raise ValueError(f"No walkable pixels in {settings['image']}")
        self.distance = distance_transform_edt(np.pad(walkable, 1))[1:-1, 1:-1] * self.scale
        self.cells = {code: np.argwhere(self.grid == code)[:, ::-1]
                      for code in range(1, len(FEATURES))}

    def pixels(self, xy):
        return (np.asarray(xy) - self.origin) / self.scale

    def lookup(self, cells):
        x, y = np.moveaxis(np.asarray(cells), -1, 0)
        rows, cols = self.grid.shape
        valid = (x >= 0) & (x < cols) & (y >= 0) & (y < rows)
        return np.where(valid, self.grid[y.clip(0, rows - 1), x.clip(0, cols - 1)], WALL)

    def codes(self, xy):
        return self.lookup(np.floor(self.pixels(xy)).astype(int))

    def crosses(self, starts, ends):
        # Traverse each raster cell intersected by the continuous segment.
        start, end = self.pixels(starts), self.pixels(ends)
        cell = np.floor(start).astype(int)
        goal = np.floor(end).astype(int)
        direction = np.sign(end - start).astype(int)
        delta = np.abs(end - start)
        increment = np.divide(1, delta, out=np.full_like(delta, np.inf), where=delta > 0)
        gap = np.where(direction > 0, cell + 1 - start, start - cell)
        crossing = np.divide(gap, delta, out=np.full_like(delta, np.inf), where=delta > 0)
        hit = self.lookup(cell) == WALL
        active = ~hit & np.any(cell != goal, axis=1)
        while active.any():
            times = np.where(cell != goal, crossing, np.inf)
            advance = active[:, None] & (times == times.min(axis=1, keepdims=True))
            cell += np.where(advance, direction, 0)
            crossing += np.where(advance, increment, 0)
            hit |= active & (self.lookup(cell) == WALL)
            active = ~hit & np.any(cell != goal, axis=1)
        return hit

    def nearest(self, xy, code, previous=None):
        cells = self.cells[code]
        centers = self.origin + (cells + 0.5) * self.scale
        if len(centers):
            order = np.argsort(np.sum((centers - xy) ** 2, axis=1))
            if previous is None:
                return centers[order[0]]
            for offset in range(0, len(order), 64):
                candidates = centers[order[offset:offset + 64]]
                starts = np.broadcast_to(previous, candidates.shape)
                reachable = candidates[~self.crosses(starts, candidates)]
                if len(reachable):
                    return reachable[0]
        return previous


class FloorPlan:
    def __init__(self, config):
        self.layers = {int(key): Layer(value, config['color_tolerance'])
                       for key, value in config['floors'].items()}

    def feature(self, x, y, floor):
        return FEATURES[self.layers[floor].codes([x, y])]

    def is_wall_crossing(self, p0, p1, floor):
        return bool(self.layers[floor].crosses([p0], [p1])[0])

    def wall_distance(self, x, y, floor):
        layer = self.layers[floor]
        col, row = np.floor(layer.pixels([x, y])).astype(int)
        return float(layer.distance[row, col]) if layer.lookup([col, row]) != WALL else 0.0


if __name__ == '__main__':
    from shared.config import load, parser

    args = parser(__doc__).parse_args()
    for floor, layer in FloorPlan(load(args.config)).layers.items():
        print(floor, {name: int(mask.sum()) for name, mask in layer.masks.items()})
