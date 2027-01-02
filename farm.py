"""Repeat only a marked quest, credit each confirmed results page once."""
import json
import re
import time
import unicodedata
from session_state import save
from settings import LOCAL

START = ('开始任务','开始战斗')
RISK = re.compile(
    r'圣[晶品]|聖[晶品]|晶石|付费|收费|费用|购买|充值|支付|兑换|续关|复活|消耗道具|消耗果实|'
    r'使用令咒|删除账号|切换账号|引继|确认召唤|支援角色不存在|验证码|恢复行动力|行动力不足|'
    r'消耗[^|]{0,8}[个颗枚]|使用圣杯|清除缓存|区服选择|登录密码|账号登录|灵基变还'
)
OVERLAY = re.compile('是否|确定要|取消|关闭|连接中|重试|(?:^|[|])提示(?:[|]|$)')


def _party(im):
    """Only a unique lit party indicator can authorize a second attempt."""
    if im is None or im.shape != (432,768,3):
        return None
    active=[]
    for number in range(1,16):
        x=279+15*(number-1)
        dot=im[26:34,x-5:x+6]
        if ((dot[:,:,1]>145)&(dot[:,:,2]>184)&(dot[:,:,0]<135)).sum()>=6:
            active.append(number)
    return active[0] if len(active)==1 else None


def title(s):
    return ''.join(unicodedata.normalize('NFKC',s).lower().split())


def strength_options(rows):
    if not any(title(s)=='强化任务' and x>550 and y<45 for s,x,y in rows):
        return []
    if re.search('未开放|未解锁|没有相关任务|是否|申请好友|好友申请|确定要|暂无相关任务|取消|连接中', '|'.join(s for s,_,_ in rows)) or any(RISK.search(s) for s,_,_ in rows):
        return []
    options=[]
    for s,x,y in rows:
        name=''.join(s.split())
        if not (name.startswith('强化关卡') and len(name)>4 and 385<=x<=688 and 45<=y<=368):
            continue
        if sum(title(t)==title(name) for t,_,_ in rows)!=1:
            continue
        costs=[int(m[1]) for t,u,v in rows if 385<=u<620 and 24<=v-y<65
               and (m:=re.fullmatch(r'ap(\d{1,2})',title(t)))]
        if len(costs)==1 and costs[0] and any('任务进行度' in title(t) and u>400 and 10<v-y<42 for t,u,v in rows):
            options.append((name,costs[0]))
    return options


def locate(rows,name):
    if title(name).startswith('强化关卡') and not any(title(s)==title(name) for s,_ in strength_options(rows)):
        return None
    # A bare name elsewhere on a map or in a message is never a quest.
    if not title(name) or RISK.search('|'.join(s for s,_,_ in rows)):
        return None
    if any(re.search('没有相关任务|是否|申请好友|好友申请|确定要|暂无相关任务',s) for s,_,_ in rows):
        return None
    matches=[]
    for s,x,y in rows:
        if title(s)!=title(name) or not (385<=x<=688 and 45<=y<=368):continue
        if any(385<=u<620 and 0<=v-y<65 and re.search(r'AP\s*\d+',t,re.I)
               for t,u,v in rows):
            matches.append((x,y+12))
    if len(matches)==1:return matches[0]


class Farm:
    def __init__(self,config,folder=LOCAL):
        self.cfg=config
        self.path=folder/'farm.json'
        self.job=json.loads(self.path.read_text('utf8')) if self.path.exists() else {}
        self.enabled=config['mode']=='farm'
        self._started=self._stable=self._party=None
        self._retry=False

    @property
    def awaiting_start(self):
        return self.enabled and self.job.get('phase')=='starting'

    def _finish_wait(self,phase):
        self.job['phase']=phase
        for key in ('start_party','retried','transition'):
            self.job.pop(key,None)
        self._started=self._stable=self._party=None
        self._retry=False

    def _support_again(self):
        self._finish_wait('selected')
        self.job['support_returns']=self.job.get('support_returns',0)+1
        save(self.path,self.job)

    def observe(self,rows,acts,now,im=None):
        """Called after safety checks, before allow/stale. Never generates a tap."""
        self._retry=False
        if not self.enabled or (not self.awaiting_start and not acts):
            return acts,''
        label=acts[0][0] if acts else ''
        if not self.awaiting_start and label not in START:
            return acts,''
        text='|'.join(s for s,_,_ in rows)
        if RISK.search(text):
            return [],'开战前后发现需核对的提示'
        header=any(s=='队伍确认' and x>580 and y<55 for s,x,y in rows)
        if not self.awaiting_start:
            if not header or OVERLAY.search(text) or '加载中' in text:
                return [],''
            self._party=_party(im)
            return acts,''

        # A restart keeps the spent retry but requires fresh observations.
        if self._started is None:
            self._started=now
        elapsed=now-self._started
        if not header:
            self._stable=None
            if re.search('是否|确定要|支付|确认购买',text) and label!='确认跳过':
                return [],'开战后遇到未确认的提示'
            if any(s=='助战选择' and x>570 and y<55 for s,x,y in rows):
                self._support_again()
                return [],self.reason()
            battle=any(s=='战斗场次' and 440<x<545 and y<32 for s,x,y in rows)
            results=(label=='下一步' and re.search('获得量子合计|获得的战利',text)
                     and re.search('持有量子|显示切换',text))
            if battle or results:
                self._finish_wait('battle')
                save(self.path,self.job)
                return (acts if label not in START else []),''
        if elapsed>=45:
            return [],'开战后未识别到战斗或结算，需核对进度'
        if re.search('加载中|小贴士',text) or label in ('剧情跳过','确认跳过'):
            if not self.job.get('transition'):
                self.job['transition']=True
                save(self.path,self.job)
            self._stable=None
            return (acts if label in ('剧情跳过','确认跳过') and not header else []),''
        button=any(s in (*START,'战斗开始') and x>600 and y>370 for s,x,y in rows)
        if not header or not button or label not in START or len(acts)!=1 or OVERLAY.search(text):
            self._stable=None
            return [],''
        party=_party(im)
        if not party or party!=self.job.get('start_party') or self.job.get('transition'):
            return [],'无法确认仍是同一队伍或已进入加载，取消重复开战'
        if self._stable is None:
            self._stable=now
        if elapsed<5 or now-self._stable<2:
            return [],''
        if self.job.get('retried'):
            return [],'开战重试后仍停留在队伍确认页'
        self._retry=True
        return acts,''

    def mark(self,rows):
        if not self.enabled or not locate(rows,self.cfg['quest']):
            raise ValueError('请切换到刷本，打开列表，填写唯一且完整的关卡标题并保存')
        self.path.parent.mkdir(exist_ok=True)
        self.job=dict(quest=self.cfg['quest'],runs=self.cfg['runs'],done=0,phase='list',created=time.time())
        save(self.path,self.job)

    def ready(self):
        return self.enabled and all(self.job.get(k)==self.cfg[k] for k in ('quest','runs'))

    def reason(self):
        if not self.enabled:return ''
        if not self.ready():return '请先在关卡列表标记刷本任务'
        if self.job['done']>=self.job['runs']:return '指定刷本次数已完成'
        if self.job.get('support_returns',0)>2:return '连续返回助战页，请重新核实关卡'
        return ''

    def choose(self,rows):
        if not self.enabled or self.reason():return []
        text='|'.join(s for s,_,_ in rows)
        if RISK.search(text):return []
        if re.search('是否|继续挑战|再次挑战|好友申请|申请好友|关注对方',text):
            if self.job['phase']=='list' and re.search('继续挑战|再次挑战|连续出击|继续进行同一',text):
                return [('退出连战',x,y) for s,x,y in rows if s in ('取消','否','结束','不继续') and 80<x<395 and 200<y<414][:1]
            return []
        loc=locate(rows,self.job['quest'])
        if loc and self.job['phase']=='list':return [('指定关卡',*loc)]
        return []

    def allow(self,label):
        if not self.enabled:return True
        if self.reason():return False
        if label in ('主线地图','进入主线章节','主线任务','主线推进','重试关卡','返回终端重新定位主线','退出自由关卡','退出未识别关卡面板') or label.startswith('强化关卡'):
            return False
        phase=self.job['phase']
        if phase=='list':return label in ('指定关卡','退出连战','不申请','不关注','取消','关闭','否')
        if label=='下一步':return phase=='battle'
        if label in START:return phase=='selected' or (self.awaiting_start and self._retry)
        return True

    def sent(self,label,now=None):
        if not self.enabled:return
        if label=='指定关卡':self.job['phase']='selected'
        elif label in START and self.job['phase']=='selected':
            self.job.update(phase='starting',start_party=self._party,bond_party=self._party,retried=False)
            self._started=time.monotonic() if now is None else now
            self._stable=None
        elif label in START and self.awaiting_start and self._retry:
            self.job['retried']=True
            self._stable=None
            self._retry=False
        elif label=='退出失效助战' and self.job['phase'] in ('starting','battle'):
            return self._support_again()
        elif label=='下一步' and self.job['phase']=='battle':
            party=self.job.pop('bond_party',None)
            self.job['done']+=1
            self.job.pop('support_returns',None)
            self._finish_wait('list')
        else:return
        save(self.path,self.job)
        if label=='下一步' and party and self.cfg.get('bond_goals'):
            import bond
            bond.credit(getattr(self,'folder',self.path.parent),self.cfg,party)
