"""Read-only FGO CN screen analysis, no device access or bundled game images.

Use one current, unobstructed 16:9 BGR game frame. OCR rows are
(text, center_x, center_y), scaled to 768 x 432 before calling this module.
All coordinates returned here also use 768 x 432.
"""
from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

import cv2 as cv
import numpy as np

from tactics import WAIT_ENEMY_NP, XS, faces, np_cards, select, pending_reinforcements, early_np, enemy_gauges, hand_meter, charge_chain
from tactics import card_color as _color
from tactics import card_roles, weighted, dual_np_values, unable, locked_cards, played_cards, restricted_hand, rescue_single, hold_burst, drain_pair

NP_X = (246, 385, 523)
UNSAFE = re.compile(
    r'圣晶|聖晶|续关|复活|购买|支付|充值|召唤确认|兑换|全灭|战败|战斗失败|撤退|'
    r'是否|确定要|请选择对象|选择目标|使用令咒|技能使用|消耗道具|行动力回复|'
    r'引继|删除账号|网络异常|通信失败|重新连接|放弃战斗|攻略提示|没有相关任务|'
    r'请确认|注意事项|消耗果实|行动力不足|恢复行动力|是否执行|使用道具|替换存档'
)
COLOR_TEXT = {'力击': 'R', '技击': 'B', '迅击': 'G',
              'buster': 'R', 'arts': 'B', 'quick': 'G'}


def normalize(im):
    """Return a 768x432 BGR uint8 image or None for unsupported layouts."""
    if not isinstance(im, np.ndarray) or im.dtype != np.uint8 or im.ndim != 3:
        return None
    h, w, c = im.shape
    if c != 3 or w < 640 or h < 360 or abs(w / h - 16 / 9) > .01:
        return None
    if (w, h) == (768, 432):
        return im
    return cv.resize(im, (768, 432), interpolation=cv.INTER_AREA)


def _rows(rows):
    return [(re.sub(r'\s', '', unicodedata.normalize('NFKC', s)), x, y)
            for s, x, y in rows if 0 <= x < 768 and 0 <= y < 432]


def _attack_button(a):
    h, s, v = cv.split(cv.cvtColor(a[340:380, 646:715], cv.COLOR_BGR2HSV))
    blue = (s > 120) & (v > 163) & (h >= 87) & (h < 121)
    white = (s < 38) & (v > 216)
    return blue.sum() > 750 and white.sum() > 385


def _blocked(rows):
    if UNSAFE.search(''.join(s for s, _, _ in rows)):
        return True
    if any(165 < x < 600 and 126 < y < 203 and re.search('等级[0-9]|充能时间|冷却时间', s)
           for s, x, y in rows) and any(s == '战斗场次' for s, _, _ in rows):
        return True
    # Names and signatures in the support list are not dialog controls.
    return any(s in ('是', '否', '决定', '确定', '取消', '关闭', '重试', '确认')
               and 90 <= x < 655 and 130 <= y < 389 for s, x, y in rows)


def screen(rows, im, templates=None):
    """Classify one frame. An unrecognized or obstructed frame is never actionable."""
    a = normalize(im)
    if a is None:
        return 'unknown'
    rows = _rows(rows)
    from logic import lesson_layout
    if _blocked(rows) or lesson_layout(a):
        return 'blocked'
    title = ''.join(s for s, x, y in rows if x > 580 and y < 54)
    header = ''.join(s for s, x, y in rows if y < 100)
    if '助战选择' in title and ('职阶' in header or '列表更新' in header):
        return 'support'
    if '队伍确认' in title and ('队伍编队' in header or '先发成员' in header):
        return 'formation'
    tutorial = '向从者下达指示' in header and '指令卡' in header
    hud = any(re.search('战斗场次|敌方单位|回合数', s)
              for s, x, y in rows if 450 < x < 598 and y < 72)
    attack = any(s == '攻击' and 631 < x < 729 and 328 < y < 391 for s, x, y in rows)
    attack_tutorial = any(s == '请点击攻击' and y < 240 for s, x, y in rows)
    if (hud or attack_tutorial) and _attack_button(a) and (
            attack or _matches(a, templates, 'attack')):
        return 'battle'
    back = any(s == '返回' and x > 668 and y > 380 for s, x, y in rows)
    if not (back or _matches(a, templates, 'back')):
        return 'unknown'
    colors = [_color(a, x) for x in XS]
    if tutorial and all(colors[:3]):
        return 'cards'
    if hud:
        if all(colors):
            return 'cards'
        # The dark selection badge may cover the color of an already
        # chosen card. Still require every unselected card to be visible.
        played=played_cards(a,rows)
        if 1<=len(played)<=2 and all(c or x in played for x,c in zip(XS,colors)):
            return 'cards'
    return 'unknown'


@dataclass(frozen=True)
class Card:
    x: int
    color: str
    critical: int
    owner: int
    affinity: float

    @property
    def value(self):
        return {'R': 1.5, 'B': 1., 'G': .8, 'selected':0.}[self.color] * (1 + self.critical / 100) * self.affinity


def _percent(rows, x):
    candidates = {int(s[:-1]) for s, u, y in rows if 213 <= y <= 240 and abs(u-x) < 41
                  and re.fullmatch(r'(?:100|[1-9]0)%', s)}
    return candidates.pop() if len(candidates) == 1 else 0


def _affinity(a, rows, x):
    text = ''.join(s for s, u, y in rows if x+25 < u < x+66 and 187 < y < 253)
    if '抵抗' in text:
        return .5
    if '克制' in text:
        return 1.9
    h, s, v = cv.split(cv.cvtColor(a[190:250, x+30:x+60], cv.COLOR_BGR2HSV))
    blue = ((h > 93) & (h < 121) & (s > 160) & (v > 145)).sum()
    red = (((h < 8) | (h > 170)) & (s > 185) & (v > 150)).sum()
    if 210 < blue < 440 and red < 70:
        return .5
    if 106 < red < 210 and blue < 135:
        return 1.9
    return 1.


def inspect_cards(rows, im, templates=None):
    """Return five Card records in screen order or an empty list."""
    a = normalize(im)
    rows = _rows(rows)
    if screen(rows, a, templates) != 'cards':
        return []
    owners = faces(a)
    played = played_cards(a,rows)
    cards = []
    for x in XS:
        label = next((COLOR_TEXT[s.lower()] for s, u, y in rows
                      if abs(u-x) < 44 and 310 < y < 375 and s.lower() in COLOR_TEXT), '')
        color = _color(a, x) or label
        if not color and x in played:color='selected'
        if not color:
            return []
        crit = _percent(rows, x) or _local_crit(a, x, templates)
        cards.append(Card(x, color, crit, owners[x], _affinity(a, rows, x)))
    return cards


def _gold_spark(rows):
    """Confirm the slot, class and current charge even when the title glints."""
    digits = [s for s,x,y in rows if 513<x<575 and 391<y<410 and s.endswith('%')]
    return (len(digits)==1 and re.fullmatch(r'(?:[12][0-9]{2}|300)%',digits[0]) is not None
            and any(s=='黄金冲击' and abs(x-523)<29 and 142<y<175 for s,x,y in rows)
            and any(s in ('助战','+助战') and 530<x<589 and 56<y<89 for s,x,y in rows)
            and any(s.endswith('坂田金时') and 447<x<565 and y>412 for s,x,y in rows)
            and any(s=='狂战士' and 395<x<442 and y>412 for s,x,y in rows))


def np_slots(rows, im, ready=None, templates=None):
    """Zero-based indices of visible NP cards. A full meter alone never causes a tap."""
    a = normalize(im)
    rows = _rows(rows)
    if screen(rows, a, templates) != 'cards':
        return []
    slots = []
    for i, x in enumerate(NP_X):
        b, g, r = cv.split(a[128:178, x-55:x+55])
        gold = ((r > 205) & (g > 173) & (b < 181) & (b > 45)).sum()
        ink = ((r < 55) & (g < 55) & (b < 55)).sum()
        text = any(abs(u-x) < 61 and 122 <= y < 183 and len(s) >= 2
                   and s not in ('目标', '点击', '助战') for s, u, y in rows)
        charged = (ready is not None and i in ready) or hand_meter(a,i)
        glint = i==2 and gold>210 and hand_meter(a,i) and _gold_spark(rows)
        if (glint or (gold >= 175 and ink >= 200 and (text or charged))) and not unable(a,x,124,rows):
            slots.append(i)
    return slots


def decide(rows, im, ready=None, templates=None, *, role='', own=False, quest=''):
    """Propose battle taps only. Caller owns freshness checks, device I/O and stops."""
    rows = _rows(rows)
    a = normalize(im)
    kind = screen(rows, a, templates)
    if kind == 'battle':
        return [('攻击', 680, 360)]
    if kind != 'cards':
        return []
    if any('向从者下达指示' in s and y < 80 for s, _, y in rows):
        hints = [x for x in XS if any(s == '点击' and abs(u-x) < 34 and 110 < y < 185
                                      for s, u, y in rows)]
        return [('教程指令卡', x, 300) for x in hints] if len(hints) == 3 else []
    cards = inspect_cards(rows, a, templates)
    if len(cards) != 5:
        return []
    values = {c.x: c.value for c in cards}
    owners = {c.x: c.owner for c in cards}
    crits = {c.x: c.critical for c in cards}
    colors = {c.x: c.color for c in cards}
    roles = card_roles(a,owners,role,rows)
    raw = values
    values = weighted(raw,roles)
    blocked,played=locked_cards(a,rows),played_cards(a,rows)
    hand = select(values, owners, crits, colors, roles=roles, bonuses=not (blocked or played))
    chain = (not blocked and not played and roles[hand[0]]!='helper' and len({owners[x] for x in hand}) == 1
             and all(crits[x] == 100 for x in hand))
    threat=enemy_gauges(a)[0]
    # On an illuminated card screen the thin slash sometimes reads as 1.
    # Only interpret this inside the wave counter, never in the turn or HP.
    counters={(int(s[0]),int(s[2])) for s,x,y in rows
              if 518<x<578 and y<31 and re.fullmatch('[123][/1][123]0?',s) and s[0]<=s[2]}
    current,total=next(iter(counters)) if len(counters)==1 else (0,0)
    wave=current if current<total else 0
    early_wave = bool(wave)
    if not wave and any(pending_reinforcements(s) and 517 < x < 595 and 29 < y < 47
                        for s,x,y in rows):
        wave=1
    rescue = bool(wave and rescue_single(a, own, role))
    from party_ai import goetia_opening, wait_on_russia_hud
    gold = not own and role=='single' and _gold_spark(rows)
    final = not wave and current==total and total>0
    burst = (final and not own and role=='single'
             and any(s in ('助战','+助战') and 530<x<589 and 56<y<89 for s,x,y in rows))
    skip_np = (goetia_opening(quest) or wait_on_russia_hud(quest,rows)
               or (chain and not (threat or rescue or burst)))
    slots = [] if skip_np else np_slots(rows, a, ready, templates)
    slots=[i for i in slots if NP_X[i] not in played]
    if slots:
        supports = [i for i in slots if any('石兵八阵' in s and abs(x-NP_X[i])<53
                    and 124<y<187 for s,x,y in rows)]
        if quest in WAIT_ENEMY_NP:
            slots=[i for i in slots if i not in supports]
            supports=[]
        # Only a visible, usable and unplayed borrowed attack NP can break the chain.
        rescue = rescue and 2 in slots and 2 not in supports
        burst = burst and 2 in slots and 2 not in supports
        if chain and not (burst or rescue or (threat and supports)):
            return [('普通指令卡', x, 300) for x in hand]
        if (threat and not (rescue or blocked or played) and 2 in slots and 2 not in supports
                and hold_burst(a,wave,own,role,rows=rows)):
            # Keep the original selection. A Buster outside this hand cannot finish the fight.
            same = np_cards(a,NP_X[2],owners)
            if any(c.x in hand and c.color=='R' and c.affinity>=1 and roles[c.x]!='helper'
                   and (roles[c.x]=='attacker' or c.x in same) for c in cards):
                return [('普通指令卡', x, 300) for x in hand]
        if wave:
            slots=early_np(slots,wave,own,role,supports,threat,supports,rescue=rescue)
            if (early_wave and threat and supports==[1] and slots==[1,2]
                    and role=='single' and not (own or rescue or blocked or played)):
                pair=drain_pair(a,owners,roles,colors,{c.x for c in cards if c.affinity>1},values,rows=rows)
                if pair:
                    return [('就绪宝具',385,113)]+[('普通指令卡',x,300) for x in pair]
        elif len(supports)==1:
            slots=sorted(slots,key=lambda i:i!=supports[0])
    if blocked or played:
        nps=[('就绪宝具', NP_X[i], 113) for i in slots]
        nps,normal=restricted_hand(nps,values,owners,crits,colors,roles,blocked,played)
        return nps+[('普通指令卡', x, 300) for x in normal]
    if slots:
        if (gold and burst and 2 in slots and 2 not in supports
                and any(s.endswith('伊吹童子') and 60<x<185 and y>412 for s,x,y in rows)
                and any(s.endswith('诸葛孔明') and 251<x<372 and y>412 for s,x,y in rows)):
            values=dual_np_values(a,raw,owners,roles)
        remaining = 3 - len(slots)
        same = np_cards(a, NP_X[slots[0]], owners) if len(slots) == 1 else []
        pool = (same if len(same) >= 2 and slots[0] not in supports
                and not any(roles[x]=='helper' for x in same) else XS)
        hand = sorted(sorted(pool, key=values.get, reverse=True)[:remaining], key=values.get)
    elif not chain:
        hand = charge_chain(a,hand,values,owners,crits,colors)
    return ([('就绪宝具', NP_X[i], 113) for i in slots]
            + [('普通指令卡', x, 300) for x in hand])


# Only fixed UI marks and digits are accepted. Do not capture names, IDs, or full frames.
_BOXES = {'attack': (646, 341, 714, 379), 'back': (695, 401, 749, 418)}


def _matches(a, templates, name):
    if not templates or name not in templates:
        return False
    x, y, u, v = _BOXES[name]
    ref = templates[name]
    if ref.shape != (v-y, u-x, 3) or ref.std() < 12:
        return False
    return cv.matchTemplate(a[y-4:v+4, x-4:u+4], ref, cv.TM_CCOEFF_NORMED).max() > .92


def _local_crit(a, x, templates):
    if not templates:
        return 0
    scores = []
    for n in range(10, 101, 10):
        ref = templates.get('crit_' + str(n))
        if ref is None:
            continue
        roi = a[210:243, x-(45 if n == 100 else 30):x+16]
        scores.append((float(cv.matchTemplate(roi, ref, cv.TM_CCOEFF_NORMED).max()), n))
    score, n = max(scores, default=(0., 0))
    return n if score > .88 else 0


def _box_names():
    boxes = dict(_BOXES)
    for n in range(10, 101, 10):
        boxes['crit_' + str(n)] = (-43 if n == 100 else -28, -9, 9, 10)
    return boxes


def capture_templates(rows, im, folder):
    """Save missing small, user-owned ROI samples, without overwriting earlier ones."""
    a = normalize(im)
    rows = _rows(rows)
    kind = screen(rows, a)
    if kind not in ('battle', 'cards'):
        return []
    anchors = {'attack' if kind == 'battle' else 'back': (0, 0)}
    if kind == 'cards':
        for x in XS:
            n = _percent(rows, x)
            if n:
                y = next(y for s, u, y in rows if s == str(n)+'%' and abs(u-x) < 41
                         and 213 <= y <= 240)
                anchors['crit_' + str(n)] = (x, round(y))
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    saved = []
    for name, (u, v) in anchors.items():
        x1, y1, x2, y2 = _box_names()[name]
        tile = a[v+y1:v+y2, u+x1:u+x2]
        if tile.std() < 12:
            continue
        try:
            with (root/(name+'.png')).open('xb') as out:
                out.write(cv.imencode('.png', tile)[1].tobytes())
            saved.append(name)
        except FileExistsError:
            continue
    return saved


def load_templates(folder):
    """Local files only. No template directory is needed for basic operation."""
    refs = {}
    for name, (x, y, u, v) in _box_names().items():
        p = Path(folder)/(name+'.png')
        if not p.is_file() or p.is_symlink() or not 0 < p.stat().st_size <= 32000:
            continue
        raw = p.read_bytes()
        if not raw.startswith(b'\x89PNG\r\n\x1a\n') or raw[16:24] != (
                (u-x).to_bytes(4, 'big') + (v-y).to_bytes(4, 'big')):
            continue
        im = cv.imdecode(np.frombuffer(raw, np.uint8), cv.IMREAD_COLOR)
        if im is not None and im.shape == (v-y, u-x, 3) and im.std() >= 12:
            refs[name] = im
    return refs


def _main():
    """Read a user-provided local screenshot without ever connecting to a device."""
    import argparse
    from rapidocr_onnxruntime import RapidOCR

    parser = argparse.ArgumentParser(description='Inspect a local 16:9 game frame (offline).')
    parser.add_argument('image', type=Path)
    parser.add_argument('--save', action='store_true', help='Save missing small UI crops')
    args = parser.parse_args()
    a = normalize(cv.imdecode(np.fromfile(args.image, dtype=np.uint8), cv.IMREAD_COLOR))
    if a is None:
        parser.error('Expected a 16:9 screenshot without window borders, at least 640x360.')
    ocr = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
    lines = ocr(cv.resize(a, (1280, 720)), use_cls=False)[0] or []
    rows = [(text, round(x*.6), round(y*.6)) for box, text, confidence in lines
            if confidence > .66 for x, y in [np.mean(box, axis=0)]]
    folder = Path(__file__).resolve().parent / 'local' / 'vision'
    refs = load_templates(folder)
    print('Screen:', screen(rows, a, refs))
    print('Cards:', inspect_cards(rows, a, refs))
    print('NP slots:', np_slots(rows, a, templates=refs))
    print('Proposed actions only:', decide(rows, a, templates=refs))
    if args.save:
        print('Saved:', capture_templates(rows, a, folder))


if __name__ == '__main__':
    _main()
