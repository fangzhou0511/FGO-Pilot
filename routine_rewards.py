"""Single-frame CN reward planner. No screen capture, input or ADB calls.

Use one instance per run. Call decide() on each fresh frame, prepare() after
the caller's final stale-frame check, and sent() only after successful input.
Amounts and free status must be readable in the game, not inferred from time.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import re
import time
import unicodedata

import numpy as np

from settings import LOCAL

CN = timezone(timedelta(hours=8))
QUESTS = ('missions','daily','weekly')
MENU = {'终端':81,'编队':181,'强化':284,'召唤':384,'商店':484,'好友':588,'个人空间':682}
PAID = re.compile(r'圣[晶品]|聖[晶品]|[晶品]石|付费|有偿|充值|支付|购买|稀有魔力棱镜|稀有棱镜|金方块')
RISK = re.compile(r'续关|复活|令咒|删[除去]|引继|引継|替换存档|验证[码身]|通信失败|网络异常|重试|'
                  r'是否退出|账号登录|区服选择|库存不足|持有上限|仓库已满|超过上限|空间不足|'
                  r'无法召唤|恢复行动力|使用道具|灵基变还确认|战败|全灭|出售确认|圣杯|清除缓存')
BUTTON = r'关闭|取消|是|否|确定|确认|决定|同意|执行|前往|继续|重试|OK'
START = re.compile(r'通关|完成|击败|打倒|消灭|累计|任意|进行|收集|获得|编入|在队伍|通过|达成|战利品|讨伐|战斗中')
RATIO = re.compile(r'(?<!\d)(\d{1,4})/(\d{1,4})(?!\d)')
TABS = {'daily':r'每日|每日任务|日常|日常任务','weekly':r'每周|每周任务|周常|周常任务'}
FREE = ('免费友情十连','确认免费友情十连')
TICKET = '确认魔力棱镜兑换呼符'
TICKET_TEXT = '兑换1张可进行1次圣晶石召唤的呼符'


def _norm(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC',value)).replace('，',',')


def _unique(items):
    return items[0] if len(items)==1 else None


def _green_cube(im,x,y):
    b,g,r=im[y-14:y+15,x-14:x+15].astype(np.int16).transpose(2,0,1)
    return ((g>146)&(g>r+30)&(g>b+20)).mean()>.38


def _ticket_received(p,n):
    if not (1<=n<=5 and p.one('成功获得',345,130,420,151) and
            p.one(fr'『呼符[×x]{n}』。?',320,152,449,175) and
            p.one('追加至所持道具中',313,198,459,222) and
            p.one('关闭',355,320,418,356)):
        return False
    stock=p.one(r'所持\d+个→\d+个',312,226,453,257)
    if not stock or re.search('是否|取消|再次|消耗|使用|购买|确认|决定|不足',p.text):return False
    before,after=map(int,re.findall(r'\d+',stock[0]))
    return after-before==n


class Screen:
    def __init__(self, rows):
        self.rows = sorted([(_norm(s),int(x),int(y)) for s,x,y in rows
                            if s and 0<=x<768 and 0<=y<432],key=lambda a:(a[2],a[1]))
        self.text = ''.join(s for s,_,_ in self.rows)

    def matches(self, pat, left=0, top=0, right=767, bottom=431):
        return [(s,x,y) for s,x,y in self.rows if left<=x<=right and top<=y<=bottom
                and re.fullmatch(pat,s,re.I)]

    def one(self, *args):
        return _unique(self.matches(*args))

    def area(self, left, top, right, bottom):
        return '|'.join(s for s,x,y in self.rows if left<=x<=right and top<=y<=bottom)

    def modal(self):
        return bool(self.matches(BUTTON,104,106,661,405) or
                    re.search(r'是否|确定要|请确认|确认召唤|召唤确认|兑换确认|确认兑换|交换确认|'
                              r'注意事项|操作提示|请[先选]|错误|提示信息|确认购买|数量选择|需要消耗',self.text)
                    or self.matches(r'提示|警告|通知|公告|错误|确认',154,50,600,284))


@dataclass(frozen=True)
class Decision:
    status: str
    reason: str = ''
    action: tuple | None = None
    daily: list = field(default_factory=list)
    weekly: list = field(default_factory=list)
    free_friend: bool = False
    all_done: bool = False
    # A finished screen check does not necessarily prove the reward was collected.
    outcome: str = '待核实'


def periods(when=None):
    """CN calendar keys. Never use a day change as proof an offer is free."""
    dt = (when or datetime.now(CN)).astimezone(CN)
    day = dt.date()
    login_day = (dt-timedelta(hours=4)).date().isoformat()
    return dict(daily=day.isoformat(),missions=day.isoformat(),
                weekly=(day-timedelta(days=day.weekday())).isoformat(),
                tickets=dt.strftime('%Y-%m'),friend=login_day,login=login_day,home='')


def _selected(im):
    """A blue tab, never a red unread badge or the exchange button."""
    selected=[]
    for i,kind in enumerate(('daily','weekly','special','limited')):
        x=386+i*80
        b,g,r=im[77:96,x-27:x+27].astype(np.int16).transpose(2,0,1)
        if ((b>165)&(b-r>60)&(g>92)&(g<234)).mean()>.45:
            selected.append(kind)
    return _unique(selected)


def _weekly_full(p,im):
    # A small 7/7 can OCR as 717. Verify both slanting sevens and the slash
    # in the header, separately from the account's currency and unread badges.
    if not p.one('717',532,126,545,134):return False
    white=im[121:139,516:555].min(axis=2)>157
    def seven(x):
        return (white[2:6,x:x+9].sum(axis=1).max()>=6
                and white[5:9,x+4:x+9].sum()>=3
                and white[10:14,x:x+6].sum()>=3
                and not white[5:9,x:x+2].any())
    return seven(10) and seven(25) and white[4:14,19:24].sum()>=8


def _bar(im,y):
    # Use the first part of the bar, above the numbers printed on it. A pop-up
    # can hide the first few columns, so also check the location of the edge.
    b,g,r=im[y+5:y+14,365:577].astype(np.int16).transpose(2,0,1)
    columns=(((g>=155)&(g-r>41)&(g-b>55)).mean(axis=0)>.25)
    edge=int(np.flatnonzero(columns)[-1])+1 if columns.any() else 0
    if int(columns.sum())<edge-21:return None
    return edge/len(columns)


def _task_cards(page,im,kind):
    """Each complete visible card has its own progress caption and gauge."""
    cards=[]
    if kind not in TABS or _selected(im)!=kind:return cards
    anchors=page.matches(r'[目自]标进行度|目标进度|任务进行度',360,164,476,411)
    for _,_,y in anchors:
        # The left half of the mission screen contains unrelated notices.
        if y<198:continue
        pieces=[(v,x,s) for s,x,v in page.rows if 359<=x<=586 and y-40<=v<=y-13
                and not re.search('领取|进行度|已完成|剩余|任务期限|^Mission$',s)]
        title=''.join(s for _,_,s in sorted(pieces))
        # Seasonal bonus headings can occupy their own OCR row or be merged
        # with the daily goal. Never strip an unknown objective or condition.
        title=re.sub(r'^[【\[]?20\d\d年新年限定报酬[2-9]倍[】\]]?(?=(?:通?关|完成)[123]次)', '',title)
        title=re.sub(r'^关([123]次关卡)$',r'通关\1',title)
        title=re.sub(r'^败(?=\d)','击败',title)
        if not title or not START.search(title):continue
        daily=re.fullmatch(r'(?:通关|完成)([123])次(?:任意)?关卡',title)
        if (kind=='daily')!=bool(daily):continue
        completed=bool(page.one('已完成|已达成',486,y+7,594,y+25))
        claimed=page.one('已领取|已自动领取|已获取|领取完毕',632,y-18,744,y+2)
        available=page.one('可领取',488,y-65,567,y-47)
        if available and claimed:continue
        ratios=page.matches(r'\d{1,4}/\d{1,4}',352,y+7,475,y+25)
        if len(ratios)>1:continue
        ratio=tuple(map(int,ratios[0][0].split('/'))) if ratios else None
        targets={int(n) for n in re.findall(r'(\d{1,4})(?:个|次|骑|名|体|件|枚|场|只|位|种|关)',title)}
        if len(targets)>1:continue
        expected=next(iter(targets),None)
        fill=_bar(im,y)
        if fill is None:continue
        status=''
        if completed and (available or claimed) and fill>.95:
            # On complete bars OCR may lose a slash or the leading digit.
            # Use the explicit goal only when both completion markers agree.
            total=expected or (ratio[1] if ratio and ratio[0]==ratio[1] else None)
            if not total or (ratio and ratio[1]!=total):continue
            current=total
            status=' '+(claimed[0] if claimed else '可领取')
        else:
            if completed or available or claimed or not ratio:continue
            current,total=ratio
            if (not 0<=current<total or expected!=total or abs(fill-current/total)>.06
                    or (not current and fill>.025) or (current and not fill)):
                continue
        cards.append((title,f'{title} {current}/{total}{status}',bool(available)))
    return cards


def mission_rows(rows,im=None,kind=None):
    """Only return verified mission progress. Text alone cannot prove the tab."""
    if getattr(im,'shape',None)!=(432,768,3):return []
    p=Screen(rows)
    return [s for _,s,_ in _task_cards(p,im,kind or _selected(im))]


class Rewards:
    def __init__(self, kind, folder=LOCAL, *, clock=None):
        if kind not in ('tickets','friend','home','login',*QUESTS):
            raise ValueError('未知日常任务')
        self.kind = kind
        self.clock = clock or (lambda:datetime.now(CN))
        self.period = periods(self.clock())[kind]
        self.root = Path(folder)/'reward-locks'
        self.lock = self.root/(kind+'-'+self.period+'.pending')
        self.receipt = self.lock.with_suffix('.done')
        self.steps = 0
        self.last = ''
        self.at = self.started = None
        self.proposal = self.prepared = None
        self._candidate = self._pending = None
        self.owner = False
        self.phase = ''
        self.ticket_count = 0
        self.scans = self.scrolls = 0
        self.tab = 'daily' if kind=='missions' else kind
        self.tabs = set()
        self.tasks = {'daily':{},'weekly':{}}
        self.claims = set()
        self.pages = set()
        self.claim = ''
        self.login_notes = []
        self.repeated = 0

    def _result(self,status,reason='',action=None):
        return Decision(status,reason,action,list(self.tasks['daily'].values()),
                        list(self.tasks['weekly'].values()),bool(action and action[0] in FREE))

    def _stop(self,message):
        return self._result('blocked',message)

    def _done(self,message,all_done=False,*,outcome='待核实'):
        return Decision('done',message,daily=list(self.tasks['daily'].values()),
                        weekly=list(self.tasks['weekly'].values()),all_done=all_done,outcome=outcome)

    def _wait(self,message):
        return self._result('wait',message)

    def _tap(self,name,point):
        return self._result('action',action=(name,*point[1:]))

    def _swipe(self,name,*pos):
        return self._result('action',action=(name,*pos))

    def _permanent(self,label):
        return label in (FREE[0],TICKET)

    def prepare(self,d):
        """Return a nonempty refusal before input. Reserve one irreversible attempt."""
        if d is not self.proposal or d.status!='action' or not d.action or self.prepared is not None:
            return '动作无效或已使用'
        if periods(self.clock())[self.kind]!=self.period:
            return '已跨过国服刷新时间，重新识别'
        label=d.action[0]
        if self._permanent(label):
            try:
                self.root.mkdir(parents=True,exist_ok=True)
                if self.receipt.exists():return '本周期已经完成'
                # Exclusive creation before dispatch also covers crashes between
                # input and observation. Never auto-replay an uncertain result.
                with self.lock.open('x',encoding='utf8') as f:
                    f.write(str(self.ticket_count if label==TICKET else 10))
                    f.flush()
                    os.fsync(f.fileno())
                if self.receipt.exists():return '本周期已经完成'
            except OSError:
                return '本周期存在待核实操作或记录不可写，拒绝重复执行'
        elif label==FREE[1] and not (self.owner and self.phase=='friend_open' and self.lock.is_file()):
            return '缺少本次免费十连记录'
        self.prepared=d
        return ''

    def sent(self,d,now=None):
        if self.prepared is not d or not d.action:
            raise ValueError('请先核实并调用 prepare')
        self.at = time.monotonic() if now is None else now
        name=d.action[0]
        self.steps+=1
        self.repeated=self.repeated+1 if name==self.last else 1
        self.last=name
        self.prepared=self.proposal=self._candidate=None
        if self._permanent(name):self.owner=True
        if name=='进入魔力棱镜兑换':self.phase='shop'
        elif name=='关闭呼符兑换结果':self.phase='post_ticket'
        elif name=='选择呼符':
            self.ticket_count=self._pending
            self.phase='selected'
        elif name=='选择最大兑换数量':self.phase='max'
        elif name==TICKET:self.phase='ticket_sent'
        elif name==FREE[0]:self.phase='friend_open'
        elif name==FREE[1]:self.phase='friend_sent'
        elif name=='切换召唤卡池':self.scans+=1
        elif name=='翻阅兑换商品':self.scrolls+=1
        elif name.startswith('查看') and self.tab in TABS:self.tabs.add(self.tab)
        elif name=='翻阅御主任务':
            self.pages.add(self._pending)
        elif name=='领取御主任务':
            self.claims.add(self._pending)
            self.claim=self.tab
        elif name=='确认领取御主任务':self.claim='confirmed'
        elif name=='关闭任务奖励':
            self.claim=''
            # The claim reorders this list and OCR of partially obscured rows
            # can differ between views. Start afresh on the confirmed page.
            self.tasks[self.tab].clear()
            self.pages={page for page in self.pages if page[0]!=self.tab}
        elif name=='关闭登录奖励':self.login_notes.append(self._pending)

    def _complete(self):
        try:
            self.lock.replace(self.receipt)
        except OSError:
            return self._stop('已看到完成画面，记录异常，请核实')
        return self._done('本月已兑换呼符'+str(self.ticket_count)+'张' if self.kind=='tickets' else '已确认免费友情十连结果',
                          outcome='已完成')

    def safety_rows(self,rows):
        """Only the item's exact description names a summon. Keep every cost and warning."""
        returning=self.kind=='home' and self.phase=='post_ticket'
        if not returning and (self.kind!='tickets' or self.phase not in ('shop','selected','max','ticket_sent')):
            return rows
        p=Screen(rows)
        if not p.one(r'达[·・]?芬奇工房',604,5,746,38):return rows
        item=p.one('呼符',440,55,489,382)
        if (self.phase=='shop' or returning) and item and not p.modal():
            desc=p.one(TICKET_TEXT,506,item[2]+22,574,item[2]+38)
        elif (not returning and self.phase!='shop' and p.one('呼符',288,63,328,88)
              and p.one('交换呼符',206,275,275,300) and p.one('需要魔力棱镜',205,231,313,257)
              and p.one('交换',454,341,524,374) and p.one('取消',248,342,313,375)):
            desc=p.one(TICKET_TEXT,356,94,406,116)
        else:return rows
        if not desc:return rows
        return [('常规呼符说明' if (_norm(s),x,y)==desc else s,x,y) for s,x,y in rows]

    def decide(self,rows,im,now=None):
        now=time.monotonic() if now is None else now
        if self.started is None:self.started=now
        self.proposal=None
        if self.prepared is not None:return self._stop('上次动作执行结果未知，请核实')
        if periods(self.clock())[self.kind]!=self.period:return self._stop('国服周期已刷新，重新识别')
        if self.steps>=40 or now-self.started>160:return self._stop('日常任务超时，核对当前画面')
        if getattr(im,'shape',None)!=(432,768,3) or im.dtype!=np.uint8:return self._stop('需要768×432游戏画面')
        page=Screen(self.safety_rows(rows))
        d=self._decide(page,im,now)
        if d.status!='action':
            self._candidate=None
            return d
        label=d.action[0]
        if self.repeated>=2 and label==self.last and label not in (
                '切换召唤卡池','翻阅御主任务','翻阅兑换商品','关闭登录奖励','领取御主任务'):
            return self._stop('页面未切换，停止重复'+label)
        if label in (*FREE,TICKET):
            # Require two fresh readings of the same foreground controls.
            token=(d.action,tuple(s for s,x,y in page.rows if 108<x<658 and 60<y<390))
            _,x,y=d.action
            button=im[y-20:y+20,x-53:x+53].astype(np.int16)
            if (not self._candidate or self._candidate[0]!=token or now-self._candidate[1]>10
                    or np.abs(button-self._candidate[2]).mean()>20):
                self._candidate=(token,now,button)
                return self._wait('复核数量、价格和按钮')
            if now-self._candidate[1]<.6:return self._wait('等待画面稳定')
        else:
            self._candidate=None
        self.proposal=d
        return d

    def _decide(self,p,im,now):
        text=p.text
        if self.kind in ('tickets','friend'):
            if self.receipt.exists():return self._done('本周期已有完成记录',outcome='已跳过')
            if self.lock.exists() and not self.owner:return self._stop('已有预约或待核实结果，不重复兑换或召唤')
        checking=text
        if (self.kind=='tickets' and self.phase=='shop' and
                p.one(r'达[·・]?芬奇工房',530,0,767,55) and not p.modal()):
            # A catalogue category such as 【限时使用道具】 is not an action.
            # Keep all other words, and never suppress a modal's warning.
            checking='|'.join(re.sub('【限时使用道具】','',s) if 407<x<650 and 60<y<396 else s
                              for s,x,y in p.rows)
        if RISK.search(checking):return self._stop('检测到账号、资源或异常提示')
        if self.at is not None and now-self.at<1.2:return self._wait('等待切换画面')
        if not text or re.search(r'加载中|连接中|LOADING',text,re.I):
            return self._wait('等待加载')
        if self.owner:
            return self._after_spend(p,now)
        if self.kind=='tickets' and self.phase in ('selected','max'):
            return self._ticket_dialog(p,now,im)
        login=self._login(p)
        if login is not None:return login
        if p.matches('领取确认|领取结果',280,0,495,125):
            return self._claim_dialog(p,im,now)
        if self.kind in QUESTS and self.claim:
            title=p.one(r'获得道具|获得物品|获得奖励|任务奖励|领取完成|奖励领取成功|已领取奖励',195,42,560,183)
            close=p.one(r'关闭|确定|OK',236,230,527,418)
            if title and close and not re.search(r'是否|取消|交换|兑换|召唤|支付|消耗|礼物盒|购买',text):
                return self._tap('关闭任务奖励',close)
        if self.kind=='home' and re.search(r'继续挑战|再次挑战|连续出击|继续进行同一',text):
            no=p.one(r'取消|否|结束|不继续',81,201,394,413)
            if no and not PAID.search(text) and not re.search('恢复|消耗|使用|兑换',text):
                return self._tap('退出连战',no)
        if self.kind in ('home','friend') and re.search('兑换完成|交换完成|兑换成功|交换成功|成功获得',text):
            receipt=self.root/('tickets-'+periods(self.clock())['tickets']+'.done')
            close=p.one('关闭|OK',241,240,520,407)
            if (receipt.is_file() and close and '呼符' in text and not PAID.search(text)
                    and ('成功获得' not in text or any(_ticket_received(p,n) and
                         receipt.read_text('utf8')==str(n) for n in range(1,6)))
                    and not re.search('是否|取消|再次|使用|购买|消耗',text)):
                return self._tap('关闭呼符兑换结果',close)
        if p.modal():return self._stop('未核实的弹窗，停止操作')
        if re.search(r'支付|充值|确认购买|使用圣|消耗圣|需要圣|确认使用|付费购买|购买圣晶石',text):
            return self._stop('检测到付费或资源消耗')
        if self.kind=='friend' and p.one('友情点召唤',335,200,440,260) and p.one('友情点召唤',340,386,447,428):
            return self._friend_banner(p,im)
        if (self.kind=='friend' and p.one('友情点召唤',110,390,650,428)
                and p.one('关闭|返回',0,0,115,55) and p.one('召唤|英灵召唤',550,0,767,56)
                and not p.matches('友情点召唤',120,70,650,266)):
            if self.scans>=8:return self._stop('未能切换到友情点卡池')
            return self._tap('切换召唤卡池',p.one('友情点召唤',110,390,650,428))
        nav=self._navigate(p)
        if nav is not None:return nav
        if self.kind in QUESTS and p.one(r'御主任务|御主的任务',480,0,766,58):
            return self._mission(p,im,now)
        if self.kind=='tickets' and p.one(r'达[·・]?芬奇工房|魔力棱镜[交兑]换',480,0,766,58):
            return self._shop(p,im)
        if self.kind=='friend' and p.one(r'召唤|友情点召唤|友情召唤',487,0,767,58):
            return self._friend(p)
        if self.at is not None and now-self.at<5:return self._wait('等待识别目标页面')
        return self._stop('无法核实目标页面，请从终端或对应功能页进入')

    def _login(self,p):
        titles=p.matches(r'.{0,18}(?:登录奖励|登陆奖励|连续登录|累计登录|累计登陆|登录天数|签到奖励).{0,15}',
                         140,15,625,175)
        if not titles:return None
        title=titles[0]
        if p.matches('礼物盒|邮箱|御主任务',510,0,767,56):
            return self._stop('不是独立登录奖励页')
        if re.search('是否|取消|交换|付费|购买|消耗|使用|兑换确认|召唤确认|支付|领取全部|全部领取',p.text):
            return self._stop('登录奖励与其他操作重叠')
        close=p.one(r'关闭|确定|下一步|OK|领取|点击屏幕|请点击游戏界面|点击继续',207,230,562,427)
        if not close:return self._stop('登录奖励按钮不明确')
        count=re.search(r'(?:累计|总计)(?:登录|登陆)?(?:天数)?[:达共第]*([1-9]\d{0,4})[天日]',p.text)
        milestone=count and int(count[1])%50==0
        self._pending=title[0]+(' · '+count[1]+'天里程碑' if milestone else '')+(
            ' · 已发往礼物盒' if re.search('发送至礼物盒|发放至礼物盒|已送至礼物盒|已发送到邮箱',p.text) else '')
        if self._pending in self.login_notes:return self._stop('登录奖励确认后仍在同一页面')
        return self._tap('关闭登录奖励',close)

    def _navigate(self,p):
        title=p.one('终端',600,0,767,58)
        menu=p.one('菜单',630,354,767,426)
        close=p.one('关闭|返回',0,0,135,56)
        world=p.one('管理室',0,0,116,56)
        group={name:p.one(name,x-32,350,x+32,412) for name,x in MENU.items()}
        if sum(bool(item) for item in group.values())>=4:
            target={'friend':'召唤','tickets':'商店'}.get(self.kind,'终端')
            return self._tap('前往'+target,group[target]) if group[target] else self._stop('菜单入口不明确')
        if self.kind=='home' and p.one('召唤结果|召唤完成',490,0,767,55):
            finish=p.one('结束|返回|关闭',12,320,562,431)
            if finish:return self._tap('结束召唤',finish)
        if self.kind=='home' and re.search(r'获得量子合计|获得的战利',p.text) and re.search('持有量子|显示切换',p.text):
            next_page=p.one('下一步',553,338,762,425)
            if next_page and not PAID.search(p.text):return self._tap('离开战利品页',next_page)
        if self.kind in QUESTS and p.one('御主任务|御主的任务',480,0,767,58):return None
        if self.kind=='tickets' and p.one('达[·・]?芬奇工房|魔力棱镜[兑交]换',480,0,767,58):return None
        if self.kind=='friend' and p.one('召唤|友情点召唤|友情召唤',487,0,767,58):return None
        if title and menu and not close:
            if self.kind=='home':return self._done('已到终端')
            if self.kind=='login':
                if self.login_notes:return self._done('；'.join(self.login_notes),outcome='已完成')
                return self._done('已到终端，未见待确认的登录奖励，未核实里程碑')
            if self.kind in QUESTS:
                entry=p.one('御主任务|周常任务|日常任务|每日任务',287,322,363,390)
                # The notice points to the clipboard, to the right of the gift.
                countdown=p.one('剩余',287,346,346,373)
                complete=p.one(r'完成.{0,5}',284,335,345,366)
                if entry or (countdown and complete):
                    return self._tap('打开御主任务',('',318,401))
                return self._stop('未确认剪贴板位置，避免误入礼物盒')
            return self._tap('打开菜单',menu)
        if world and menu and not close:return self._tap('打开菜单',menu)
        if close and (p.matches(r'.*(?:特异点|异闻带|Lostbelt|迦勒底之门|每日任务|修炼场|搜集种火|宝物库|'
                            r'御主任务|强化任务|达[·・]?芬奇工房|召唤|任务列表|自由关卡|魔力棱镜[兑交]换).*',450,0,767,54)
                      or re.search(r'没有相关任务|暂无相关任务',p.text)):
            return self._tap('返回上级页面',close)
        if p.one('礼物盒|邮箱',500,0,767,56):
            return self._stop('礼物盒不属于御主任务，不领取邮件')
        return None

    def _claim_dialog(self,p,im,now):
        if self.kind not in QUESTS or not self.claim:
            return self._stop('没有刚发起的御主任务领取')
        body=p.area(106,0,661,411)
        if re.search(r'消耗|支付|购买|使用|兑换|交换|召唤|充值|付费|邮箱|礼物盒|引继|删除|密码|复活',body):
            return self._stop('领取窗口出现其他操作')
        if p.one('领取确认',354,14,414,48):
            if self.claim=='confirmed':
                return self._wait('等待领取结果') if now-self.at<6 else self._stop('领取确认后画面未切换')
            button=p.one('领取',461,353,541,394)
            if (self.claim==self.tab and button and '报酬' in body and '全部报酬' in body
                    and ('最多可以领取' in body or '最多可领取' in body)
                    and (im[365:384,457:547].min(axis=2)>174).mean()>.43):
                return self._tap('确认领取御主任务',button)
        if p.one('领取结果',352,50,416,88):
            close=p.one('关闭|闭',354,312,414,355)
            if (close and p.one('统一领取[。.]?',296,263,463,310) and
                    (im[328:347,342:443].min(axis=2)>174).mean()>.32):
                return self._tap('关闭任务奖励',close)
        return self._stop('无法核实御主任务领取窗口')

    def _mission(self,p,im,now):
        if re.search('礼物盒|邮箱|支付|购买|是否|消耗道具|领取期限已过|兑换|使用圣|确认|决定',p.text):
            return self._stop('任务领取页面存在其他操作')
        center=386 if self.tab=='daily' else 466
        tab=p.one(TABS[self.tab],center-23,74,center+23,98)
        name='日常' if self.tab=='daily' else '周常'
        selected=_selected(im)
        if not (tab and selected and p.one('已完成任务',372,116,503,141)):
            return self._stop('御主任务分页或蓝色选中状态不明确')
        if self.tab not in self.tabs:
            return self._tap('查看'+name+'任务',tab)
        if selected!=self.tab or '新手任务' in p.text:
            if self.at is not None and now-self.at<5:return self._wait('等待'+name+'分页切换')
            return self._stop('未切换到'+name+'分页，禁止领取')
        totals=p.one(r'\d{1,4}/\d{1,4}',475,115,653,142)
        target=int(totals[0].split('/')[1]) if totals else None
        if target and target not in ((3,4) if self.tab=='daily' else (7,)):
            return self._stop('御主任务总数与分页不一致')
        cards=_task_cards(p,im,self.tab)
        summary=totals[0] if totals else ''
        if self.tab=='weekly' and not summary and _weekly_full(p,im):summary='7/7'
        b,g,r=im[121:135,679:742].astype(np.int16).transpose(2,0,1)
        active=((g>135)&(g-r>56)&(b-r>23)&(g-b>4)).mean()>=.23
        daily_done=(summary=='4/4' or (summary=='3/3' and
                    {line.split(' ')[1] for _,line,_ in cards}=={'1/1','2/2','3/3'}))
        complete=((daily_done if self.tab=='daily' else summary=='7/7')
                  and not active and not p.matches('可领取|未完成|待领取',360,147,765,430)
                  and cards and all(re.search('已自动领取|已获取|已领取|领取完毕',s) for _,s,_ in cards))
        if (not cards and not active and summary and not self.claim
                and p.one('可领取',668,116,751,141) and p.one('未找到对应目标',465,255,630,345)):
            if summary==f'{target}/{target}' and p.one('已完成任务',355,115,465,142):
                return self._done(name+'进度已满且无待领取奖励 '+summary,all_done=True)
            self.empty_filter=True
            return self._done(name+'可领取列表暂时为空 '+summary)
        if not cards and not re.search('全部任务已完成|全部已领取|暂无任务|没有任务',p.text):
            return self._stop('未能核实任务文字和进度条，未追加刷本')
        for key,line,_ in cards:
            self.tasks[self.tab][key]=line
        digest=(self.tab,tuple(s for _,s,_ in cards))
        if any(ready for _,_,ready in cards):
            if self.tab in self.claims:
                if self.at is not None and now-self.at<6:return self._wait('等待领取结果')
                return self._stop('已发送统一领取，尚未核实结果')
            claim=p.one('统一领取|全部领取|一键领取|批量领取|领取全部',668,116,751,141)
            if not claim or not active:
                return self._stop('未核实可用的统一领取按钮')
            self._pending=self.tab
            return self._tap('领取御主任务',claim)
        self.claim=''
        enough=complete or len(self.tasks[self.tab])>=(3 if self.tab=='daily' else 7)
        if not enough and cards and digest not in self.pages and len(self.pages)<5:
            self._pending=digest
            return self._swipe('翻阅御主任务',540,366,540,178,540)
        if self.kind=='missions' and self.tab=='daily':
            self.tab='weekly'
            return self._mission(p,im,now)
        if complete:return self._done(name+'任务已全部领取 '+summary,all_done=True)
        return self._done(('' if enough else '仅识别部分'+name+'任务，')+'已读取可核实的任务进度')

    def _friend_banner(self,p,im):
        # The bottom carousel lists other pools even on the free banner.
        btn=p.one('免费召唤10次',355,290,425,330)
        cost=p.one('消耗友情点0?',325,335,405,372)
        body=p.area(0,0,767,382)
        if not btn and re.search('今日已免费召唤|免费召唤次数已用完',body):
            return self._done('今日免费次数已使用',outcome='已跳过')
        if not btn and cost and p.one('(?:召唤)?10次(?:召唤)?',330,285,445,335) and '免费' not in body:
            return self._done('当前只有普通十连，跳过友情召唤',outcome='已跳过')
        if (not btn or not cost or not 32<=cost[2]-btn[2]<=50
                or PAID.search(p.text) or p.modal()
                or re.search('福袋|推荐召唤|剧情召唤|限定召唤|呼符|再次|非免费|不免费|已用|结束|剩余|使用|需要|额外|第[二2]次',body)
                or p.text.count('消耗')!=1 or p.text.count('免费')!=1
                or re.search(r'\d',p.area(110,265,650,386).replace('免费召唤10次','').replace('消耗友情点0','').replace('|0','',1).strip('|'))):
            return self._stop('友情点免费十连或消耗不明确')
        x,y=btn[1]+56,cost[2]
        b,g,r=im[y-13:y+14,x-32:x+32].transpose(2,0,1)
        yy,xx=np.where((r>145)&(g>120)&(b<120))
        if not xx.size:return self._stop('未识别到黄色零点价格')
        w,h=np.ptp(xx)+1,np.ptp(yy)+1
        mask=np.zeros((h,w),bool)
        mask[yy-yy.min(),xx-xx.min()]=True
        mid=mask[h//3:2*h//3]
        if (not 7<=w<=12 or not 10<=h<=16 or abs(xx.mean()-32)>9
                or not mid[:,:3].any(1).all() or not mid[:,-3:].any(1).all()
                or mid[:,w//2-1:w//2+1].any() or not mask[:3,w//2].any()
                or not mask[-3:,w//2-1:w//2+2].any()):
            return self._stop('友情点价格不是单个零')
        return self._tap(FREE[0],btn)

    def _friend(self,p):
        if re.search(r'是否|确认|取消|决定|付费|有偿|充值|支付|购买|消耗|使用.{0,8}友情点',p.text):
            return self._stop('召唤页存在付费或未知操作')
        if not p.matches(r'友情点召唤|友情召唤|友情点免费召唤',120,0,767,262):
            if self.scans>=8:return self._stop('未找到明确的友情点召唤池')
            if (p.one('召唤',568,0,767,56) and p.one('关闭|返回',0,0,128,56)
                    and p.matches('召唤详情|召唤一览|召唤记录|召唤历史',8,53,762,422)):
                # Only swipe the banner. Never tap another banner's roll buttons.
                return self._swipe('切换召唤卡池',141,176,615,176,530)
            return self._stop('无法确认友情点召唤入口')
        if PAID.search(p.text) or re.search(r'呼符|推荐召唤|限定召唤|圣品|福袋|剧情召唤|再次召唤|非免费|不免费|第[2二]次',p.text):
            return self._stop('友情点页混有其他卡池或付费货币')
        if re.search(r'今日免费(?:召唤|次数)?(?:已使用|已用完|已结束|剩余0)|今日已免费召唤',p.text):
            return self._done('今日免费次数已使用',outcome='已跳过')
        area=p.area(100,168,712,414)
        if not re.search(r'(?:每日|每天|今日|本日|1日1次|一天一次).{0,12}(?:首次|免费)|首次.{0,8}免费|免费.{0,6}首次',p.text):
            return self._stop('未确认今日首次免费')
        btn=p.one(r'(?:免费(?:召唤)?10(?:次|连)(?:召唤)?|10(?:次|连)召唤[(]?免费[)]?|(?:召唤)?10(?:次|连)(?:召唤)?)',
                  130,215,702,408)
        if not btn:return self._stop('未找到唯一十连按钮')
        near=p.area(btn[1]-94,btn[2]-43,btn[1]+94,btn[2]+34)
        if ('免费' not in near or re.search(r'[,0-9]{3,}|消耗|使用|所需|剩余0|非免费|免费结束|免费已|(?:\d+点|\d+FP)',near,re.I)
                or re.search(r'第2次|第[二2]回|免费次数已|免费.*已结束|免费剩余0',area)):
            return self._stop('十连按钮的免费或消耗信息不明确')
        return self._tap(FREE[0],btn)

    def _shop(self,p,im):
        if re.search(r'确认|是否|付费|购买|充值|消耗圣|使用圣',p.text):return self._stop('商店存在未核实交易')
        entry=p.one(r'魔力棱镜[交兑]换',437,71,722,359)
        if entry and p.one('达[·・]?芬奇工房',542,0,767,53):
            return self._tap('进入魔力棱镜兑换',entry)
        if self.phase!='shop' and not p.one('魔力棱镜[交兑]换',480,0,767,58):
            return self._stop('未确认达·芬奇工房的魔力棱镜兑换入口')
        if PAID.search(p.text):return self._stop('兑换页货币不明确')
        offers=p.matches(r'呼符(?:[×x]1)?',390,56,679,340)
        if len(offers)>1:return self._stop('呼符商品不唯一')
        ticket=_unique(offers)
        if not ticket:
            if (self.scrolls<20 and len(p.matches('剩余|交换时间还剩|兑换时间还剩',400,50,647,390))>=2
                    and not re.search('是否|确认|决定|取消|使用道具确认|消耗',p.text)):
                return self._swipe('翻阅兑换商品',515,318,515,136,590)
            return self._stop('未见唯一常规呼符行')
        _,x,y=ticket
        row=p.area(332,y-16,745,y+82)
        if re.search(r'限定|限时|特别|福袋|礼包|纪念|追加|新年',row):
            return self._stop('非每月常规呼符')
        qty=p.one(r'(?:剩余|剩余次数:?)?[0-5]次',516,y+15,649,y+83)
        price=p.one(r'(?:[×x]|魔力棱镜[×x]?)?20(?:个)?',649,y+9,747,y+83)
        if re.search('已售罄|已兑换完|售[罄馨]|已交换完',row):return self._done('本月常规呼符已售罄',outcome='已跳过')
        if not qty or not price:return self._stop('呼符剩余次数或单价20未确认')
        if '常规呼符说明' in p.text and (not p.one('常规呼符说明',506,y+22,574,y+38)
                or abs(qty[2]-price[2])>5 or not _green_cube(im,634,price[2]-6)):
            return self._stop('未核实呼符行的普通魔力棱镜')
        count=int(re.search('[0-5]',qty[0])[0])
        if count==0:return self._done('呼符剩余0次',outcome='已跳过')
        self._pending=count
        return self._tap('选择呼符',('',x,y+22))

    def _slider(self,p,im,now):
        n=self.ticket_count
        button=p.one('交换',454,341,524,374)
        if (not button or not 1<=n<=5 or not p.one('常规呼符说明',356,94,406,116)
                or not p.one(f'{n}次',424,132,460,153) or not p.one('20',539,132,577,153)
                or not _green_cube(im,479,137) or not p.one('最小',143,162,195,184)
                or not p.one('最大',574,162,626,184) or not p.one(str(n),583,186,622,210)
                or not p.one('兑换后追加至所持道具中',338,311,432,332)
                or re.search('限定|赠品|其他|额外|确认|决定|是否|消耗|使用|不足|稀有|付费|召唤',p.text)):
            return self._stop('无法核实常规呼符的兑换数量和货币')
        cost=p.one(r'\d+个',457,227,579,257)
        amount=p.one(r'\d+个',457,273,579,302)
        if not cost or not amount or len(p.matches(r'.+',179,227,587,302))!=4:
            return self._stop('未核实需要魔力棱镜与交换呼符两栏')
        count=int(amount[0][:-1])
        if not 1<=count<=n or int(cost[0][:-1])!=20*count:
            return self._stop('交换数量与魔力棱镜总价不匹配')
        if count==1 and n>1 and self.phase=='selected':
            return self._swipe('选择最大兑换数量',253,196,505,196,500)
        if count!=n:
            if self.phase=='max' and now-self.at<5:return self._wait('等待数量滑块')
            return self._stop('呼符数量不是已核实的剩余次数')
        bar=im[194:198,253:513].astype(np.int16)
        if n>1 and (self.phase!='max' or (bar[:,:,0]-bar[:,:,2]).mean()<90):
            return self._stop('滑块位置与兑换数量不符')
        return self._tap(TICKET,button)

    def _ticket_dialog(self,p,now,im):
        if PAID.search(p.text) or re.search('灵基变还|期间限定|福袋|友情点|付费|购买|不足|不可兑换',p.text):
            return self._stop('兑换包含其他货币、道具或余额不足')
        if ('常规呼符说明' in p.text or p.one('交换呼符',206,275,275,300)
                or p.one('最小',143,162,195,184)):
            return self._slider(p,im,now)
        body=p.area(119,65,651,378)
        if not p.one('取消',129,220,366,400):
            if self.at is not None and now-self.at<5 and not p.modal():return self._wait('等待呼符交换窗口')
            return self._stop('未核实呼符交换窗口')
        button=p.one('决定|确定|兑换|交换|确认|是',402,220,648,400)
        if (not button or not re.search('兑换|交换',body) or '呼符' not in body or '魔力棱镜' not in body
                or re.search(r'兑换券|兑换权|[+＋]|赠品|[×x]\d+套|稀有|礼装|灵基|友情|种火|经验|芙芙|圣遗物|QP|其他|再次',body,re.I)):
            return self._stop('未确认单一呼符与普通魔力棱镜')
        # Require named quantities and costs, not a nearby account balance.
        data=body.replace('|','').replace(',','')
        counts=re.findall(r'(?:呼符[×x*:](?:共)?|(?:兑换|交换)?数量[:×x]?|(?:交换|兑换)(?=\d+张呼符))(\d+)(?!\d)',data)
        counts+=re.findall(r'呼符(\d+)张',data)
        costs=re.findall(r'(?:消耗(?:的)?魔力棱镜(?:的消耗数)?|(?:所需|需要)魔力棱镜|'
                         r'魔力棱镜(?:消耗数|消耗量|的消耗数|合计)|总价|合计|共计|消耗)'
                         r'[:×x]*(\d+)(?!\d)',data)
        costs+=re.findall(r'(?:使用|消耗|合计|共计|花费)(\d+)个?魔力棱镜',data)
        costs+=re.findall(r'魔力棱镜[×x](\d+)',data)
        units=re.findall(r'(?:单价|每次(?:兑换|交换)?(?:消耗)?(?:魔力棱镜)?)[:×x]*(\d+)',data)
        if not counts or len(set(counts))!=1 or any(int(v)!=20 for v in units):
            return self._stop('呼符数量或单价不明')
        count=int(counts[0])
        if (not 1<=count<=self.ticket_count<=5 or not costs or set(map(int,costs))!={count*20}
                or re.search('剩余次数不足|持有数不足|不可交换|不足',body)):
            return self._stop('兑换合计须为每张20魔力棱镜，最多5张')
        if count<self.ticket_count:
            maximum=p.one('最大|最多|MAX',312,115,650,315)
            if self.phase!='max' and maximum:return self._tap('选择最大兑换数量',maximum)
            if self.phase=='max' and now-self.at<5:return self._wait('等待最大数量生效')
            return self._stop('最大值或剩余次数无法确认')
        return self._tap(TICKET,button)

    def _after_spend(self,p,now):
        elapsed=now-self.at
        if PAID.search(p.text):return self._stop('交易后出现其他货币，暂停核实')
        if self.kind=='tickets':
            if _ticket_received(p,self.ticket_count):return self._complete()
            if ('呼符' in p.text and re.search(r'交换完成|兑换成功|兑换完成|交换成功|已获得呼符',p.text)
                    and not re.search('取消|是否|再次|未完成',p.text)):
                return self._complete()
            if elapsed<6 and '取消' in p.text:return self._wait('等待兑换完成')
            if p.modal():return self._stop('兑换结果不明确，不再次提交')
            return self._wait('等待兑换回执') if elapsed<22 else self._stop('未确认兑换结果，不重复兑换')
        if p.one(r'友情点召唤结果|召唤结果|友情召唤结果',460,0,767,62) and not p.modal():
            return self._complete()
        if re.search(r'免费召唤(?:次数)?已用完|今日已免费召唤',p.text) and '友情点召唤' in p.text and not p.modal():
            return self._complete()
        if p.modal():
            if self.phase!='friend_open':
                return self._wait('等待进入召唤') if elapsed<5 else self._stop('已发送确认，不再次召唤')
            area=p.area(108,60,661,379)
            data=area.replace('|','')
            button=p.one(r'决定|确定|是|召唤|确认召唤|确认',403,220,629,382)
            cancel=p.one('取消|否',137,220,365,382)
            if (button and cancel and '免费' in data and re.search('友情点(?:免费)?召唤|友情召唤',data)
                    and re.search(r'(?<!\d)10(?:次|连)(?!\d)',data)
                    and re.search(r'召唤确认|确认召唤|是否(?:进行|使用|执行|要)?',data)
                    and not re.search(r'消耗|使用|需要|[0-9,]{3,}|呼符|兑换|交换|额外|第[二2]次|'
                                      r'非免费|不免费|免费已|再次|推荐召唤|取消后|[0-9]+点|[0-9]+FP',data,re.I)):
                return self._tap(FREE[1],button)
            return self._stop('未确认免费友情十连，禁止再次召唤')
        return self._wait('等待免费召唤结果') if elapsed<70 else self._stop('未见召唤结果，不重复执行')
