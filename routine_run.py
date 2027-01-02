"""Batch adapter for auto_grind. Only verified battle phases enter the combat loop."""
import json
import re
from pathlib import Path

from event_guides import window
from farm import Farm, START
from routine import day, steps, follow_up, record_step
from routine_rewards import Rewards
from store_ap import StoreAP, find
from routine_routes import Route
from session_state import Session, save
from settings import LOCAL

DONE='指定刷本次数已完成'
NAMES={'login':'登录奖励','daily':'每日任务','weekly':'每周任务','friend':'免费友情十连',
       'tickets':'每月呼符','store_ap':'存蓝苹果','home':'返回终端','launch':'启动模拟器与 FGO'}


def new_session(folder=LOCAL):
    root=folder/'routine_run'
    root.mkdir(parents=True,exist_ok=True)
    # An explicit run starts a new bounded batch. Keep prior audit events.
    (root/'progress.json').unlink(missing_ok=True)
    return Session(root)


class Batch(Farm):
    def __init__(self,config,session,info,folder=LOCAL):
        self.folder=Path(folder)
        self.session=session
        self.info=info
        self.batch=json.loads((self.folder/'batch.json').read_text('utf8'))
        self.options=self.batch['config']
        if self.options.get('stockpile'):
            # Per-run settings only. auto_grind derives fruit.permitted from this dict.
            config['apples']=[]
            self.info('囤资源：本轮禁用全部苹果，仅使用现有体力')
        self.todo=steps(self.batch)
        self.left=self.options['limit']
        self.problem=''
        self.route=self.reward=self.decision=None
        self.task=None
        self.active=''
        self.home=False
        self.notes=[]
        self.report={'day':self.batch['day'],'limit':self.left,'done':0,'notes':self.notes,'lines':{}}
        self.base=config.copy()
        super().__init__(config,session.folder)
        self.enabled=True
        self.job={}
        self.launch_pending=self.options['launch']
        if self.launch_pending:self._step('进行中','核对游戏前台',kind='launch')
        self.next()

    def _step(self,status,detail='',*,kind=None,name=None):
        kind=kind or self.active.removeprefix('check_')
        if kind=='home' and status=='进行中':return
        name=name or NAMES.get(kind,self.session.state['quest'])
        try:
            record_step(self.folder,self.batch,self.session.run,kind,name,status,detail)
        except (OSError,TypeError,ValueError,AttributeError):
            self.info('今日记录无法写入，请核对日常日志')

    def launched(self,message):
        self._step('已完成',message,kind='launch')
        self.launch_pending=False
        if not self.problem:self._step('进行中')

    def finished(self,reason,stop_note=''):
        if reason!=DONE and (self.launch_pending or not self.problem):
            self._step('失败' if reason else '已停止',reason or stop_note or '本轮已停止',
                       kind='launch' if self.launch_pending else None)

    def record(self,line=''):
        if line:
            self.notes.append(line)
            self.info('日常 %s',line)
        self.report['current']=self.session.state['quest']
        self.report['remaining']=len(self.todo)
        save(self.folder/'routine_report.json',self.report)

    def next(self):
        if self.task:
            done=self.job['done']
            self._step('已完成' if done>=self.job['runs'] else '已跳过',
                       f"结算 {done}/{self.job['runs']} 次"+('，剩余体力不足' if done<self.job['runs'] else ''))
            self.record(f"{self.task['quest']} 结算 {self.job['done']} 次")
        self.route=self.task=self.reward=self.decision=None
        self.job={}
        self.session.state.pop('farm',None)
        self.session.state.update(activity='日常',wave='',support='',party='',role='',own=False)
        self.home=False
        while self.todo:
            item=self.todo.pop(0)
            if isinstance(item,str):
                self.active=item
                kind=item.removeprefix('check_')
                self.reward=StoreAP(self.options,self.folder) if kind=="store_ap" else Rewards(kind,self.folder)
                self.session.state.update(key='routine/'+item,quest=NAMES[kind])
            else:
                if not item.get('available_today',True):
                    self._step('已跳过','常规轮换未开放',kind='farm',name=item['quest'])
                    self.record('常规轮换未开放，跳过 '+item['quest'])
                    continue
                if self.left<=0:
                    self._step('已跳过','本轮战斗次数已用完',kind='farm',name=item['quest'])
                    self.record('次数上限，跳过 '+item['quest'])
                    continue
                self.active='farm'
                self.task=item
                self.route=Route(item)
                self._finish_wait('list')
                self.job.update(quest=item['quest'],runs=min(self.left,item['runs']),done=0)
                self.cfg.update(mode='farm',quest=item['quest'],runs=self.job['runs'],
                                target=item['target'],enemy=item.get('enemy',''),
                                support=self.base['support'] if self.base['support']!='auto'
                                else item.get('support','auto'))
                self.cfg['_batch_aoe']=(item['target']=='aoe' and item.get('enemy') not in ('foreigner','beast'))
                self.session.state.update(key='route/'+str(item['id']),quest=item['quest'],farm=self.job)
                save(self.path,self.job)
            self.session.event('日常步骤')
            if not self.launch_pending:self._step('进行中')
            self.record('准备 '+self.session.state['quest'])
            return
        self.problem=DONE
        self.session.state.update(quest='日常队列已结束',activity='日常结束')
        self.record('队列已结束，请核对识别记录和跳过项')

    @property
    def exclusive(self):
        return not self.task or self.job['phase']=='list'

    def reason(self,label=''):
        if self.problem:return self.problem
        if self.options.get('stockpile') and label.startswith(('补体力','确认苹果','恢复行动力','恢复AP','前往恢复')):
            return '囤资源模式禁止补体力'
        # A sent start may already have spent AP. Allow its result to arrive
        # across reset, but never send another start for yesterday's plan.
        if self.job.get('phase') not in ('starting','battle') or label in START:
            if self.task and self.task.get('kind')=='event' and window(self.task,self.task)!='开放中':
                return '活动关卡不在开放时间内'
            if day()!=self.batch['day']:return '已跨日，请重新预览'
        return super().reason() if self.task else ''

    def _reward_done(self,d):
        kind=self.reward.kind
        if kind=='home':
            self.reward=None
            self.home=True
            return
        note=''
        if kind in ('daily','weekly'):
            lines=getattr(d,kind)
            self.report['lines'][kind]=lines
            if d.all_done:
                extra,note=[],NAMES[kind]+'已全部完成，不追加刷本'
            else:
                extra,note=follow_up(kind,lines,self.left,recheck=self.active.startswith('check_'))
            if note:self.record(note)
            self.todo[:0]=extra
        self._step('已完成' if d.all_done else d.outcome,d.reason+(' · '+note if note and not d.all_done else ''))
        self.record(NAMES[kind]+' '+d.reason)
        if self.todo and self.todo[0]!='home':self.todo.insert(0,'home')
        self.next()

    def propose(self,rows,im,now):
        self.decision=None
        if self.problem:return [],self.problem
        if self.task and not self.reward:
            cost=self.task.get('ap',0)
            if (self.options.get('stockpile') and cost>0 and find(rows,'菜单',710,391)
                    and find(rows,'终端',686,26,80)):
                ap=find(rows,r'行动力([0-9]{1,3})/[0-9]{1,3}',146,405)
                if ap:
                    available=int(ap[0][1])//cost
                    if available+self.job['done']<self.job['runs']:
                        self.record('囤资源：现有体力仅够再打 %d 次，保留后续领奖和存蓝苹果步骤'%available)
                        if not available:
                            self.next()
                            return [],self.problem
                        self.cfg['runs']=self.job['runs']=self.job['done']+available
                        save(self.path,self.job)
            text='|'.join(s for s,_,_ in rows)
            if self.job['done']:
                actions=super().choose(rows)
                if actions and actions[0][0]=='退出连战':return actions,''
                if re.search('好友申请|申请好友|关注对方',text):
                    no=[(s,x,y) for s,x,y in rows if s in ('不申请','不关注') and y>180]
                    return (no,'') if len(no)==1 else ([], '好友提示无法核实')
            action,warning=self.route.decide(rows)
            if action or warning:return [action] if action else [],warning
            if not rows or re.search('连接中|加载中|LOADING',text,re.I):return [],''
            # Only a recognized, unrelated page can send us back to the terminal.
            if self.route.at or self.home:return [],''
            self.reward=Rewards('home',self.folder)
        d=self.reward.decide(rows,im,now)
        if d.status=='blocked':return [],d.reason
        if d.status=='done':
            if self.task:
                self.reward=None
                self.home=True
            else:
                if self.active=='home':
                    self.next()
                    return [],self.problem
                self._reward_done(d)
            return [],self.problem
        if d.status=='action':
            self.decision=d
            return [d.action],''
        return [],''

    def prepare(self,action):
        refusal=self.reason(action[0])
        if refusal:return refusal
        if self.decision:
            if self.decision.action!=action:return '日常动作已变化'
            return self.reward.prepare(self.decision)
        return ''

    def allow(self,label):
        if self.reason(label):return False
        if self.exclusive:
            if self.decision:return self.decision.action[0]==label
            return bool(self.task and (label in ('指定关卡','查找关卡','退出连战','不申请','不关注')
                                       or label.startswith('前往')))
        return super().allow(label) and not label.startswith(('主线','剧情前开始','强化关卡','进入主线'))

    def sent(self,label,now=None):
        if self.decision:
            self.reward.sent(self.decision,now)
            self.decision=None
            return
        if self.route and self.exclusive:self.route.sent(label)
        was_battle=self.task and self.job['phase']=='battle'
        super().sent(label,now)
        if label=='下一步' and was_battle:
            self.left-=1
            self.report['done']+=1
            self.record()
            if self.job['done']>=self.job['runs']:
                if self.todo:self.todo.insert(0,'home')
                self.next()
            else:
                self.route=Route(self.task)
                self.home=False


class StoryClaims:
    """Optional claim-only detour. Never proposes quests, purchases or summons."""
    def __init__(self,folder,serial,log):
        self.folder=folder
        self.file=folder/'story_claims.json'
        self.log=log
        self.data=json.loads(self.file.read_text('utf8')) if self.file.exists() else {}
        if self.data.get('device')!=serial:self.data={'device':serial}
        self.active=False
        self.queue=[]
        self.reward=None
        self.proposal=None
        self.wins=-10
        self.opened=False

    def due(self,wins):
        from routine_rewards import periods
        keys=periods()
        return [k for k in ('daily','weekly') if self.data.get(k)!=keys[k] and
                (self.data.get('seen_'+k)!=keys[k] or wins>=self.wins+(1 if k=='daily' and self.data.get('empty_daily')==keys[k] else 3))]

    @staticmethod
    def map_ready(rows):
        return (any(s=='管理室' and x<108 and y<50 for s,x,y in rows)
                and any(s=='菜单' and x>650 and y>360 for s,x,y in rows)
                and any(s.startswith('完成') and 290<x<346 and 337<y<367 for s,x,y in rows)
                and any(s=='剩余' and 290<x<346 and 347<y<376 for s,x,y in rows)
                and not any(re.search('取消|确认|是否|关闭|召唤|支付|购买|兑换|申请|提示|消耗',s) for s,x,y in rows))

    def begin(self,rows,wins):
        items=self.due(wins)
        if not items or not self.map_ready(rows):return False
        self.queue=items
        self.active=True
        self.wins=wins
        self.opened=False
        return True

    def decide(self,rows,im,now):
        self.proposal=None
        if not self.opened:
            if not self.map_ready(rows):return [],'任务入口已变化，停止领取'
            return [('主线查看御主任务',317,400)],''
        if self.queue:
            if self.reward is None:self.reward=Rewards(self.queue[0],self.folder)
            d=self.reward.decide(rows,im,now)
            if d.status=='blocked':return [],d.reason
            if d.status=='done':
                kind=self.queue.pop(0)
                self.data['seen_'+kind]=self.reward.period
                if kind=='daily':
                    self.data['empty_daily']=self.reward.period if getattr(self.reward,'empty_filter',False) else ''
                if d.all_done:self.data[kind]=self.reward.period
                save(self.file,self.data)
                self.log('主线领取 %s',d.reason)
                self.reward=None
            if d.status!='action':return [],''
            if d.action[0] not in ('查看日常任务','查看周常任务','翻阅御主任务','领取御主任务',
                                   '确认领取御主任务','关闭任务奖励'):
                return [],'任务页未打开，请核实当前画面'
            self.proposal=d
            return [d.action],''
        close=[('关闭御主任务',x,y) for s,x,y in rows if s=='关闭' and x<109 and y<53]
        if (len(close)==1 and any(s=='御主任务' and x>585 and y<53 for s,x,y in rows)
                and any(s=='已完成任务' and 359<x<549 and 112<y<145 for s,x,y in rows)
                and not any(re.search('领取确认|领取结果|是否|支付|决定|取消',s) for s,x,y in rows)):
            return close,''
        return [],'领取完成，未能核实御主任务关闭按钮'

    def prepare(self):
        return self.reward.prepare(self.proposal) if self.proposal else ''

    def sent(self,label,now):
        if label=='主线查看御主任务':self.opened=True
        elif label=='关闭御主任务':self.active=False
        else:self.reward.sent(self.proposal,now)
