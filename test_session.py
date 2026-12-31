"""Offline lifecycle, retry limits, end boundary and app recovery tests."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from unittest.mock import patch

import party_ai as party
import recovery
from session_state import Session, FINAL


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

for window,process,allowed in [(b'launcher',b'',True),(b'launcher',b'com.bilibili.fatego',False),
                               (b'unrelated',b'',False),(b'com.hypergryph.arknights/',b'',True)]:
    with patch('recovery.Path.exists',return_value=False),patch('recovery.adb') as adb:
        adb.side_effect=[b'mCurrentFocus='+window,process,b'',b'']
        assert recovery.recover_app(threading.Event(),lambda *_:None)==allowed
        assert any('start' in call.args for call in adb.call_args_list)==allowed
print('Session, handoff, 15+5 limits, app recovery and final boundary OK')
