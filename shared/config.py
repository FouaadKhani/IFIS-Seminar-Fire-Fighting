import argparse
from pathlib import Path

import yaml


def parser(description):
    cli = argparse.ArgumentParser(description=description)
    cli.add_argument('--config', type=Path, default=Path('config.yaml'))
    return cli


def load(path):
    with path.open() as source:
        config = yaml.safe_load(source)
    for layer in config['floors'].values():
        layer['image'] = path.parent / layer['image']
    return config
