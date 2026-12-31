"""Recognize a route one screen at a time. Click only OCR anchors from that screen."""
import re
import unicodedata

from event_guides import window
from farm import RISK

DENY=re.compile(r'购买|支付|召唤|变还|使用道具|是否|确定要|取消|没有相关任务|暂无相关任务|兑换|战败|加载中|连接中|奖励详情|继续挑战|确认|撤退|解锁条件|已结束|编队限制')
BLOCKED=re.compile(r'通关后开放|开放条件|未开放|尚未解锁|未解放|已结束|无法进行|无法挑战|限时结束|主线任务|主线关卡|MainQuest',re.I)
PROMO=r'(?:【[^【】]{1,20}】|\[[^\[\]]{1,20}\])'
LEVELS=('初级','中级','上级','超级','极级')
DAILY_SWEEP=39


def norm(s):
    return re.sub(r'[\s·・<>\[\]【】〈〉《》「」!！、]','',unicodedata.normalize('NFKC',s)).lower()


def _unique(rows, words, where):
    wanted={norm(s) for s in words if s}
    found=[(x,y) for s,x,y in rows if where(x,y) and norm(s) in wanted]
    return found[0] if len(found)==1 else None


def _titles(rows,task):
    """Yield a single anchor per exact title, with any verified campaign prefix."""
    names={norm(s) for s in [task['quest'],*task.get('aliases',[])] if s}
    if task.get('category')=='种火集结':
        # Reverse order labels refer to the same two classes during all-open campaigns.
        names.update(re.sub(r'(种火|集结)([剑弓枪骑术暗杀狂])([剑弓枪骑术暗杀狂])篇',r'\1\3\2篇',n) for n in list(names))
    for s,x,y in rows:
        if not (375<=x<=686 and 52<=y<=343):continue
        if task['kind']=='daily':
            # The New badge and recommended level share the title's baseline.
            # Only an adjacent difficulty may complete a split daily title.
            raw=re.sub(r'\s+','',unicodedata.normalize('NFKC',s))
            right=sorted((u,norm(t)) for t,u,v in rows if x<u<695 and abs(v-y)<9)
            if right and right[0][1] in LEVELS:
                if norm(raw).endswith(LEVELS) or sum(t in LEVELS for _,t in right)>1:continue
                raw+=right[0][1]
            # OCR can separate the bracketed label from 每日替换 and the title.
            left=max(((u,t) for t,u,v in rows if 370<u<x and abs(v-y)<9),default=None)
            if left:
                prefix=re.sub(r'\s+','',unicodedata.normalize('NFKC',left[1]))
                if re.fullmatch(PROMO+r'(?:每日替换)?',prefix):raw=prefix+raw
            promo=re.match(PROMO+r'(?=每日替换)',raw)
            title=raw[promo.end():] if promo else raw
            if norm(title) in names:yield x,y,bool(promo)
        else:
            line=sorted((u,t) for t,u,v in rows if 370<u<695 and abs(v-y)<9)
            if norm(s) in names or (line and line[0][0]==x and norm(''.join(t for _,t in line)) in names):
                yield x,y,False


def _match(rows,task,titles=None):
    candidates=[]
    for x,y,promo in (_titles(rows,task) if titles is None else titles):
        band=''.join(t for t,u,v in rows if u>365 and -24<=v-y<63)
        if BLOCKED.search(norm(band)):continue
        ap=[int(m[1]) for t,u,v in rows if 381<=u<=605 and 3<=v-y<=61
            and (m:=re.fullmatch(r'(?:消耗)?AP(\d{1,2})',norm(t),re.I))]
        levels=[int(m[1]) for t,u,v in rows if u>365 and -24<=v-y<63
                for m in re.finditer(r'等级(\d+)',norm(t))]
        discounted=(promo and task.get('recommend_level') and ap==[task['ap']//2]
                    and levels==[task['recommend_level']]
                    and any('每日任务' in t and u>540 and v<52 for t,u,v in rows))
        if ap!=[task['ap']] and not discounted:continue
        if task.get('difficulty') and task['kind']=='daily' and norm(task['difficulty']) not in norm(band):
            continue
        candidates.append((x,y+11))
    return candidates


def _daily_direction(rows,task):
    """Pick an initial direction once. QP stages are normally near the bottom."""
    if task.get('category')!='宝物库之门':return False
    if task.get('difficulty') not in LEVELS:return True
    visible=[i for i,d in enumerate(LEVELS) if any(
        375<=x<=686 and 52<=y<=343 and '打开宝物库之门'+d in norm(s) for s,x,y in rows)]
    return not visible or LEVELS.index(task['difficulty'])>min(visible)


class Route:
    def __init__(self,task):
        self.task=task
        self.at=''
        self.pending=''
        self._reset_search()

    def _reset_search(self):
        self.page=0
        self.signature=None
        self.seen=set()
        self.forward=False
        self.direction=False
        self.reversed=False

    def sent(self,label):
        if label=='查找关卡':
            if self.page and self.direction!=self.forward:self.reversed=True
            self.page+=1
            self.seen.add((self.direction,self.signature))
            self.forward=self.direction
        elif label.startswith('前往'):
            self._reset_search()
            self.at=self.pending
        elif label=='指定关卡':
            self._reset_search()

    def decide(self,rows):
        t=self.task
        text='|'.join(s for s,x,y in rows)
        if re.search('没有相关任务|暂无相关任务',text):return None,'当前地点无关卡'
        if re.search('好友申请|申请好友|出现错误|通信失败|网络错误|[|]提示[|]|^提示[|]',text):
            return None,'弹窗遮挡，停止选关'
        if any(118<x<651 and 70<y<400 and s in ('确定','关闭','是','否','提示','决定','确认','取消') for s,x,y in rows):
            return None,'弹窗遮挡，停止选关'
        # A rotating banner above the Gate advertises the gacha. Ignore only
        # the exact banner line for a verified Gate tap below the banner.
        gate_visible=(self.task['kind']=='daily'
                      and any(s=='终端' and x>640 and y<40 for s,x,y in rows)
                      and any(s=='迦勒底之门' and 380<x<690 and 180<y<333 for s,x,y in rows))
        check='|'.join(s for s,x,y in rows if not (gate_visible and s=='圣晶石召唤' and x>500 and 55<y<142)
                       and not re.fullmatch(r'未确认坐标x-[a-z0-9]+',norm(s)))
        if DENY.search(check) or RISK.search(check):return None,''
        if any(x<300 and y>370 and s in ('终端','编队','强化') for s,x,y in rows):return None,''
        header=norm(''.join(s for s,x,y in rows if x>375 and y<=51))
        home='终端' in header and any(s in ('通知','迦勒底之门') for s,x,y in rows)
        panel=any(x<124 and y<55 and s in ('关闭','返回') for s,x,y in rows)
        chapter=norm(t.get('chapter',''))
        category=[t.get('category',''),*t.get('category_aliases',[])]
        gate='迦勒底之门' in header
        daily=t['kind']=='daily'
        event=t['kind']=='event'
        if event and window(t,t)!='开放中':return None,'活动已过期或尚未开放'
        group=daily and any(norm(s) in header for s in category if s)
        chapters=[t.get('chapter',''),*t.get('chapter_aliases',[])]
        area=bool(chapter and any(norm(c) in header for c in chapters if c))
        spot=t.get('spot','')
        on_spot=(not spot or self.at=='地点' or any(norm(s)==norm(spot) and x<370 and 65<y<360 for s,x,y in rows))
        selected=[norm(s) for s,x,y in rows if 183<=x<=239 and 278<=y<=310 and len(norm(s))>1]
        if area and panel and spot and selected and norm(spot) not in selected:
            return None,'已选地点与目标不一致'
        in_list=panel and (group or (gate and daily) or (area and on_spot))
        has_ap=any(x>380 and re.fullmatch(r'(?:消耗)?ap\d{1,2}',norm(s)) for s,x,y in rows)
        if in_list and has_ap:
            titles=list(_titles(rows,t))
            matches=_match(rows,t,titles)
            if len(matches)>1:return None,'同屏有多个同名关卡，停止选关'
            if matches:return ('指定关卡',*matches[0]),''
            if titles:
                return None,'关卡 AP、开放状态或难度无法核实'
        def goto(key,words,where=lambda x,y:365<x<735 and 57<y<357):
            self.pending=key
            loc=_unique(rows,words,where)
            if loc:return ('前往'+key,*loc)
        if home:
            words=[t['entry']] if daily or event else [*chapters,t['entry'],*t.get('entry_aliases',[])]
            action=goto('副本入口',words)
            if action:return action,''
        elif gate and daily:
            action=goto('资源分类',['每日任务']) or (not has_ap and goto('资源分类',category))
            if action:return action,''
        elif not daily and area and not panel and spot and not has_ap:
            action=goto('地点',[spot],lambda x,y:45<x<730 and 78<y<352)
            if action:return action,''
        elif t['kind']=='free' and re.search('主线记录|主线物语记录|主要记录|已通关|主线章节',header):
            action=goto('章节',chapters)
            if action:return action,''
        if (in_list and has_ap) or (gate and daily) or home or (re.search('主线记录|主要记录|主线物语记录',header) and not daily):
            long_list=daily and area and panel and has_ap
            cells=sorted((y,x,norm(s)) for s,x,y in rows if x>380 and 55<y<361)
            self.signature=tuple(s for _,_,s in cells if not long_list or not re.search('剩余|期间|友情点',s))
            if not self.signature:return None,''
            self.direction=not (gate or (home and (daily or event)))
            if long_list:
                # A list can reopen anywhere. A repeated page in the first
                # direction is an edge, not proof that the target is absent.
                # Reserve half the budget for the return sweep if OCR jitters.
                self.direction=self.forward if self.page else _daily_direction(rows,t)
                if not self.reversed and (self.page>=DAILY_SWEEP or (self.direction,self.signature) in self.seen):
                    self.direction=not self.direction
            if self.page>=(2*DAILY_SWEEP if long_list else 7) or (self.direction,self.signature) in self.seen:
                return None,'当前列表未找到已开放的目标关卡，请打开准确的关卡列表再运行'
            # Terminal, Gate and daily lists remember an arbitrary previous
            # position. Search towards the Gate first and then across pages.
            if gate or (home and (daily or event)):
                return ('查找关卡',571,101,571,337,340),''
            if long_list:
                a,b=(330,119) if self.direction else (119,330)
                return ('查找关卡',556,a,556,b,410),''
            return ('查找关卡',581,330,581,141,480),''
        return None,''
