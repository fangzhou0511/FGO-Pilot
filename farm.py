"""Repeat only a marked quest, credit each confirmed results page once."""
import json
import re
import time
import unicodedata
from session_state import save
from settings import LOCAL


def title(s):
    return ''.join(unicodedata.normalize('NFKC',s).lower().split())


def locate(rows,name):
    # A bare name elsewhere on a map or in a message is never a quest.
    if not title(name) or any(re.search('没有相关任务|是否|申请好友|好友申请|付费|确定要|确认购买|暂无相关任务',s) for s,_,_ in rows):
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
        return ''

    def choose(self,rows):
        if not self.enabled or self.reason():return []
        text='|'.join(s for s,_,_ in rows)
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
        if label in ('开始任务','开始战斗'):return phase=='selected'
        return True

    def sent(self,label):
        if not self.enabled:return
        if label=='指定关卡':self.job['phase']='selected'
        elif label in ('开始任务','开始战斗') and self.job['phase']=='selected':
            self.job['phase']='battle'
        elif label=='下一步' and self.job['phase']=='battle':
            self.job['done']+=1
            self.job['phase']='list'
        else:return
        save(self.path,self.job)
