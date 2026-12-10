"""Metric calibration and tracker export for a traced floor plan."""
from copy import deepcopy
from math import dist, floor, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageColor, ImageDraw
import yaml

from shared.floorplan import COLORS, FEATURES

DEFAULT_PALETTE = dict(zip(FEATURES, ('#%02x%02x%02x' % color for color in COLORS)))


def calibrated_scale(dimensions):
    """Fit one uniform scale to all marked distances by least squares."""
    if not dimensions:
        raise ValueError('Mark a known distance first.')
    numerator = denominator = 0
    for a, b, meters in dimensions:
        length = dist(a, b)
        if length <= 0 or meters <= 0 or not isfinite(meters):
            raise ValueError('Use two distinct points and a positive distance.')
        numerator += length * meters
        denominator += length ** 2
    return numerator / denominator


def export(directory, config, source, size, dimensions, areas, palette, entry, heading):
    directory = Path(directory).absolute()
    scale = calibrated_scale(dimensions)
    colors = {feature: ImageColor.getrgb(palette[feature]) for feature in FEATURES}
    if len(set(colors.values())) != len(FEATURES):
        raise ValueError('Choose a different color for each feature.')
    if not isfinite(heading):
        raise ValueError('Enter a finite starting heading.')
    labels = Image.new('RGB', size, colors['wall'])
    draw = ImageDraw.Draw(labels)
    for feature, points in areas:
        draw.polygon([tuple(p) for p in points], fill=colors[feature])
    if entry is None:
        raise ValueError('Mark the entry point on a walkable area.')
    col, row = map(floor, entry)
    if not (0 <= col < size[0] and 0 <= row < size[1]) or labels.getpixel((col, row)) == colors['wall']:
        raise ValueError('Place the entry inside a colored walkable area.')

    result = deepcopy(config)
    for layer in result['floors'].values():
        layer['image'] = str(Path(layer['image']).resolve())
    start = result['start']
    layer = result['floors'][start['floor']]
    ox, oy = layer['origin']
    start.update(x=ox + (col + .5) * scale, y=oy + (size[1] - row - .5) * scale,
                 heading_deg=heading)
    layer.update(image='labels.png', meters_per_pixel=scale, colors=palette,
                 drawing=dict(source=str(Path(source).resolve()), dimensions=dimensions,
                              areas=areas, entry=entry))
    if directory.exists():
        raise ValueError('Choose a new project folder name.')
    with TemporaryDirectory(dir=directory.parent) as tmp:
        project = Path(tmp) / 'project'
        project.mkdir()
        labels.save(project / 'labels.png')
        (project / 'config.yaml').write_text(yaml.safe_dump(result, sort_keys=False))
        project.rename(directory)
    return directory / 'config.yaml'
