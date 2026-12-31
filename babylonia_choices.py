"""Recognize verified battle-affecting choices in Babylonia and Lostbelt 1 (CN).

The pair of button labels comes from the CN scripts' selectBranch markers.
For example https://static.atlasacademy.io/CN/Script/01/0100071240.txt and
https://static.atlasacademy.io/CN/Script/01/0100071450.txt (replace 1450
with 1410, 1420, 1440 or 1460 for the other four).
Fight variants: https://fgo.wiki/w/巴比伦尼亚#第14节
Russia choices and variants: https://fgo.wiki/w/第一异闻带 (sections 8 and 16).

Rows are (text, center_x, center_y) on a 768x432 game image. Coordinates
are a guard, never the source of an answer. No tap on a partial match.
"""
from math import isfinite
from numbers import Real
import re
import unicodedata


# Expected top and bottom labels after punctuation removal, then 1-based
# choice. Each result agrees with the corresponding local bosses.json row.
_QUETZ = '赞同魁札尔科亚特尔'
_ISHTAR = '伊什塔尔'
_ERESH = '埃列什基伽勒'
_VILLAGE = '说不定它会去袭击村庄战斗吧'
_PAIRS = {
    '3000110-1': ('趁它还没发现我们赶紧回避吧', _VILLAGE, 2),
    '3000118-2': ('我想帮忙采伐林木', '我想帮忙挖掘隧道', 1),
    '1000712-4': (_QUETZ, '不'+_QUETZ, 2),
    '1000714-1': (_ISHTAR, _ERESH, 2),
    '1000714-2': ('不用想也知道是'+_ISHTAR+'小姐', '经过深思熟虑决定是'+_ERESH, 1),
    '1000714-4': ('洁癖我不是很明白大概是'+_ISHTAR+'吧', _ERESH, 2),
    '1000714-5': ('油脂与肉与'+_ISHTAR, '对肝脏有益的'+_ERESH, 2),
    '1000714-6': (_ERESH+'没有错', '我没兴趣那是你该尽的职责', 2),
}
KEYS = frozenset(_PAIRS)
_DANGER = re.compile(
    r'圣[晶品]|聖晶|晶石|支付|消耗|付费|有偿|购买|兑换|使用道具|令咒|复活|续关|战败|全灭|'
    r'召唤|恢复|行动力|充值|引继|是否|确定|取消|确认|关闭|返回|领取|重试|通信失败|'
    r'助战|队伍|终端|菜单|战斗|技能使用|请选择对象|关卡|任务开始|开始任务|跳过剧情|剧情跳过|删除|贩卖|强化'
)
_SEPARATORS = re.compile(r'[\s.,，。!?！？…·・()、]+')


def _read(rows):
    """Accept OCR punctuation and whitespace, preserving every actual word."""
    if not isinstance(rows,(tuple,list)) or len(rows)>64:
        return None
    out=[]
    for row in rows:
        if not isinstance(row,(tuple,list)) or len(row)!=3:
            return None
        s,x,y=row
        if not isinstance(s,str) or len(s)>256:
            return None
        if any(isinstance(v,bool) or not isinstance(v,Real) or not isfinite(v) for v in (x,y)):
            return None
        if not (0<=x<768 and 0<=y<432):
            return None
        s=_SEPARATORS.sub('',unicodedata.normalize('NFKC',s))
        if s:
            out.append((s,x,y))
    return out


def _buttons(rows, key):
    """Two centered, vertically separated single-line choices only."""
    # One complete story option contains 战斗. Exempt that exact label
    # only in its own phase. The pair and layout must still match below.
    if _DANGER.search(''.join(s for s,_,_ in rows
                              if not (key == '3000110-1' and s == _VILLAGE))):
        return None
    center=[]
    for s,x,y in rows:
        # SKIP and the bottom log/auto controls can remain visible.
        if s.upper() in ('SKIP','跳过') and 632<=x and y<=61:
            continue
        if s in ('自动','记录','纪录','LOG','AUTO') and x>=678 and y>=303:
            continue
        if 80<=y<=300 and 120<=x<=648:
            center.append((s,x,y))
        elif y<300 or (y<327 and 210<=x<=565) or x<25 or x>680:
            return None
    if len(center)!=2:
        return None
    top,bottom=sorted(center,key=lambda v:v[2])
    if not (310<=top[1]<=458 and 310<=bottom[1]<=458 and abs(top[1]-bottom[1])<=42
            and 35<=bottom[2]-top[2]<=125):
        return None
    return top,bottom


def choose(rows, key):
    """Return at most one center from this frame, bound to the active phase."""
    if not isinstance(key,str) or key not in KEYS:
        return []
    current=_read(rows)
    if not current:
        return []
    buttons=_buttons(current,key)
    upper,lower,answer=_PAIRS[key]
    if not buttons or (buttons[0][0],buttons[1][0])!=(upper,lower):
        return []
    # A duplicated label outside the pair is ambiguous, including dialogue
    # history. In particular, never match 赞同 inside 不赞同 by substring.
    if sum(s in (upper,lower) for s,_,_ in current)!=2:
        return []
    _,x,y=buttons[answer-1]
    return [('剧情分支',round(x),round(y))]


def is_branch(rows, key):
    """A partial branch should wait for a fresh frame, not fall back to SKIP."""
    if not isinstance(key,str) or key not in KEYS:
        return False
    current=_read(rows)
    if not current:
        return False
    markers=('赞同','魁札尔','科亚特尔') if key=='1000712-4' else (
        _ISHTAR,_ERESH,'洁癖','深思熟虑','对肝脏','我没兴趣','该尽的职责')
    if key=='3000110-1':
        markers=('还没发现','赶紧回避','袭击村庄','战斗吧')
    if key=='3000118-2':
        markers=('帮忙','采伐林木','挖掘隧道')
    return any(120<=x<=648 and 80<=y<=300 and any(m in s for m in markers)
               for s,x,y in current)
