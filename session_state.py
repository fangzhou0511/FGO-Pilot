"""本地运行记录。仅记录已发送的动作，和已核实的交接结果。"""
from datetime import datetime
import json
import os
from pathlib import Path
import time

# LB6 第30节「仲夏夜之梦」的第三段是最后一战，第四段和「终」只有剧情。
LAST_FIGHT = '3001008-3'
LAST_STORY = '3001008-4'
FINAL = '3001009-1'
MASH_SURVIVAL = '3000102-3'
NORDIC_SOLO = '3000208-2'
SIN_DUO = ('3000305-1', '3000305-2')
INDIA_LOCKED = ('3000403-1','3000403-2')
ATLANTIS_DUO = ('3000506-2','3000506-3','3000516-2')
ATLANTIS_SOLO = {'3000517-2':('80级','11,267'),'3000521-3':('100级','14,783')}
FIXED_FORMATIONS = ('3000607-1',*ATLANTIS_SOLO,*ATLANTIS_DUO,'3000506-1','3000505-3', *INDIA_LOCKED, '3000007-1', MASH_SURVIVAL, NORDIC_SOLO, *SIN_DUO)
NAVIGATION = {'主线地图','平移所罗门地图','进入主线章节','主线任务','主线推进','重试关卡','返回终端重新定位主线'}
FINAL_CONTINUE = {'剧情跳过','确认跳过','战斗结算','下一步'}


def save(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')
    for n in range(5):
        try:
            temp.replace(path)
            return
        except PermissionError:
            if n == 4:
                raise
            time.sleep(.04)


def machine_handoff(label,key):
    return (key in ('3000607-2','3000614-2','3000622-3') and
            label in ('主线任务','剧情前开始','高等级助战','剧情助战','开始任务','开始战斗','重试关卡'))


class Session:
    def __init__(self, folder='.'):
        self.folder = Path(folder)
        self.file = self.folder / 'progress.json'
        self.state = json.loads(self.file.read_text('utf8')) if self.file.exists() else {
            'key':'', 'quest':'', 'activity':'', 'attempt':0, 'settlements':0,
            'attempts':{}, 'losses':{}, 'apples':{}, 'final':False, 'role':'', 'own':False,
            'mode':'aoe', 'wave':'', 'support':'', 'last':'', 'enemy':'', 'party':'',
        }
        # Older progress files only have the active quest. Keep this marker
        # separately because a manually marked farming job replaces that key.
        if self.state['key'] in (LAST_FIGHT,LAST_STORY):
            self.state['lb6_checkpoint'] = self.state['key']
        elif self.state['key']==FINAL:
            self.state['final'] = True
        self.run = datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + str(os.getpid())
        self.last_update = 0
        self.status = '运行中'
        self.reason = ''

    def begin(self):
        for name in ('HANDOFF','handoff.png'):
            p = self.folder/name
            if p.exists():
                archive = self.folder/'history'
                archive.mkdir(exist_ok=True)
                p.replace(archive/f'{self.run}-previous-{name}')
        self.event('启动')

    def pulse(self, force=False):
        now = time.time()
        if not force and now-self.last_update < 3:
            return
        snapshot = {k:v for k,v in self.state.items() if k not in ('losses','attempts')}
        snapshot.update(pid=os.getpid(), run=self.run, updated=now, status=self.status,
                        reason=self.reason, retries=self.state['losses'].get(self.state['key'],{}))
        save(self.folder/'status.json',snapshot)
        self.last_update = now

    def event(self,name,**details):
        s = self.state
        data = dict(time=datetime.now().isoformat(timespec='seconds'),run=self.run,
                    event=name,key=s['key'],quest=s['quest'],attempt=s['attempt'],**details)
        save(self.file,s)
        with (self.folder/'events.jsonl').open('a',encoding='utf8') as stream:
            stream.write(json.dumps(data,ensure_ascii=False)+'\n')
        self.pulse(True)

    def check(self,label,key,*,farming=False):
        s = self.state
        # Only the active, separately validated farm run can bypass the story
        # boundary. A saved farm key or old farm settings are not authority.
        if not farming or label in NAVIGATION:
            if s['final'] and label not in FINAL_CONTINUE:
                return '已进入第六异闻带终章，请核实通关画面'
            checkpoint = s.get('lb6_checkpoint',s['key'])
            if checkpoint in (LAST_FIGHT,LAST_STORY):
                # A helper may have finished the post-battle story manually.
                # Only 主线任务 has a freshly planned key. NEXT can be stale.
                allowed = (LAST_STORY,FINAL) if checkpoint==LAST_STORY else (LAST_FIGHT,LAST_STORY,FINAL)
                if label=='主线推进' or (label=='主线任务' and key not in allowed):
                    return '第六异闻带末段未确认后续关卡，请核实「仲夏夜之梦」或「终」'
                if (checkpoint==LAST_STORY or s['key']!=LAST_FIGHT or s['activity']=='结算') and (
                        label in ('开始任务','开始战斗','剧情前开始','高等级助战','剧情助战','重试关卡')
                        or label.startswith(('补体力','确认苹果'))):
                    return '第六异闻带末段未确认战斗，请核实主线进度'
        limit=self._retry_limit(label,key)
        if not limit and not farming and machine_handoff(label,key) and Path('REVIEW_OLYMPUS').is_file():
            return '机神击破战，等待接手 '+key
        return limit

    def _retry_limit(self,label,key):
        s = self.state
        record = s['losses'].get(key if label=='主线任务' else s['key'],{})
        if any(r.get('stage')=='stop' for r in s['losses'].values()):
            return '攻略后仍失败5次，停止推关'
        if label in ('开始任务','开始战斗','主线任务','重试关卡') and record.get('stage')=='research':
            return '养成后已败15次，需要查攻略'
        return ''

    def _deploy(self,party_name,activity):
        s=self.state
        key=s['key']
        n=s['attempts'].get(key,0)+1
        if key:
            s['attempts'][key]=n
        s.update(attempt=n,activity=activity,party=party_name,wave='')
        self.event('出战',party=party_name)

    def sent(self,label,party):
        s = self.state
        s['last'] = label
        if label=='指定关卡':
            s.update(key='farm/'+s['farm']['quest'],quest=s['farm']['quest'],activity='选关',
                     attempt=0,mode=party.mode,enemy=party.enemy,role='',own=False,party='',wave='',support='',support_class='',support_levels=[])
            self.event('指定关卡')
        elif label=='主线任务':
            s.pop('farm',None)
            key = getattr(party,'scene_key','') or party.quest_key
            q = party.encounter(key) if hasattr(party,'encounter') else party.BOSSES.get(key,{})
            scene = getattr(party,'QUESTS',{}).get(key.partition('-')[0],{})
            title = q.get('title',scene.get('title','剧情或未匹配任务'))
            if q:
                title = f"第{q['section']}节 {title} · {q['phase']}/{q['total']}"
            s.update(key=key, quest=title, activity='选关', attempt=0, enemy=party.enemy,
                     mode=party.mode, role='', support='', support_class='', support_levels=[], support_form='', own=False, party='', wave='')
            if key==FINAL:
                s['final'] = True
            elif key in (LAST_FIGHT,LAST_STORY):
                s['lb6_checkpoint'] = key
            self.event('选关',mode=s['mode'],enemy=s['enemy'])
        elif label in ('高等级助战','剧情助战'):
            s.update(role=party.borrowed_role,own=party.own,activity='编队',
                     support=getattr(party,'borrowed_name','') or party.borrowed_role,
                     support_class=getattr(party,'borrowed_class',''),
                     support_form=getattr(party,'borrowed_form','') if getattr(party,'borrowed_class','')=='unBeastOlgaMarie' else '',
                     support_levels=list(getattr(party,'borrowed_levels',())))
            self.event('选择助战',role=s['role'],own=s['own'],support=s['support'])
        elif label in ('开始任务','开始战斗'):
            if s['activity']!='出战':
                cfg=getattr(party,'preferences',{})
                number=cfg.get('party',1)
                custom=getattr(party,'fixed_party',False) or number!=1 or not cfg.get('auto_party',True)
                mixed=hasattr(party,'ibuki_single_guest') and party.ibuki_single_guest()
                lord=party.lord_team() if not custom and hasattr(party,'lord_team') else 0
                nordic=s['key']=='3000207-4' and getattr(party,'borrowed_name','')=='拿破仑' and party.napoleon_required()
                olympus=hasattr(party,'mash_required') and party.mash_required() and party._auto_encounter()==s['key']
                number = str(number) if custom else ('XI' if nordic or olympus else 'XII' if lord==12 else 'XIII' if lord==13 else 'XIV' if mixed or party.own and s['role']=='ibuki_castoria'
                                                      else 'XV' if party.own else 'I')
                self._deploy('剧情固定队' if s['key'] in FIXED_FORMATIONS else number,'出战')
        elif label=='退出失效助战':
            s.update(activity='助战失效',wave='',own=False,role='',support='',support_class='',support_levels=[])
            self.event('助战失效')
        elif label=='攻击':
            # Story-only scenes and stale battle keys must never start an
            # attempt. A fixed line-up can skip both support and formation.
            if (s['activity'] in ('选关','剧情') and not s['attempt'] and not s['party']
                    and not s['role'] and s['key'] and s['key']==getattr(party,'quest_key','')
                    and hasattr(party,'encounter') and party.encounter(s['key'])):
                self._deploy('剧情固定队','战斗')
            else:
                s['activity']='战斗'
        elif label=='下一步' and s['activity'] in ('战斗','出战'):
            s['settlements']+=1
            s.update(activity='结算',wave='')
            self.event('战斗结算')
        elif label.startswith('确认苹果'):
            name = label[4:]
            s['apples'][name] = s['apples'].get(name,0)+1
            self.event('已发送苹果确认',fruit=name)
        elif label in ('剧情跳过','确认跳过') and s['activity'] not in ('出战','战斗'):
            s['activity']='剧情'
        self.pulse()

    def defeat(self):
        s = self.state
        if not s['key'] or not s['attempt'] or s['activity'] not in ('战斗','出战'):
            return
        r = s['losses'].setdefault(s['key'],dict(stage='initial',total=0,trained=0,guide=0))
        if r.get('last_attempt')==s['attempt']:
            return
        r['last_attempt']=s['attempt']
        r['total']+=1
        if r['stage']=='trained':
            r['trained']+=1
            if r['trained']>=15:
                r['stage']='research'
        elif r['stage']=='guide':
            r['guide']+=1
            if r['guide']>=5:
                r['stage']='stop'
        s['activity']='战败'
        self.event('战败',record=r)

    def review(self,key,stage,note):
        r=self.state['losses'].get(key,{})
        expected={'trained':'initial','guide':'research'}
        if not note.strip() or stage not in expected or r.get('stage')!=expected[stage]:
            raise ValueError('缺少记录或阶段不匹配')
        r['stage']=stage
        self.event('已养成' if stage=='trained' else '已查攻略',review_key=key,note=note)

    def finish(self,reason='',*,stop_note=''):
        if reason=='战败':
            self.defeat()
            # This is a report, not a new story action. Keep a farm loss
            # distinct even after the story reached the final chapter.
            reason = self._retry_limit('开始任务',self.state['key']) or reason
        self.status='已完成' if reason=='指定刷本次数已完成' else '待接手' if reason else '已停止'
        if self.status=='已完成':
            self.state['last']=reason
            reason=''
        self.reason=reason
        self.event(self.status,reason=reason,**({'note':stop_note} if stop_note else {}))
