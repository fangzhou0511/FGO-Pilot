"""Read only the visible quest and support rows. Coordinates refer to 768 x 432."""
import json
import logging
import re
import unicodedata
import story_guests
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import cv2 as cv
import numpy as np
from roster import CAMELOT_CLASSES, COUNTERS as COUNTER, REVERSED, RULER_GIFT, camelot_score, duel_bonus

ROOT = Path(__file__).resolve().parent
info = logging.getLogger('grind').info
mode, enemy, tries, own = 'aoe', '', 0, False
quest_key, waves, borrowed_role = '', 0, ''
scene_key, borrowed_name, borrowed_class = '', '', ''
borrowed_levels = ()
borrowed_form = ''
WAR = {
    106: ('卡美洛', '第六特异点', '神圣圆桌'), 107: ('巴比伦', '第七特异点', '绝对魔兽'),
    108: ('所罗门', '终局特异点', '冠位时间神殿'), 300: ('序／2018',),
    301: ('阿纳斯塔西娅', '永久冻土'), 302: ('诸神黄昏', '无间冰焰'),
    303: ('人智统合', '统合真国'), 304: ('由伽', '创世灭亡'),
    305: ('亚特兰蒂斯', '神代巨神'), 306: ('奥林波斯', '星间都市'),
    307: ('平安京', '地狱界曼荼罗'), 308: ('阿瓦隆', '妖精圆桌'),
}
def read_index(name, default):
    path=ROOT/name
    return json.loads(path.read_text('utf-8-sig')) if path.exists() else default


BOSSES = read_index('bosses.json',{})
SPOTS = read_index('quest_spots.json',{'quests':{}})
PHASE_SPOTS = read_index('phase_spots.json',{})
preferences={}
preferred_masters={}
fixed_party=False
QUESTS = SPOTS['quests']
TABS = dict(saber=95, archer=136, lancer=177, rider=217, caster=257, assassin=298,
            berserker=338, avenger=380, alterEgo=380, moonCancer=380)
WITH_RECOMMENDED = dict(saber=126, archer=163, lancer=199, rider=236, caster=272,
                        assassin=309, berserker=345, avenger=382, alterEgo=382, moonCancer=382)
AVENGER_DUELS=frozenset(('1000709-3','1000714-5','1000715-5','1000715-6'))
SERPENT_DUELS=frozenset(('1000711-2','1000712-4'))
TIAMAT_DUELS=frozenset(('1000721-5','1000721-6'))
SHUFFLE_DUELS={'1000720-4':('saber',576919),'1000720-5':('ushiChaosTide',189260),
                '1000720-6':('saber',528055)}
SOLOMON_DUELS=frozenset(('1000802-1','1000802-2','1000802-3','1000818-2','1000821-1',
                         *(f'{n}-1' for n in range(1000830,1000837))))
FUTURE_PAIR=frozenset(('1000819-2','1000825-2'))
FUTURE_KEY='solomon/12-2'
OPENING_PAIR=frozenset(('1000819-1','1000825-1'))
OPENING_KEY='solomon/12-1'
BABYLONIA_DUELS=AVENGER_DUELS|SERPENT_DUELS|TIAMAT_DUELS
# Beast II has neutral class affinity. These are mechanics, not counters:
# anti-Divine damage for Scathach, defense down and Divine stun for Enkidu.
TIAMAT_LANCERS={'斯卡哈':'贯穿死翔之枪','恩奇都':'世人啊冀以锁系神明'}
# Atlas CN nice_servant traits, keyed by class and normalized CN identity.
# Only audited, non-Good single-target attackers may challenge the winged serpent.
# 600500 (Jack) is 雾都弃子 in CN. 700100 has alignmentMadness.
SERPENT_DPS={
    'assassin':frozenset(('迦摩','雾都弃子','山中老人','卡米拉','燕青','静谧哈桑','咒腕哈桑',
                         '百貌哈桑','佐佐木小次郎','卫宫assassin','望月千代女','李书文',
                         '周照','冈田以藏','夏尔亨利桑松','洛库斯塔','河上彦斋')),
    'berserker':frozenset(('赫拉克勒斯','弗拉德三世','库丘林alter','茨木童子','土方岁三',
                          '谜之女主角xalter','森长可','鬼女红叶','伽拉忒亚','克里姆希尔德',
                          '莎乐美','静希草十郎','虎狼','阿塔兰忒alter','莉莉丝')),
}


def recommended_tab(im):
    """Compare the edges of eight diamonds. A 推荐 tab moves ALL from 55 to 91."""
    if im is None or im.shape[:2] != (432,768):
        return False
    bar=cv.cvtColor(im[54:101,:420],cv.COLOR_BGR2GRAY)
    def strength(centers):
        dy=np.arange(-11,12)[:,None,None,None]
        x=np.array(centers)[None,:,None,None]+(16-abs(dy))*np.array([-1,1])[None,None,:,None]
        return bar[23+dy,x+np.arange(-1,2)].max(axis=-1).mean()
    compact=strength([91,126,163,199,236,272,309,345])
    return compact>130 and compact>strength([95,136,177,217,257,298,338,380])+15


def tab_x(im, cls):
    if recommended_tab(im):
        return WITH_RECOMMENDED.get(cls,91)
    if im is None or cls not in TABS or cls in ('berserker','avenger','alterEgo','moonCancer') or not (ROOT/'samples/support.png').is_file():
        return TABS.get(cls,55)
    x=TABS[cls]
    data=np.fromfile(ROOT/'samples'/'support.png',dtype=np.uint8)
    ref=cv.imdecode(data,cv.IMREAD_COLOR) if data.size else None
    if ref is None:
        return x
    ref=cv.resize(ref,(768,432),interpolation=cv.INTER_AREA)
    _,value,_,(u,_)=cv.minMaxLoc(cv.matchTemplate(im[58:96,x-23:x+51],ref[68:86,x-8:x+8],cv.TM_CCOEFF_NORMED))
    return x-23+u+8 if value>.77 else x


@lru_cache(3)
def _load_portraits(path, number, modified):
    # Key the cache by file and timestamp so recalibration takes effect at once.
    data = np.fromfile(path, dtype=np.uint8)
    image = cv.imdecode(data, cv.IMREAD_COLOR) if data.size else None
    if image is None or image.shape[:2] != (432,768) or not _selected(image,number):
        return ()
    refs = tuple(image[135:189,x-29:x+29].copy() for x in (80,200))
    # A solid-colour template makes TM_CCOEFF_NORMED report a perfect match.
    return refs if all(ref.std(axis=(0,1)).max()>3 for ref in refs) else ()


def _portraits(number):
    names={1:'frame522.png',11:'nordicXI.png',12:'lordXII.png',13:'lordXIII.png',14:'ibuki_party.png',15:'frame521.png'}
    path=ROOT/'samples'/names[number]
    try:
        return _load_portraits(path,number,path.stat().st_mtime_ns)
    except (OSError,cv.error):
        return ()


def _ibuki_ready():
    return (ROOT/'samples/ibuki_ready').is_file() and bool(_portraits(14))


def _can_switch():
    return (preferences.get('auto_party',True) and not fixed_party and preferences.get('party',1)==1
            and all((ROOT/'samples'/f'frame{i}.png').is_file() for i in (521,522)))


def lord_route():
    key=_auto_encounter()
    q=BOSSES.get(key,{})
    if (key=='3000320-4' and mode=='single' and enemy=='assassin' and not fixed_party
            and preferences.get('support','auto')=='auto' and _can_switch()
            and (ROOT/'samples/lord_ready').is_file() and len(_portraits(13))==2):
        return 13
    if (not key or fixed_party or preferences.get('support','auto')!='auto'
            or not _can_switch() or q.get('war',0)<301 or q.get('waves') not in (2,3)
            or russia_mixed() or russia_finale() or napoleon_required() or sigurd_duel() or shuffled_guest()
            or not (ROOT/'samples/lord_ready').is_file()):return 0
    last=q.get('end',[])
    if not last or any(c not in ('saber','lancer','rider','caster','assassin','berserker') for _,c,_ in last):return 0
    number=13 if len(last)==1 and mode=='single' else 12 if len(last)>1 and mode=='aoe' else 0
    return number if number and _portraits(number) else 0

def mayall_caster():
    return (_auto_encounter()=='3000320-4' and not own and borrowed_class=='caster'
            and borrowed_role=='aoe' and borrowed_name in ('水妃摩根','雨之魔女梣'))

def olga_team():
    return (not own and borrowed_class=='unBeastOlgaMarie' and borrowed_role=='aoe'
            and norm(borrowed_name)=='u奥尔加玛丽' and lord_route()==12)


def lord_team():
    if olga_team():return 12
    if mayall_caster():return lord_route()
    if own or borrowed_name not in ('坂田金时','领主洛格雷斯'):return 0
    number=lord_route()
    if number==13 and (borrowed_name,borrowed_class,borrowed_role)==('坂田金时','berserker','single'):return 13
    if number==12 and (borrowed_name,borrowed_class,borrowed_role)==('领主洛格雷斯','saber','aoe'):return 12
    return 0

OLYMPUS_MASH=('3000602-1','3000602-2','3000602-3')
mash_required_for=''

def mash_required():
    key=_auto_encounter()
    return bool(key and (key in OLYMPUS_MASH or key==mash_required_for))

def formation(im):
    requested=preferences.get('party',1)
    ibuki = borrowed_role=='ibuki_castoria'
    if (borrowed_role=='castoria' and own and preferences.get('support','auto')=='auto'
            and (_auto_encounter() in BABYLONIA_DUELS or _auto_encounter()=='1000818-2') and not _can_switch()):
        # The XV party was required at selection. Do not launch another team
        # if a template disappears while the support screen is closing.
        return []
    if ibuki and own and (not _ibuki_ready() or not _can_switch()):
        # A marker removed after support selection must not silently start XV.
        return []
    if not _can_switch():
        return saved_party(im,requested)
    number = 14 if (ibuki and own) or ibuki_single_guest() else 15 if own else 1
    number=lord_team() or number
    if mash_required():
        number=11
    if _auto_encounter()=='3000207-4' and napoleon_required():
        if borrowed_name!='拿破仑':return []
        number=11
    refs = _portraits(number)
    if not refs:
        return []
    if not _selected(im,number):
        label = {11:'切换玛修队',12:'切换双领主队',13:'切换领主金时队',14:'切换水伊吹队',15:'切换大公队',1:'切换群攻队'}[number]
        return [(label,279+15*(number-1),30)]
    for x, ref in zip((80, 200), refs):
        region = im[121:206, x-47:x+47]
        if cv.matchTemplate(region, ref, cv.TM_CCOEFF_NORMED).max() < .83:
            return []
    return [('开始任务', 700, 403)]


def _selected(im,number):
    x=279+15*(number-1)
    b,g,r=cv.split(im[26:34,x-5:x+6])
    return ((g>145)&(r>184)&(b<135)).sum()>=6


def saved_party(im, number):
    if _selected(im,number):
        return [('开始任务',700,403)]
    return [('切换已存队伍',279+15*(number-1),30)]


def norm(s):
    return re.sub(r'[^一-鿿a-z0-9]', '', unicodedata.normalize('NFKC', s).lower())


def _progress(im, pt):
    # The marker bobs vertically. Measure completed blue chevrons, not the
    # section number, AP value or blue panel edge on the left.
    y = pt[1] + 54
    if y < 12 or y+12 > im.shape[0]:
        return None
    b, g, r = cv.split(im[y-12:y+12, 515:646])
    mask = ((b.astype(int)-r > 65) & (g > 95) & (b > 180)).astype('uint8')
    _, _, stats, _ = cv.connectedComponentsWithStats(mask)
    return 1 + sum(1 for _, _, w, h, a in stats[1:] if a > 42 and h >= 10 and 5 <= w <= 24)


def _map_id(headers):
    text = norm(headers)
    matches = {k for k, labels in WAR.items() if any(norm(t) in text for t in labels)}
    if text in ('秦', 'sin'):
        matches.add(303)
    return matches.pop() if len(matches) == 1 else 0


retry_stage = ''
retry_support = ''


def retry_key(state):
    if state.get('activity')!='战败' or state.get('mode') not in ('single','aoe'):
        return ''
    return restored_scene(dict(state,activity='结算'))


def restored_scene(state):
    """Recover location only. A settled fight cannot restore the old party."""
    key=state.get('key','')
    base,_,part=key.partition('-')
    q=QUESTS.get(base,{})
    if not part.isdecimal() or preferences.get('mode','story')!='story':
        return ''
    phase=int(part)
    if state.get('activity')=='结算':
        return key if phase in q.get('phases',()) and encounter(key) else ''
    if state.get('activity') in ('选关','编队','战斗','出战','剧情') and phase in q.get('story',()):
        return key
    return ''


def next_phase_spot(war):
    """Only advance within a known quest. Chapter changes require a visible marker."""
    if not war or preferences.get('mode','story')!='story':
        return ''
    base,_,part=(scene_key or quest_key).partition('-')
    q=QUESTS.get(base,{})
    if not part.isdecimal() or q.get('war')!=war:
        return ''
    current=int(part)
    if not {current,current+1}<=set(q.get('phases',())):
        return ''
    return PHASE_SPOTS.get(f'{base}-{current+1}',q.get('spot',''))


def _candidates(title, war, section, phase, spot=''):
    if phase is None:
        return []
    if war and section is not None:
        title=re.sub(r'(?<=[一-鿿])qu[l1i]?est$', '', title)
    scores = []
    for key, q in QUESTS.items():
        if war and q['war'] != war:
            continue
        if section is not None and q['section'] != section:
            continue
        name = norm(q['title'])
        score = 1 if title and title == name else SequenceMatcher(None, title, name).ratio()
        scores.append((score, key))
    if not scores:
        return []
    scores.sort(reverse=True)
    score, key = scores[0]
    expected=norm(QUESTS[key]['title'])
    if len(expected)<=3 and title.startswith(expected) and len(title)>len(expected):
        return []  # Ambiguous extra words on short names can inflate fuzzy scores.
    tied = [k for s,k in scores if s >= score-.06]
    if len({QUESTS[k]['title'] for k in tied}) != 1:
        return []
    if score < (.68 if war and section is not None else .85):
        if title or not (war and section is not None and len(scores) == 1):
            return []
    # Ensure a phase exists before deciding which of two same-title quests
    # is active. Story phases must remain in contention to avoid false battles.
    result = []
    for k in tied:
        q = QUESTS[k]
        if phase not in q['phases']:
            continue
        if spot and norm(q['spot']) != norm(spot):
            # A section may move across the map. Only accept a different
            # location for the exact CN phase within the observed war.
            moved = PHASE_SPOTS.get(f'{k}-{phase}')
            if not war or not moved or norm(moved) != norm(spot):
                continue
        if k == '3001009' and not (war == 308 and title == '终' and spot == '空洞'):
            continue
        result.append(f'{k}-{phase}')
    return result


def _lookup(title, war, section, phase, spot=''):
    choices = _candidates(title, war, section, phase, spot)
    return choices[0] if len(choices) == 1 and choices[0] in BOSSES else ''


def _future_boss(q):
    return (q.get('war')==108 and q.get('section')==12 and q.get('phase')==2
            and q.get('title')=='未来' and q.get('waves')==1 and q.get('total')==2
            and [(c,hp) for _,c,hp in q.get('end',[])]==[('beastI',1500000)])


def _opening_record():
    # Both routes show the same phase in the client. One data row can be
    # empty, so require positive identification from the actual battle row.
    battle=BOSSES.get('1000819-1',{})
    alt=BOSSES.get('1000825-1',{})
    for index,row in enumerate((battle,alt)):
        if not (row.get('war')==108 and row.get('section')==12 and row.get('phase')==1
                and row.get('total')==2 and row.get('title')=='未来'):
            return {}
        if index and row.get('end')==[] and row.get('waves') in (0,1):
            continue
        if (row.get('waves')!=1
                or [(c,hp) for _,c,hp in row.get('end',[])]!=[('beastI',1000000)]):
            return {}
    return battle


def goetia_opening(key):
    return key==OPENING_KEY and bool(_opening_record())


def encounter(key):
    if key==OPENING_KEY:
        return _opening_record()
    if key!=FUTURE_KEY:
        q=BOSSES.get(key,{})
        # The seven one-off finales carry raid IDs 30..36 in the source,
        # but the game shows story sections 3..9. Preserve the actual keys.
        if (q.get('war')==108 and re.fullmatch(r'100083[0-6]-1',key)
                and q.get('section')==30+int(key[6])):
            return dict(q,section=3+int(key[6]))
        return q
    # CN has two identical chapter 12 rows. Share the strategy and the
    # retry counter, without claiming to know which record we clicked.
    if all(_future_boss(BOSSES.get(k,{})) for k in FUTURE_PAIR):
        return BOSSES['1000819-2']
    return {}


# One Assassin instead of eight Lancers or nine Berserkers. Both choices
# precede the fight. The exact pair of story buttons is checked separately.
RUSSIA_BRANCHES={
    (8,'火酒',1,'雪间之路'):('3000110-1','3000109-1',468457,'lancer',8),
    (16,'采伐与挖掘与建造',2,'大溪谷之堡垒'):('3000118-2','3000119-2',489628,'berserker',9),
}


def russia_branch(choices, section, title, phase, spot):
    route=RUSSIA_BRANCHES.get((section,title,phase,spot))
    if (not route or preferences.get('mode','story')!='story' or preferences.get('enemy')
            or preferences.get('support','auto')!='auto'):
        return ''
    selected,other,hp,group_class,count=route
    if set(choices)!={selected,other}:
        return ''
    duel,group=BOSSES.get(selected,{}),BOSSES.get(other,{})
    if any(q.get('war')!=301 or q.get('section')!=section or q.get('phase')!=phase
           or q.get('title')!=title or q.get('waves')!=1 for q in (duel,group)):
        return ''
    if ([(c,h) for _,c,h in duel.get('end',[])]!=[('assassin',hp)]
            or [c for _,c,_ in group.get('end',[])]!=[group_class]*count):
        return ''
    return selected


def plan(rows, im, pt):
    global mode, enemy, tries, own, quest_key, waves, borrowed_role, scene_key, borrowed_name, borrowed_class, borrowed_levels
    global borrowed_form
    borrowed_form = ''
    borrowed_levels = ()
    mode, enemy, tries, own = 'aoe', '', 0, False
    borrowed_role, quest_key, waves = '', '', 0
    scene_key, borrowed_name, borrowed_class = '', '', ''
    headers = ''.join(s for s, x, y in rows if y < 55 and x > 450)
    war = _map_id(headers)
    section = next((int(m[1]) for s, x, y in rows if 350 < x < 480 and abs(y-pt[1]-56) < 24
                    and (m := re.search(r'第(\d+)节', s))), None)
    title = norm(''.join(s for s, x, y in sorted(rows, key=lambda r: r[1])
                         if 458 < x < 690 and abs(y-pt[1]-11) < 14
                         and not re.search('上次执行|推荐|等级|倾向',s)
                         and not re.fullmatch(r'main|(?:main)?que(?:st?)?',norm(s))))
    phase = _progress(im, pt)
    # Use the label underneath the enlarged selected node, never neighbouring
    # map labels visible through the overlay.
    labels = {norm(s) for s,x,y in rows if 183 <= x <= 239 and 278 <= y <= 310}
    known = {norm(q['spot']) for q in QUESTS.values() if q['war'] == war}
    known.update(norm(s) for k,s in PHASE_SPOTS.items()
                 if QUESTS.get(k.partition('-')[0],{}).get('war') == war)
    places = labels & known
    spot = places.pop() if len(places) == 1 else ''
    if war == 108 and spot == 'vi之座':
        from solomon_map import panel_seat
        spot = panel_seat(rows, im, title, section, spot)
    choices = _candidates(title, war, section, phase, spot)
    if war==301 and len(choices)==2:
        branch=russia_branch(choices,section,title,phase,spot)
        if branch:
            choices=[branch]
            info('第一异闻带第%d节 预计选择单体暗匿者分支，等待双选项核实',section)
    if (war==108 and title=='未来' and phase==1 and (section==12 or spot=='玉座')
            and set(choices)==OPENING_PAIR and encounter(OPENING_KEY)):
        choices=[OPENING_KEY]
    if (war==108 and title=='未来' and (section==12 or spot=='玉座')
            and set(choices)==FUTURE_PAIR and encounter(FUTURE_KEY)):
        choices=[FUTURE_KEY]
    if len(choices) > 1:
        possibilities = [BOSSES.get(k) for k in choices]
        if all(d and d['end'] for d in possibilities):
            kinds = {len(d['end']) == 1 for d in possibilities}
            classes = {max(d['end'], key=lambda e:e[2])[1] for d in possibilities}
            counts = {d['waves'] for d in possibilities}
            if len(kinds) == 1:
                mode = 'single' if kinds.pop() else 'aoe'
                enemy = classes.pop() if len(classes) == 1 else ''
                waves = counts.pop() if len(counts) == 1 else 0
                info('同名关卡 %s 仅采用共同策略 %s', choices, mode)
                return
    if len(choices) != 1:
        info('关底不明确 章节%s 第%s节 %s 进度%s 默认群攻', war, section, title, phase)
        return
    scene_key = choices[0]
    q = encounter(scene_key)
    if not q:
        info('剧情关卡 %s %s 地点%s', scene_key, title, spot)
        return
    quest_key = scene_key
    waves, end = q['waves'], q['end']
    if end:
        enemy = max(end, key=lambda e: e[2])[1]
    if len(end) == 1 or sin_break():
        mode = 'single'
    if quest_key in REVERSED:
        info('崔斯坦反转，优先单体剑阶')
    if quest_key in RULER_GIFT:
        info('兰斯洛特防御相性为裁定者，优先复仇或狂阶')
    info('关底 %s %s 进度%d 敌人%s 策略%s', quest_key, q['title'], phase, end, mode)


units = [(norm(n), norm(np), c, r) for n, np, c, r in read_index('units.json',[])]


def _identify(detail):
    name, _, np_name = norm(detail.rsplit('从者', 1)[-1]).partition('宝具')
    if (name,np_name.split('等级')[0]) in (('水妃摩根','孵化希望夏之水镜'),('雨之魔女梣','圣剑遥远梦之遗痕')):
        return 'aoe','caster'
    if not units and name=='贞德alter' and np_name.startswith('咆哮吧吾之愤怒'):
        return 'single','avenger'
    # A named character can have multiple roles (e.g. both Castorias).
    names = [u for u in units if u[0] == name]
    by_np = [u for u in units if len(u[1]) >= 3 and np_name.startswith(u[1])]
    if by_np:
        length = max(len(u[1]) for u in by_np)
        by_np = [u for u in by_np if len(u[1]) == length]
    matching = [u for u in by_np if u in names] if names else by_np
    if names and by_np and not matching:
        return '', ''
    if not by_np and len({u[2] for u in names})>1:
        # Exact servant name, full NP title, one OCR substitution. Never
        # infer a class from a prefix or break ties between alternate forms.
        full=np_name.split('等级')[0]
        near=[u for u in names if len(full)>=6 and len(u[1])==len(full)
              and sum(a!=b for a,b in zip(full,u[1]))==1]
        if len(near)==1:
            matching=near
    candidates = matching or names
    roles = {r for n, t, c, r in candidates}
    classes = {c for n, t, c, r in candidates}
    return (roles.pop() if len(roles) == 1 else '', classes.pop() if len(classes) == 1 else '')


def role(detail):
    return _identify(detail)[0]


def _detail(rows, y):
    # Signatures are at +29. Names and NP labels are +44..+78 from level.
    fields = [(w-y, u, v) for v, u, w in rows if 140 < u < 500 and 36 <= w-y < 85]
    # In guest rows the header is lower than the level badge. Prefer
    # the two actual label baselines over a fixed offset from that header.
    actors=[dy for dy,x,s in fields if s=='从者' and x<195]
    nps=[dy for dy,x,s in fields if s=='宝具' and x<195]
    split=61
    if len(actors)==len(nps)==1 and 14<=nps[0]-actors[0]<=32:
        split=(actors[0]+nps[0])/2
    return ''.join(v for dy, u, v in sorted(fields, key=lambda f: (f[0] >= split, f[1])))


def _auto_encounter():
    if preferences.get('mode','story') != 'story' or preferences.get('enemy'):
        return ''
    return quest_key


def goetia_duel():
    key=_auto_encounter()
    return ((key==FUTURE_KEY or key in FUTURE_PAIR) and not fixed_party
            and preferences.get('support','auto')=='auto' and mode=='single'
            and enemy=='beastI' and _future_boss(encounter(key)))


def shuffled_guest():
    key=_auto_encounter()
    q=BOSSES.get(key,{})
    return (key in SHUFFLE_DUELS and not fixed_party and not own
            and preferences.get('support','auto')=='auto' and mode==borrowed_role=='single'
            and q.get('war')==107 and q.get('waves')==1 and enemy==SHUFFLE_DUELS[key][0]
            and [(c,h) for _,c,h in q.get('end',[])]==[SHUFFLE_DUELS[key]])


# One Saber on the field. NPC restrictions, the pair with Ortlinde
# and both Surtr variants need different plans.
SIGURD_DUELS={
    '3000203-1':(2,1,614900), '3000203-2':(2,2,614900),
    '3000207-3':(6,3,279500),
}


# These three Nordic battles lock the support list. 6-4 also needs the
# player's Ortinax Mash in front, checked separately from NPC selection.
NORDIC_GUESTS={
    '3000207-4':(6,4,[('saber',307450)]),
    '3000213-4':(12,4,[('lancer',124072),('saber',167700)]),
    '3000213-5':(12,5,[('saber',237575)]),
}


def napoleon_required():
    key=_auto_encounter()
    if key not in NORDIC_GUESTS or preferences.get('support','auto')!='auto':
        return False
    section,phase,foes=NORDIC_GUESTS[key]
    q=BOSSES.get(key,{})
    return (q.get('war')==302 and q.get('section')==section and q.get('phase')==phase
            and q.get('waves')==waves==1 and enemy=='saber'
            and mode==('single' if len(foes)==1 else 'aoe')
            and sorted((c,hp) for _,c,hp in q.get('end',[]))==foes)


def nordic_archer(rows):
    """Read both the name and NP in one NPC row. Never infer the order."""
    if any((x<135 and 112<y<390 and re.search(r'\d{2,3}[/／]\d+',s))
           or s in ('决定','取消','确定','关闭','好友申请','提示') for s,x,y in rows):
        return None
    anchors=[y for s,x,y in rows if s=='客将从者' and 140<x<450 and 110<y<395]
    if not 1<=len(anchors)<=2 or max(anchors)-min(anchors)<89*(len(anchors)-1):
        return None
    matches=[]
    for y in anchors:
        if not 112<y<335:
            continue
        def line(low,high):
            return norm(''.join(s for s,x,v in sorted(rows,key=lambda r:r[1])
                                if 140<x<500 and low<=v-y<=high))
        if (line(32,53)=='从者拿破仑' and
                re.fullmatch('宝具高歌凯旋之虹弓(?:等级4[a-z]?)?',line(54,84))):
            matches.append(y)
    return matches[0] if len(matches)==1 else None


def sigurd_duel():
    key=_auto_encounter()
    if (key not in SIGURD_DUELS or fixed_party or own or mode!='single'
            or enemy!='saber' or preferences.get('support','auto')!='auto'):
        return False
    section,phase,hp=SIGURD_DUELS[key]
    q=BOSSES.get(key,{})
    return (q.get('war')==302 and q.get('section')==section and q.get('phase')==phase
            and q.get('waves')==waves==1 and [(c,n) for _,c,n in q.get('end',[])]==[('saber',hp)])


def ciel_duel():
    # These three fights are damage races. Section 9 instead requires
    # waiting for the enemy to act. A fixed team never opts into a redraw.
    key = _auto_encounter()
    if (fixed_party or own or preferences.get('support','auto')!='auto'
            or key not in ('1000714-5','1000715-5','1000715-6')):
        return False
    group = BOSSES.get(key,{}).get('end',[])
    return mode=='single' and enemy=='avenger' and len(group)==1 and group[0][1]=='avenger'


def _ibuki_group(key):
    # Never infer an ordinary group from the default "aoe" of an unknown node.
    group=BOSSES.get(key,{}).get('end',[])
    # Only the audited mixed wave and the Eleven Bel Lahmu encounter.
    # Do not generalize Beast II to every Beast or single-target fight.
    if key in ('1000718-5','1000721-4'):
        expected=['beastII','lancer','lancer'] if key=='1000718-5' else ['beastII']*11
        return sorted(c for _,c,_ in group)==expected
    standard={'saber','archer','lancer','rider','caster','assassin','berserker',
              'ruler','avenger','moonCancer','alterEgo','pretender'}
    return (bool(key) and key not in CAMELOT_CLASSES and len(group)>1
            and all(cls in standard for _,cls,_ in group))


def ibuki_three_waves():
    # Refund depends on the waves, not the final enemy's HP.
    key=_auto_encounter()
    return (not fixed_party and own and borrowed_role=='ibuki_castoria' and mode=='aoe'
            and preferences.get('support','auto')=='auto' and _ibuki_group(key)
            and BOSSES[key].get('waves')==3)


def durable_ibuki_boss():
    # Static HP is a reason to plan the chain, never evidence that an NP
    # or skill is ready. The caller still verifies the wave and frontline.
    key=_auto_encounter()
    if fixed_party or mode!='aoe' or not _ibuki_group(key):
        return False
    return max(hp for _,_,hp in BOSSES[key]['end'])>=120000


def elite_reinforcements():
    """Length of a short, single-wave gauntlet with no low-HP opening mobs."""
    key=_auto_encounter()
    row=BOSSES.get(key,{})
    if (not own or fixed_party or borrowed_role!='ibuki_castoria' or mode!='aoe'
            or preferences.get('support','auto')!='auto' or row.get('waves')!=1
            or not _ibuki_group(key)):
        return 0
    group=row['end']
    if 4<=len(group)<=12 and all(hp>=50000 for _,_,hp in group):
        return len(group)
    return 0


# https://fgo.wiki/w/第一异闻带 — AoE first, then one boss.
# Verify section, phase, wave count and final enemy together. A single
# boss in another section does not imply Ibuki can clear its opening.
MIXED_RUSSIA = {
    '3000116-2': (14,2,2,'caster',412090),
    '3000117-1': (15,1,3,'assassin',180044),
    '3000122-1': (19,1,3,'assassin',249930),
    '3000123-2': (20,2,2,'berserker',340893),
    '3000123-3': (20,3,2,'berserker',334805),
}


def russia_mixed():
    expected=MIXED_RUSSIA.get(_auto_encounter())
    if (not expected or fixed_party or mode!='single' or preferences.get('party',1)!=1
            or preferences.get('support','auto')!='auto' or not preferences.get('auto_party',True)):
        return False
    q=BOSSES.get(quest_key,{})
    section,phase,count,cls,hp=expected
    return (q.get('war')==301 and q.get('section')==section and q.get('phase')==phase
            and q.get('waves')==waves==count and enemy==cls
            and [(c,h) for _,c,h in q.get('end',())]==[(cls,hp)])


# Phase-specific mechanics and the first visible bar, checked against
# https://fgo.wiki/w/第一异闻带 . Do not infer these from a boss name.
RUSSIA_FINALE = {
    '3000124-1': (21,1,'rider',380590,'survive'),
    '3000124-2': (21,2,'rider',245005,'golem'),
    '3000125-1': (22,1,'rider',497751,'ivan'),
    '3000125-3': (22,3,'caster',235273,'kadoc'),
    '3000125-4': (22,4,'rider',152189,'tree'),
}


def russia_finale():
    row=RUSSIA_FINALE.get(_auto_encounter())
    if (not row or fixed_party or mode!='single' or waves!=1
            or preferences.get('support','auto')!='auto' or not preferences.get('auto_party',True)
            or preferences.get('party',1)!=1):
        return ''
    q=BOSSES.get(quest_key,{})
    section,phase,cls,hp,mechanic=row
    if (q.get('war')==301 and q.get('section')==section and q.get('phase')==phase
            and q.get('waves')==1 and enemy==cls
            and [(c,h) for _,c,h in q.get('end',())]==[(cls,hp)]):
        return mechanic
    return ''


def wait_on_russia_hud(key,rows):
    """Portable mode needs positive evidence that the opening has ended."""
    if key!=quest_key:return False
    phase=russia_finale()
    if phase!='kadoc':return phase=='survive'
    turns={int(m[1]) for s,x,y in rows if 525<x<594 and 47<y<70
           and (m:=re.fullmatch(r'([1-9]\d?)回合',norm(s)))}
    return len(turns)!=1 or 1 in turns


def sin_break():
    q=BOSSES.get(quest_key,{})
    return (quest_key=='3000310-2' and _auto_encounter()==quest_key and not fixed_party
            and preferences.get('support','auto')=='auto' and q.get('war')==303
            and q.get('waves')==1 and [(c,h) for _,c,h in q.get('end',[])]==
            [('saber',183062),('berserker',605880)])

def russia_captain():
    # Section 12-2 ends at the captain's first break. The list contains
    # 99 regular enemies, not 100 simultaneous targets.
    # https://gamewith.jp/fgo/article/show/98168
    if (_auto_encounter()!='3000114-2' or fixed_party or mode!='aoe' or waves!=1
            or preferences.get('support','auto')!='auto' or preferences.get('party',1)!=1
            or not preferences.get('auto_party',True)):
        return False
    q=BOSSES.get(quest_key,{})
    group=q.get('end',())
    return (q.get('war')==301 and q.get('section')==12 and q.get('phase')==2
            and q.get('waves')==1 and len(group)==100 and group[6][2]==260950
            and all(c=='assassin' and (i==6 or 0<hp<40000) for i,(_,c,hp) in enumerate(group)))


def russia_ghosts():
    # The Avenger is in the first group of wave 3. Waiting for the final
    # three enemies would let the ghosts buff him each turn.
    # https://gamewith.jp/fgo/article/show/98189
    if (_auto_encounter()!='3000115-3' or fixed_party or mode!='aoe' or waves!=3
            or preferences.get('support','auto')!='auto'):
        return False
    q=BOSSES.get(quest_key,{})
    group=q.get('end',())
    return (q.get('war')==301 and q.get('section')==13 and q.get('phase')==3 and q.get('waves')==3
            and len(group)==11 and tuple(group[1][1:])==('avenger',147760)
            and all(i==1 or c=='assassin' and 0<hp<30000 for i,(_,c,hp) in enumerate(group)))


def ibuki_single_guest():
    """A known AoE front plus a max-battery guest for a later solo boss."""
    key=_auto_encounter()
    q=BOSSES.get(key,{})
    last=q.get('end',())
    if (russia_finale()=='golem' and not own and borrowed_role=='single'
            and (norm(borrowed_name),borrowed_class)==('迦摩','assassin')):
        return _can_switch() and _ibuki_ready()
    battery={'坂田金时':1,'莉莉丝':2}.get(norm(borrowed_name))
    solo=(mode=='single' and waves in (2,3) and len(last)==1
          and last[0][1] in ('saber','archer','lancer','rider','caster','assassin','berserker'))
    return bool(not own and not fixed_party and key and q.get('war',0)>=107
                and q.get('waves')==waves and (solo or (battery==1 and (russia_captain() or russia_finale()=='golem')))
                and borrowed_role=='single' and preferences.get('support','auto')=='auto'
                and borrowed_class=='berserker' and battery is not None
                and len(borrowed_levels)==3 and borrowed_levels[battery]==10
                and _can_switch() and _ibuki_ready())


def _ibuki_castoria(name,np_name,kind,cls):
    # The two Castorias have the same name. Require the Caster NP as a
    # separate piece of evidence even when the name is fully readable.
    if (kind,cls) not in (('support','caster'),('','')):
        return False
    title=np_name.partition('等级')[0]
    if not title or '之剑' in title or '承继' in title:
        return False
    def near(value,expected):
        return abs(len(value)-len(expected))<=1 and SequenceMatcher(None,value,expected).ratio()>=.86
    return (near(name,'阿尔托莉雅卡斯特') and
            (title=='真圆集结誓约之星' or title.startswith('环抱着你的希望之星') or near(title,'环抱着你的希望之星')))


def _affinity(cls):
    target = preferences.get('enemy') or enemy
    if not target or not cls:
        return 0
    key = _auto_encounter()
    special = camelot_score(key,cls)
    if special is not None:
        return special
    group = BOSSES.get(key,{}).get('end',[])
    if len(group)>1 and mode=='aoe' and enemy==max(group,key=lambda e:e[2])[1]:
        if cls=='berserker':
            return 22 if not any(e[1]=='foreigner' for e in group) else -90
        hp=sum(max(e[2],1) for e in group)
        return round(sum(max(h,1)*(40 if COUNTER.get(c)==cls else -45 if COUNTER.get(cls)==c else 0)
                         for _,c,h in group)/hp)
    if COUNTER.get(target) == cls:
        return 40
    if COUNTER.get(cls) == target:
        return -90
    return 12 if cls == 'berserker' and target != 'berserker' else 0


def support_state():
    return tries, own, borrowed_role, borrowed_name, borrowed_class, borrowed_levels


def restore_support(snapshot):
    global tries, own, borrowed_role, borrowed_name, borrowed_class, borrowed_levels
    tries, own, borrowed_role, borrowed_name, borrowed_class, borrowed_levels = snapshot


def ready_list(rows):
    # Heading appears before the list is populated. Don't consume a search step.
    return any(106<y<400 and ((x<135 and re.search(r'\d{1,3}[/／]\d+',s))
                              or '客将从者' in s or '宝具' in s or '无可用' in s
                              or '没有可' in s) for s,x,y in rows)


def bonus_goal():
    return preferences.get('farm_bonus','power') if preferences.get('mode')=='farm' else 'power'


def ce_strip(im,y):
    if im is None or im.shape[:2]!=(432,768) or not 112<y<=335:return None
    strip=im[y+66:y+90,32:123]
    marker=strip[15:22,80:87].astype(np.int16)
    gold=(marker[:,:,1]>215)&(marker[:,:,2]>215)&(marker[:,:,1]-marker[:,:,0]>35)
    return strip if strip[:,:72].std()>16 and gold.sum()>=4 else None


def ce_matches(im,y,ref):
    if ref is None or ref.shape!=(24,91,3):return False
    for dy in (0,-1,1,-2,2,-3,3):
        strip=ce_strip(im,y+dy)
        if strip is None:continue
        # Require the artwork and the lower right limit-break marker at the same offset.
        if all(cv.absdiff(a,b).mean()<17 and cv.matchTemplate(a,b,cv.TM_CCOEFF_NORMED)[0,0]>.92
               for a,b in ((strip[:,:72],ref[:,:72]),(strip[12:,77:90],ref[12:,77:90]))):
            return True
    return False


def bonus_reference():
    import settings
    goal=bonus_goal()
    if goal not in settings.BONUSES:return None
    path=settings.LOCAL/f'ce-{goal}.png'
    if path.is_file() and path.stat().st_size:
        return cv.imdecode(np.fromfile(path,dtype=np.uint8),1)
    return None


def solo_guest(rows):
    if any(s in ('确定','取消','关闭','决定','提示','好友申请') or y>224 and 130<x<500
           or x<135 and '/' in s and y>100 for s,x,y in rows):return None
    anchors=[y for s,x,y in rows if s=='客将从者' and 140<x<450 and 112<y<150]
    if len(anchors)!=1:return None
    y=anchors[0]
    detail=_detail(rows,y)
    title,_,np_name=detail.partition('宝具')
    name=title.removeprefix('从者')
    if name not in story_guests.POLICY or len(np_name)<4:return None
    cls,role=story_guests.POLICY[name][:2]
    if not (name=='宫本武藏' and np_name.startswith('六道五轮')) and _identify(detail)!=(role,cls):return None
    return y,name,cls,role


def choose(rows, im):
    global tries, own, borrowed_role, borrowed_name, borrowed_class
    selected=preferences.get('support','auto')
    automatic = selected=='auto'
    target = preferences.get('enemy') or enemy
    desired = preferences.get('target',mode) if preferences.get('enemy') else mode
    if not automatic:
        desired = selected
    key = _auto_encounter() if automatic else ''
    if (key=='3000320-2' and key==retry_stage and retry_support=='莉莉丝'
            and not fixed_party and target=='ruler' and desired=='single'
            and _can_switch() and len(_portraits(15))==2):
        desired='castoria'
    if key=='3000208-2':
        guests=[y for s,x,y in rows if '客将从者' in s and 140<x<450 and 112<y<369]
        if (len(guests)!=1 or _detail(rows,guests[0]).partition('宝具')[0].removeprefix('从者').strip()!='Unknown'
                or any(s in ('确定','取消','关闭','决定','提示') for s,_,_ in rows)):return []
        tries,own,borrowed_role,borrowed_name,borrowed_class=0,False,'npc','Unknown',''
        return [('剧情助战',324,guests[0]+30)]
    if napoleon_required():
        y=nordic_archer(rows)
        if y is None:
            return []
        tries,own,borrowed_role,borrowed_name,borrowed_class=0,False,'aoe','拿破仑','archer'
        info('限定助战 依据从者和宝具选择拿破仑')
        return [('剧情助战',324,y+30)]
    if key in story_guests.PHASES and '拿破仑' not in story_guests.PHASES[key]:
        if any(s in ('确定','取消','关闭','决定','提示','好友申请') for s,_,_ in rows):return []
        choices=[]
        for s,x,y in rows:
            if s!='客将从者' or not 140<x<450 or not 112<y<335:continue
            label,sep,np=_detail(rows,y).partition('宝具')
            if not sep or not np.strip() or not label.startswith('从者'):continue
            name=story_guests.identify(key,label[2:].strip())
            if not name:continue
            cls,role=story_guests.POLICY[name][:2]
            choices.append((role!=desired,role=='npc',y,name,cls,role))
        if choices and len({c[2] for c in choices})==len(choices):
            _,_,y,borrowed_name,borrowed_class,borrowed_role=min(choices)
            tries,own=0,False
            return [('剧情助战',324,y+30)]
        return []
    if automatic and preferences.get('mode','story')=='story' and not key:
        guest=solo_guest(rows)
        if guest:
            y,borrowed_name,borrowed_class,borrowed_role=guest
            tries,own=0,False
            return [('剧情助战',324,y+30)]
    ce_required=bonus_goal()!='power'
    ref=bonus_reference() if ce_required else None
    if ce_required and (ref is None or tries>=9):
        info('周回礼装未登记或九次查找未命中，等待接手')
        return []
    priority = CAMELOT_CLASSES.get(key, ())
    strict_duel=((key in SOLOMON_DUELS or any(key==r[0] for r in RUSSIA_BRANCHES.values()))
                 and desired=='single' and not fixed_party
                 and [c for _,c,_ in BOSSES.get(key,{}).get('end',[])]==[target])
    finale=russia_finale()
    sigurd=sigurd_duel()
    if finale or sigurd:strict_duel=True
    if strict_duel and target in COUNTER:
        priority=(COUNTER[target],)
    # On the 900k throne fight, a high first-turn burst reduces the time
    # exposed to repeated Evade. Keep the ordinary Rider route as fallback.
    boss=BOSSES.get(key,{})
    throne=(strict_duel and key=='1000818-2' and boss.get('war')==108
            and boss.get('section')==11 and boss.get('waves')==1
            and target=='caster' and boss['end'][0][2]==900000)
    if throne:priority=('berserker',)
    # Long routes have a dedicated tab for each class, with Berserker last.
    route = priority if len(priority)>=3 else ()
    last_tab = 1+4*(len(route)-1) if route else 9
    can_switch = _can_switch()
    defend=goetia_duel() and can_switch and _ibuki_ready()
    tiamat=(key in TIAMAT_DUELS and target=='beastII'
            and [c for _,c,_ in BOSSES.get(key,{}).get('end',[])]==['beastII'])
    special=desired=='single' and (key in AVENGER_DUELS or key in SERPENT_DUELS or tiamat)
    counter='lancer' if tiamat else 'assassin' if key in SERPENT_DUELS else 'moonCancer'
    # The XV preset has Berserker Vlad (700700, alignmentEvil) in slot 1.
    # formation() rechecks both portraits before it will actually start.
    vlad_ready=(special or throne) and can_switch and len(_portraits(15))==2
    ibuki = (automatic and desired=='aoe' and can_switch and (_ibuki_group(key) or preferences.get('_batch_aoe',False))
             and _ibuki_ready())
    mixed=russia_mixed() and can_switch and _ibuki_ready()
    # AppMedia Anastasia section 21: charm and class advantage after a failed burst.
    ivan_retry=automatic and key==retry_stage and finale=='golem' and can_switch and _ibuki_ready()
    charm=ivan_retry and retry_support=='坂田金时'
    captain=(ibuki and russia_captain()) or (ivan_retry and not charm) or sin_break()
    # After a failed double-Logres run, keep the Arts route open from
    # page one. Scope the retry to the exact recorded battle and support.
    arts_retry=ibuki and key and key==retry_stage and retry_support=='领主洛格雷斯'
    lord=lord_route() if automatic and tries<3 and not (captain or special or strict_duel or arts_retry) else 0
    qin=(key=='3000320-2' and not fixed_party and target=='ruler' and desired=='single' and tries<8)
    mayall=key=='3000320-4' and tries<6 and lord_route()==13
    if lord==12 and target=='archer':lord=0
    if mayall:desired='aoe'
    if captain and tries<5:desired='single'
    options = []
    alternate = []
    for s, x, y in rows:
        m = re.search(r'(\d{2,3})/', unicodedata.normalize('NFKC', s))
        if x >= 135 or not 112 < y < 390 or not m:
            continue
        lv = int(m[1])
        if not 70 <= lv <= 120:
            continue
        detail = _detail(rows, y)
        kind, cls = _identify(detail)
        name, _, np_name = norm(detail.rsplit('从者',1)[-1]).partition('宝具')
        if ce_required:
            if not ce_matches(im,y,ref):continue
            if kind=='support' and cls=='caster' and '卡斯特' in name:kind='castoria'
            if kind not in ('single','aoe','crit','castoria') or not automatic and kind!=desired:continue
            options.append((lv+100*(kind==desired)+_affinity(cls),y,kind,detail))
            continue
        if mayall:
            if (lv>=100 and name in ('水妃摩根','雨之魔女梣') and cls=='caster' and kind=='aoe'
                    and re.match(r'(孵化希望夏之水镜|圣剑遥远梦之遗痕)等级[2-5](?!\d)',np_name)):
                options.append((lv+200,y,kind,detail))
            continue
        if qin:
            if (lv>=90 and (name,cls,kind)==('贞德alter','avenger','single')
                    and (power:=re.match('咆哮吧吾之愤怒等级([2-5])(?![0-9])',np_name))):
                options.append((lv+200+int(power[1])*10,y,kind,detail))
            continue
        if lord:
            if (lord==12 and lv>=90 and name=='u奥尔加玛丽' and np_name.startswith('既已过去的人理之终')
                    and (kind,cls)==('aoe','unBeastOlgaMarie')):
                level=re.search(r'等级([1-5])(?![0-9])',np_name)
                options.append((lv+300+(int(level[1])*10 if level else 0),y,kind,detail))
                continue
            required=('坂田金时','黄金冲击','berserker','single') if lord==13 else ('领主洛格雷斯','如斯誓约胜利之剑','saber','aoe')
            if lv>=90 and (name,cls,kind)==(required[0],required[2],required[3]) and np_name.startswith(required[1]):
                options.append((lv+200,y,kind,detail))
            continue
        # Super Orion's NP buffs his critical attacks. Require both OCR fields
        # so a cropped row cannot turn a different support into our damage dealer.
        if (automatic and desired=='single' and key in ('1000630-1','1000631-2')
                and (kind,cls)==('support','archer') and name=='超人俄里翁'
                and np_name.startswith('月女神的纯洁之爱')):
            kind='crit'
        if throne:
            # Six Berserker pages, then four Rider pages. Do not return to
            # the first NP1 Rider if the verified Vlad party is available.
            if tries>=11 and vlad_ready and _ibuki_castoria(name,np_name,kind,cls):
                options.append((lv+180,y,'castoria',detail))
                continue
            if tries<7:
                if not (lv>=100 and (kind,cls,name)==('single','berserker','坂田金时')
                        and re.match(r'黄金冲击等级[3-5](?!\d)',np_name)):continue
            elif tries<10 or vlad_ready:
                if not (lv>=90 and (kind,cls)==('single','rider')
                        and re.search(r'.+等级[2-5](?!\d)',np_name)):continue
        bonus = duel_bonus(key,cls,kind,name)
        euryale=False
        if sigurd and (kind,cls)==('single','archer'):
            # Require both fields. Super Orion is a different, non-damaging NP.
            euryale=name=='尤瑞艾莉' and bool(re.match(r'女神的视线等级5(?!\d)',np_name))
            if euryale:bonus+=80
            elif name=='俄里翁' and np_name.startswith('月女神的爱箭恋矢'):bonus+=65
        if lv<80 and not (euryale or (key=='1000631-2' and name=='尤瑞艾莉' and bonus)):
            continue
        if defend:
            if _ibuki_castoria(name,np_name,kind,cls):
                options.append((lv+180,y,'ibuki_castoria',detail))
            continue
        if special:
            if (tries>=9 and vlad_ready and (kind,cls)==('support','caster')
                    and _ibuki_castoria(name,np_name,kind,cls)):
                options.append((lv+180,y,'castoria',detail))
                continue
            if kind!='single' or not cls or _affinity(cls)<0:
                continue
            if tiamat:
                partner=(cls=='lancer' and name in TIAMAT_LANCERS and
                         np_name.startswith(TIAMAT_LANCERS[name]))
                if partner:
                    bonus+=65 if name=='斯卡哈' else 45
                elif tries<5 or (tries<9 and cls!='berserker'):
                    continue
                elif cls=='lancer' and name in TIAMAT_LANCERS:
                    continue  # ambiguous NP text, including the Assassin namesake
            if key in SERPENT_DUELS:
                if name not in SERPENT_DPS.get(cls,()):continue
                if np_name and not any(n==name and c==cls and title and np_name.startswith(title)
                                       for n,title,c,r in units if r=='single'):continue
                if name in ('迦摩','雾都弃子','赫拉克勒斯'):bonus+=55
            if tries<5 and cls!=counter and not (tries==0 and cls=='berserker' and lv>=90):
                continue
            if tries<9 and cls not in (counter,'berserker'):
                continue
            if cls==counter and not tiamat:bonus+=40
        if mixed and tries<4:
            # The formation still requires a verified level-10 battery.
            # If that evidence is absent, keep the ordinary ST formation.
            title={'坂田金时':'黄金冲击','莉莉丝':'虚妄乃黑暗的女儿'}.get(name)
            if (title and lv>=100 and (kind,cls)==('single','berserker')
                    and (power:=re.match(title+r'等级([3-5])(?!\d)',np_name))):
                score=lv+5*int(power[1])+5*(name=='坂田金时')
                options.append((score,y,kind,detail))
            continue
        if finale and kind=='single' and cls==COUNTER.get(target):
            # The tree's first two bars resist Buster. Prefer a verified
            # Quick assassin over a Buster burst until the fourth page.
            quick={'迦摩':'持爱却枯无恋也','雾都弃子':'解体圣母','谜之女主角x':'无铭胜利剑'}
            if finale=='tree':
                if name in quick and np_name.startswith(quick[name]):
                    bonus+=50
                elif tries<4:
                    continue
            if name in ('迦摩','奥斯曼狄斯'):bonus+=18
        if charm and tries<6:
            if lv>=90 and (name,cls,kind)==('迦摩','assassin','single') and np_name.startswith('持爱却枯无恋也'):
                options.append((lv+240,y,'single',detail))
            continue
        if captain and tries<5:
            if (lv>=100 and (kind,cls,name)==('single','berserker','坂田金时')
                    and re.match(r'黄金冲击等级[3-5](?!\d)',np_name)):
                options.append((lv+240,y,'single',detail))
            continue
        if ibuki:
            if tries<(9 if captain else 5):
                if _ibuki_castoria(name,np_name,kind,cls):
                    options.append((lv+180,y,'ibuki_castoria',detail))
                continue
            # Back on the ordinary damage-dealer route. Never accept the
            # Berserker namesake or a support for this group as a last resort.
            if kind!='aoe':
                continue
        # Search only a bounded number of pages for the preferred class.
        # A matching DPS already on screen needs no tab change or refresh.
        fallback = automatic and not route and not throne and desired=='single' and tries>=5 and can_switch
        if (desired=='castoria' or fallback) and '卡斯特' in detail and kind=='support' and cls=='caster':
            options.append((lv+180, y, 'castoria', detail))
            continue
        if (strict_duel or mixed) and (kind!='single' or not cls or _affinity(cls)<0):
            continue
        if route and (kind!=desired or cls not in route or (cls=='berserker' and tries<last_tab)):
            continue
        if priority and tries<5 and cls not in priority:
            continue
        if selected!='auto' and kind!=desired:
            continue
        if kind not in ('single', 'aoe', 'crit'):
            continue
        power = re.search(r'等级([1-5])(?!\d)', detail) if kind!='crit' else None
        score = lv + 5*(int(power[1])-1 if power else 0) + _affinity(cls) + bonus
        score += 26*('摩根' in detail) + 18*bool(re.search('金时|阿周那|伊吹童子|弗拉德|赫拉克勒斯', detail))
        if kind == desired:
            score += 200
        elif kind=='crit':
            # Rank below comparable damaging Archers, above neutral alternatives.
            score += 190
        elif (key in REVERSED and tries>=1
              and cls=='saber' and kind=='aoe' and lv>=100 and power and int(power[1])>=3
              and '誓约胜利之剑' in detail):
            # A highly developed Saber can beat neutral Berserkers on Reversal.
            # Still prefer a matching single-target Saber visible on this page.
            alternate.append((score,y,kind,detail))
            continue
        # These have damaging NPs but are primarily buffers. Reserve them
        # for a last resort when a dedicated damage dealer is unavailable.
        if re.search('光之高扬斯卡娅|奥伯龙|灵裳重光|于彼方点缀的梦之童话', detail):
            if automatic and (route or tries < 9):
                continue
            score -= 80
        if automatic and tries < 9 and (score < 240 or _affinity(cls) < 0):
            continue
        options.append((score, y, kind, detail))
    if alternate and not any(row[2]==desired for row in options):
        options=alternate
    if options and (ce_required or max(options)[2] in (desired, 'castoria', 'ibuki_castoria', 'crit') or tries >= 9 or options is alternate):
        score, y, kind, name = max(options)
        if preferred_masters and automatic and not fixed_party and key:
            from support_book import preferred
            # A nickname isn't proof of identity. Resolve only near ties in
            # the same eligible class and role. Never replace a required NPC.
            affinity_class=_identify(name)[1]
            ranked=[(preferred(rows,row[1],preferred_masters),row) for row in options
                    if row[2]==kind and row[0]>=score-4 and affinity_class
                    and _identify(row[3])[1]==affinity_class]
            if ranked and max(ranked)[0]:
                score,y,kind,name=max(ranked)[1]
                info('常用助战 同职阶同定位优先选择已核实名单中的昵称')
        borrowed_class = _identify(name)[1]
        own, borrowed_role = kind in ('castoria','ibuki_castoria') and can_switch, kind
        borrowed_name = name.partition('宝具')[0].removeprefix('从者').strip()
        if kind=='ibuki_castoria':
            borrowed_name='阿尔托莉雅·卡斯特'
        info('助战策略%s 选择%s %s 分数%d', mode, kind, name, score)
        tries = 0
        return [('高等级助战', 335, min(y+30, 404))]
    tries += 1
    if ce_required:
        if tries in (1,5):
            return [('筛选克制职阶',tab_x(im,'caster' if (selected=='castoria' or tries==5) else None),77)]
        return [('翻页找输出',350,351)]
    if mayall:
        if tries==1:return [('筛选克制职阶',tab_x(im,'caster'),77)]
        if tries==6:return [('筛选狂阶',tab_x(im,'berserker'),77)]
        return [('翻页找输出',350,351)]
    if qin:
        if tries==1:return [('筛选克制职阶',tab_x(im,None),77)]
        if tries==8:return [('筛选狂阶',tab_x(im,'berserker'),77)]
        return [('翻页找输出',350,351)]
    if lord:
        if lord==12 and tries==1:return [('筛选克制职阶',tab_x(im,'alterEgo'),77)]
        if lord==12 and tries==2:return [('筛选克制职阶',tab_x(im,'saber'),77)]
        if tries==1:return [('筛选克制职阶',tab_x(im,'berserker' if lord==13 else 'saber'),77)]
        if tries==2:return [('翻页找输出',350,351)]
        if ibuki:return [('查找术呆',tab_x(im,'caster'),77)]
        return [('筛选克制职阶',tab_x(im,COUNTER.get(target)),77)]
    if throne:
        if tries==1:return [('筛选狂阶',tab_x(im,'berserker'),77)]
        if tries==7:return [('筛选克制职阶',tab_x(im,'rider'),77)]
        if tries==11:
            if vlad_ready:return [('查找术呆',tab_x(im,'caster'),77)]
            return [('筛选克制职阶',tab_x(im,None),77)]
        return [('翻页找输出',350,351)] if tries<15 else []
    if defend:
        if tries==1:return [('查找术呆',tab_x(im,'caster'),77)]
        return [('翻页找输出',350,351)] if tries<10 else []
    if special:
        if tries==1:return [('筛选对神性枪兵' if tiamat else '筛选克制职阶',tab_x(im,counter),77)]
        if tries==5:return [('筛选狂阶',tab_x(im,'berserker'),77)]
        if tries==9 and vlad_ready:return [('查找术呆',tab_x(im,'caster'),77)]
        if tries==(11 if vlad_ready else 9):return [('筛选克制职阶',tab_x(im,None),77)]
        if tries<=12:return [('翻页找输出',350,351)]
        return []
    if charm and tries<6:
        if tries==1:return [('筛选克制职阶',tab_x(im,'assassin'),77)]
        return [('翻页找输出',350,351)]
    if captain and tries<5:
        if tries==1:return [('筛选狂阶',tab_x(im,'berserker'),77)]
        return [('翻页找输出',350,351)]
    if ibuki and tries==(5 if captain else 1):
        return [('查找术呆',tab_x(im,'caster'),77)]
    if ibuki and tries==(9 if captain else 5):
        return [('筛选狂阶',tab_x(im,'berserker'),77)]
    if desired=='castoria':
        if tries==1:return [('查找术呆',tab_x(im,'caster'),77)]
        if tries<10:return [('翻页找输出',350,351)]
        return []
    if route and tries<=last_tab+3:
        if tries%4==1:
            cls = route[tries//4]
            label = '筛选狂阶' if cls=='berserker' else '筛选克制职阶'
            return [(label,tab_x(im,cls),77)]
        return [('翻页找输出',350,351)]
    if priority:
        if tries==1:
            cls = priority[0]
            label = ('反转筛选剑阶' if key in REVERSED else
                     '筛选狂阶' if cls=='berserker' else '筛选克制职阶')
            return [(label,tab_x(im,cls),77)]
        if tries==5:
            if priority[0]!='berserker':
                return [('筛选狂阶',tab_x(im,'berserker'),77)]
            return [('筛选克制职阶',tab_x(im,None),77)]
        if tries==9:
            if desired=='single' and can_switch and priority[0]!='caster':
                return [('查找术呆',tab_x(im,'caster'),77)]
            if priority[0]=='berserker':
                return [('筛选狂阶',tab_x(im,'berserker'),77)]
            return [('筛选克制职阶',tab_x(im,None),77)]
    if tries == 1:
        return [('筛选狂阶', tab_x(im,'berserker'), 77)]
    if tries in (2, 3, 4, 6, 7, 8, 10, 11, 12):
        return [('翻页找输出', 350, 351)]
    if mixed and target in COUNTER:
        if tries==5:return [('筛选克制职阶',tab_x(im,COUNTER[target]),77)]
        if tries==9:return [('查找术呆',tab_x(im,'caster'),77)]
    if tries == 5 and desired == 'single' and can_switch:
        return [('查找术呆', tab_x(im,'caster'), 77)]
    if tries in (5, 9):
        cls=COUNTER.get(target) if tries==5 or (desired=='single' and can_switch) else None
        return [('筛选克制职阶', tab_x(im,cls), 77)]
    if tries == last_tab+4 and selected=='auto':
        guests = [(x, y) for s, x, y in rows if '客将从者' in s and 140 < x < 450 and 112 < y < 369]
        if guests:
            own, borrowed_role, borrowed_class = False, 'npc', ''
            borrowed_name = _detail(rows, guests[0][1]).partition('宝具')[0].removeprefix('从者').strip()
            return [('剧情助战', 324, guests[0][1]+30)]
    return []
