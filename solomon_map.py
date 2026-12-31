"""Route only permanent Solomon finales from the foreground quest sheet."""
import re

import cv2 as cv

import party_ai as party
from portable_vision import _blocked


def seat(text):
    # The III glyph can be read as three lowercase Ls or 川.
    name = party.norm(text)
    return {'川之座': 'iii之座', 'lll之座': 'iii之座'}.get(name, name)


def panel_seat(rows, im, title, section, spot):
    """A narrow VII can lose its last stroke in both the title and nameplate."""
    if (spot != 'vi之座' or im is None or im.shape[:2] != (432,768)
            or not any(s == '生命院斯伯纳克' and x < 106 and 221 <= y <= 238
                       for s,x,y in rows) or status_at(im,6) != 'cleared'):
        return spot
    if section == 8 and title == '生命院临终':
        # The closing story opens before the last rail changes to blue.
        suppressed = any(s in ('制压','镇压') and 242 < x < 328 and 8 < y < 42
                         for s,x,y in rows)
        story = any(s == '无战斗' and 652 < x < 737 and 70 < y < 98 for s,x,y in rows)
        if status_at(im,7) == 'cleared' or (status_at(im,7) == 'active' and suppressed and story):
            return 'vii之座'
    if status_at(im,7) == 'active' and (
            (section == 8 and title in ('vi生命院斯伯纳克','vii生命院斯伯纳克'))
            or (section is None and title == '生命院斯伯纳克最终战')):
        return 'vii之座'
    return spot


def finale(rows, im):
    """None for other pages, empty for an uncertain finale, else a quest key."""
    header = ''.join(s for s,x,y in rows if x > 465 and y < 58)
    if party._map_id(header) != 108:
        return None
    title = party.norm(''.join(s for s,x,y in sorted(rows,key=lambda t:t[1])
                              if 458 < x < 684 and 72 <= y <= 96))
    caption = party.norm(''.join(s for s,x,y in sorted(rows,key=lambda t:t[1])
                                if 455 < x < 649 and 96 < y < 109))
    if '最终战' not in title and 'boss' not in caption:
        return None
    if (not any(s == '关闭' and x < 110 and y < 52 for s,x,y in rows)
            or '终局特异点' not in header or _blocked(rows)
            or not title.endswith('最终战') or caption != 'bossbattle'
            or any(re.search('管理室|自由关卡|讨伐战|重复|圣晶|支付|购买|兑换|召唤|是否|确认',s)
                   for s,x,y in rows)):
        return ''
    costs = [(x,y) for s,x,y in rows if x > 395 and re.fullmatch(r'AP\d+',s,re.I)]
    if (len(costs) != 1 or not (457 < costs[0][0] < 521 and 117 < costs[0][1] < 145)
            or not any('进行度' in s and 535 < x < 631 and 105 < y < 125 for s,x,y in rows)):
        return ''
    b,g,r = cv.split(im[70:108,462:657])
    if ((r > b.astype(int)+48) & (r > g.astype(int)+34) & (r > 75)).mean() < .45:
        return ''
    spots = {seat(s) for s,x,y in rows if 181 < x < 240 and 278 < y < 310 and '之座' in s}
    if len(spots) == 1:
        spots = {panel_seat(rows, im, title, None, next(iter(spots)))}
    for i in range(7):
        base = str(1000830+i)
        key = base+'-1'
        q = party.QUESTS.get(base,{})
        enemy = party.BOSSES.get(key,{})
        if (q.get('war') == 108 and q.get('phases') == [1]
                and q.get('requires') == [1000803+2*i]
                and party.norm(q.get('title','')) == title == party.norm(enemy.get('title',''))
                and spots == {seat(q.get('spot',''))} and enemy.get('war') == 108
                and enemy.get('waves') == 1 and len(enemy.get('end',())) == 1):
            return key
    return ''


def active_pillar(key):
    for i, name in enumerate(('Ⅱ','Ⅲ','Ⅳ','Ⅴ','Ⅵ','Ⅶ','Ⅹ')):
        if key in (f'{1000803+2*i}-1',f'{1000830+i}-1'):
            return seat(name+'之座')
    return ''


def marked_seat(im, x, y):
    # A lit orange quest counter beside this node, and a white/blue
    # current-location diamond underneath. The gate alone has a diamond.
    h,s,v = cv.split(cv.cvtColor(im[y-95:y-72,x+21:x+45],cv.COLOR_BGR2HSV))
    if ((h >= 4) & (h <= 20) & (s > 145) & (v > 155)).sum() < 200:
        return False
    h,s,v = cv.split(cv.cvtColor(im[y-82:y-28,x-16:x+16],cv.COLOR_BGR2HSV))
    return (((h >= 94) & (h <= 118) & (s > 93) & (v > 192)).sum() > 260
            and ((s < 65) & (v > 205)).sum() > 135)


# Short drags between confirmed landmarks. Never infer a tap from a drag.
NORTH_FROM_III = ('平移所罗门地图',271,90,385,337,710)
WEST_TO_IV = ('平移所罗门地图',175,128,633,109,710)
NORTH_FROM_IV = ('平移所罗门地图',515,110,515,293,710)
EAST_FROM_VI = ('平移所罗门地图',586,219,168,220,710)
SOUTHEAST_FROM_X = ('平移所罗门地图',568,297,221,88,710)
SOUTHWEST_FROM_V = ('平移所罗门地图',166,285,612,104,710)


def status_at(im, number):
    """The left rail is blue for cleared, orange for active, else unknown."""
    y = {2:82,3:115,4:149,5:183,6:217,7:250,10:284}[number]
    b,g,r = cv.split(im[y-5:y+4,:44].astype('int16'))
    blue = ((b > r+27) & (b > 80) & (g < 180)).sum()
    orange = ((r > b+27) & (r > 110)).sum()
    if blue >= 170 and orange < 50:
        return 'cleared'
    if orange >= 170 and blue < 50:
        return 'active'
    return ''


def between_seats(key, rows, im, arrows):
    if any(120 < x < 700 and 43 <= y <= 299 for x,y in arrows):
        return None
    def at(name, x, y):
        return any(seat(s) == name+'之座' and abs(u-x) < 32 and abs(v-y) < 26
                   for s,u,v in rows)
    if (key == '1000806-1' and status_at(im,3) == 'cleared'
            and status_at(im,4) == 'active'):
        if at('iii',424,244):
            return [NORTH_FROM_III]
        # The edge of V and the top of VII identify the intermediate view.
        # VII is sometimes read as VI when the nameplate is clipped.
        if ((at('vii',548,76) or at('vi',548,76)) and at('v',721,334)
                and any(700 < x < 740 and 203 < y < 262 for x,y in arrows)):
            return [WEST_TO_IV]
    if (key == '1000808-1' and status_at(im,4) == 'cleared'
            and status_at(im,6) == 'active' and at('iv',224,245)):
        return [NORTH_FROM_IV]
    if (key == '1000812-1' and status_at(im,6) == 'cleared'
            and status_at(im,7) == 'active' and at('vi',384,245)):
        return [EAST_FROM_VI]
    if (key == '1000816-1' and status_at(im,10) == 'cleared'
            and status_at(im,5) == 'active' and at('x',385,250)):
        return [SOUTHEAST_FROM_X]
    if (key == '1000810-1' and status_at(im,5) == 'cleared'
            and status_at(im,2) == 'active' and at('v',545,245)):
        return [SOUTHWEST_FROM_V]
    return None


def follow_pan(key, origin, action):
    return (key == '1000806-1' and origin == NORTH_FROM_III[1:3]
            and action == WEST_TO_IV)


def pillar_map(rows, im, age):
    """Only called on a verified, unobstructed Solomon world map."""
    from portable_map import _arrows
    key = party.scene_key or party.quest_key
    expected = active_pillar(key)
    after = key in ('1000806-1','1000808-1','1000810-1','1000812-1','1000816-1')
    if not (expected or after or key == '1000802-4'):
        return None
    # The status list on the left is not a set of travel buttons.
    sidebar = {y//30 for s,x,y in rows if x < 107 and 49 < y < 265
               and re.search('情报室|观测所|管制|兵装|生命院|窥觉|废弃孔',s)}
    if len(sidebar) < 2:
        return [] if after else None
    if age < 2:
        return []
    if after:
        return between_seats(key, rows, im, list(_arrows(im)))
    for s,x,y in rows:
        if (expected and seat(s) == expected and 140 < x < 690 and 136 < y < 367
                and marked_seat(im,x,y)):
            return [('主线地图',x,y-55)]
    gate = any(s == '仪式原始圣门' and abs(x-385) < 25 and abs(y-248) < 24
               for s,x,y in rows)
    if gate and key == '1000802-4' and any(x > 723 and 42 < y < 81 for x,y in _arrows(im)):
        return [('平移所罗门地图',569,272,321,275,710)]
    return None
