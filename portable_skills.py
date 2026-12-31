"""Conservative, template-free, non-targeted skills for the CN battle UI."""
from dataclasses import dataclass
import re

import cv2 as cv

from portable_vision import normalize, screen, _rows
from tactics import rider_skills


PROTECTED = re.compile(
    r'圣[晶品]|聖晶|晶石|购买|支付|兑换|充值|付费|消耗|复活|续关|战败|全灭|'
    r'撤退|召唤|是否|确认购买|道具|令咒复活|使用令咒|行动力|重试|通信失败|'
    r'请选择对象|选择目标|删除|引继|替换存档|强化确认|贩卖|出售|放弃'
)
LABELS = {
    ('ibaraki', 1): '鬼种之魔',
    ('ibaraki', 3): '变化',
    ('waver', 2): '军师的忠言',
    ('waver', 3): '军师的指挥',
    ('saber', 1): '领导力',
    ('saber', 2): '龙之炉心',
    ('saber', 3): '光辉之路',
}
CENTERS = ((45, 97, 150), (235, 288, 341), (426, 478, 532))
RIDERS = {
    'taigong': (re.compile(r'骑[兵宾]等级\d{1,3}太公望'), ('quick','seal','sword')),
    'ozy': (re.compile(r'骑[兵宾]等级\d{1,3}奥斯曼狄斯'), ('attack','privilege','sword')),
}


def _name(rows, slot):
    return ''.join(s for s, x, y in rows
                   if 416 <= y < 432 and 191*slot <= x < 191*(slot+1))


def _profile(a, rows, x):
    """Identify lit skill buttons by their color distribution, excluding cooldowns."""
    if any(re.search('封印|剩余|无法|禁用', s) and abs(u-x) < 25 and 319 < v < 372
           for s, u, v in rows):
        return ''
    h, s, v = cv.split(cv.cvtColor(a[332:365, x-16:x+16], cv.COLOR_BGR2HSV))
    colored = (s > 100) & (v > 160)
    # Taigong's seal has a dark silhouette on a crimson and violet field.
    if ((v > 202).mean() > .25 and ((h < 8) & colored).mean() > .15
            and ((h > 140) & colored).mean() > .12 and (v < 115).mean() > .30):
        return 'seal'
    if ((v>202).mean() > .38 and (v<115).mean() < .2 and (s<100).mean() > .6
            and ((h>=45) & (h<95) & (s>32) & (v>95)).mean() > .55):
        return 'privilege'
    if (v > 202).mean() < .38 or colored.mean() < .30 or (v < 115).mean() > .24:
        return ''
    if ((h >= 36) & (h < 64) & colored).mean() > .44:
        return 'quick'
    red = ((h < 8) & colored).mean()
    orange = ((h >= 8) & (h < 16) & colored).mean()
    gold = ((h >= 16) & (h < 26) & colored).mean()
    yellow = ((h >= 26) & (h < 36) & colored).mean()
    if red > .12 and orange > .10:
        return 'burst' if gold > .23 else 'attack'
    if .03 < red < .13 and orange > .18 and gold > .22:
        return 'shield'
    if red < .025 and yellow > .39 and gold > .16:
        return 'stars'
    if red < .025 and .02 < orange < .14 and gold > .3 and yellow < .14:
        return 'sword'
    return ''


def _actor(rows, i, profiles, verified=False):
    name = _name(rows, i)
    for actor, (pattern, _) in RIDERS.items():
        if pattern.fullmatch(name):
            return actor
    if name.endswith('茨木童子') and re.search('狂.士', name):
        return 'ibaraki'
    if '诸葛孔明' in name:
        return 'waver'
    if not name.endswith('阿尔托莉雅') or re.search('魔术师|弓兵|枪兵|骑兵|狂战士|暗匿者', name):
        return ''
    # The same short display name is used by multiple variants, including Caster.
    # Require the expected icon set as a second independent signal.
    first, second, third = profiles
    if third == 'sword' and (first == 'attack' or second == 'burst'):
        return 'saber'
    if not third and (verified or ('剑士' in name and first == 'attack' and second == 'burst')):
        return 'saber'
    return ''


def _np(a, i):
    x = (94, 286, 478)[i]
    return (a[408, x:x+82, 2] > 120).mean()


def _final_group(rows):
    # In the tiny wave counter OCR may read the slash as 1.
    return (any(518 < x < 578 and y < 31 and re.fullmatch(r'([123])[/1]\1', s)
                for s,x,y in rows) and
            any(517 < x < 595 and 29 < y < 47 and re.fullmatch('还剩[123][名久]?', s)
                for s,x,y in rows))


def _prompt(rows, a, expected):
    if not any(s == '技能使用' and 320 < x < 448 and 92 < y < 125 for s, x, y in rows):
        return False
    if not any(expected in s and 158 < x < 445 and 133 < y < 172 for s, x, y in rows):
        return False
    if not any('充能时间' in s and 482 < x < 649 and 133 < y < 172 for s, x, y in rows):
        return False
    for label, center in [('取消', 255), ('决定', 512)]:
        if not any(s == label and abs(x-center) < 43 and 234 < y < 275 for s, x, y in rows):
            return False
        if (a[237:272, center-74:center+74].min(axis=2) > 185).mean() < .64:
            return False
    return True


@dataclass
class Pending:
    slot: int
    actor: str
    label: str
    start: float


class SkillPlan:
    """One instance per battle. Returns at most one action on a fresh frame."""

    def __init__(self):
        self.pending = None
        self.used = {}
        self.cooling = set()
        self.sabers = set()

    def decide(self, rows, im, now):
        a = normalize(im)
        rows = _rows(rows)
        if a is None or PROTECTED.search(''.join(s for s, _, _ in rows)):
            self.pending = None
            return []
        if self.pending:
            p = self.pending
            if not 0 <= now-p.start <= 12:
                self.pending = None
            elif _prompt(rows, a, p.label):
                self.pending = None
                actor = _name(rows, p.slot)
                if ((p.actor in RIDERS and RIDERS[p.actor][0].fullmatch(actor))
                        or (p.actor == 'waver' and '诸葛孔明' in actor)
                        or (p.actor == 'ibaraki' and actor.endswith('茨木童子'))
                        or (p.actor == 'saber' and actor.endswith('阿尔托莉雅'))):
                    return [('确认技能', 510, 254)]
                return []
            elif now - p.start < 1.4:
                return []
        if screen(rows, a) != 'battle':
            return []
        self.pending = None
        choices = []
        for slot, centers in enumerate(CENTERS):
            icons = tuple(_profile(a, rows, x) for x in centers)
            actor = _actor(rows, slot, icons, slot in self.sabers)
            if actor == 'saber':
                self.sabers.add(slot)
            else:
                self.sabers.discard(slot)
            if not actor:
                continue
            charge = _np(a, slot)
            rider_order = {}
            if actor in RIDERS:
                ally_ready = any(i!=slot and _np(a,i)>=.96 for i in range(3))
                order = rider_skills(actor,_final_group(rows),charge>=.96,ally_ready)
                rider_order = {s:(3+n,label) for n,(s,label) in enumerate(order)}
            for skill, icon in enumerate(icons, 1):
                label = LABELS.get((actor, skill))
                if skill in rider_order:
                    label = rider_order[skill][1]
                if not label:
                    continue
                key = slot, actor, skill
                if key in self.used:
                    if not icon:
                        self.cooling.add(key)
                    if key not in self.cooling or now - self.used[key] < 45:
                        continue
                priority = None
                if actor in RIDERS:
                    if icon == RIDERS[actor][1][skill-1]:
                        priority = rider_order[skill][0]
                elif actor == 'waver':
                    if skill == 3 and icon == 'attack':
                        priority = 1
                    elif skill == 2 and icon == 'shield':
                        priority = 2
                elif actor == 'ibaraki':
                    # Her upgraded second skill asks for a target. Only use the
                    # untargeted skills, and keep the damage buff for the NP.
                    if skill == 1 and icon == 'attack' and charge >= .96:
                        priority = 3
                    left = (94, 286, 478)[slot]
                    hp = (a[386, left:left+82, 0] > 135).mean()
                    if skill == 3 and icon == 'shield' and .01 < hp < .40:
                        priority = 0
                elif actor == 'saber':
                    if skill == 3 and icon == 'sword' and .12 < charge < .96:
                        priority = 3
                    elif skill == 1 and icon == 'attack' and charge >= .96:
                        priority = 4
                    elif skill == 2 and icon == 'burst' and charge >= .96:
                        priority = 5
                if priority is not None:
                    choices.append((priority, key, label))
        if not choices:
            return []
        _, key, label = min(choices)
        slot, actor, skill = key
        self.pending = Pending(slot, actor, label, now)
        self.used[key] = now
        self.cooling.discard(key)
        return [('技能'+label, CENTERS[slot][skill-1], 349)]
