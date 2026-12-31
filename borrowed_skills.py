"""Conservative, one-step-at-a-time NP preparation for the borrowed attacker."""
import re
import unicodedata

from borrowed_catalog import ALIASES, RULES
from tactics import early_np

PREFIX = '技能助战·'
CLASSES = dict(剑士='saber', 弓兵='archer', 枪兵='lancer', 骑兵='rider',
               魔术师='caster', 暗匿者='assassin', 狂战士='berserker',
               裁定者='ruler', 复仇者='avenger', 月之癌='moonCancer', 月癌='moonCancer', 他人格='alterEgo', 兽='beastEresh')


def norm(text):
    return re.sub(r'[^一-鿿a-z0-9]', '', unicodedata.normalize('NFKC', text).lower())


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


KINTOKI = ('坂田金时', 'berserker')


def kintoki_waver(percent, self_ready):
    # Waver gives 30. Animal Communication gives 30–50. Where the
    # latter alone could suffice, try it and measure before adding more.
    return 70 <= percent < 100 or (self_ready and 20 <= percent < 50)


def plan(key, role, wave, ready, percent, available, danger=False, *, rescue=False):
    """Use the same wave policy as card selection. Re-read NP after each tap."""
    if not RULES.get(key) or role not in ('single', 'aoe'):
        return None
    if wave in (1, 2) and 2 not in early_np(set(ready) | {2}, wave, False, role, [1], danger, rescue=rescue):
        return None
    full = 2 in ready
    if not full and (wave == 0 or not 0 <= percent < 100):
        return None
    if key == KINTOKI and role == 'single':
        if full and wave == 3 and 3 in available:
            # HP recovery and resistance, not a damage multiplier. Do not
            # undo a low-HP early-wave NP decision by healing before it.
            return 3, PREFIX + '天性的肉体'
        if not full and 2 in available and percent >= 50:
            return 2, PREFIX + '动物会话'
    candidates = []
    for slot, titles, kind, turns, amount in RULES[key]:
        if slot not in available:
            continue
        if full:
            if kind == 'charge':
                continue
            priority = -turns  # longer buffs first, one-turn boosts last
        else:
            if not amount or percent + amount < 100:
                continue
            priority = (kind != 'mixed', amount)
        candidates.append((priority, slot, titles))
    if not candidates:
        return None
    _, slot, _ = min(candidates, key=lambda row: row[0])
    allowed = [title for _, s, titles in candidates if s == slot for title in titles]
    return slot, PREFIX + '/'.join(allowed)


def matches(label, rows):
    """Require an exact title, including qualifiers, ignoring only rank/level."""
    if not label.startswith(PREFIX):
        return False
    allowed = {norm(t) for t in label[len(PREFIX):].split('/') if t}
    titles = [s for s, x, y in rows if 158 < x < 475 and 133 < y < 172]
    if not titles or not any('充能时间' in s and 482 < x < 649 and 133 < y < 172
                             for s, x, y in rows):
        return False
    title = unicodedata.normalize('NFKC', ''.join(titles)).replace(' ', '')
    title = re.sub(r'(?:等级|Lv\.?)\d{1,2}$', '', title, flags=re.I)
    title = re.sub(r'(?:EX|[A-E])[-+]*$', '', title, flags=re.I)
    return norm(title) in allowed
