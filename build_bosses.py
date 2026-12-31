"""Build a restartable local boss index from CN metadata and Atlas JP stage data."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from time import sleep
from urllib.request import urlopen

from build_spots import add_missing_pillars, build as build_spots
from session_state import save

ROOT = Path(__file__).resolve().parent
URL = 'https://api.atlasacademy.io/nice/JP/quest/'


def fetch(job):
    key, q, phase = job
    qid = key.split('-')[0]
    for i in range(3):
        try:
            with urlopen(URL + qid + '/' + str(phase), timeout=30) as stream:
                data = json.load(stream)
            if str(data['id']) != qid or data['phase'] != phase:
                raise ValueError('Unexpected quest phase')
            stages = data.get('stages') or []
            enemies = stages[-1].get('enemies', []) if stages else []
            return key, dict(
                title=q['title'], war=q['war'], section=q['section'], phase=phase,
                total=len(q['phases']), waves=len(stages),
                end=[[e['name'], e['svt']['className'], e['hp']]
                     for e in enemies if e['deck'] == 'enemy'])
        except (OSError, ValueError, KeyError) as exc:
            if i == 2:
                print('Failed:', key, str(exc), flush=True)
                return key, None
            sleep(2**i)


def build():
    path = ROOT / 'quest_spots.json'
    meta = json.loads(path.read_text('utf-8-sig')) if path.is_file() else build_spots()
    add_missing_pillars(meta)
    out = ROOT / 'bosses.json'
    partial = ROOT / 'bosses.partial.json'
    cache = {}
    for file in (out, partial):
        if file.is_file():
            cache.update(json.loads(file.read_text('utf-8-sig')))
    records, pending = {}, []
    for qid, q in meta['quests'].items():
        for phase in q['phases']:
            if phase in q['story']:
                continue
            key = f'{qid}-{phase}'
            if not qid.isdecimal() or type(phase) is not int:
                raise ValueError('Invalid index key')
            saved = cache.get(key)
            if (saved and saved.get('phase') == phase and saved.get('title') == q['title']
                    and saved.get('war') == q['war'] and 'end' in saved and 'waves' in saved):
                records[key] = saved
            else:
                pending.append((key, q, phase))
    if not records and not pending:
        raise ValueError('No quest phases')
    print('Cached:', len(records), 'download:', len(pending), flush=True)
    failures = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i, (key, row) in enumerate(pool.map(fetch, pending), 1):
            if row is None:
                failures.append(key)
            else:
                records[key] = row
            if i % 20 == 0 or i == len(pending):
                save(partial, records)
                print(f'Bosses: {i}/{len(pending)}', flush=True)
    if failures:
        raise SystemExit(f'{len(failures)} phases missing. Run build_bosses.py again to resume.')
    save(out, records)
    partial.unlink(missing_ok=True)
    print('Bosses:', len(records))


if __name__ == '__main__':
    build()
