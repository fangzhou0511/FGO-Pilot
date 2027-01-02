"""Local FGO roster. No emulator, network or game input access.

Pure Python for catalogue management, recommendations and training plans.
Image methods import OpenCV/NumPy on demand. scan_file also uses RapidOCR.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import unicodedata


ROLES = {'single', 'aoe', 'support'}
COLS = (106, 218, 331, 443, 556, 668)
TRAINING_COLS = (94, 206, 319, 431, 544)
LEVEL = re.compile(r'(?:等[一-鿿]|[一-鿿]级|Lv\.?)?(\d{1,3})/(\d{1,3})', re.I)
COST = {0, 3, 4, 7, 12, 16}
COUNTERS = dict(saber='archer', archer='lancer', lancer='saber',
                rider='assassin', caster='rider', assassin='caster',
                avenger='moonCancer', ruler='avenger', moonCancer='ruler')

# Shared by the offline planner and the live support list. These are per
# quest phase, not per section. For example, 17 (3/5) changes class rules
# between its two battles. Other quests retain ordinary class matching.
# https://appmedia.jp/fategrandorder/1307289, /1307454, /1307493, /1307532
REVERSED = frozenset(('1000619-3','1000619-4','1000630-2'))
RULER_GIFT = frozenset(('1000622-1','1000624-1'))
AMON_RA = frozenset(('1000626-2','1000626-3'))
CAMELOT_CLASSES = {
    **dict.fromkeys(REVERSED, ('saber',)),
    **dict.fromkeys(RULER_GIFT, ('avenger','berserker')),
    **dict.fromkeys(AMON_RA, ('rider','assassin','caster','berserker')),
    '1000620-1': ('caster',),                # Soul Eater
    '1000621-1': ('rider','berserker'),     # Ifrita and two Berserkers
    '1000622-2': ('rider',),
    '1000623-1': ('lancer',),
    '1000623-2': ('lancer','berserker'),
    '1000623-3': ('lancer','berserker'),
    '1000623-4': ('assassin',),
    '1000625-1': ('rider','berserker'),
    '1000625-2': ('lancer','berserker'),
    '1000626-1': ('rider',),
    '1000626-4': ('alterEgo','rider','berserker'),  # Rider and Caster
    '1000627-1': ('caster','berserker'),
    '1000628-1': ('berserker','pretender'),
    '1000629-1': ('berserker','avenger'),
    '1000629-2': ('archer',),
    '1000630-1': ('archer',),               # Mordred
    '1000631-1': ('berserker','pretender'),
    '1000631-2': ('archer',),               # Gawain
    '1000631-3': ('saber',),
    '1000632-1': ('saber',),
}


# Class and NP role must match before a name can grant a bonus.
_DUELS = {
    '1000630-1': ('archer', {'俄里翁':35}),  # Mordred recharges every turn
    '1000630-2': ('saber', {'狄俄斯库里':45}),  # pierces Tristan's evade
    '1000631-2': ('archer', {'尤瑞艾莉':55,'俄里翁':35}),
    '1000631-3': ('saber', {'齐格鲁德':45}),
    '1000632-1': ('saber', {'齐格鲁德':45}),
}


def duel_bonus(key, cls, role, name):
    if role!='single' or key not in _DUELS:
        return 0
    expected, bonuses=_DUELS[key]
    return bonuses.get(name,0) if cls==expected else 0


def camelot_score(key, cls):
    """Override only special encounters and preferred classes, else return None."""
    order = CAMELOT_CLASSES.get(key, ())
    if cls in order:
        return (80,55,50,40)[order.index(cls)]
    if key in REVERSED:
        return -100 if cls == 'lancer' else 0
    if key in RULER_GIFT:
        return -90 if cls in ('saber','archer','lancer','caster','rider','assassin') else 0
    if key in AMON_RA:
        return -90 if cls in ('saber','archer','lancer') else 0
    return None


def _atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _rows(rows):
    return [(re.sub(r'\s+', '', unicodedata.normalize('NFKC', s)), int(x), int(y))
            for s, x, y in rows]


def _screen(rows, source):
    headers = ''.join(s for s,x,y in rows if y < 55 and x > 500)
    if any(re.search('确认出售|是否|是否执行|统一锁定中|支付|圣晶石|使用道具|消耗果实', s)
           for s,x,y in rows):
        return False
    if source == 'selection':
        return ('从者选择' in headers and
                any('总消耗' in s and x < 160 and 55 < y < 105 for s,x,y in rows))
    if source == 'inventory':
        return bool(re.search('从者一览|从者仓库|从者保管室|从者列表', headers))
    if source == 'training':
        return ('从者强化' in headers and
                any('请选择想要强化的从者' in s and x < 360 and y < 55 for s,x,y in rows))
    raise ValueError("source must be 'selection', 'training' or 'inventory'")


def _slots(rows, source='selection'):
    """Only index full cards. Partial rows are handled on the next scroll."""
    found = {}
    for text, px, y in rows:
        m = LEVEL.fullmatch(text)
        if not m or not 115 <= y <= 333:
            continue
        level, cap = map(int, m.groups())
        if not 1 <= level <= cap <= 120:
            continue
        columns = TRAINING_COLS if source == 'training' else COLS
        x = min(columns, key=lambda c: abs(c + 16 - px))
        if abs(x + 16 - px) > 13:
            continue
        key = x, y
        found[key] = level, cap
    for (x, y), (level, cap) in found.items():
        if any(xx == x and 0 < abs(yy-y) < 100 for xx,yy in found):
            continue
        yield x, y, level, cap


def _locked(im, x, y):
    # Bright padlock body on both sides of a dark keyhole, with a top loop.
    # No positive evidence is different from a confirmed unlocked card.
    a = im[y+30:y+52, x-60:x-40].min(axis=2)
    if ((a[2:7,7:14] > 140).sum() >= 6 and (a[10:18,8:13] < 77).sum() >= 13
            and (a[9:18,3:8] > 125).sum() >= 23 and (a[9:18,13:17] > 125).sum() >= 18):
        return True
    return None


def _active(im, x, y):
    b,g,r = im[y+81:y+96, x-21:x+22].astype('int16').transpose(2,0,1)
    return bool(((g>95) & (g-r>20) & (g-b>20)).sum() >= 54)


def _deselect_button(im, x, y):
    # OCR occasionally omits the characters under the selected card.
    return all((im[y+71:y+86, a:b].min(axis=2)>184).mean() > .78
               for a,b in ((x-36,x-16),(x+16,x+36)))


def _cost(rows, x, y):
    for text, px, py in rows:
        if 4 < px-x < 48 and 50 < py-y < 67:
            match = re.fullmatch(r'(?:消耗)?(16|12|7|4|3|0)(?:\+\d{1,2})?', text)
            if match:
                return int(match[1])
    return None


def _read_cost(im, x, y, ocr):
    """Try the full servant+CE string before any narrow numeric crops."""
    import cv2 as cv
    votes = Counter()
    for left in (2, 19, 23, 14, 29):
        strip = im[y+49:y+66, x+left:x+47]
        tile = cv.resize(strip, None, fx=4, fy=4, interpolation=cv.INTER_CUBIC)
        tile = cv.copyMakeBorder(tile,8,8,8,8,cv.BORDER_CONSTANT,value=(10,10,10))
        rec = ocr(tile, use_det=False, use_cls=False)[0] or []
        if not rec:
            continue
        value, confidence = rec[0]
        if '+' in value:
            match = re.fullmatch(r'(16|12|7|4|3|0)\+\d{1,2}', value)
            if match and confidence >= .88:
                return int(match[1])
            continue
        if value in ('0','3','4','7','12','16') and confidence >= .80:
            votes[int(value)] += 1
            if votes[int(value)] >= 2:
                return int(value)
    return next(iter(votes)) if len(votes) == 1 else None


@lru_cache(maxsize=1)
def _ocr():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


class Roster:
    """Single writer. Leave path unset for an in-memory index."""

    def __init__(self, path=None, catalog=None):
        self.path = Path(path).resolve() if path else None
        if isinstance(catalog, (str, Path)):
            catalog = json.loads(Path(catalog).read_text('utf-8-sig'))
        self.catalog = {}
        if isinstance(catalog, dict):
            catalog = [dict(value, name=key) for key,value in catalog.items()]
        for c in catalog or []:
            if not isinstance(c,dict):
                name, _, cls, role = c
                c = dict(name=name, class_name=cls, role=role)
            self.catalog.setdefault(c['name'], []).append(c)
        self._items = {}
        self._faces = {}
        self.pages = []
        if self.path and (self.path/'roster.json').exists():
            data = json.loads((self.path/'roster.json').read_text('utf-8-sig'))
            if data['version'] != 1:
                raise ValueError('Unsupported roster version')
            self.pages = data['pages']
            self._items = {item['id']: item for item in data['entries']}
            for uid, item in self._items.items():
                if not re.fullmatch('[a-zA-Z0-9_-]{1,64}', uid):
                    raise ValueError('Invalid local ID')
                if item.get('portrait'):
                    item['portrait'] = f'portraits/{uid}.png'

    def _save(self):
        if self.path:
            data = dict(version=1, pages=self.pages, entries=list(self._items.values()))
            _atomic(self.path/'roster.json', json.dumps(data, ensure_ascii=False,
                                                      indent=2).encode('utf8'))

    def entries(self):
        entries = deepcopy(list(self._items.values()))
        for item in entries:
            item.pop('art', None)
            if self.path and item.get('portrait'):
                art = f"portraits/card_{item['id']}.png"
                if (self.path/art).is_file():
                    item['art'] = art
        return entries

    def _save_art(self, uid, raw, x, y):
        """Keep the wider, native-resolution artwork separate from matching pixels."""
        import cv2 as cv
        path = self.path/'portraits'/f'card_{uid}.png'
        sy, sx = raw.shape[0]/432, raw.shape[1]/768
        art = raw[round((y+7)*sy):round((y+51)*sy), round((x-44)*sx):round((x+44)*sx)]
        if path.is_file():
            with path.open('rb') as f:
                header = f.read(24)
            if header.startswith(b'\x89PNG\r\n\x1a\n') and int.from_bytes(header[16:20],'big') >= art.shape[1]:
                return
        _atomic(path, cv.imencode('.png',art)[1].tobytes())

    def _image(self, uid):
        import cv2 as cv
        import numpy as np
        if uid not in self._faces and self.path:
            path = self.path/'portraits'/f'{uid}.png'
            if path.is_file():
                self._faces[uid] = cv.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1)
        return self._faces.get(uid)

    def _match(self, crop):
        import cv2 as cv
        scores = []
        for uid, item in self._items.items():
            if not item.get('portrait'):
                continue
            ref = self._image(uid)
            if ref is None or ref.shape != crop.shape:
                continue
            score = float(cv.matchTemplate(crop, ref[3:-3, 3:-3],
                                           cv.TM_CCOEFF_NORMED).max())
            scores.append((score, uid))
        scores.sort(reverse=True)
        if not scores or scores[0][0] < .88:
            return '', 0.
        if len(scores) > 1 and scores[0][0] - scores[1][0] < .04:
            return '', -1.
        return scores[0][1], round(scores[0][0], 4)

    def _scan(self, rows, im, source, store, raw=None):
        import cv2 as cv
        if im is None or im.shape != (432,768,3):
            raise ValueError('Expected BGR image of 768x432')
        rows = _rows(rows)
        if not _screen(rows, source):
            return []
        seen = []
        for x, y, level, cap in _slots(rows,source):
            # Ignore class icons, locks, CE slots, levels and status banners.
            crop = im[y+11:y+50, x-33:x+33].copy()
            if float(crop.std(axis=(0,1)).mean()) < 10:
                continue
            uid, confidence = self._match(crop)
            if not uid:
                if not store or confidence < 0:
                    continue
                uid = 'p' + hashlib.sha256(crop.tobytes()).hexdigest()[:16]
                self._faces[uid] = crop
                if self.path:
                    _atomic(self.path/'portraits'/f'{uid}.png', cv.imencode('.png',crop)[1].tobytes())
            item = self._items.get(uid, dict(id=uid, name='', role='', class_name='',
                                            portrait=f'portraits/{uid}.png', cost=None)).copy()
            cost = _cost(rows, x, y) if source == 'selection' else None
            locked = _locked(im, x, y-7 if source == 'training' else y)
            active = _active(im, x, y)
            selected = _deselect_button(im, x, y)
            for label, px, py in rows:
                if abs(px-x) < 49 and 0 < py-y < 96:
                    if label in ('编队','编入','卸除','已选择','不可选择'):
                        active = True
                    if label in ('卸除','已选择','不可选择'):
                        selected = True
                    if label in ('未锁定','已锁定'):
                        locked = label == '已锁定'
            if cost is not None and not item.get('cost_override'):
                item['cost'] = cost
            item.update(level=level, max_level=cap, locked=locked, active=active or selected)
            if store:
                if self.path:
                    self._save_art(uid, im if raw is None else raw, x, y)
                self._items[uid] = item
            seen.append(dict(item, x=x, y=y+32, confidence=confidence,selected=selected))
        if store and seen:
            ids = [card['id'] for card in seen]
            if ids not in self.pages:
                self.pages.append(ids)
            self._save()
        # Stable visual order, even when OCR reports columns out of order.
        return sorted(seen,key=lambda c: (round((c['y']-min(x['y'] for x in seen))/120),c['x']))

    def scan(self, rows, im, source='selection'):
        return self._scan(rows, im, source, True)

    def scan_file(self, path, source='selection'):
        import cv2 as cv
        import numpy as np
        raw = cv.imdecode(np.frombuffer(Path(path).read_bytes(),np.uint8), 1)
        if raw is None or abs(raw.shape[1]/raw.shape[0] - 16/9) > .025:
            raise ValueError('Please use a 16:9 game screenshot without window borders')
        im = cv.resize(raw, (768,432), interpolation=cv.INTER_AREA)
        ocr = _ocr()
        boxes = ocr(cv.resize(raw, (1280,720)), use_cls=False)[0] or []
        rows = [(s, *np.rint(np.mean(box, axis=0)*.6).astype(int).tolist())
                for box, s, confidence in boxes if confidence >= .66]
        if source == 'selection' and _screen(rows, source):
            for x,y,*_ in list(_slots(_rows(rows))):
                if _cost(rows,x,y) is not None:
                    continue
                value = _read_cost(im,x,y,ocr)
                if value is not None:
                    rows.append((str(value),x+32,y+57))
        return self._scan(rows, im, source, True, raw)

    def rename(self, id, name, role='', class_name='', cost=None):
        name, class_name = name.strip(), class_name.strip()
        matches = [c for c in self.catalog.get(name, [])
                   if not class_name or c['class_name'] == class_name]
        if len(matches) == 1:
            role = role or matches[0]['role']
            class_name = class_name or matches[0]['class_name']
            if cost is None:
                cost = matches[0].get('cost')
        if role not in ROLES or not name or not class_name:
            raise ValueError('Specify a name, role (aoe/single/support) and class_name')
        if cost is not None and (type(cost) is not int or cost not in COST):
            raise ValueError('Invalid servant cost')
        item = self._items[id]
        item.update(name=name.strip(), role=role, class_name=class_name.strip())
        if cost is not None:
            item.update(cost=cost, cost_override=True)
        self._save()
        return deepcopy(item)

    def add(self, id, name, role, class_name, level, max_level, cost, locked=None):
        """Manual entries participate in planning but cannot be clicked."""
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}',id) or id in self._items:
            raise ValueError('Invalid or duplicate ID')
        if not 1 <= level <= max_level <= 120 or locked not in (None,True,False):
            raise ValueError('Invalid level or lock state')
        self._items[id] = dict(id=id, level=level, max_level=max_level,
                               locked=locked, cost=None, active=False, portrait='')
        try:
            return self.rename(id,name,role,class_name,cost)
        except Exception:
            del self._items[id]
            raise

    def profile(self, id, *, skills=None, np_skills=None, card=None, boost=None, charge=None):
        """Manual details that are invisible on a grid. Skills use 1-based indices."""
        item = deepcopy(self._items[id])
        if skills is not None:
            if len(skills) != 3 or any(type(n) is not int or not 0 <= n <= 10 for n in skills):
                raise ValueError('skills requires three levels, 0 means locked')
            item['skills'] = list(skills)
        if np_skills is not None:
            if any(i not in (1,2,3) for i in np_skills):
                raise ValueError('NP skill indices must be 1, 2 or 3')
            item['np_skills'] = sorted(set(np_skills))
        for key, value in [('card',card),('boost',boost)]:
            if value is not None:
                if value not in ('arts','buster','quick','all',''):
                    raise ValueError('Invalid card type')
                item[key] = value
        if charge is not None:
            if type(charge) is not int or not 0 <= charge <= 100:
                raise ValueError('Charge must be 0..100')
            item['charge'] = charge
        self._items[id] = item
        self._save()
        return deepcopy(item)

    @staticmethod
    def _allowed(item, policy):
        allow, deny = policy.get('allow') or [], policy.get('deny') or []
        return (item['id'] not in deny and (not allow or item['id'] in allow)
                and (policy.get('locked',True) or item.get('locked') is False))

    def _eligible(self, policy):
        for item in self._items.values():
            if item.get('name') and item.get('role') in ROLES and self._allowed(item, policy):
                yield item

    def suggest(self,cfg,status):
        """Share quest selection between the console and on-device party editor."""
        auto=(cfg['mode']=='story' and not cfg['enemy']
              and status.get('activity') in ('选关','编队','战斗','出战','战败','剧情')
              and status.get('mode') in ('aoe','single') and status.get('enemy')
              and re.fullmatch(r'\d+-\d+',status.get('key','')))
        mode=status['mode'] if auto else cfg['target']
        enemy=status['enemy'] if auto else cfg['enemy']
        policy=dict(cfg)
        if auto and status['key'] in CAMELOT_CLASSES:
            policy['encounter']=status['key']
        lost=auto and status.get('activity')=='战败'
        if lost:
            policy['retry_key']=status['key']
            if status['key']=='3000607-2':
                enemy,mode='caster','single'
        result=self.recommend(enemy,mode,policy=policy)
        if lost:
            result['reason']=self.retry_advice(result,status,enemy,mode)
            if status.get('party')=='剧情固定队':
                result.update(team=[],cost=0)
        if auto:
            result['reason']='按当前主线关底推荐。'+result['reason']
        return result

    def retry_advice(self,result,status,enemy,mode):
        key=status['key']
        team=result['team']
        if status.get('party')=='剧情固定队':
            return '剧情固定队，先核对编成限制，不自动套用普通队伍。'
        if not team:return result['reason']
        lead=team[0]
        notes=[result['reason']]
        if key=='3000607-2':
            notes.append('固定凯妮斯首发，不能借好友。第一条打破后会清强化并施加强化无效，先用普通增益消耗无效次数，后上核心增益。末条每回合回复1万，复活15万，留第二轮输出。')
        else:
            from story_guests import PHASES
            if key in PHASES:
                notes.append('本关有剧情助战记录，先核对编成限制。')
            elif lead['role']!=mode or not any(e['role']=='support' for e in team):
                notes.append('可自由借人时，优先借'+(('单体' if mode=='single' else '群体')+'输出。' if lead['role']!=mode else '充能辅助。'))
        from tactics import strip_risk
        if key!='3000607-2' and any(strip_risk(key,w,True) for w in range(1,4)):
            notes.append('有强化解除风险，关键增益留到宝具回合。')
        if (lead['name'],lead['class_name'])==('坂田金时','rider'):
            levels=lead.get('skills') or []
            if len(levels)==3 and levels[1]:
                charge=(30,32,34,36,38,40,42,44,46,50)[levels[1]-1]
                notes.append(f'骑金时二技能按记录补{charge}% NP，需另备{100-charge}%。')
            else:
                notes.append('骑金时二技能等级未核实或未解锁，不预支充能。')
        if len(team)>1 and team[1]['name']=='诸葛孔明':
            notes.append('孔明群充后再看主攻缺口，单充给能立刻开宝具的输出。')
        reserves=[e['name'] for e in team[2:] if e['role']==mode]
        if reserves:notes.append('后排接力可用'+ '、'.join(reserves[:2])+'。')
        if key=='3000607-2':
            notes.append('攻略 https://fgo.gamepress.gg/boss-guide-ch7-2-olympus')
        elif status.get('quest'):
            from urllib.parse import quote
            query=' '.join([status['quest'].split('·')[0].strip(),lead['name'],'攻略'])
            notes.append('查找相近打法 https://fgo.wiki/w/特殊:搜索?search='+quote(query))
        return ' '.join(notes)

    def recommend(self, enemy='', mode='aoe', budget=100, policy=None, slots=5):
        """Choose owned servants. Caller reserves the borrowed slot and CE costs."""
        if mode not in ('single', 'aoe') or type(slots) is not int or not 1 <= slots <= 6:
            raise ValueError('Expected mode aoe/single and 1..6 owned slots')
        if type(budget) is not int or budget < 0:
            raise ValueError('budget must be a nonnegative integer')
        policy = policy or {}
        encounter = policy.get('encounter','') if not policy.get('advantage') else ''
        advantage=policy.get('advantage',COUNTERS.get(enemy))
        preferred = set(policy.get('preferred', []))
        candidates = [entry for entry in self._eligible(policy) if entry['cost'] is not None]
        # 0/1 knapsack with additional flags for carry, support and matching buffs.
        # The possible lead NP colours number four, regardless of catalogue size.
        best = None
        for card in {entry.get('card','') for entry in candidates if entry['role']!='support'}:
            # One copy of a servant at most, including alternative portraits.
            groups = {}
            for item in candidates:
                groups.setdefault((item['name'],item['class_name']), []).append(item)
            dp = {(0,0,False,False):(0, ())}
            for group in groups.values():
                new = dp.copy()
                for entry in group:
                    support = entry['role']=='support'
                    cls = entry['class_name']
                    value = entry['level'] + 35 * (entry['id'] in preferred)
                    if not support:
                        value += 20*(entry['role']==mode)
                        if (policy.get('retry_key') and not encounter and advantage==cls
                                and entry['role']==mode and entry['level']>=60):
                            value+=45
                            skills=entry.get('skills') or []
                            if len(skills)==3:value+=sum(skills)//3
                        value += duel_bonus(encounter,cls,entry['role'],entry['name'])
                        special = camelot_score(encounter, cls)
                        if special is not None:
                            value += special
                        elif advantage==cls:
                            value += 35
                        elif not policy.get('advantage') and COUNTERS.get(cls)==enemy:
                            value -= 65
                        elif cls=='berserker':
                            value += 10
                    for (n, spent, main, buff), (score, order) in dp.items():
                        total = spent + entry['cost']
                        if n >= slots or total > budget:
                            continue
                        # Keep both choices (lead / backline) until the next group.
                        choices = [(main,buff,0,'back')]
                        if not main and not support and entry.get('card','')==card:
                            choices.append((True,buff,value + 90*(entry['role']==mode),'lead'))
                        if not buff and support:
                            synergy = bool(card and entry.get('boost') in ('all',card))
                            choices.append((main,True,60+entry.get('charge',0)+40*synergy,'buff'))
                        for m, b, bonus, position in choices:
                            key = n+1,total,m,b
                            result = score+value+bonus,order+((position,entry['id']),)
                            if key not in new or result > new[key]:
                                new[key] = result
                dp = new
            for (_, cost, main, _), (score, order) in dp.items():
                if main and (best is None or (score,-cost,order) > best):
                    best = score,-cost,order
        if best is None:
            return dict(team=[],cost=0,reason='可用输出不足，请检查名单、消耗值和预算。')
        _, cost, order = best
        order = sorted(order, key=lambda pair: ('lead','buff','back').index(pair[0]))
        team = [deepcopy(self._items[uid]) for _,uid in order]
        lead = team[0]
        notes = ['单体' if lead['role']=='single' else '群体']
        if encounter in CAMELOT_CLASSES and lead['class_name'] in CAMELOT_CLASSES[encounter]:
            notes.append('适合当前关底')
        elif encounter not in REVERSED | RULER_GIFT | AMON_RA and advantage==lead['class_name']:
            notes.append('职阶克制')
        if len(team)>1 and team[1]['role']=='support':
            notes.append(f"辅助 {team[1]['name']}")
        return dict(team=team, cost=-cost, reason=f"主攻 {lead['name']}，"+'，'.join(notes))

    @staticmethod
    def _level_goal(entry, policy):
        # Never recommend grails. Respect the final ten levels unless opted in.
        ceiling = {16:90, 12:80, 7:70, 4:65, 3:60}.get(entry['cost'],entry['max_level'])
        ceiling = max(ceiling,entry['max_level'])
        if entry['id'] not in policy.get('finish',[]):
            ceiling -= 10
        return max(0,min(int(policy.get('level_cap',90)),ceiling))

    def training(self, policy=None):
        """Planning only. 0 means a skill has not been unlocked yet."""
        policy = policy or {}
        ordinary = min(6,max(0,int(policy.get('skill_cap',6))))
        np = min(10,max(0,int(policy.get('np_cap',10))))
        result = []
        for entry in self._eligible(policy):
            goal = self._level_goal(entry,policy)
            upgrades = []
            for i, cur in enumerate(entry.get('skills',[]),1):
                charge = i in entry.get('np_skills',[])
                limit = np if charge else ordinary
                if 0 < cur < limit:
                    upgrades.append(dict(skill=i,current=cur,target=limit,np=charge))
            if entry['level'] >= goal and not upgrades:
                continue
            action = ('skills' if entry['level'] >= goal else
                      'ascend' if entry['level'] >= entry['max_level'] else 'level')
            result.append(dict(deepcopy(entry),action=action,
                               target_level=max(entry['level'],min(goal,entry['max_level'])),
                               goal_level=max(entry['level'],goal),upgrades=upgrades))
        return sorted(result,key=lambda e:(e['id'] not in policy.get('preferred',[]),
                                           not any(u['np'] for u in e['upgrades']),-e['level']))

    def select(self, rows, im, target, policy=None, source='selection'):
        """Return at most one proposed click. Never save/act on this path."""
        if source not in ('selection','training'):
            return []
        cards = self._scan(rows, im, source, False)
        matches = [c for c in cards if c['id'] == target]
        if len(matches) != 1:
            return []
        item = matches[0]
        if not self._allowed(item, policy or {}) or item['selected'] or item['confidence'] < .94:
            return []
        if source == 'selection' and item['active']:
            return []
        if source == 'training' and (not item['name'] or item['level'] >= item['max_level']
                                     or item['level'] >= self._level_goal(item, policy or {})):
            return []
        return [('选择从者', item['x'], item['y'])]


def main():
    import argparse
    ap = argparse.ArgumentParser(description='Local roster tools, never sends input')
    ap.add_argument('--path', required=True, help='Private roster directory')
    ap.add_argument('--catalog', help='Optional local catalogue JSON')
    command = ap.add_subparsers(dest='action', required=True)
    scan = command.add_parser('scan')
    scan.add_argument('screens', nargs='+')
    scan.add_argument('--source', choices=['selection','training','inventory'], default='selection')
    rename = command.add_parser('rename')
    rename.add_argument('id')
    rename.add_argument('name')
    rename.add_argument('role', choices=sorted(ROLES))
    rename.add_argument('class_name')
    rename.add_argument('--cost',type=int)
    command.add_parser('list')
    team = command.add_parser('recommend')
    team.add_argument('--enemy',default='')
    team.add_argument('--mode',default='aoe',choices=['aoe','single'])
    team.add_argument('--budget',default=100,type=int)
    team.add_argument('--slots',default=5,type=int)
    team.add_argument('--policy')
    training = command.add_parser('training')
    training.add_argument('--policy')
    args = ap.parse_args()
    roster = Roster(args.path, args.catalog)
    policy = json.loads(Path(args.policy).read_text('utf-8-sig')) if getattr(args,'policy',None) else {}
    if args.action == 'scan':
        counts = [len(roster.scan_file(file,args.source)) for file in args.screens]
        result = dict(visible_per_image=counts, indexed=len(roster.entries()))
    elif args.action == 'rename':
        result = roster.rename(args.id,args.name,args.role,args.class_name,args.cost)
    elif args.action == 'recommend':
        result = roster.recommend(args.enemy,args.mode,args.budget,policy,args.slots)
    elif args.action == 'training':
        result = roster.training(policy)
    else:
        result = roster.entries()
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
