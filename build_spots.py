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
PILLARS = range(1000830,1000837)


def in_story(war, q):
    if q['type'] == 'main':
        return True
    # The seven permanent, one-time pillar finales unlock a main quest
    # each, despite being tagged as events. Never index a repeatable raid.
    return (war == q.get('warId') == 108 and q['type'] == 'event'
            and q['id'] in PILLARS and q.get('phases') == [1]
            and q.get('afterClear') == 'close'
            and {'raid','raidLastDay'} <= set(q.get('flags',[]))
            and any(c.get('type') == 'questClear'
                    and c.get('targetId') == 1000803 + 2*(q['id']-PILLARS.start)
                    for c in q.get('releaseConditions',[])))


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
            if not in_story(war,q):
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


def add_missing_pillars(data):
    """Upgrade an existing index without overwriting any local records."""
    if '108' not in data.get('wars',{}):
        return
    missing = {str(k) for k in PILLARS} - data['quests'].keys()
    if not missing:
        return
    _, _, index = download(108)
    if not missing <= index.keys():
        raise ValueError('Incomplete Solomon finale index')
    data['quests'].update({key:index[key] for key in sorted(missing)})
    save(ROOT/'quest_spots.json', data)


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


def phase_location(raw, qid, phase, names):
    quest, current = raw['mstQuest'], raw['mstQuestPhase']
    if (quest['id'] != qid or quest['spotId'] not in names
            or (current['questId'], current['phase']) != (qid, phase)):
        raise ValueError('Unexpected CN quest phase')
    detail = raw.get('mstQuestPhaseDetail')
    if not detail:
        return None
    if (detail['questId'], detail['phase']) != (qid, phase):
        raise ValueError('Unexpected CN spot override')
    spot = detail.get('spotId')
    if not spot or spot == quest['spotId']:
        return None
    return names[spot]


def build_phase_spots(war):
    """Refresh one chapter without changing other chapters or the base index."""
    if war not in WARS:
        raise ValueError('Unknown chapter')
    with urlopen(BASE + str(war), timeout=25) as stream:
        data = json.load(stream)
    if data['id'] != war:
        raise ValueError('Unexpected chapter')
    names = {s['id']: s['name'] for s in data['spots']}
    quests = {q['id']: q for s in data['spots'] for q in s.get('quests', [])
              if q['type'] == 'main' and q['warId'] == war}
    if not quests:
        raise ValueError('Missing main quests')
    jobs = [(qid, p) for qid, q in quests.items() for p in q['phases'] if p > 1]

    def fetch(job):
        qid, phase = job
        url = 'https://api.atlasacademy.io/raw/CN/quest/%d/%d' % job
        for attempt in range(3):
            try:
                with urlopen(url, timeout=25) as stream:
                    raw = json.load(stream)
                return f'{qid}-{phase}', phase_location(raw, qid, phase, names)
            except OSError:
                if attempt == 2:
                    raise
                sleep(2**attempt)

    with ThreadPoolExecutor(max_workers=2) as pool:
        moved = {k: s for k, s in pool.map(fetch, jobs) if s}
    path = ROOT / 'phase_spots.json'
    existing = json.loads(path.read_text('utf-8-sig')) if path.is_file() else {}
    keys = {str(qid) for qid in quests}
    keep = {k: s for k, s in existing.items() if k.partition('-')[0] not in keys}
    save(path, {**keep, **moved})
    print('Chapter', war, 'checked', len(jobs), 'relocated', len(moved))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--phase-war', type=int, choices=WARS)
    args = parser.parse_args()
    if args.phase_war is None:
        build()
    else:
        build_phase_spots(args.phase_war)
