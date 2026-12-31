"""Template-free CN battle skills, including verified Waver charges for borrowed attackers."""
from dataclasses import dataclass
import re

import cv2 as cv
import numpy as np

import borrowed_skills
import party_ai as party
from portable_vision import normalize, screen, _rows
from tactics import enemy_gauges, filled_np, healthy_hp_bar, hold_burst, pending_reinforcements, rescue_single, rider_skills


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
    return ''.join(s for s, x, y in sorted(rows, key=lambda r: r[1])
                   if 416 <= y < 432 and 191*slot <= x < 191*(slot+1))


def _third_badge(a, rows):
    """Look for a white tag with a red plus and two red characters above slot 3."""
    def marked(x):
        b, g, r = cv.split(a[233:250, x:x+60].astype('int16'))
        white = (b > 175) & (g > 175) & (r > 175)
        red = (r > 145) & (r > g+40) & (r > b+40)
        return (white.mean() > .46 and .10 < red.mean() < .40
                and red[:, 3:15].sum() >= 12 and red[:, 17:32].sum() >= 32
                and red[:, 35:53].sum() >= 32)
    if any('助战' in s and 228 < y < 254 and x < 480 for s, x, y in rows):
        return False
    return marked(500) and not marked(309) and not marked(118)


def _borrowed_key(rows):
    if party.own or party.borrowed_role not in ('single', 'aoe'):
        return None
    return borrowed_skills.identify(party.borrowed_name, party.borrowed_class, _name(rows, 2))


def _counter(rows):
    pairs = {(s[0],s[2]) for s,x,y in rows if 518 < x < 578 and y < 31
             and re.fullmatch(r'[123][/1][123]0?',s) and s[0] <= s[2]}
    return pairs.pop() if len(pairs)==1 else ()


def _wave(rows):
    if any(pending_reinforcements(s) and 517 < x < 595 and 29 < y < 47 for s,x,y in rows):
        return 1
    counter = _counter(rows)
    if not counter:
        return 0
    current, total = counter
    return 3 if current == total else int(current)


def _percent(a, rows, i):
    # A nearly full bar can already look complete. A readable percentage
    # can veto it, but an OCR number alone cannot promote a dark bar.
    level = _np(a, i)
    bar = 100 if level >= .96 else round(100*level)
    left = (94, 286, 478)[i]
    values = {int(s[:-1]) for s,x,y in rows if left+28 < x < left+92 and 392 <= y < 406
              and re.fullmatch(r'\d{1,3}%',s)}
    if len(values)==1:
        value = next(iter(values))
        if value < 100 and abs(value-bar) <= 3:
            return value
    return min({bar, *values})


def _lit(a, rows, x):
    if any(re.search(r'封印|剩余|无法|禁用|冷却', s) and abs(u-x)<25 and 319<v<372
           for s,u,v in rows):
        return False
    # Do not assume a red sword icon. Batteries and card buffs have a wide
    # variety of shapes. The dialog must independently verify the exact name.
    _, sat, value = cv.split(cv.cvtColor(a[335:362,x-13:x+13],cv.COLOR_BGR2HSV))
    return (value>192).mean()>.25 and ((sat>60) & (value>145)).mean()>.12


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
    return filled_np(a,i)/82


def _final_group(rows):
    # In the tiny wave counter OCR may read the slash as 1.
    return (any(518 < x < 578 and y < 31 and re.fullmatch(r'([123])[/1]\1', s)
                for s,x,y in rows) and
            any(517 < x < 595 and 29 < y < 47 and re.fullmatch('还剩[123][名久]?', s)
                for s,x,y in rows))


def _unsafe_borrowed_effect(p, rows):
    detail = ''.join(s for s, _, y in rows if 155 < y < 232).replace(' ', '')
    if (p.actor == borrowed_skills.LILITH and p.label == borrowed_skills.PREFIX+'如丑陋之恋'
            and borrowed_skills.matches(p.label, rows)
            and re.search(r'(?:宝具值|NP)增加', detail)):
        # Permit only this verified drawback, never a generic negative marker.
        detail = re.sub(r'精神异常耐性(?:降低|下降)[（(]3回合[）)][【〖\[]负面效果[】〗\]]',
                        '', detail, count=1)
    return re.search(r'负面效果|自身退场|生命值减少|换装宝具|己方单体|选择对象',detail)


def _prompt(rows, a, expected):
    if not any(s == '技能使用' and 320 < x < 448 and 92 < y < 125 for s, x, y in rows):
        return False
    if not any((expected is None or expected in s) and 158 < x < 475 and 133 < y < 172
               for s, x, y in rows):
        return False
    if not any('充能时间' in s and 482 < x < 649 and 133 < y < 172 for s, x, y in rows):
        return False
    for label, center in [('取消', 255), ('决定', 512)]:
        if not any(s == label and abs(x-center) < 43 and 234 < y < 275 for s, x, y in rows):
            return False
        if (a[237:272, center-74:center+74].min(axis=2) > 185).mean() < .64:
            return False
    return True


WAVER_CHARGE = borrowed_skills.PREFIX+'鉴识眼/时钟塔的奇宝'
SELF_TARGET = {
    borrowed_skills.KAMA_OC: borrowed_skills.KAMA,
    borrowed_skills.PREFIX+'Blue Glass Moon': borrowed_skills.PHANTASMOON,
    borrowed_skills.PREFIX+'夏日啦啦队队长': ('伊吹童子','berserker'),
    borrowed_skills.PREFIX+'原初之卢恩': ('斯卡哈','lancer'),
    borrowed_skills.PREFIX+'原初之卢恩补充': ('斯卡哈','lancer'),
    borrowed_skills.PREFIX+'湖之加护/阿瓦隆妖精': ('摩根','berserker'),
}


def _target_prompt(p, rows):
    if p.actor=='waver':
        return borrowed_skills.matches(WAVER_CHARGE,rows)
    if p.slot!=2 or SELF_TARGET.get(p.label)!=p.actor:
        return False
    label=p.label.removesuffix('补充')
    effect=borrowed_skills.norm(''.join(s for s,x,y in rows if 160<x<605 and 165<y<231))
    # The unupgraded rune has the very same title, but no immediate NP.
    if (p.label.endswith('补充') or p.actor==('摩根','berserker')) and 'np增加' not in effect:
        return False
    return '己方单体' in effect and borrowed_skills.matches(label,rows)


def _support_state(rows):
    # Keep the actual counter as well as the tactical wave. For example both
    # 1/1 and 3/3 are final waves but must never share a pending action.
    return _borrowed_key(rows), party.borrowed_role, _counter(rows), _wave(rows)


def _charge_party(a, rows, caster):
    """The modal covers the assist badge, but not the nameplates or blue HP bars."""
    if (not _counter(rows) or not _borrowed_key(rows)
            or not borrowed_skills.identify(party.borrowed_name,'',_name(rows,2))
            or (caster!=2 and not re.fullmatch(r'(?:魔术师)?(?:等级\d{1,3})?诸葛孔明', _name(rows,caster)))):
        return ()
    alive = []
    for i,x in enumerate((94,286,478)):
        b,g,r = cv.split(a[386:389,x:x+12].astype(np.int16))
        if (((b>110) & (b>r+60) & (b>g+12)).sum(axis=0)>=2).sum() >= 2:
            alive.append(i)
        elif _name(rows,i):
            return ()  # Do not infer a death from an obscured gauge.
    return tuple(alive) if len(alive)>=2 and caster in alive and 2 in alive else ()


def _charge_target(a, count):
    # No private HP-label template. Count separate portrait columns and
    # require the same living slots as on both previous frames.
    if ((a[106:126,337:431].min(axis=2)>145).sum() < 180
            or (a[130:150,104:649].max(axis=2)<90).mean() < .95):
        return None
    mask = (a[162:293,110:658].max(axis=2)>88)
    cols = (mask.sum(axis=0)>9).astype(np.uint8)[None,:]
    cols = cv.morphologyEx(cols,cv.MORPH_CLOSE,np.ones((1,19),np.uint8))[0]
    runs = np.flatnonzero(np.diff(np.r_[0,cols,0])).reshape(-1,2)
    runs = [(lo,hi) for lo,hi in runs if hi-lo>=24]
    if len(runs)!=count or any(not 55<=hi-lo<=170 for lo,hi in runs):
        return None
    expected = (195,384,573) if count==3 else (290,478)
    if any(abs(110+(lo+hi)//2-x)>32 for (lo,hi),x in zip(runs,expected)):
        return None
    # The attacker is the last live slot. Never tap a gap or a previous 3-unit position.
    lo,hi = runs[-1]
    x = expected[-1]-110
    if lo+10 < x < hi-10 and mask[50:90,x-12:x+12].mean()>.25:
        return expected[-1]
    return None


@dataclass
class Pending:
    slot: int
    actor: str | tuple
    label: str
    start: float
    charging: tuple = ()
    confirmed: bool = False
    support: tuple = ()


class SkillPlan:
    """One instance per battle. Returns at most one action on a fresh frame."""

    def __init__(self):
        self.pending = None
        self.used = {}
        self.cooling = set()
        self.sabers = set()

    def _available(self, key, lit, now):
        if key not in self.used:
            return lit
        if not lit:
            self.cooling.add(key)
        return lit and key in self.cooling and now - self.used[key] >= 45

    def _borrowed(self, a, rows, now):
        if not _third_badge(a, rows):
            return None
        actor = _borrowed_key(rows)
        if actor is None:
            return None
        available = {n for n,x in enumerate(CENTERS[2],1)
                     if self._available((2,actor,n),_lit(a,rows,x),now)}
        meters = [_percent(a,rows,i) for i in range(3)]
        ready = {i for i,v in enumerate(meters) if v==100}
        wave = _wave(rows)
        context = (actor,party.borrowed_role,wave,ready,meters[2],available)
        status = dict(danger=enemy_gauges(a)[0], levels=getattr(party,'borrowed_levels',()),
                      rescue=rescue_single(a,party.own,party.borrowed_role))
        if (status['danger'] and not status['rescue']
                and hold_burst(a,wave,party.own,party.borrowed_role,rows=rows)):
            return None
        sigurd=party.sigurd_duel()
        can_target=bool(_charge_party(a,rows,2))
        waver=False
        for slot in (0,1):
            key = (slot,'waver',1)
            # A lit button alone cannot prove the upgraded damage bonus.
            if (_charge_party(a,rows,slot)
                    and self._available(key,_lit(a,rows,CENTERS[slot][0]),now)):
                waver=True
                if borrowed_skills.waver_target(*context,boost=False,targeted=can_target,sigurd=sigurd,**status):
                    return (3,key,'孔明单充')
        step = borrowed_skills.plan(*context,ciel_duel=party.ciel_duel(),sigurd=sigurd,**status)
        if step:
            skill, label = step
            return (3, (2,actor,skill), label)
        if can_target:
            healthy=(actor==borrowed_skills.KAMA and (2,actor,1) not in self.used
                     and healthy_hp_bar(a,2))
            label=borrowed_skills.target_self(*context,waver=waver,hp_safe=healthy,**status)
            if SELF_TARGET.get(label)==actor:
                return (3,(2,actor,borrowed_skills.targeted_slot(actor)),label)
        return None

    def decide(self, rows, im, now):
        a = normalize(im)
        rows = _rows(rows)
        p = self.pending
        if p and p.support and (p.confirmed or any('技能使用' in s for s,_,_ in rows)):
            if _support_state(rows)!=p.support:
                self.pending = None
                return []
        if p and p.confirmed:
            # Only a verified, recent targeted skill can pass this one chooser.
            chooser = [r for r in rows if r[0]=='请选择对象' and 337<r[1]<431 and 104<r[2]<127]
            if (a is None or not 0<=now-p.start<=12
                    or PROTECTED.search(''.join(s for s,x,y in rows if (s,x,y) not in chooser))):
                self.pending = None
                return []
            if not chooser:
                if (screen(rows,a) in ('battle','cards','formation','support')
                        or (_prompt(rows,a,None) and not _target_prompt(p,rows))):
                    self.pending = None
                return []
            if len(chooser)!=1 or _charge_party(a,rows,p.slot)!=p.charging:
                self.pending = None
                return []
            x = _charge_target(a,len(p.charging))
            if x is None:
                return []
            self.pending = None
            return [('技能指定第3位',x,232)]
        if a is None or PROTECTED.search(''.join(s for s, _, _ in rows)):
            self.pending = None
            return []
        if self.pending:
            p = self.pending
            if not 0 <= now-p.start <= 12:
                self.pending = None
            elif p.charging:
                if _prompt(rows,a,None):
                    if (_charge_party(a,rows,p.slot)==p.charging
                            and (p.label==borrowed_skills.KAMA_OC
                                 or not any(re.search('负面效果|自身退场|生命值减少|换装宝具',s)
                                            for s,_,_ in rows))):
                        if _target_prompt(p,rows):
                            p.confirmed = True
                            return [('确认技能',510,254)]
                        if p.slot==2:
                            if now-p.start<1.4:
                                return []
                            self.pending=None
                            return [('取消未发起技能',255,254)]
                    self.pending = None
                elif now-p.start>=1.4 and screen(rows,a)=='battle':
                    self.pending = None
                return []
            elif isinstance(p.actor, tuple) and _prompt(rows, a, None):
                # The dialog covers the badge. Bind the pending slot to a
                # fresh name and class reading as well as the skill title.
                if (p.slot != 2 or _borrowed_key(rows) != p.actor
                        or _unsafe_borrowed_effect(p, rows)):
                    self.pending = None
                    return []
                if borrowed_skills.matches(p.label,rows):
                    self.pending = None
                    return [('确认技能', 510, 254)]
                if now-p.start >= 1.4:
                    self.pending = None
                    return [('取消未发起技能', 255, 254)]
                return []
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
        waiting = (party.goetia_opening(party.quest_key)
                   or party.wait_on_russia_hud(party.quest_key,rows))
        for slot, centers in enumerate(CENTERS):
            if (slot==2 and not party.own and party.borrowed_name
                    and party.borrowed_role in ('single','aoe')):
                self.sabers.discard(slot)
                if waiting:
                    continue
                candidate = self._borrowed(a, rows, now)
                if candidate:
                    choices.append(candidate)
                continue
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
                if not self._available(key, bool(icon), now):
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
                if waiting and (actor,skill) not in (('waver',2),('ibaraki',3)):
                    continue
                if priority is not None:
                    choices.append((priority, key, label))
        if not choices:
            return []
        _, key, label = min(choices)
        slot, actor, skill = key
        self.pending = Pending(slot, actor, label, now)
        if (actor=='waver' and skill==1) or SELF_TARGET.get(label)==actor:
            self.pending.charging = _charge_party(a,rows,slot)
        if self.pending.charging or isinstance(actor,tuple):
            self.pending.support = _support_state(rows)
        self.used[key] = now
        self.cooling.discard(key)
        return [(label if isinstance(actor,tuple) else '技能'+label, CENTERS[slot][skill-1], 349)]
