"""Build a role index from the public Atlas export. No source artwork is saved."""
from argparse import ArgumentParser
import json
from pathlib import Path
from urllib.request import urlopen

from session_state import save

ROOT = Path(__file__).resolve().parent
URL = 'https://api.atlasacademy.io/export/CN/nice_servant.json'


def units_from(servants):
    units = {}
    for unit in servants:
        for np in unit['noblePhantasms']:
            flags = np.get('effectFlags', [])
            role = ('aoe' if 'attackEnemyAll' in flags else
                    'single' if 'attackEnemyOne' in flags else 'support')
            units[unit['name'], np['name'], unit['className'], role] = None
    if not units:
        raise ValueError('Empty servant index')
    return [list(row) for row in units]


def build(source=None):
    if source:
        data = json.loads(Path(source).read_text('utf-8-sig'))
    else:
        with urlopen(URL, timeout=90) as stream:
            data = json.load(stream)
    rows = units_from(data)
    save(ROOT/'units.json', rows)
    print('Servant/NP rows:', len(rows))


if __name__ == '__main__':
    args = ArgumentParser(description=__doc__)
    args.add_argument('--source', type=Path, help='Local CN nice_servant.json export')
    build(args.parse_args().source)
