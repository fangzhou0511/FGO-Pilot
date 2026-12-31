"""Read skill levels on the selected CN support row. No templates or I/O.

OCR coordinates are normalized to 768 x 432. Use the original 16:9 BGR
frame to retain the tiny numerals. A zero always means unknown, never Lv10.
The caller supplies a local RapidOCR.text_rec callable or None.
"""
from math import isfinite
from numbers import Real
import re
import unicodedata

import cv2 as cv
import numpy as np

UNKNOWN = (0, 0, 0)
_X = (506, 533, 560)
_HEADINGS = {'技能', '持有技能', '固有技能', '保有技能', '技能等级'}


def _number(v):
    return isinstance(v, Real) and not isinstance(v, bool) and isfinite(v)


def changed(before, after, y):
    """Veto a visibly replaced support row between OCR and tap.

    Both frames must already be 768x432 BGR. The anchor is the slash line,
    *not* the tap. Only compare the static servant label and level numerals.
    Portraits, player signatures, icons and friend-point glints are excluded.
    This adds a narrow veto to the caller's normal whole-frame checks.
    """
    if not _number(y) or not 112 < y <= 374:
        return False
    if any(not isinstance(a, np.ndarray) or a.shape != (432,768,3)
           or a.dtype != np.uint8 for a in (before, after)):
        return False
    y = round(y)

    def different(x1, x2, top, bottom, minimum):
        old, new = (cv.cvtColor(a[top:bottom,x1:x2], cv.COLOR_BGR2GRAY).astype(np.int16)
                    for a in (before, after))
        delta = new-old
        # Uniform lighting changes are not evidence of a new digit. Require
        # a group of strokes rather than isolated compression/sparkle pixels.
        marks = np.abs(delta-np.median(delta)) > 54
        return bool(marks.sum() >= minimum and marks.any(0).sum() >= 4
                    and marks.any(1).sum() >= 4)

    # At tap y=404 the last name can be clipped and the digits entirely
    # offscreen. Never slide those crops back up onto a neighbouring row.
    if different(185, 398, y+39, min(432,y+60), 42):
        return True
    if y+87 > 432:
        return False
    return any(different(x-8, x+8, y+75, y+87, 14) for x in _X)


def _heading(rows, y):
    """Require an unambiguous slash anchor and skill heading in that row."""
    if not _number(y) or not 112 < y < 390 or not isinstance(rows, (list, tuple)):
        return None
    anchors = []
    titles = []
    for row in rows:
        if not isinstance(row, (tuple, list)) or len(row) != 3:
            return None
        s, u, v = row
        if not isinstance(s, str) or not _number(u) or not _number(v):
            return None
        if 0 < u < 135 and abs(v-y) <= 4:
            text = ''.join(unicodedata.normalize('NFKC', s).split())
            if re.search(r'(?<!\d)\d{2,3}/', text):
                anchors.append(v)
        if 507 <= u <= 541 and 51 <= v-y <= 65:
            title = ''.join(s.split())
            if title in _HEADINGS or title == '特有技能':
                titles.append((v,title))
    if len(anchors) != 1 or len(titles) != 1:
        return None
    center, text = titles[0]
    if abs(center-anchors[0]-58) > 6 or center+30 > 432:
        return None
    return float(center), text


def _digit(item, minimum=.94):
    if not isinstance(item, (list, tuple)) or len(item) != 2:
        return 0
    text, confidence = item
    if not isinstance(text, str) or not _number(confidence) or not minimum <= confidence <= 1:
        return 0
    text = unicodedata.normalize('NFKC', text).strip()
    return int(text) if re.fullmatch(r'[1-9]|10', text) else 0


def _read(tiles, recognizer):
    try:
        # RapidOCR returns ([(text, confidence), ...], elapsed_seconds).
        result = recognizer(tiles)
    except Exception:
        # Recognition is optional. Do not retry on another row or pass on
        # recognizer exceptions that may contain unrelated OCR content.
        return ()
    if not isinstance(result, (tuple, list)) or len(result) != 2:
        return ()
    items = result[0]
    if not isinstance(items, (tuple, list)) or len(items) != len(tiles):
        return ()
    return items


def _confirm_heading(image, center, recognizer):
    # 特 and 持 can merge with the skill emblem at full-frame OCR size.
    # Only trust the actual heading twice, on the selected row itself.
    h, w = image.shape[:2]
    left, right = (round(x*w/768) for x in (508,552))
    tiles = []
    for dy in (6,7):
        top, bottom = (round(t*h/432) for t in (center-dy,center+dy+1))
        tiles.append(cv.resize(image[top:bottom,left:right],(220,72),interpolation=cv.INTER_CUBIC))
    rows = _read(tiles, recognizer)
    return len(rows) == 2 and all(
        isinstance(item,(list,tuple)) and len(item) == 2 and item[0] == '持有技能'
        and _number(item[1]) and .94 <= item[1] <= 1 for item in rows)


def read_levels(image, rows, y, recognizer):
    """Return the three independently verified levels for party_ai.choose's y."""
    if not callable(recognizer) or not isinstance(image, np.ndarray):
        return UNKNOWN
    if image.dtype != np.uint8 or image.ndim != 3:
        return UNKNOWN
    h, w, channels = image.shape
    if channels != 3 or w < 640 or h < 360 or abs(w/h-16/9) > .01:
        return UNKNOWN
    heading = _heading(rows, y)
    if heading is None:
        return UNKNOWN
    title, text = heading
    if text == '特有技能' and not _confirm_heading(image, title, recognizer):
        return UNKNOWN
    cy = title + 23

    def sample(dx, dy, offset=0):
        readable = [True]*3
        top, bottom = (round(t*h/432) for t in (cy-dy, cy+dy))
        tiles = []
        for i, cx in enumerate(_X):
            left, right = (round(t*w/768) for t in (cx+offset-dx, cx+offset+dx))
            crop = image[top:bottom, left:right]
            gray = cv.cvtColor(crop, cv.COLOR_BGR2GRAY)
            if (gray < 105).mean() < .06 or (gray > 159).mean() < .06:
                readable[i] = False
            tiles.append(cv.resize(crop, (dx*11, dy*11), interpolation=cv.INTER_CUBIC))
        items = _read(tiles, recognizer) if any(readable) else ()
        return [v if ok else None for v,ok in zip(items,readable)]

    # Require two confident, consistent readings. When both crops agree but
    # one score is marginal, recheck with the tighter width and taller height.
    # Never resolve a conflicting digit by voting, or infer a missing level.
    first, second = sample(8,6), sample(9,7)
    if not first or not second:
        return UNKNOWN
    levels = [0]*3
    extra = narrow = None
    for i,(a,b) in enumerate(zip(first,second)):
        value = _digit(a,.60)
        if not value or _digit(b,.60) != value:
            continue
        if _digit(a) and _digit(b):
            levels[i] = value
        elif (_digit(a) or _digit(b)) and _digit(a,.90) and _digit(b,.90):
            if extra is None:
                extra = sample(8,7)
            if extra and _digit(extra[i]) == value:
                levels[i] = value
        elif value < 10 and (_digit(a,.80) or _digit(b,.80)):
            # A single left-aligned numeral may share the wide crop with
            # artwork. Require two new high-confidence reads of that numeral.
            # Neither a truncated ten nor a disagreeing pair is eligible.
            if narrow is None:
                narrow = sample(6,6,-1), sample(7,6,-1)
            if all(row and _digit(row[i]) == value for row in narrow):
                levels[i] = value
    return tuple(levels)
