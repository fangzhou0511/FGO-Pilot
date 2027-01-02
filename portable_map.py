"""Locate only the foreground main-story marker, without stored screenshots."""
import re

import cv2 as cv
import numpy as np

from portable_vision import normalize, _rows, _blocked

CHAPTER = re.compile(
    r'特异点|异闻带|异闻域|Lostbelt|终局|地狱界曼荼罗|平安京|序章|序/2018|'
    r'神圣圆桌|卡美洛|巴比伦|人智统合|永冻|永久冻土|由伽|阿瓦隆|妖精圆桌|'
    r'亚特兰蒂斯|奥林波斯|诸神黄昏|无间冰焰|星间都市', re.I
)


def _arrows(a, *, compact=False):
    # Look for a gold, downward-facing, tapered wedge. Mask out dimmed markers.
    h, s, v = cv.split(cv.cvtColor(a, cv.COLOR_BGR2HSV))
    mask = ((h > 14) & (h < 32) & (s > 143) & (v > (178 if compact else 205))).astype(np.uint8)
    _, labels, stats, _ = cv.connectedComponentsWithStats(mask)
    for i, (x, y, w, height, area) in enumerate(stats[1:], 1):
        if compact:
            if not (24 <= w <= 35 and 8 <= height <= 12 and 60 <= area <= 135):
                continue
        elif not (28 <= w <= 49 and 9 <= height <= 17 and 93 <= area <= 222):
            continue
        if not (21 < y < 378 and .18 < area/(w*height) < .47):
            continue
        patch = labels[y:y+height, x:x+w] == i
        widths = patch.sum(axis=1)
        if widths[-3:].mean() >= widths.max() * .55 or widths.argmax() >= height*.7:
            continue
        tip = np.nonzero(patch[-2:])[1]
        if len(tip) and abs(tip.mean() - w/2) < 5:
            yield int(x+w//2), int(y)


def _quest(rows, a, x, y):
    # A quest tile has its own marker over the left edge, a blue title band
    # and a title/cost row. A dim marker on the underlying map is unrelated.
    if not 386 < x < 455 or not 58 < y < 359:
        return None
    b, g, r = cv.split(a[y-5:y+13, 463:665])
    if ((b > 96) & (b.astype(int) > r.astype(int)+45) & (g > 45)).mean() < .45:
        return None
    details = ''.join(s for s, u, v in rows if 450 < u < 724 and -17 < v-y < 63)
    section = any(re.search('第.+节|序章|终章', s)
                  and abs(x-u) < 48 and 20 < v-y < 66 for s, u, v in rows)
    if ('自由关卡' in details or '强化关卡' in details or '幕间物语' in details):
        return None
    if not (section or re.search('Main|主线', details, re.I)):
        return None
    if re.search('AP|进行度|推荐|消耗|主线|Main', details, re.I):
        return x, y-6
    return None


def optional_chapter(rows,y):
    # Epic of Remnant is optional on the route from Solomon to Part 2.
    return any(x>353 and abs(v-y)<54 and re.search(r'亚种(?:特异点|断章)|新宿幻灵|下总国|塞勒姆',s)
               for s,x,v in rows)


def terminal_arrows(a):
    return [(x,y) for x,y in _arrows(a)
            if 58 < y < 329 and (427 < x < 492 or 627 < x < 692)]


def _covered_node(a, rows, expected):
    # The large Tiamat sprite can cover the arrow. Check the remaining
    # gold pixels, red node and numbered orange badge around one nameplate.
    labels=[(x,y) for s,x,y in rows if s==expected]
    if len(labels)!=1:
        return None
    x,y=labels[0]
    if not (72<=x<=702 and 152<=y<=360):
        return None
    h,s,v=cv.split(cv.cvtColor(a[y-148:y,x-42:x+46],cv.COLOR_BGR2HSV))
    yy,xx=np.mgrid[:148,:88]
    d=(xx-70)**2+(yy-100)**2
    white=(s<80)&(v>205)
    orange=(h>2)&(h<21)&(s>150)&(v>187)
    red=((h>170)|(h<4))&(s>150)&(v>68)
    gold=(h>13)&(h<32)&(s>95)&(v>149)
    if ((orange&(d<144)).sum()>=180 and (white&(d<225)&(d>100)).sum()>=55
            and (white&(d<49)).sum()>=7 and red[107:132,7:77].sum()>=180
            and gold[:52,7:77].sum()>=8):
        return x,y-34
    return None


def locate(rows, im, kind, *, expected_spot=''):
    """Return map/terminal taps or the quest marker anchor, never a fallback tap.

    The quest anchor is for the planner. Add (+85, +22) only for navigation.
    """
    if kind not in ('map', 'quest', 'terminal'):
        return None
    a = normalize(im)
    if a is None:
        return None
    rows = _rows(rows)
    if _blocked(rows) or any(s in ('返回', '关闭') and y >= 60 for s, x, y in rows):
        return None
    title = ''.join(s for s, x, y in rows if x > 450 and y < 58)
    top = {s for s, x, y in rows if x < 115 and y < 56}
    if kind == 'terminal':
        if '终端' not in title or '关闭' in top:
            return None
    else:
        if not CHAPTER.search(title):
            return None
        if kind == 'quest' and ('关闭' not in top or '管理室' in top):
            return None
        if kind == 'map' and ('管理室' not in top or '关闭' in top or not any(
                s == '菜单' and x > 610 and y > 344 for s, x, y in rows)):
            return None
    points = []
    arrows = terminal_arrows(a) if kind == 'terminal' else _arrows(a)
    if kind == 'terminal' and len(arrows) != 1:
        return None
    for x, y in arrows:
        if kind == 'quest':
            point = _quest(rows, a, x, y)
            if point:
                points.append(point)
        elif kind == 'map':
            if 66 <= x <= 705 and 43 <= y <= 299:
                points.append((x, y+60))
        else:
            # Adjacent chapter banners alternate the emblem and NEXT arrow.
            if optional_chapter(rows,y):
                continue
            left,right=(500,718) if x<500 else (375,625)
            if any(left < u < right and -16 < v-y < 46 and CHAPTER.search(s)
                   for s, u, v in rows):
                points.append((535, y+34))
    if kind=='map' and re.search(r'由伽|刹多罗|LostbeltNo[.]?4',title,re.I):
        # During the node reveal the terrain can be the only gold wedge.
        tags=[(x,y) for s,x,y in rows if s=='下一个']
        if tags:
            points=[(x,y) for x,y in points if len(tags)==1
                    and abs(x-tags[0][0])<=12 and 64<=y-tags[0][1]<=83]
        else:
            points=[(x,y) for x,y in points if any(abs(x-u)<=12 and 23<=v-y<=78
                    and re.fullmatch('[一-龥]{2,10}',s) and v<340 for s,u,v in rows)]
    if kind=='map' and len(points)>1:
        # Bright terrain can also form a gold wedge. Require one matching caption.
        tags=[(x,y) for s,x,y in rows if s=='下一个']
        if len(tags)==1:
            u,v=tags[0]
            points=[(x,y) for x,y in points if abs(x-u)<=12 and 64<=y-v<=83]
    if not points and kind=='map' and '亚特兰蒂斯' in title:
        # The central core uses a smaller NEXT wedge than other nodes.
        core=[(x,y) for s,x,y in rows if s=='中央核']
        if len(core)==1:
            u,v=core[0]
            points=[(x,y+60) for x,y in _arrows(a,compact=True)
                    if 66<=x<=705 and 43<=y<=299 and abs(x-u)<=10 and 80<=v-y<=104]
    if (not points and kind=='map' and expected_spot in ('波斯湾','提亚马特')
            and re.search('第七特异点|巴比伦尼亚',title)):
        return _covered_node(a,rows,expected_spot)
    return points[0] if len(points) == 1 else None
