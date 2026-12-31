"""Rebuild the offline CN map index with public Atlas Academy data."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from time import sleep
from urllib.request import urlopen
from session_state import save

ROOT = Path(__file__).resolve().parent
BASE = 'https://api.atlasacademy.io/nice/CN/war/'
WARS = (106,107,108,*range(300,309))


def download(war):
    for attempt in range(3):
        try:
            with urlopen(BASE + str(war), timeout=20) as stream:
                data = json.load(stream)
            if data.get('id') != war:
                raise ValueError('Unexpected war ID')
            break
        except (OSError, ValueError):
            if attempt == 2:
                raise
            sleep(attempt + 1)
    meta = dict(title=data['longName'], last=data['lastQuestId'])
    index = {}
    for s in data['spots']:
        for q in s.get('quests', []):
            if q['type'] != 'main':
                continue
            index[str(q['id'])] = dict(
                war=war, section=q['chapterSubId'], title=q['name'],
                spot=q['spotName'], phases=q['phases'],
                story=q.get('phasesNoBattle', []),
                requires=[c['targetId'] for c in q.get('releaseConditions', [])
                          if c['type'] == 'questClear'],
                level=q.get('recommendLv'),
            )
    return str(war), meta, index


def build():
    data = dict(source=BASE, wars={}, quests={})
    with ThreadPoolExecutor(max_workers=3) as pool:
        for war, meta, index in pool.map(download, WARS):
            data['wars'][war] = meta
            data['quests'].update(index)
            print(war, meta['title'].replace('\n',' '), len(index))
    if not data['quests'] or len(data['wars']) != len(WARS):
        raise ValueError('Incomplete CN quest index')
    save(ROOT/'quest_spots.json', data)
    return data


if __name__ == '__main__':
    build()
