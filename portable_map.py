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


def _arrows(a):
    # Look for a gold, downward-facing, tapered wedge. Mask out dimmed markers.
    h, s, v = cv.split(cv.cvtColor(a, cv.COLOR_BGR2HSV))
    mask = ((h > 14) & (h < 32) & (s > 143) & (v > 205)).astype(np.uint8)
    _, labels, stats, _ = cv.connectedComponentsWithStats(mask)
    for i, (x, y, w, height, area) in enumerate(stats[1:], 1):
        if not (28 <= w <= 49 and 9 <= height <= 17 and 93 <= area <= 222):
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


def terminal_arrows(a):
    return [(x,y) for x,y in _arrows(a)
            if 58 < y < 329 and (427 < x < 492 or 627 < x < 692)]


def locate(rows, im, kind):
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
            left,right=(500,718) if x<500 else (375,625)
            if any(left < u < right and -16 < v-y < 46 and CHAPTER.search(s)
                   for s, u, v in rows):
                points.append((535, y+34))
    return points[0] if len(points) == 1 else None
