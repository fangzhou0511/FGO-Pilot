"""Offline lifecycle, retry limits, end boundary and app recovery tests."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from unittest.mock import patch

import party_ai as party
import recovery
from session_state import Session, LAST_FIGHT, LAST_STORY, FINAL

with TemporaryDirectory() as folder, patch.multiple(
        party,own=True,borrowed_role='ibuki_castoria',fixed_party=False,preferences={}):
    s=Session(folder)
    s.sent('高等级助战',party)
    s.sent('开始任务',party)
    assert s.state['party']=='XIV'


# Some story fights omit support selection and party confirmation.
with TemporaryDirectory() as folder, patch.multiple(
        party,scene_key='3000004-1',quest_key='3000004-1',
        BOSSES={'3000004-1':dict(title='序',section=4,phase=1,total=1)}):
    s=Session(folder)
    s.sent('主线任务',party)
    s.sent('剧情跳过',party)
    assert not s.state['attempts']
    s.sent('攻击',party)
    assert s.state['attempt']==1 and s.state['party']=='剧情固定队'
    s=Session(folder)
    assert s.state['activity']=='战斗'
    s.sent('攻击',party)
    s.defeat()
    assert s.state['losses'][party.scene_key]['total']==1
    s.sent('主线任务',party)
    s.sent('攻击',party)
    s.sent('下一步',party)
    assert s.state['settlements']==1 and s.state['attempt']==2
    s.sent('主线任务',party)
    party.quest_key=''
    s.sent('攻击',party)
    assert s.state['attempt']==0 and s.state['attempts'][party.scene_key]==2


def lose(folder, key):
    s = Session(folder)
    party.scene_key = key
    s.sent('主线任务',party)
    s.sent('开始任务',party)
    s.sent('开始任务',party)
    s.sent('攻击',party)
    s.finish('战败')
    s.defeat()
    return s


with TemporaryDirectory() as folder:
    s=Session(folder)
    (Path(folder)/'HANDOFF').write_text('old')
    s.begin()
    assert not (Path(folder)/'HANDOFF').exists()
    s.finish('画面无进展')
    assert not s.state['losses']
    key='1000618-1'
    s=lose(folder,key)
    assert s.state['attempt']==1
    assert s.state['losses'][key]['total']==1
    s.review(key,'trained','训练记录')
    for i in range(15):
        s=lose(folder,key)
        assert bool(s.check('开始任务',key))==(i==14)
    assert not s.check('主线任务','1000618-2')
    s.review(key,'guide','攻略及调整')
    for i in range(5):
        s=lose(folder,key)
        assert bool(s.check('开始任务',key))==(i==4)
    assert s.state['losses'][key]['total']==21
    assert '停止' in s.reason
    assert json.loads((Path(folder)/'status.json').read_text('utf8'))['status']=='待接手'

with TemporaryDirectory() as folder:
    s=Session(folder)
    party.scene_key='1000618-1'
    s.sent('主线任务',party)
    s.sent('开始任务',party)
    s.sent('确认苹果白银果实',party)
    s.sent('下一步',party)
    s.sent('下一步',party)
    assert s.state['settlements']==1 and s.state['apples']=={'白银果实':1}
    party.scene_key=FINAL
    s.sent('主线任务',party)
    s=Session(folder)
    assert s.check('主线地图','')
    assert not s.check('剧情跳过','')

with TemporaryDirectory() as folder:
    s=Session(folder)
    # Outside LB6's last encounter an unresolved quest retains its old behavior.
    for key in ('1000632-1','1000701-1','3001008-2'):
        party.scene_key=key
        s.sent('主线任务',party)
        assert not s.check('主线任务','')
        assert not s.check('主线推进','')
    party.scene_key=LAST_FIGHT
    s.sent('主线任务',party)
    assert s.check('主线任务','') and s.check('主线任务','1000701-1')
    assert s.check('主线推进',LAST_FIGHT)
    for key in (LAST_FIGHT,LAST_STORY,FINAL):
        assert not s.check('主线任务',key)
    assert not s.check('高等级助战','') and not s.check('开始任务',LAST_FIGHT)
    s.sent('开始任务',party)
    s.finish('战败')
    s=Session(folder)
    assert not s.check('主线任务',LAST_FIGHT)
    assert not s.check('重试关卡','')
    s.sent('主线任务',party)
    s.sent('开始任务',party)
    s.sent('下一步',party)
    assert s.check('剧情助战','') and s.check('开始战斗','')
    assert not s.check('主线地图','')
    assert not s.check('主线任务',LAST_STORY)
    party.scene_key=LAST_STORY
    s.sent('主线任务',party)
    assert s.check('主线任务',LAST_FIGHT)
    assert s.check('主线任务','') and not s.state['final']
    assert not s.check('确认跳过','') and not s.check('主线任务',FINAL)
    assert s.check('剧情前开始','') and s.check('确认苹果黄金果实','')
    s.finish('手动接手')
    s=Session(folder)
    assert s.check('主线任务','') and not s.check('主线任务',FINAL)
    party.scene_key=FINAL
    s.sent('主线任务',party)
    s=Session(folder)
    for label in ('剧情跳过','确认跳过','下一步','战斗结算'):
        assert not s.check(label,'')
    for label in ('主线任务','进入主线章节','主线推进','高等级助战','剧情助战','剧情前开始',
                  '开始任务','开始战斗','重试关卡','补体力白银果实','确认苹果白银果实','攻击'):
        assert s.check(label,FINAL)

for key in (LAST_FIGHT,LAST_STORY,FINAL):
    with TemporaryDirectory() as folder:
        # Restore a pre-checkpoint save and interrupt it with an independent job.
        s=Session(folder)
        s.state['key']=key
        s.finish('手动接手')
        s=Session(folder)
        assert s.check('主线任务','')
        assert not s.check('指定关卡','',farming=True)
        s.state['farm']=dict(quest='模拟任务')
        s.sent('指定关卡',party)
        s=Session(folder)
        for label in ('剧情助战','开始任务','确认苹果白银果实','攻击','下一步'):
            assert not s.check(label,'',farming=True)
        assert s.check('主线任务','',farming=True)
        assert s.check('开始任务','') and s.check('主线任务','')
        assert bool(s.check('主线任务',FINAL))==(key==FINAL)
        s.sent('开始任务',party)
        s.finish('战败')
        assert s.reason=='战败' and s.state['losses']['farm/模拟任务']['total']==1

for window,process,allowed in [(b'launcher',b'',True),(b'launcher',b'com.bilibili.fatego',False),
                               (b'unrelated',b'',False),(b'com.hypergryph.arknights/',b'',True)]:
    with patch('recovery.Path.exists',return_value=False),patch('recovery.adb') as adb, \
            patch('recovery.selected',return_value=True),patch('recovery._special',return_value=True):
        adb.side_effect=[b'mCurrentFocus='+window,process,b'',b'']
        assert recovery.recover_app(threading.Event(),lambda *_:None)==allowed
        assert any('start' in call.args for call in adb.call_args_list)==allowed
print('Session, handoff, 15+5 limits, app recovery and final boundary OK')
