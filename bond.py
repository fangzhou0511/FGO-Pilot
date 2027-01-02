"""Local bond estimates. A forecast never authorizes an in-game action."""
import json
from session_state import save


def validate(cfg):
    goals=cfg['bond_goals']
    if not isinstance(goals,dict) or len(goals)>2000:
        raise ValueError('羁绊档案无效')
    for uid,g in goals.items():
        if (not isinstance(uid,str) or not 0<len(uid)<100 or not isinstance(g,dict)
                or set(g)!={'left','priority','base'} or any(type(x)!=int for x in g.values())
                or not 1<=g['left']<=100000000 or not 1<=g['priority']<=3
                or not 0<=g['base']<=10**12):
            raise ValueError('请核对羁绊差值和优先级')


def plan(roster,cfg,totals):
    index={u['id']:u for u in roster.entries()}
    front=cfg['team'][:2]
    def eligible(uid):
        u=index.get(uid)
        return (u and u.get('name') and type(u.get('cost')) is int and u['cost']>=0
                and roster._allowed(u,cfg))
    if len(front)!=2 or not all(map(eligible,front)):
        raise ValueError('请先加入两名允许出战且消耗已知的前排')
    budget=cfg['bond_budget']-sum(index[i]['cost'] for i in front)
    if budget<0:raise ValueError('前排已超过从者预算')
    excluded={index[i]['name'] for i in front}
    groups={}
    rate=cfg['bond_rate']
    for uid,g in cfg['bond_goals'].items():
        if uid in front or not eligible(uid):continue
        u=index[uid]
        if u['name'] in excluded:continue
        left=g['left']-max(0,totals.get(uid,0)-g['base'])
        if left<=0:continue
        runs=(left+rate-1)//rate
        groups.setdefault(u['name'],[]).append((uid,u['cost'],g['priority'],runs))
    # One copy per name. Prefer full benches, then priority, then nearer goals.
    dp={(0,0):(0,0,[])}
    for group in groups.values():
        before=list(dp.items())
        for uid,cost,priority,runs in group:
            for (n,used),(weight,near,team) in before:
                key=(n+1,used+cost)
                if n>=3 or key[1]>budget:continue
                value=(weight+priority,near-runs,team+[(uid,runs)])
                if key not in dp or value[:2]>dp[key][:2]:dp[key]=value
    (size,cost),(_,_,bench)=max(dp.items(),key=lambda v:(v[0][0],*v[1][:2],-v[0][1]))
    if not size:raise ValueError('没有可用后排，请检查目标、消耗、名单和剩余点数')
    return dict(team=front+[i for i,_ in bench],runs=min(n for _,n in bench),
                cost=cfg['bond_budget']-budget+cost,bench=bench)


def credit(folder,cfg,party):
    goals=cfg.get('bond_goals')
    if not goals or cfg.get('auto_party') or str(party)!=str(cfg['party']):return
    formation=folder/'formation.json'
    if not formation.exists():return
    saved=json.loads(formation.read_text('utf8'))
    if saved.get('party')!=cfg['party'] or saved.get('ids')!=cfg['team']:return
    path=folder/'bond_totals.json'
    totals=json.loads(path.read_text('utf8')) if path.exists() else {}
    for uid in cfg['team']:
        if uid in goals:totals[uid]=totals.get(uid,0)+cfg['bond_rate']
    save(path,totals)
