"""Local bounded task batches. The planner is pure and never receives a tap."""
from datetime import datetime,timedelta
import json
import re
from pathlib import Path

from event_guides import CN, Guides
from settings import LOCAL
from session_state import save

FLAGS=('launch','login','friend','daily','weekly','tickets','store_ap')
KINDS=('none','resource','servant','event')
FIELDS={'stockpile','kind','resource','servant','level','target_level','skills','target_skills','inventory',
        'runs','difficulty','class_name','event','stage','version','limit','amount','ascension','max_war','store_limit','store_reserve',*FLAGS}


def validate(raw):
    if not isinstance(raw,dict) or set(raw)-FIELDS:
        raise ValueError('未知任务设置')
    if type(raw.get('stockpile',False)) is not bool:
        raise ValueError('囤资源预设无效')
    if raw.get('stockpile'):
        raw=dict(stockpile=True,limit=raw.get('limit',12),launch=True,login=True,friend=True,
                 weekly=True,daily=True,store_ap=True,store_limit=0,store_reserve=0)
    cfg={'kind':'none','limit':12,'runs':1,**dict.fromkeys(FLAGS,False),**raw}
    if cfg['kind'] not in KINDS or not all(type(cfg[k]) is bool for k in FLAGS):
        raise ValueError('任务类型或选项无效')
    if cfg['store_ap']:
        cfg.setdefault('store_limit',1)
        cfg.setdefault('store_reserve',0)
    for k,n in [('store_limit',3),('store_reserve',999)]:
        if k in cfg and (type(cfg[k])!=int or not 0<=cfg[k]<=n):
            raise ValueError('蓝苹果数量或保留体力无效')
    if cfg.get('store_limit')==0:cfg['store_reserve']=0
    for k,n in [('limit',999),('runs',999),('level',120),('target_level',120),('version',999999)]:
        if k in cfg and (type(cfg[k])!=int or not 1<=cfg[k]<=n):
            raise ValueError(f'{k} 应为 1 至 {n} 的整数')
    for k,lo,hi in (('amount',1,10**12),('ascension',0,4),('max_war',100,999)):
        if k in cfg and (type(cfg[k])!=int or not lo<=cfg[k]<=hi):
            raise ValueError('库存、灵基或章节范围无效')
    for k in ('class_name','servant','resource','event','stage','difficulty'):
        if k in cfg and (not isinstance(cfg[k],str) or len(cfg[k])>80):
            raise ValueError('请输入有效名称')
    for k in ('skills','target_skills'):
        if k not in cfg:continue
        v=cfg[k]
        if not isinstance(v,list) or len(v)!=3 or any(type(n)!=int or not 1<=n<=10 for n in v):
            raise ValueError('请输入三个 1 至 10 级的技能')
    inv=cfg.get('inventory',{})
    if not isinstance(inv,dict) or len(inv)>300 or not all(isinstance(k,str) and 1<=len(k)<=60 and
            type(v)==int and 0<=v<=10**12 for k,v in inv.items()):
        raise ValueError('请按材料名填写库存数量')
    if cfg['kind']=='none' and not any(cfg[k] for k in FLAGS[1:]):
        raise ValueError('请先选择至少一项日常或刷本目标')
    return cfg


def plan(cfg,folder=LOCAL):
    from routine_planner import plan as propose
    from roster import Roster
    cfg=validate(cfg)
    kind=cfg['kind']
    result=dict(ok=True,warnings=[],tasks=[],needs=[],missions=[],reason='')
    if kind in ('resource','servant'):
        result=propose(cfg,Roster(folder).entries())
    elif kind=='event':
        result['tasks']=[Guides(folder).task(cfg)]
    if cfg.get('stockpile'):
        result['warnings'].append('囤资源 · 全程只用自然体力。先做周常并领取，再补每日并领取，最后存蓝苹果。')
    planned=sum(t['runs'] for t in result['tasks'] if t.get('available_today',True))
    if planned>cfg['limit']:
        result['warnings'].append(f'计划 {planned} 次，本轮最多 {cfg["limit"]} 次。后续任务可能未执行。')
    if cfg['store_ap']:
        cap=cfg['store_limit']
        result['warnings'].append('最后存蓝苹果，每颗消耗 40 AP 和 1 棵青铜树苗。'+
            (f"最多 {cap} 颗，保留 {cfg['store_reserve']} AP。" if cap else '换到体力不足或树苗用完。'))
    result['steps']=(['launch'] if cfg['launch'] else [])+steps(dict(config=cfg,tasks=[]))
    # Use the runner's ordering: fixed targets precede dynamic mission checks.
    result['order']=(['launch'] if cfg['launch'] else [])+steps(
        dict(config=cfg,tasks=['farm'] if result['tasks'] else []))
    result['extraRuns']=min(planned,cfg['limit'])
    result['remainingRuns']=cfg['limit']-result['extraRuns']
    if planned and not result['remainingRuns'] and (cfg['weekly'] or cfg['daily']):
        result['warnings'].append('额外关卡预计用完战斗次数。仍会核对并领取任务奖励，未完成的任务无法再追加战斗。')
    return result


def day(now=None):
    return ((now or datetime.now(CN))-timedelta(hours=4)).date().isoformat()


def profile(folder=LOCAL):
    path=Path(folder)/'routine.json'
    return json.loads(path.read_text('utf8')) if path.exists() else {}


def device_key(device):
    return device['serial'].replace('localhost:', '127.0.0.1:')


def dispatch(cfg,folder=LOCAL,*,device):
    """Only server-created routes are trusted. Snapshot so edits can't extend an active run."""
    cfg=validate(cfg)
    result=plan(cfg,folder)
    if not result['ok']:raise ValueError(result['reason'] or '无法制定计划')
    folder.mkdir(exist_ok=True,parents=True)
    # Only an explicit save may replace the default routine.
    save(folder/'batch.json',dict(config=cfg,tasks=result['tasks'],day=day(),device=device_key(device)))


def schedule_config(cfg,hour):
    if type(hour)!=int or not 4<=hour<=23:raise ValueError('执行时间应在北京时间 4 至 23 时')
    # Never repeat a finite farming budget or an event guide every day.
    saved=validate(cfg)
    daily=validate({k:saved[k] for k in (*FLAGS,'stockpile','limit','store_limit','store_reserve') if k in saved})
    return dict(config=daily,hour=hour,enabled=True,last='')


def due(schedule,now=None):
    now=now or datetime.now(CN)
    return bool(schedule.get('enabled') and now.hour>=schedule['hour'] and schedule.get('last')!=day(now))


def schedule_view(schedule,paused,now=None):
    now=now or datetime.now(CN)
    ran=schedule.get('last')==day(now)
    if not schedule.get('enabled'):label='未启用'
    elif paused:label='已暂停'
    elif due(schedule,now):label='今天空闲时补跑'
    else:
        # 00:00–03:59 still belongs to the previous game day.
        label=('明天' if ran and now.hour>=4 else '今天')+f" {schedule['hour']:02}:00"
    return dict(schedule,paused=paused,ranToday=ran,next=label)


def _today_log(folder,date):
    try:
        data=json.loads((folder/'routine_today.json').read_text('utf8'))
        if isinstance(data,dict) and data.get('day')==date and isinstance(data.get('devices'),dict):
            return data
    except (OSError,ValueError):pass
    return dict(day=date,devices={})


def record_step(folder,batch,run,kind,name,status,detail):
    """One latest observation per step and device. Never use this for authorizing a tap."""
    now=datetime.now(CN)
    if day(now)!=batch['day']:return
    data=_today_log(folder,batch['day'])
    items=data['devices'].setdefault(batch.get('device',''),{})
    key=kind+'/'+name
    items.pop(key,None)
    items[key]=dict(kind=kind,name=name,status=status,detail=detail,time=now.strftime('%H:%M'),run=run)
    save(folder/'routine_today.json',data)


def today(folder,device,live_run=''):
    date=day()
    data=_today_log(folder,date)
    items=[]
    history=data['devices'].get(device,{})
    if not isinstance(history,dict):return dict(day=date,items=[])
    for row in history.values():
        if not isinstance(row,dict) or not all(isinstance(row.get(k),str)
                for k in ('kind','name','status','time','detail')):continue
        item=dict(row)
        run=item.pop('run','')
        if item['status']=='进行中' and (not live_run or live_run!=run):
            item.update(status='待核实',detail='没有收到该步骤的结束记录')
        items.append(item)
    return dict(day=date,items=items)


def daily_left(lines):
    import unicodedata
    found=[]
    for line in lines:
        s=re.sub(r'\s','',unicodedata.normalize('NFKC',line))
        if not re.search('完成|通关',s) or not re.search('关卡|任务',s):continue
        if re.search('职阶|击败|击倒|包含|持有|属性|指定|活动|从者|种火|修炼|宝物库',s):continue
        for a,b in re.findall(r'(?<!\d)([0-3])/([123])(?!\d)',s):
            if int(a)<=int(b):found.append((int(b),int(a)))
    if not found:return None
    if max(b for b,a in found)<3:return None
    return 3-max(a for b,a in found)


def steps(batch):
    cfg=batch['config']
    work=[]
    if cfg['login']:work.append('login')
    if cfg['friend']:work.append('friend')
    work+=batch['tasks']
    if cfg['weekly']:work.append('weekly')
    if cfg['daily']:work.append('daily')
    if cfg['tickets']:work.append('tickets')
    if cfg.get('store_ap'):work.append('store_ap')
    return work


def follow_up(kind,lines,budget,*,recheck=False):
    """Use a fresh panel after a bounded plan. Never grind on unreadable counters."""
    from routine_planner import plan as propose
    if kind=='daily':
        left=daily_left(lines)
        if left is None:return [],'未读到每日 3 次进度，未追加刷本'
        if not left:return [],''
        req=dict(kind='resource',resource='QP',difficulty='初级',runs=left)
    else:
        lines=[s for s in lines if len(re.findall(r'(?<!\d)\d+\s*[/／]\s*\d+(?!\d)',s))==1]
        if not lines:return [],'未读到可信的每周进度，未追加刷本'
        req=dict(kind='weekly',weekly=lines)
    result=propose(req)
    if not result['ok']:return [],result['reason'] or '任务未匹配，未追加刷本'
    if not result['tasks']:return [],' / '.join(result['warnings'])
    if recheck or budget<=0:return [],'复查仍有任务未完成或达到次数上限，停止追加'
    return [*result['tasks'],'check_'+kind],' / '.join(result['warnings'])
