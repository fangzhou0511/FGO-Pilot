"""Validated user settings. Real settings and job state are never versioned."""
import json
from pathlib import Path
from session_state import save

ROOT=Path(__file__).resolve().parent
LOCAL=ROOT/'local'
CONFIG=LOCAL/'settings.json'
APPLES={'gold':'黄金果实','silver':'白银果实','bronze':'青铜果实','copper':'赤铜果实'}
BONUSES=('bond','qp','master','event')
DEFAULT=dict(farm_bonus='power',bond_goals={},bond_rate=500,bond_budget=60,overflow='stop',burn_count=5,story_claims=False,mode='story',quest='',runs=1,party=1,auto_party=True,team=[],allow=[],deny=[],
             locked=True,apples=[],auto_train=False,level_cap=80,skill_cap=6,
             np_cap=10,support='auto',enemy='',target='aoe',train_ids=[])

PAGES = {
    'task': {'mode','quest','runs','support','enemy','target','farm_bonus'},
    'team': {'party','auto_party','locked','team','train_ids','allow','deny',
             'bond_goals','bond_rate','bond_budget'},
    'safe': {'apples','overflow','burn_count','story_claims','auto_train',
             'level_cap','skill_cap','np_cap'},
}


def page_update(page, changes, base):
    """Called under the command lock. Never replace another page's fields."""
    if (not isinstance(page,str) or page not in PAGES or
            not isinstance(changes,dict) or not changes or not isinstance(base,dict) or
            changes.keys()!=base.keys() or not changes.keys()<=PAGES[page]):
        raise ValueError('请核对要保存的页面和设置项')
    current=load()
    if any(current[k]!=v for k,v in base.items()):
        raise ValueError('这项设置已在其他窗口更改，请重新载入本页')
    cfg=validate({**current,**changes})
    if page=='task' and cfg['mode']=='farm' and not cfg['quest']:
        raise ValueError('请填写指定关卡名称')
    return cfg


def validate(raw):
    if not isinstance(raw,dict) or set(raw)-set(DEFAULT):
        raise ValueError('未知设置项，请刷新页面')
    cfg={**DEFAULT,**raw}
    for name,choices in dict(farm_bonus=('power',)+BONUSES,overflow=('stop','review','auto'),mode=('story','farm'),support=('auto','single','aoe','castoria'),
                             target=('aoe','single')).items():
        if cfg[name] not in choices:
            raise ValueError('选项无效 '+name)
    import bond
    bond.validate(cfg)
    for name,limit in [('bond_rate',100000),('bond_budget',999),('burn_count',10),('runs',999),('party',15),('level_cap',120),('skill_cap',6),('np_cap',10)]:
        if type(cfg[name])!=int or not 1<=cfg[name]<=limit:
            raise ValueError(f'{name} 必须是 1 到 {limit} 的整数')
    for key in ('locked','auto_party','auto_train','story_claims'):
        if not isinstance(cfg[key],bool):
            raise ValueError(key+' 必须为开关')
    for key in ('quest','enemy'):
        if not isinstance(cfg[key],str) or len(cfg[key])>80:
            raise ValueError('名称过长或无效')
        cfg[key]=cfg[key].strip()
    for name in ('allow','deny','train_ids','team','apples'):
        values=cfg[name]
        if not isinstance(values,list) or not all(isinstance(v,str) and 0<len(v)<100 for v in values):
            raise ValueError('名单无效 '+name)
        if len(values)!=len(set(values)):
            raise ValueError('存在重复选择 '+name)
    if len(cfg['team'])>5 or set(cfg['apples'])-set(APPLES):
        raise ValueError('队伍上限为五名自有从者，补体力只允许果实')
    active=set(cfg['team']+cfg['train_ids'])
    if set(cfg['deny']) & (set(cfg['allow'])|active):
        raise ValueError('禁用名单与可用名单或任务冲突')
    if cfg['allow'] and active-set(cfg['allow']):
        raise ValueError('所选从者不在允许名单内')
    if cfg['auto_train'] and not cfg['train_ids']:
        raise ValueError('请先明确允许强化的从者')
    return cfg


def load():
    return validate(json.loads(CONFIG.read_text('utf-8-sig')) if CONFIG.exists() else {})


def write(raw):
    cfg=validate(raw)
    LOCAL.mkdir(exist_ok=True)
    save(CONFIG,cfg)
    return cfg


def formation(cfg):
    path=LOCAL/'formation.json'
    data=json.loads(path.read_text('utf8')) if path.exists() else {}
    return data.get('ids',[]) if data.get('party')==cfg['party'] else []


def fixed_party(cfg):
    return bool(formation(cfg) or not cfg['auto_party'] or cfg['party']!=1)


def team_guard(cfg):
    """A roster filter cannot be claimed for an arbitrary, pre-existing party."""
    ids=formation(cfg)
    if not cfg['auto_party'] and (not ids or cfg['team']!=ids):
        return '自定义队伍尚未写入，请核实队伍'
    if cfg['allow'] or cfg['deny'] or not cfg['locked']:
        from roster import Roster
        roster=Roster(LOCAL)
        allowed={e['id'] for e in roster.entries() if roster._allowed(e,cfg)}
        if not ids or set(ids)-allowed:
            return '已存队伍无法核实名单，请重新编队'
    return ''


def adb_path():
    from emulator_profiles import current
    return current()['adb']


def __getattr__(name):
    # Keep the old public attribute while the web console changes profiles.
    if name=='SERIAL':
        from emulator_profiles import current
        return current()['serial']
    raise AttributeError(name)
