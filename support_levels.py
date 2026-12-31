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
            if ''.join(s.split()) in _HEADINGS:
                titles.append(v)
    if len(anchors) != 1 or len(titles) != 1:
        return None
    if abs(titles[0]-anchors[0]-58) > 6 or titles[0]+30 > 432:
        return None
    return float(titles[0])


def _digit(item):
    if not isinstance(item, (list, tuple)) or len(item) != 2:
        return 0
    text, confidence = item
    if not isinstance(text, str) or not _number(confidence) or not .94 <= confidence <= 1:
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
        return UNKNOWN
    if not isinstance(result, (tuple, list)) or len(result) != 2:
        return UNKNOWN
    items = result[0]
    if not isinstance(items, (tuple, list)) or len(items) != 3:
        return UNKNOWN
    return tuple(_digit(item) for item in items)


def read_levels(image, rows, y, recognizer):
    """Return the three independently verified levels for party_ai.choose's y."""
    if not callable(recognizer) or not isinstance(image, np.ndarray):
        return UNKNOWN
    if image.dtype != np.uint8 or image.ndim != 3:
        return UNKNOWN
    h, w, channels = image.shape
    if channels != 3 or w < 640 or h < 360 or abs(w/h-16/9) > .01:
        return UNKNOWN
    title = _heading(rows, y)
    if title is None:
        return UNKNOWN
    cy = title + 23
    reads = []
    readable = [True]*3
    # The second crop includes one more pixel of context in each direction.
    # Keep the same order and batch length even if only one slot is blank.
    for dx, dy in ((8, 6), (9, 7)):
        top, bottom = (round(t*h/432) for t in (cy-dy, cy+dy))
        tiles = []
        for i, cx in enumerate(_X):
            left, right = (round(t*w/768) for t in (cx-dx, cx+dx))
            crop = image[top:bottom, left:right]
            gray = cv.cvtColor(crop, cv.COLOR_BGR2GRAY)
            if (gray < 105).mean() < .06 or (gray > 159).mean() < .06:
                readable[i] = False
            tiles.append(cv.resize(crop, (dx*11, dy*11), interpolation=cv.INTER_CUBIC))
        if not any(readable):
            return UNKNOWN
        reads.append(_read(tiles, recognizer))
    return tuple(a if ok and a == b else 0 for ok, a, b in zip(readable, *reads))
