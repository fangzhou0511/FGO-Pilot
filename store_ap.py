"""One verified bronze fruit transaction at the end of a daily batch."""
import re
import unicodedata
from routine_rewards import Decision, Rewards


def find(rows, pattern, x, y, width=48):
    hits=[]
    for s,u,v in rows:
        m=re.fullmatch(pattern,unicodedata.normalize('NFKC',s).replace(' ',''))
        if m and abs(u-x)<=width and abs(v-y)<=12:
            hits.append((m,u,v))
    return hits[0] if len(hits)==1 else None


def chooser(rows):
    return (find(rows,'行动力回复',384,32) and find(rows,'消耗道具回复行动力',384,49)
            and find(rows,'关闭',384,370) and find(rows,'兑换青铜树苗',532,363)
            and not any(re.search('是否|确认|购买|使用|决定|支付|取消|召唤|续关',s) for s,_,_ in rows))


class StoreAP:
    kind='store_ap'

    def __init__(self,cfg,folder):
        self.limit=cfg['store_limit']
        self.reserve=cfg['store_reserve'] if self.limit else 0
        self.home=Rewards('home',folder)
        self.phase='start'
        self.pending=self.prepared=None
        self.count=0
        self.outcome='已跳过'
        self.at=None

    def safety_rows(self,rows):
        # Only the inactive currency label on the item list, never a dialog.
        if self.phase in ('list','result') and chooser(rows):
            return [(s,x,y) for s,x,y in rows if not (s=='圣晶石' and 260<x<340 and 75<y<101)]
        return rows

    def prepare(self,d):
        if self.pending is None or self.pending[0] is not d or self.prepared:
            return '存蓝苹果动作已失效'
        if self.pending[1]=='start':
            error=self.home.prepare(d)
            if error:return error
        self.prepared=d
        return ''

    def sent(self,d,now):
        if d is not self.prepared or not self.pending:raise ValueError('未核实兑换动作')
        self.phase=self.pending[1]
        if self.phase in ('quantity','result') and d.action[0]!='查看青铜树苗':self.count+=1
        if self.phase=='start':self.home.sent(d,now)
        self.pending=self.prepared=None
        self.at=now

    def decide(self,rows,im,now):
        self.pending=None
        def tap(name,pos,phase):
            d=Decision('action',action=(name,pos[1],pos[2]))
            self.pending=(d,phase)
            return d
        def wait():
            if self.at is not None and now-self.at>20:
                return Decision('blocked','存蓝苹果未核实画面，停止重试')
            return Decision('wait')
        if self.phase=='done':return Decision('done',self.note,outcome=self.outcome)
        if self.at is not None and now-self.at<1:return wait()
        ap=find(rows,r'行动力([0-9]{1,3})/[0-9]{1,3}',146,405)
        current=int(ap[0][1]) if ap else None
        if self.phase=='start':
            if not (ap and find(rows,'菜单',710,391) and
                    (find(rows,'管理室',65,25) or find(rows,'终端',686,26,80))):
                d=self.home.decide(rows,im,now)
                if d.status=='action':self.pending=(d,'start')
                if d.status=='done':return Decision('blocked','未识别行动力')
                return d
            if current<40+self.reserve:return Decision('done','可用体力不足 40',outcome='已跳过')
            self.before=current
            return tap('打开行动力列表',('',99,416),'list')
        if self.phase=='list' and chooser(rows):
            return tap('查看青铜树苗',find(rows,'兑换青铜树苗',532,363),'quantity')
        if self.phase=='result':
            if current is not None and self.ap-40*self.count<=current<=self.ap-40*self.count+1:
                self.note=f'已核对体力扣减，存入 {self.count} 颗蓝苹果'
                self.outcome='已完成'
                if chooser(rows):return tap('关闭行动力列表',find(rows,'关闭',384,370),'done')
                if find(rows,'菜单',710,391) and not find(rows,'取消',281,357):
                    return Decision('done',self.note,outcome=self.outcome)
            return wait()
        if self.phase=='close' and chooser(rows):
            return tap('关闭行动力列表',find(rows,'关闭',384,370),'done')
        if self.phase!='quantity' or not ap:return wait()
        cost=find(rows,r'([0-9]+)行动力/所持([0-9]+)行动力',516,254,78)
        seed=find(rows,r'([0-9]+)个/所持([0-9]+(?:,[0-9]{3})?)个',540,228,70)
        ok=find(rows,'交换',488,356)
        cancel=find(rows,'取消',281,357)
        if not (cost and seed and ok and cancel and find(rows,'青铜树苗',252,228)
                and find(rows,'青铜果实',326,59) and find(rows,'青铜果实',252,292)
                and find(rows,'1AP40',538,124)):return wait()
        n=int(seed[0][1])
        stock=int(seed[0][2].replace(',',''))
        if (any(re.search('圣晶|晶石|购买|支付|召唤|是否|决定|充值|回复后',s) for s,_,_ in rows)
                or current!=int(cost[0][2]) or not self.before<=current<=self.before+1
                or int(cost[0][1])!=40*n or n<1):
            return Decision('blocked','蓝苹果兑换价格或体力不符')
        target=min(stock,(current-self.reserve)//40,self.limit or stock)
        if not target:
            self.note='树苗或体力不足'
            return tap('取消存蓝苹果',cancel,'close')
        if n!=self.count+1:return wait()
        self.ap=current
        if n>target:return Decision('blocked','超过兑换上限')
        if n<target:
            plus=find(rows,r'\+',546,182,16)
            if not plus:return wait()
            return tap(f'蓝苹果数量调至{n+1}',plus,'quantity')
        return tap(f'存蓝苹果{n}颗',ok,'result')
