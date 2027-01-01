"""CN iOS support search. Keys and clicks require a freshly checked game frame."""
import re
import time
from dataclasses import dataclass

import cv2 as cv
import numpy as np

from support_directory import OFFERS


class Uncertain(RuntimeError):
    pass


def require(ok, message):
    if not ok:
        raise Uncertain(message)


@dataclass
class Frame:
    im: np.ndarray
    rows: list

    def field(self, pattern, x, y, dx=32, dy=10):
        found = [s for s,u,v in self.rows if abs(u-x)<=dx and abs(v-y)<=dy
                 and re.fullmatch(pattern,s,re.I)]
        return found[0] if len(found)==1 else ''

    def slots(self):
        value=self.field(r'\d{1,2}/\d{1,2}',595,38,24,8)
        if self.field('好友',724,22) and self.field('关注数',495,38,29,8) and value:
            used,capacity=map(int,value.split('/'))
            if 0<=used<=capacity<=10 and capacity:
                return used,capacity
        return None

    def query(self):
        # Never use the owner's ID printed at the bottom of the page.
        return self.field(r'[0-9]{12}',346,186,45,12)

    def keyboard(self):
        return bool(self.field('确定',739,409,24,10))

    def search(self):
        return bool(self.slots() and self.field('好友',184,71,26,7)
                    and self.field('搜索',184,85,26,7)
                    and self.field('输[入人]用户ID[，,]可以搜[索素]',384,131,64,8)
                    and self.field('想要申请好友或者添加关注的用户',384,150,69,8)
                    and self.field('搜索',571,186,36,12)
                    and not self.unsafe())

    def unsafe(self):
        return any(re.search('购买|兑换|圣晶|支付|充值|删除|取消关注|解除关注|解除好友|好友申请|申请确认|确定要|是否|消耗|引继|道具使用|确认关注|关注确认|取消$|^确定$|^决定$|^提示$',s)
                   for s,x,y in self.rows if 100<x<662 and 54<y<373)

    def result(self):
        if not self.search() or self.keyboard() or not self.query():
            return None
        if not (self.field('搜索结果',92,231,39) and self.field(r'等级\d{1,3}',476,281,32)
                and self.field('助战',700,273,23,7) and self.field('编队确认',700,286,28,7)
                and self.field('从者',179,319,21) and self.field('宝具',180,340,21)):
            return None
        name=self.field('.{1,24}',288,281,137,10)
        unit=self.field('.{1,28}',340,318,121,9)
        last=self.field(r'[0-9一]+(?:分钟|小时|天|日|个月|年)(?:前|以上)|刚刚',621,278,29,9)
        level=self.field(r'等级\d{1,3}',476,281,32)
        return dict(master=name,unit=unit,level=level,last=last)

    def can_follow(self):
        # The lower button sends a friend request. Never search for just '关注'
        # in free text and never use coordinates from the lower row.
        return bool(self.result() and self.slots()[0]<self.slots()[1]
                    and self.field('关注',705,313,19,7)
                    and self.field('好友',705,343,21,6) and self.field('申请',705,354,21,6)
                    and not any(re.search('解除|取消|已关注|取关',s)
                                for s,x,y in self.rows if 646<x and 296<=y<=365))

    def tab(self):
        return bool(self.slots() and self.field('关闭',66,25)
                    and self.field('好友',184,71,26,7) and self.field('搜索',184,85,26,7)
                    and self.field('列表',35,85,25,8))

    def home(self):
        if self.unsafe() or not self.field('菜单',711,392,40,16):
            return False
        if any(re.search('关闭|取消|确认|提示|是否|申请|战斗|搜索结果',s) for s,x,y in self.rows):
            return False
        return bool((self.field('管理室',66,25) or self.field('终端',716,21,48))
                    and self.field('完成.*',324,352,36,10)
                    and self.field('剩余',310,364,35,10))

    def menu(self):
        return bool(self.field('关闭',710,282) and self.field('好友',588,385)
                    and self.field('商店',484,385) and self.field('强化',284,385)
                    and self.field('个人空间',675,385,49,13)
                    and not any(re.search('是否|购买|消耗|支付|确认|搜索结果',s) for s,x,y in self.rows))

    def self_id(self):
        if self.search() and self.field('你的用户ID',384,268,54) and self.field('复制',385,359):
            return self.field(r'[0-9，,]{12,15}',386,315,55)
        return ''

    def existing(self):
        return bool(self.field('已关注',384,81,42) and self.field('已关注的玩家[。.]?',378,205,62)
                    and self.field('关闭',384,338,39) and not self.unsafe())


def changed(old,new):
    # Text entry doesn't clear the old search result. Wait until the actual
    # returned card changes, not just the ID in the input field.
    if not old.field('搜索结果',92,231,39):
        return bool(old.field('你的用户ID',384,268,45) and old.field('复制',384,359))
    if not old.result() or not new.result():
        return False
    card=cv.absdiff(old.im[262:359,44:141],new.im[262:359,44:141])
    a,b=old.result(),new.result()
    return (a['master'] and b['master'] and a['master']!=b['master']
            and ((card>36).mean()>.18 or a['level']!=b['level'] or a['unit']!=b['unit']))


class Search:
    """Only IDs in the curated catalogue may reach the numeric input."""
    def __init__(self, capture, read, send, guard, audit, observe=None):
        self.capture,self.read,self.send=capture,read,send
        self.guard,self.audit,self.observe=guard,audit,observe
        self.pending=None

    def frame(self, label=''):
        self.guard()
        raw=self.capture()
        require(raw.shape==(720,1280,3),'画面比例不匹配')
        im=cv.resize(raw,(768,432),interpolation=cv.INTER_AREA)
        rows=self.read(raw)
        if self.observe and label:
            self.observe(label,raw)
        return Frame(im,rows)

    def act(self,f,action,area,description,wait=.55):
        self.guard()
        cur=cv.resize(self.capture(),(768,432),interpolation=cv.INTER_AREA)
        for x,y,r,d in area:
            delta=cv.absdiff(f.im[y:d,x:r],cur[y:d,x:r])
            require(delta.size and delta.mean()<9 and (delta>62).mean()<.025,'操作前画面已变化')
        self.guard()
        self.send(action)
        self.audit(description,action)
        time.sleep(wait)

    def lookup(self,uid):
        self.pending=None
        require(uid in OFFERS,'编号不在公开名单中')
        start=self.frame('start')
        require(start.search() and not start.keyboard(),'请进入好友搜索页并关闭键盘')
        prev=start.query()
        require(prev in OFFERS or start.field('输[入人]用户ID',346,186,38),'输入框有其他内容')
        field=[(252,119,517,157),(223,170,460,199)]
        self.act(start,(343,186),field,'编辑用户 ID')
        edit=self.frame('edit')
        require(edit.search() and edit.keyboard() and edit.query()==prev,'未核实数字输入框')
        keyboard=field+[(719,397,758,421),(5,398,104,421)]
        if prev:
            require(edit.field(r'[0-9]{12}',60,409,35)==prev,'待替换编号与输入栏不一致')
            self.act(edit,'clear',keyboard,'清空上一个候选编号')
            edit=self.frame('empty')
        require(edit.search() and edit.keyboard() and not edit.query()
                and edit.field('输[入人]用户ID',47,409,36),'未确认输入框已清空')
        self.act(edit,uid,keyboard,'输入选中编号')
        typed=self.frame('typed')
        require(typed.search() and typed.keyboard() and typed.query()==uid
                and typed.field(r'[0-9]{12}',60,409,34)==uid,'两处编号不一致')
        self.act(typed,(738,409),keyboard,'收起数字键盘')
        filled=self.frame('filled')
        require(filled.search() and not filled.keyboard() and filled.query()==uid,'搜索编号未保留')
        self.act(filled,(571,186),field+[(527,168,616,202)],'搜索所选御主',1.25)
        for _ in range(3):
            result=self.frame('result')
            if (result.query()==uid and result.result() and changed(filled,result)
                    and result.slots()==start.slots()):
                self.pending=uid,result
                return result
            time.sleep(.5)
        raise Uncertain('未核实新的搜索结果，已保留原关注')

    def enter(self,back=False):
        f=self.frame()
        if back:
            require(f.field('助战选择',689,24,65,17) and f.field('返回',66,25)
                    and f.field('列表更新|列表更|列表',560,75,41,16)
                    and not f.unsafe(),'无法核实助战列表的返回键')
            self.act(f,(66,25),[(30,7,101,44),(608,4,760,39)],'退出已查完的助战列表',1.5)
            f=self.frame()
            if (f.field('关闭',66,25) and f.field('菜单',711,392,40,16)
                    and any('推荐' in s and x>570 and y<260 for s,x,y in f.rows)
                    and not f.unsafe() and not any(s=='取消' for s,x,y in f.rows)):
                self.act(f,(66,25),[(27,6,98,43),(674,378,748,404)],'收起关卡列表')
                f=self.frame()
        if f.home():
            self.act(f,(710,389),[(667,375,753,407)],'打开菜单',.9)
            f=self.frame()
        if f.menu():
            self.act(f,(585,364),[(560,332,611,396),(674,271,739,298)],'打开好友页',1.5)
            f=self.frame()
        if f.tab() and not f.search():
            self.act(f,(183,76),[(145,61,211,95),(680,6,751,41)],'打开好友搜索',.85)
            f=self.frame()
        require(f.search() and not f.keyboard() and f.self_id(),'请先回到主线地图或空白好友搜索页')
        return f

    def leave(self):
        f=self.frame()
        require(f.tab() and f.search() and not f.keyboard(),'好友页有未处理的弹窗')
        self.act(f,(66,25),[(27,7,97,42),(680,5,751,41),(270,120,507,158)],'退出好友搜索',1.1)

    def follow(self):
        require(self.pending,'必须先完成一次新搜索')
        uid,result=self.pending
        self.pending=None
        top=[(252,171,465,201),(454,28,612,47),(48,220,144,244)]
        profile=[(155,268,500,294),(162,305,476,349)]
        require(result.can_follow(),'名额已满或按钮不明确')
        self.act(result,(704,313),top+profile+[(664,298,728,360)],'关注所选御主',1.05)
        reply=self.frame('reply')
        if reply.existing():
            self.act(reply,(384,338),[(338,64,435,96),(299,186,461,223),(311,321,450,352)],'关闭已关注提示')
            return 'existing'
        # Some versions return straight to the result. Do not dismiss
        # arbitrary confirmations even when a success keyword is visible.
        if (reply.field('关注成功|关注完成|已关注',384,81,42)
                and reply.field('关闭',384,338,39) and not reply.unsafe()
                and not any(s in ('取消','确定','是','否','决定') for s,x,y in reply.rows)):
            self.act(reply,(384,338),[(329,64,441,96),(311,321,450,352)],'关闭关注完成提示')
            reply=self.frame()
        used,total=result.slots()
        if (reply.query()==uid and reply.result() and reply.slots()==(used+1,total)
                and result.result()['master'] and all(reply.result()[k]==result.result()[k]
                    for k in ('level','master','unit'))):
            return 'followed'
        raise Uncertain('需核实关注反馈，禁止重复点击')

    def apply(self,book,missing=None,key=''):
        requested=book.pending() if missing is None else [i for i in book.ids if i in missing]
        if not requested:
            return 0
        f=self.enter(back=missing is not None)
        book.bind(f.self_id())
        slots=f.slots()
        book.capacity(slots)
        if missing is not None:
            book.data['rechecked']=key
            book.commit()
        for uid in requested:
            if slots[0]>=slots[1]:
                break
            found=self.lookup(uid)
            require(found.slots()==slots and found.result()['master'],'请核实关注数和搜索结果')
            require(found.can_follow(),'未确认关注按钮或名额')
            # If the app crashes or someone takes over after the tap, a new
            # launch must not repeat an unconfirmed transaction.
            book.receipt(uid,found.result(),'uncertain')
            outcome=self.follow()
            book.receipt(uid,found.result(),outcome)
            if outcome=='followed':
                slots=(slots[0]+1,slots[1])
                book.capacity(slots)
        self.leave()
        return len(book.pending())
