"""Conservative, one-step-at-a-time NP preparation for the borrowed attacker."""
import re
import unicodedata

from borrowed_catalog import ALIASES, RULES
from tactics import early_np

PREFIX = '技能助战·'
CLASSES = dict(剑士='saber', 弓兵='archer', 枪兵='lancer', 骑兵='rider',
               魔术师='caster', 暗匿者='assassin', 狂战士='berserker', 身披角色者='pretender',
               裁定者='ruler', 复仇者='avenger', 月之癌='moonCancer', 月癌='moonCancer', 他人格='alterEgo', 兽='beastEresh')


def norm(text):
    return re.sub(r'[^一-鿿a-z0-9]', '', unicodedata.normalize('NFKC', text).lower())


def has_plan(name, cls):
    """May suppress icon-only guesses, never sufficient to approve a skill."""
    label = norm(name)
    return bool(label) and any((not cls or key[1] == cls) and RULES[key]
                               and label in map(norm, aliases)
                               for key, aliases in ALIASES.items())


def identify(name, cls, display):
    """Bind the chosen support to the live HUD. A name alone is insufficient."""
    text = norm(display)
    seen = next((value for label, value in CLASSES.items() if text.startswith(label)), '')
    if not name or (cls and seen and cls != seen):
        return None
    cls = cls or seen
    live = re.split(r'\d+', text)[-1]
    matches = [k for k, aliases in ALIASES.items() if k[1] == cls and RULES[k]
               and norm(name) in map(norm, aliases) and live in map(norm, aliases)]
    return matches[0] if len(matches) == 1 else None


OZYMANDIAS = ('奥斯曼狄斯', 'rider')
ARCHER_ARTORIA = ('阿尔托莉雅·潘德拉贡', 'archer')
KINTOKI = ('坂田金时', 'berserker')
EURYALE = ('尤瑞艾莉', 'archer')
ORION = ('俄里翁', 'archer')
NAPOLEON = ('拿破仑','archer')
KAMA = ('迦摩', 'assassin')
KAMA_OC = PREFIX+'女神的恩惠'
LILITH = ('莉莉丝', 'berserker')
PHANTASMOON = ('Phantasmoon', 'pretender')
CIEL = ('谜之代行者C.I.E.L', 'moonCancer')


def kintoki_waver(percent, self_ready):
    # Waver gives 30. Animal Communication gives 30–50. Where the
    # latter alone could suffice, try it and measure before adding more.
    return 70 <= percent < 100 or (self_ready and 20 <= percent < 50)


# Only use a level curve checked for this skill. Other skills retain their
# reviewed floor, even if the name or class looks similar.
_CURVES = {
    '地球心律': 1, '吻魔': 2, '可能性之光': 1,
    '如丑陋之恋': 2,
    '动物会话': 2, '沙滩启示录': 2, '渴望的魅力': 1, '龙之心': 1,
    '千里眼（超越）': 1, '闪耀之路': 1, '天魔波旬': 2, '民之睿智': 2,
}


def level_bonus(levels, slot):
    if not isinstance(levels, (list, tuple)) or len(levels) != 3 or slot not in (1,2,3):
        return None
    level = levels[slot-1]
    if type(level) is not int or not 1 <= level <= 10:
        return None
    return 10 if level == 10 else level-1


def charge_amount(key, slot, title, floor, levels):
    bonus = level_bonus(levels, slot)
    if bonus is None:
        # A borrowed Kintoki may have 50%. Re-read after the cast, never
        # assume the gauge is full on the strength of this estimate.
        return 50 if key == KINTOKI and slot == 2 else floor
    if key==EURYALE and slot==1 and title=='汲取':
        return 18 + 9*bonus//10
    return floor + _CURVES.get(title, 0)*bonus


def _rules(key, role, wave, sigurd):
    # Only a verified lone male enemy permits the enemy-targeted drain.
    # Its chance to reduce enemy charge is never used in survival decisions.
    base=RULES[key]
    if sigurd and role=='single' and wave==3:
        if key==EURYALE:
            return [*base, (1, ('汲取',), 'charge', 1, 18)]
        if key==ORION:
            return [*base, (2, ('移情别恋之楔',), 'buff', 1, 0)]
    return base


def castoria_charge(levels):
    # Unknown levels use the minimum. Do not count the NP gain buff as NP.
    return 20 + (level_bonus(levels,1) or 0), 10 + (level_bonus(levels,2) or 0)


def targeted_slot(key):
    if key == KAMA:
        return 1
    return 3 if key == PHANTASMOON else 2


def target_self(key, role, wave, ready, percent, available, *, levels=(), waver=False,
                danger=False, rescue=False, hp_safe=False):
    """Verified targeted skills only. Caller must also verify the ally chooser."""
    if (wave not in (1,2,3) or targeted_slot(key) not in available or
            not may_fire(key,role,wave,ready,danger,rescue)):
        return None
    if key == KAMA and role == 'single' and wave == 3 and 2 in ready:
        # Raise OC on her own Quick NP after the attack buff. Never budget
        # this as flat NP or trade max HP when preparing a rescue strike.
        if hp_safe and not (danger or rescue or 2 in available):
            return KAMA_OC
    if key == PHANTASMOON and 2 in ready and not {1,2}.intersection(available):
        return PREFIX+'Blue Glass Moon'
    if key == ('伊吹童子','berserker') and 2 in ready:
        return PREFIX+'夏日啦啦队队长'
    if key == ('斯卡哈','lancer') and (2 in ready or (not waver and 80 <= percent < 100)):
        # The old skill also boosts Quick but gives no NP. Always re-read.
        return PREFIX+'原初之卢恩' if 2 in ready else PREFIX+'原初之卢恩补充'
    if key == ('摩根','berserker') and 2 not in ready:
        lake = 10 + (level_bonus(levels,2) or 0)
        charisma = 20 + (level_bonus(levels,1) or 0) if 1 in available else 0
        missing = 100-percent
        if charisma < missing <= charisma + lake + (30 if waver else 0):
            if not waver or missing > charisma+30:
                return PREFIX+'湖之加护/阿瓦隆妖精'
    return None


def may_fire(key, role, wave, ready, danger, rescue):
    if not RULES.get(key) or role not in ('single', 'aoe'):
        return False
    return wave not in (1,2) or 2 in early_np(set(ready) | {2}, wave, False, role, [1],
                                             danger, rescue=rescue)


def opening_skill(key, available, full):
    """Read the resulting meter before allocating another servant's NP charge."""
    if key == OZYMANDIAS and 3 in available and (not full or 2 in available):
        # The one-turn success buff also matters when the gauge is full.
        return 3, PREFIX+'太阳神的加护'
    if key == ARCHER_ARTORIA and 1 in available:
        # Both versions boost Arts. Never assume the upgraded charge.
        return 1, PREFIX+'夏日水花飞溅！'
    if key == PHANTASMOON and 1 in available:
        return 1, PREFIX+'地球心律'
    return None


def waver_target(key, role, wave, ready, percent, available, *, danger=False,
                 rescue=False, levels=(), boost=False, targeted=False, sigurd=False):
    """Allocate one verified targeted charge. A new frame plans the next cast."""
    if wave not in (1,2,3) or not may_fire(key,role,wave,ready,danger,rescue):
        return False
    if 2 in ready:
        return bool(boost and wave == 3)
    if not 0 <= percent < 100:
        return False
    if key == KINTOKI and level_bonus(levels,2) is None:
        return kintoki_waver(percent,2 in available)
    if opening_skill(key, available, False):
        return False
    pool = [(charge_amount(key, slot, titles[0], floor, levels), kind)
            for slot, titles, kind, _, floor in _rules(key,role,wave,sigurd) if floor and slot in available]
    missing = 100 - percent
    # Only a profile able to verify and select a friendly target can
    # follow this with Primordial Rune. Check the meter after both.
    if targeted and key == ('斯卡哈','lancer') and 2 in available and 30 < missing <= 50:
        return True
    if any(n >= missing and kind == 'mixed' for n,kind in pool):
        return False
    if missing <= 30:
        return True
    # If self-charge alone suffices, keep Waver for the next wave.
    return any(n < missing <= n+30 for n,_ in pool) and not any(n >= missing for n,_ in pool)


def master_bridge(key, role, wave, ready, percent, available, *, levels=(), waver=False, sigurd=False):
    # Try Spiritron Transfer only when precisely these 20 points unlock
    # a final-wave NP. Never budget an unverified support skill or level.
    if (wave != 3 or 2 in ready or not 0 <= percent < 80
            or not may_fire(key,role,wave,ready,False,False)):
        return False
    if opening_skill(key, available, False):
        return False
    if key == PHANTASMOON:
        return 80 <= percent + (30 if waver else 0) + (20 if 2 in available else 0) < 100
    charges = [0]
    for slot, titles, _, _, floor in _rules(key,role,wave,sigurd):
        if (floor and slot in available and (titles[0] in _CURVES or key==EURYALE)
                and level_bonus(levels,slot) is not None):
            charges.append(charge_amount(key,slot,titles[0],floor,levels))
    total = percent + (30 if waver else 0) + max(charges)
    return 80 <= total < 100


def plan(key, role, wave, ready, percent, available, danger=False, *, rescue=False, levels=(),
         ciel_duel=False, sigurd=False, ally_damage=False):
    """Use the same wave policy as card selection. Re-read NP after each tap."""
    if not may_fire(key,role,wave,ready,danger,rescue):
        return None
    full = 2 in ready
    if not full and (wave == 0 or not 0 <= percent < 100):
        return None
    opener = opening_skill(key, available, full)
    if opener:
        return opener
    if key == OZYMANDIAS and 2 in available:
        return 2, PREFIX+'皇帝特权'
    if ciel_duel and key==CIEL and role=='single' and wave==3:
        # Mana Factory grants NP at turn end. Do not include it in the
        # current gauge. Blood Ring redraws the hand for Ciel and charges
        # 30–50%; re-read before allocating Waver or the mystic code.
        if 1 in available:
            return 1, PREFIX+'人类魔力工厂'
        if not full and 3 in available:
            return 3, PREFIX+'原理血戒'
        # Even short of 100, her Busters can now build the remaining NP.
        if 2 in available:
            return 2, PREFIX+'相位滑剑'
    if key == KINTOKI and role == 'single':
        # With an empty meter after an early NP, healing must not wait
        # for the next burst. Do not cancel a ready early-wave rescue NP
        # by healing out of the threshold before the attack.
        if 3 in available and ((full and wave == 3) or (not full and rescue)):
            return 3, PREFIX + '天性的肉体'
    candidates = []
    for slot, titles, kind, turns, amount in _rules(key,role,wave,sigurd):
        if slot not in available:
            continue
        if full:
            if kind == 'charge':
                continue
            priority = -turns  # longer buffs first, one-turn boosts last
        else:
            floor = amount
            amount = charge_amount(key, slot, titles[0], floor, levels)
            # In the last wave, use a verified self battery if it could
            # finish the bar. The upper bound never authorizes an NP,
            # another unit's charge, or a one-turn damage buff.
            if wave == 3 and kind == 'charge' and level_bonus(levels,slot) is None:
                amount = floor + 10 * _CURVES.get(titles[0],0)
            if not amount or percent + amount < 100:
                continue
            priority = (kind != 'mixed', amount)
        candidates.append((priority, slot, titles))
    # The first damage dealer can use Napoleon's team ATK and NP buffs
    # even when the guest can't fire. A ready Waver alone isn't a burst.
    if (not candidates and key==NAPOLEON and wave==3 and role=='aoe'
            and ally_damage and 0 in ready and not full):
        for slot,titles,kind,_,_ in RULES[key]:
            if kind=='buff' and slot in available:
                return slot,PREFIX+'/'.join(titles)
    if not candidates:
        return None
    _, slot, _ = min(candidates, key=lambda row: row[0])
    allowed = [title for _, s, titles in candidates if s == slot for title in titles]
    return slot, PREFIX + '/'.join(allowed)


def kama_effect(rows):
    """Only the reviewed single-target 1000 max-HP cost plus OC and self-heal."""
    effect = norm(''.join(s for s,x,y in rows if 147 < x < 644 and 165 <= y < 232))
    cost = r'己方单体(?:的)?最大(?:hp|生命值)减少1000(?!\d)'
    oc = r'(?:使用宝具时|宝具使用时)(?:的)?充能阶段(?:上升|提升)1(?:级|阶段)'
    heal = r'自身(?:的)?(?:hp|生命值)(?:回复|恢复)'
    rest, count = re.subn(cost,'',effect)
    return bool(count == 1 and re.search(oc,rest) and re.search(heal,rest)
                and not re.search('退场|减少|扣除|即死|牺牲|换装宝具|其他己方|己方全体|消耗',rest)
                and rest.count('负面效果') <= 1)


def matches(label, rows):
    """Require an exact title, including qualifiers, ignoring only rank/level."""
    if not label.startswith(PREFIX):
        return False
    allowed = {norm(t) for t in label[len(PREFIX):].split('/') if t}
    # A four-line description can start at y=170. Use the cooldown as
    # the title baseline and retain every qualifier on that line.
    baseline = [y for s,x,y in rows if '充能时间' in s and 482<x<649 and 137<y<164]
    if len(baseline)!=1:
        return False
    titles = [s for s,x,y in sorted(rows,key=lambda r:r[1])
              if 158<x<475 and 133<y<165 and abs(y-baseline[0])<=9]
    if not titles:
        return False
    title = unicodedata.normalize('NFKC', ''.join(titles)).replace(' ', '')
    title = re.sub(r'(?:等级|Lv\.?)\d{1,2}$', '', title, flags=re.I)
    # XEX belongs to the title even when OCR omits the separate rank.
    # Try the complete title before removing a single trailing rank.
    if norm(title) not in allowed:
        title = re.sub(r'(?:EX|[A-E])[-+]*$', '', title, flags=re.I)
    return norm(title) in allowed and (label != KAMA_OC or kama_effect(rows))
