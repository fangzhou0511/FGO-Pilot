"""Regression tests using an in-memory party, temp files and a loopback HTTP fixture."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import numpy as np
import auto_grind as g
import farm
import fruit
import operations
import server
from session_state import Session
import settings


class PublicTests(unittest.TestCase):
    def test_overflow(self):
        import overflow
        self.assertEqual(settings.validate({})['overflow'],'stop')
        for bad in [dict(overflow='all'),dict(burn_count=True),dict(burn_count=11)]:
            with self.assertRaises(ValueError):settings.validate(bad)
        self.assertFalse(overflow.full([('概念礼装数已超上限',385,100)]))
        rows=[('从者数已超上限。',380,100),('变还',205,285),('强化',383,285),('灵基保管室',560,285)]
        self.assertTrue(overflow.full(rows))
        stop=unittest.mock.Mock()
        stop.wait.return_value=False
        rng=np.random.default_rng(45)
        card=rng.integers(0,255,(90,80,3),dtype=np.uint8)
        modal=rng.integers(0,255,(110,400,3),dtype=np.uint8)
        blank=np.zeros((432,768,3),np.uint8)
        grid=blank.copy()
        grid[110:200,50:130]=card
        confirm=blank.copy()
        confirm[90:200,180:580]=modal
        title=[('灵基变还',660,20)]
        scenes=[(rows,blank),(title+[('已选中:0/100',270,78)],grid),
                (title+[('已选中:1/100',270,78),('决定',690,402)],blank),
                ([('是否变还',385,215),('取消',260,350),('决定',500,350)],confirm),
                ([('变还完成',380,80),('关闭',380,350)],blank),
                (title+[('返回',55,20)],blank)]
        def run(mode):
            actions=[]
            with patch.object(overflow,'load_refs',return_value=[card,modal]):
                reason=overflow.handle(settings.validate(dict(overflow=mode,burn_count=1)),Path('.'),
                    lambda:scenes[len(actions)],lambda a:a[1],lambda a:a[0],
                    lambda act:actions.append(act) or True,stop,lambda *args:None)
            return len(actions),reason
        self.assertEqual(run('stop')[0],0)
        self.assertEqual(run('review')[0],1)
        self.assertEqual(run('auto'),(6,''))
        scenes[3][0].append(('圣晶石',80,80))
        self.assertEqual(run('auto')[0],3)
        scenes[3][0].pop()
        confirm[120:136,230:246]=0
        self.assertEqual(run('auto')[0],3)
        scenes[3]=(scenes[3][0],blank)
        self.assertEqual(run('auto')[0],3)
        scenes[1]=(title+[('已选中:1/100',270,78)],grid)
        self.assertEqual(run('auto')[0],1)

    def test_live_ocr_keeps_background_budget_and_override(self):
        for available,workers in ((None,2),(2,2),(4,2),(8,3),(12,4),(16,6),(20,8),(64,8)):
            with patch.object(g.os,'cpu_count',return_value=available), \
                 patch.dict(g.os.environ,PILOT_OCR_THREADS=''):
                self.assertEqual(g.ocr_threads(),workers)
        with patch.object(g.os,'cpu_count',return_value=20):
            for override,workers in (('2',2),('1',1),(' 4 ',4),('-1',8),('9',8),('foo',8)):
                with patch.dict(g.os.environ,PILOT_OCR_THREADS=override):
                    self.assertEqual(g.ocr_threads(),workers)

    def test_game_takeover_ignores_desktop_and_keeps_stop(self):
        from unittest.mock import Mock
        event=Mock()
        event.is_set.return_value=False
        event.wait.side_effect=[False,False,True]
        with patch.multiple(g,stop=event,stop_note=''), patch.object(g,'corner_active') as corner, \
             patch.object(g, 'Path') as root, patch.object(g,'info'), patch.object(settings,'LOCAL'):
            root.return_value.exists.side_effect=[False,True]
            g.watch(None)
            corner.assert_not_called()
            event.set.assert_called_once()
            self.assertEqual(g.stop_note,'STOP 文件')

    def test_game_touch_scope(self):
        import manual_control as control
        from unittest.mock import Mock
        desc=('add device 1: /dev/input/event1\nPower button\n'
              'add device 2: /dev/input/event4\nABS_MT_POSITION_X\n'
              'ABS_MT_POSITION_Y\nABS_MT_TRACKING_ID\n')
        self.assertEqual(control.touchscreen(desc),'/dev/input/event4')
        self.assertIsNone(control.touchscreen(desc.replace('ABS_MT_POSITION_X','X')))
        self.assertIsNone(control.touchscreen(desc+desc))
        with self.assertRaises(ValueError):
            control.touch_command('/dev/input/event4; exit')
        for focused,away,expected in [(True,False,'FGO 画面手动操作'),
                                      (False,True,'已切出 FGO'), (False,False,None)]:
            stopped=[]
            guard=control.GameTouch(stopped.append)
            proc=guard.process=Mock()
            proc.poll.return_value=None
            proc.stdout=[b'READY\n',b'TOUCH\n']
            def check():
                self.assertFalse(guard.permits_input())
                return focused
            with patch.object(control,'focus',side_effect=check), \
                 patch.object(control,'switched_away',return_value=away):
                guard._listen(proc)
            self.assertEqual(stopped,[expected] if expected else [])
            self.assertFalse(guard.permits_input())
            self.assertFalse(guard.arm())
            with patch.multiple(g,game_touch=guard,focus=lambda:True),patch.object(g,'adb') as adb:
                self.assertFalse(g.tap(('攻击',680,360)))
                adb.assert_not_called()

    def test_game_switch_distinct_from_overlay_or_crash(self):
        import manual_control as control
        game=b'topResumedActivity=ActivityRecord{u0 com.bilibili.fatego/.Unity}'
        home=b'topResumedActivity=ActivityRecord{u0 launcher/.Home}'
        for report,stop in [(game+b'\nFGO_ALIVE',False),(home,False),
                            (b'FGO_ALIVE',False),(home+b'\nFGO_ALIVE',True)]:
            with patch.object(control,'adb',return_value=report):
                self.assertEqual(control.switched_away(),stop)

    def test_stop_sources_and_corner_hold(self):
        from unittest.mock import Mock
        def replay(hold, samples, file=False):
            event=Mock()
            event.is_set.return_value=False
            event.wait.side_effect=[False]*len(samples)+[True]
            pending=threading.Event()
            with patch.multiple(g,stop=event,corner_pending=pending,stop_note=''), \
                 patch.object(g,'corner_active',side_effect=[v for t,v in samples]), \
                 patch.object(g.time,'monotonic',side_effect=[t for t,v in samples]), \
                 patch.object(g, 'Path') as root, patch.object(g,'info'), patch.object(settings,'LOCAL'):
                root.return_value.exists.side_effect=file if isinstance(file,list) else None
                root.return_value.exists.return_value=file
                g.watch(hold)
                return event.set.call_count,g.stop_note,pending.is_set()
        self.assertEqual(replay(0,[(2,True)])[:2],(1,'鼠标左上角'))
        self.assertEqual(replay(1,[(2,True),(2.99,True),(3,False),(3.1,True),(4,False)]),
                         (0,'',False))
        self.assertEqual(replay(1,[(2,True),(2.99,True),(3,True)])[:2],(1,'鼠标左上角停留1秒'))
        self.assertEqual(replay(1,[(2,True),(2.05,True)],[False,True])[:2],(1,'STOP 文件'))

    def test_stop_note_is_not_a_handoff(self):
        with tempfile.TemporaryDirectory() as root:
            s=Session(root)
            s.begin()
            s.finish(stop_note='鼠标左上角停留1秒')
            line=(Path(root)/'events.jsonl').read_text('utf8').splitlines()[-1]
            self.assertEqual(json.loads(line)['note'],'鼠标左上角停留1秒')
            self.assertEqual((s.status,s.reason),('已停止',''))
            self.assertFalse(s.state['losses'])

    def test_mouse_hold_blocks_new_taps(self):
        from unittest.mock import Mock
        pending=threading.Event()
        pending.set()
        event=Mock()
        event.is_set.return_value=False
        with patch.multiple(g,corner_pending=pending,stop=event,focus=lambda:True), \
             patch.object(g,'adb') as adb, patch.object(g.Path,'exists',return_value=False):
            event.wait.return_value=True
            self.assertFalse(g.tap(('攻击',680,360)))
            adb.assert_not_called()
            event.wait.side_effect=lambda _:pending.clear()
            with patch.object(g,'scale',2.5,create=True):
                self.assertTrue(g.tap(('攻击',680,360)))
            adb.assert_called_once()

    def test_phase_refresh_is_scoped_and_atomic(self):
        import build_spots as build
        import io
        war={'id':107,'spots':[{'id':10,'name':'A','quests':[
             {'id':123,'type':'main','warId':107,'phases':[1,2,3]}]},
             {'id':11,'name':'B'}]}
        def fetch(url,timeout):
            if url.endswith('war/107'):
                return io.StringIO(json.dumps(war))
            phase=int(url.split('/')[-1])
            self.assertIn(phase,(2,3))
            raw={'mstQuest':{'id':123,'spotId':10},
                 'mstQuestPhase':{'questId':123,'phase':phase},
                 'mstQuestPhaseDetail':{'questId':123,'phase':phase,
                                        'spotId':override if phase==2 else 0}}
            return io.StringIO(json.dumps(raw))
        with tempfile.TemporaryDirectory() as root, patch.object(build,'ROOT',Path(root)), \
             patch.object(build,'urlopen',side_effect=fetch):
            out=Path(root)/'phase_spots.json'
            out.write_text('{"789-2":"C","123-3":"old"}',encoding='utf8')
            override=11
            build.build_phase_spots(107)
            self.assertEqual(json.loads(out.read_text('utf8')),{'123-2':'B','789-2':'C'})
            saved=out.read_bytes()
            override=999
            with self.assertRaises(KeyError):
                build.build_phase_spots(107)
            self.assertEqual(out.read_bytes(),saved)

    def test_relocated_quest_phase(self):
        p=g.party_ai
        q=dict(title='天命泥板',war=107,section=7,phases=[1,2,3,4],spot='神塔')
        boss=dict(q,phase=3,total=4,waves=3,end=[['B','assassin',240000]])
        aliases={'1000707-3':'库撒','1000707-4':'库撒'}
        rows=[('第七特异点',631,34),('天命泥板',552,87),('第7节',416,134),('库撒',207,292)]
        with patch.multiple(p,QUESTS={'1000707':q},BOSSES={'1000707-3':boss},
                            mode='aoe',enemy='',quest_key='',scene_key='',waves=0), \
             patch.object(p,'PHASE_SPOTS',aliases,create=True), \
             patch.object(p,'_progress',return_value=3) as phase:
            self.assertEqual(p._lookup('天命泥板',107,7,3,'库撒'),'1000707-3')
            self.assertFalse(p._lookup('天命泥板',107,7,3,'北壁'))
            self.assertFalse(p._candidates('天命泥板',107,7,1,'库撒'))
            p.plan(rows,None,(418,77))
            self.assertEqual((p.quest_key,p.mode,p.enemy),('1000707-3','single','assassin'))
            phase.return_value=4
            p.plan(rows,None,(418,77))
            self.assertEqual((p.scene_key,p.quest_key),('1000707-4',''))
            phase.return_value=1
            p.plan(rows,None,(418,77))
            self.assertFalse(p.scene_key)

    def test_russia_choice_notice_is_not_a_formation_or_an_empty_map(self):
        im=np.zeros((432,768,3),np.uint8)
        rows=[('永久冻土帝国阿纳斯塔西娅',603,16),('关闭',66,26),('LostbeltNo.1A.D.1570?',660,41),
              ('本关卡的战斗内容会随着',384,176),('对话时的剧情选择而发生变化。',378,200),
              ('取消',264,338),('开始',504,339),('菜单',712,392)]
        for key in ('3000110-1','3000118-2'):
            with patch.object(g.party_ai,'quest_key',key):
                n=g.Navigation()
                n.sent(('主线任务',503,102),0,im,key)
                action=[('剧情前开始',504,339)]
                self.assertEqual(g.decide(rows,im,3),action)
                self.assertEqual(n.observe(rows,action,3,im,key),(action,''))
                self.assertFalse(n.label)
                for i in (0,1,3,4,5,6):
                    self.assertEqual(g.decide(rows[:i]+rows[i+1:],im,3),[])
                for extra in [('取消',260,339),('开始',711,394),('使用圣晶石',470,236),
                              ('消耗',726,85),('确认',525,335),('未知提示',395,275)]:
                    self.assertEqual(g.decide(rows+[extra],im,3),[])
                self.assertEqual(g.decide(rows[:6]+[('开始',264,338)],im,3),[])
        for key in ('','3000109-1','3000119-2','1000714-1'):
            with patch.object(g.party_ai,'quest_key',key):
                self.assertEqual(g.decide(rows,im,3),[])

    def test_atlantis_before_battle(self):
        im=np.zeros((432,768,3),np.uint8)
        rows=[('神代巨神海洋亚特兰蒂斯',617,18),('关闭',66,26),
              ('该关卡的队伍编制',383,154),('将在战斗开始前进行。',377,176),
              ('是否现在开始挑战关卡？',380,222),('取消',264,339),('开始',504,339)]
        self.assertEqual(g.decide(rows,im,3),[('剧情前开始',504,339)])
        for i in range(len(rows)):
            self.assertFalse(g.decide(rows[:i]+rows[i+1:],im,3))
        for extra in [('圣晶石',715,95),('开始',710,380),('未知',374,276)]:
            self.assertFalse(g.decide(rows+[extra],im,3))

    def test_atlantis_turn_limit(self):
        im=np.zeros((432,768,3),np.uint8)
        rows=[('神代巨神海洋亚特兰蒂斯',617,18),('关闭',66,26),
              ('该关卡如果无法在规定回合数内',384,142),('满足通关条件即视为败北。',378,165),
              ('此外，队伍编制将在战斗开始前进行。',378,188),('是否现在开始挑战关卡？',380,233),
              ('取消',264,339),('开始',504,339)]
        self.assertEqual(g.decide(rows,im,3),[('剧情前开始',504,339)])
        for i in range(len(rows)):
            self.assertFalse(g.decide(rows[:i]+rows[i+1:],im,3))
        for extra in [('圣晶石',715,95),('开始',710,380),('未知',374,276)]:
            self.assertFalse(g.decide(rows+[extra],im,3))

    def test_russia_formation_after_choice(self):
        im=np.zeros((432,768,3),np.uint8)
        rows=[('永久冻土帝国阿纳斯塔西娅',602,16),('关闭',66,26),
              ('本关卡的战斗内容会随着',384,142),('对话时的剧情选择而发生变化',375,165),
              ('此外，队伍编制会在战斗前进行。',378,188),('是否开始关卡？',379,232),
              ('取消',264,339),('开始',504,338)]
        with patch.object(g.party_ai,'quest_key','3000118-2'):
            self.assertEqual(g.decide(rows,im,3),[('剧情前开始',504,338)])
            for i in range(len(rows)):
                self.assertEqual(g.decide(rows[:i]+rows[i+1:],im,3),[])
            for extra in [('是否恢复',712,102),('消耗',719,70),('未知',316,272),('开始',625,399)]:
                self.assertEqual(g.decide(rows+[extra],im,3),[])
            self.assertEqual(g.decide(rows[:5]+[('是否开始关卡？',365,270)]+rows[6:],im,3),[])
        for key in ('','3000110-1','3000119-2'):
            with patch.object(g.party_ai,'quest_key',key):
                self.assertEqual(g.decide(rows,im,3),[])

    def test_story_only_prompt(self):
        im=np.zeros((432,768,3),np.uint8)
        rows=[('关闭',66,26),('第七特异点',622,40),('无战斗',702,83),
              ('该任务没有战斗',384,190),('是否开始任务？',380,295),
              ('取消',268,339),('任务开始',503,339)]
        action=[('剧情前开始',503,339)]
        nav=g.Navigation()
        nav.sent(('主线任务',503,100),0,im,'')
        self.assertEqual(g.decide(rows,im,3),action)
        self.assertEqual(nav.observe(rows,action,3,im,''),(action,''))
        self.assertFalse(nav.label)
        for i in (0,3,4,5,6):
            self.assertEqual(g.decide(rows[:i]+rows[i+1:],im,0),[])
        for extra in [('使用圣晶石',395,230),('取消',230,350),('任务开始',500,330),
                      ('消耗道具',712,85),('其他提示',320,212),('确认',340,356)]:
            self.assertEqual(g.decide(rows+[extra],im,0),[])
        self.assertEqual(g.decide(rows[:-1]+[('任务开始',260,337)],im,0),[])

    def test_terminal_to_prologue(self):
        im=np.zeros((432,768,3),np.uint8)
        nav=g.Navigation()
        nav.sent(('进入主线章节',535,136),0,im,'')
        skip=[('剧情跳过',714,24)]
        story=[('跳过',714,24),('自动',735,380)]
        for rows in ([],story+[('终端',735,18)],story+[('确定',380,221)]):
            self.assertEqual(nav.observe(rows,skip,10,im,''),([],''))
        self.assertEqual(nav.observe(story,skip,11,im,''),(skip,''))
        self.assertFalse(nav.label)

    def test_main_quest_retry_ignores_coordinate_jitter_and_empty_frames(self):
        nav=g.Navigation()
        panel=[('关闭',65,25),('第六特异点',626,40),('任务进行度',537,122)]
        im=np.full((432,768,3),130,np.uint8)
        key='1000631-2'
        taps=[]
        for i,y in enumerate((145,140,144,145,129,132,149,130,149,131,135,139)):
            t=3.6*i
            self.assertEqual(nav.observe([],[],t,im,key),([],''))
            # The old off-screen marker must be rejected on the first frame.
            self.assertEqual(nav.observe(panel,[('主线任务',758,y)],t,im,key),([],''))
            acts,why=nav.observe(panel,[('主线任务',503,y)],t,im,key)
            self.assertFalse(why)
            if acts:
                taps.append(i)
                nav.sent(acts[0],t,im,key)
        self.assertEqual(taps,[0,2])
        self.assertIn('导航未确认',nav.observe([],[],53,im,key)[1])
        action=[('筛选克制职阶',163,77)]
        self.assertEqual(nav.observe([('助战选择',693,23)],action,54,im,key),(action,''))
        self.assertFalse(nav.label)

    def test_main_map_requires_layer_change_and_same_retry_target(self):
        nav=g.Navigation()
        im=np.full((432,768,3),145,np.uint8)
        world=[('管理室',66,25),('菜单',710,389),('第六特异点',626,40)]
        panel=[('关闭',65,25),('第六特异点',626,40),('任务进行度',537,122)]
        empty=panel+[('没有相关任务。',535,225)]
        target=[('主线地图',466,197)]
        quest=[('主线任务',503,100)]
        close=[('关闭空任务面板',65,25)]
        nav.sent(close[0],0,im,'')
        for rows in (empty,world+empty,panel,world+[('确定',477,242)],world[:1]):
            self.assertEqual(nav.observe(rows,target,3,im,''),([],''))
            self.assertEqual(nav.label,close[0][0])
        self.assertEqual(nav.observe(world,target,5,im,''),(target,''))
        nav.sent(target[0],5,im,'')
        self.assertEqual(nav.observe(empty,close,9,im,''),(close,''))
        nav.sent(target[0],12,im,'')
        self.assertEqual(nav.observe(panel,quest,16,im,'q'),(quest,''))
        nav.sent(quest[0],16,im,'q')
        for rows,frame,key in ((panel,im,'other'),(panel,im//2,'q'),(empty,im,'q'),
                               (panel+[('取消',199,333)],im,'q')):
            self.assertEqual(nav.observe(rows,quest,26,frame,key),([],''))
        for label in ('剧情前开始','补体力赤铜果实','剧情跳过'):
            action=[(label,450,290)]
            self.assertEqual(nav.observe([],action,27,im,'q'),(action,''))
            self.assertFalse(nav.label)
            nav.sent(quest[0],28,im,'q')

    def test_final_chapter_split_ocr(self):
        for title in (('第七异闻带',),('Ｌｏｓｔｂｅｌｔ','Ｎｏ．７'),('LoSTbelt No. 7',),
                      ('黄金树海','纪行'),('第７','异闻带'),('非灵长类生存圈',)):
            self.assertIn('之后的章节',g.danger_reason([(s,650,25) for s in title]))
        for label in ('第七特异点','第六异闻带','Lostbelt No.6','第七节'):
            self.assertEqual(g.danger_reason([(label,621,26)]),'')

    def test_interlude_notice_center_and_old_layout(self):
        im=np.ones((432,768,3),np.uint8)
        notice=[('幕间物语',384,101),('已开放！',379,297)]
        full=notice+[('关闭',384,338)]
        self.assertEqual(g.decide(full,im,0),[('关闭幕间开放提示',384,338)])
        titled=full+[('斯卡哈的',384,125),('「邀请前往影之国的存在」',385,149)]
        self.assertEqual(g.decide(titled,im,0),[('关闭幕间开放提示',384,338)])
        self.assertEqual(g.decide(full+[('「邀请前往影之国的存在]',385,149)],im,0),
                         [('关闭幕间开放提示',384,338)])
        for line in [('前往',551,338),('前往任务',384,149),('「立即前往」',384,338),
                     ('「是否前往」',384,149),('消耗',324,258)]:
            self.assertEqual(g.decide(titled+[line],im,0),[])
        self.assertEqual(g.decide(notice+[('关闭',251,338)],im,0),[('关闭资料提示',251,338)])
        for scene in (notice,full[1:],full+[('前往',551,338)],
                      full+[('购买',221,338)],notice+[('关闭',654,338)],
                      full+[('关闭',251,338)],full+[('消耗圣晶石',326,273)]):
            self.assertEqual(g.decide(scene,im,0),[])

    def test_singularity_announcement(self):
        import cv2 as cv
        im=np.full((432,768,3),220,np.uint8)
        rows=[('第七特异点',386,50),('绝对魔兽战线巴比伦尼亚开放！',388,84),
              ('攻略特异点可获得',578,326),('圣杯×1圣晶石×30',634,348)]
        self.assertFalse(g.decide(rows,im,0))
        for a,b in ((740,754),(754,740)):
            cv.line(im,(a,13),(b,27),(20,20,20),2,cv.LINE_AA)
        self.assertEqual(g.decide(rows,im,0),[('关闭特异点开放说明',747,20)])
        self.assertFalse(g.decide(rows,im//2,0))
        self.assertFalse(g.decide(rows[:2],im,0))
        self.assertFalse(g.decide(rows+[('确认',510,338)],im,0))
        self.assertFalse(g.decide(rows+[('是否消耗',384,196)],im,0))

    def test_chapter_delivery_receipt(self):
        im=np.ones((432,768,3),np.uint8)
        notice=[('终端',734,18),('通知',66,25),('可以兑换「主线物语虚数大海战',382,136),
                ('上浮吧鹦鹉螺号」的关卡开放权了。',379,155),('※可免费兑换！',379,194),
                ('只要完成兑换，就能游玩',385,233),('关闭',384,339)]
        self.assertEqual(g.decide(notice,im,1),[('关闭主线物语开放说明',384,339)])
        for word in ('关闭','兑换','使用圣晶石','决定'):
            self.assertFalse(g.decide(notice+[(word,510,338)],im,1))
        info=[('终端',734,19),('免费条件达成',384,74),('达成免费条件之后，',377,245),
              ('免费兑换。',380,281),('关闭',384,338)]
        self.assertEqual(g.decide(info,im,1),[('关闭免费条件说明',384,338)])
        for button in ('兑换','立即兑换','确定','前往'):
            self.assertFalse(g.decide(info+[(button,536,338)],im,1))
        rows=[('终端',734,19),('章节通关奖励',384,81),
              ('贝德维尔已发送至礼物盒',385,213),('关闭',384,339)]
        self.assertEqual(g.decide(rows,im,1),[('关闭章节奖励提示',384,339)])
        for i in range(len(rows)):
            self.assertFalse(g.decide(rows[:i]+rows[i+1:],im,1))
        for button in ('前往','领取','确认','取消','关闭','是否消耗圣晶石'):
            self.assertFalse(g.decide(rows+[(button,510,339)],im,1))

    def test_recheck_previous_ios_after_invalid_support(self):
        from recovery import ResumeIOS
        error=[('该支援角色不存在。',378,205),('退出',384,339),('加载中.',582,415)]
        title=[('清除缓存',70,348),('区服选择',697,348),('点击屏幕',386,325)]
        menu=[('区服选择',385,80),('ios',384,176),('哔哩安卓',384,246),
              ('享游安卓',384,315),('上次选择',437,160)]
        s=ResumeIOS(True)
        self.assertTrue(ResumeIOS(False).decide(error,'出战')[1])
        for rows in (error[1:],error[:-1],error+[('是否付费',321,200)],error+[('取消',201,339)]):
            self.assertFalse(s.decide(rows,'出战')[0])
        self.assertFalse(s.decide(error,'战斗')[0])
        self.assertIsNone(s.decide(title,'出战')[0])
        for _ in range(2):
            for rows,label in ((error,'退出失效助战'),([('请点击游戏界面',385,404)],'继续加载标题'),
                               (title,'查看上次区服'),(menu,'确认上次iOS'),(title,'进入已核对区服')):
                previous=s.phase
                if rows==menu:
                    for bad in (menu[:-1],menu[:-1]+[('上次选择',437,230)],menu+[('密码',300,221)]):
                        self.assertTrue(s.decide(bad,'助战失效')[1])
                actions,reason=s.decide(rows,'出战' if rows==error else '助战失效')
                self.assertFalse(reason)
                self.assertEqual(actions[0][0],label)
                self.assertEqual(s.phase,previous)
                s.sent(label)
                if rows==error:self.assertEqual(s.decide(rows,'助战失效'),([],''))
            self.assertEqual(s.decide([('终端',730,18)],'助战失效'),(None,''))
        self.assertTrue(s.decide(error,'出战')[1])
        s.sent('攻击')
        self.assertTrue(s.decide(error,'出战')[0])
        with tempfile.TemporaryDirectory() as folder:
            tracker=Session(folder)
            tracker.state.update(key='1000626-4',activity='出战',attempt=1)
            tracker.sent('退出失效助战',g.party_ai)
            tracker.sent('下一步',g.party_ai)
            tracker.defeat()
            self.assertEqual(tracker.state['settlements'],0)
            self.assertFalse(tracker.state['losses'])

    def test_arts_top_up_after_substitutions(self):
        t=g.tactics
        a=np.zeros((432,768,3),np.uint8)
        values=dict(zip(t.XS,[2.,2.,3.,3.,3.8]))
        owners=dict(zip(t.XS,[0,1,0,2,2]))
        crits=dict.fromkeys(t.XS,100)
        colors=dict(zip(t.XS,'BBRGB'))
        original=(384,537,691)
        def play(hand=original):
            return t.charge_chain(a,hand,values,owners,crits,colors)
        self.assertEqual(play(),original)
        for x,n in zip((94,286,478),(58,78,74)):
            a[408,x:x+n,2]=134
        self.assertEqual(play(),(77,231,691))
        for hazard in ((True,False),(False,True)):
            with patch.object(t,'enemy_gauges',return_value=hazard):
                self.assertEqual(play(),original)
        crits[691]=30
        self.assertEqual(play(),original)
        crits[691]=100
        owners[691]=0
        self.assertEqual(play(),original)

    def test_relief_saber_waits_for_charge(self):
        rng=np.random.default_rng(43)
        ref=rng.integers(0,256,(432,768,3),dtype=np.uint8)
        other=rng.integers(0,256,ref.shape,dtype=np.uint8)
        with patch.multiple(g,skill_times={},pending=None,front=other,stage=lambda a:3),patch.object(
                g.Path,'is_file',return_value=True),patch.object(
                    g.tactics,'pic',side_effect=lambda name: ref if name=='saber_relief' else other):
            def plan(ready):
                return g.replacement_skills(ref,[0,1,0],ready,False)
            self.assertEqual(plan([]),[('技能领袖气质',235,349)])
            self.assertEqual(plan([]),[('技能闪耀之路',341,349)])
            self.assertFalse(plan([]))
            self.assertEqual(plan([1]),[('技能龙之炉心',288,349)])
            self.assertFalse(plan([1]))

    def test_third_saber_uses_her_own_slot_after_substitution(self):
        rng=np.random.default_rng(194)
        front=rng.integers(0,256,(432,768,3),dtype=np.uint8)
        other=rng.integers(0,256,front.shape,dtype=np.uint8)
        im=front.copy()
        im[253:290,455:501]=other[253:290,258:304]
        cooldown={x:g.time.monotonic() for x in (426,532)}
        with patch.multiple(g,front=front,skill_times=cooldown,pending=None,stage=lambda a:3), \
                patch.object(g.Path,'is_file',return_value=True), \
                patch.object(g.tactics,'pic',return_value=other):
            def plan(ready):
                return g.replacement_skills(im,[0,0,.7],ready,False)
            self.assertFalse(plan([]))
            icon=im[326:370,457:499]
            saved=icon.copy()
            icon[:]=saved//2
            self.assertFalse(plan([2]))
            icon[:]=saved
            self.assertEqual(plan([2]),[('技能龙之炉心',478,349)])
            self.assertFalse(plan([2]))

    def test_legacy_icon_cannot_spend_saber_buff_at_95_percent(self):
        rng=np.random.default_rng(95)
        ref=rng.integers(0,256,(432,768,3),dtype=np.uint8)
        other=rng.integers(0,256,ref.shape,dtype=np.uint8)
        ref[408,286:364,2]=200
        ref[408,364:370,2]=0
        used={x:g.time.monotonic() for x in (235,341,478,544,596,650)}
        icon=ref[331:365,271:305]
        with patch.multiple(g,skill_times=used,pending=None,master_plan=None,front=other,
                            skills=[('魔力放出',288,icon)],atk=ref[342:378,645:715],
                            target_title=other[:16,:30],skill_confirm=other[:16,:30],
                            stage=lambda a:3,lineup=lambda a:False,arts_team=lambda *args:[],
                            refresh_third=lambda a:None),patch.object(g.Path,'is_file',return_value=True),patch.object(
                                g.tactics,'pic',side_effect=lambda name: ref if name=='saber_relief' else other):
            with patch.object(g.tactics,'gauges',return_value=([.6,1,.26],[0,2],False,False)):
                self.assertFalse(g.buffs(ref))
                self.assertNotIn(288,used)
            with patch.object(g.tactics,'gauges',return_value=([.6,1,.26],[0,1,2],False,False)):
                self.assertEqual(g.buffs(ref),[('技能龙之炉心',288,349)])

    def test_miniature_cards_during_attack_are_not_a_hand(self):
        from logic import decide
        im=np.zeros((432,768,3),np.uint8)
        hud=[('暴击星',600,409)]
        mini=[('技击',x,371) for x in (644,683,720)]
        back=[('返回',720,410)]
        self.assertFalse(decide(hud+mini,im,0))
        self.assertFalse(decide(hud+mini+back,im,0))
        actual=[('技击',x,340) for x in (77,384,691)]
        self.assertFalse(decide(hud+actual,im,0))
        self.assertEqual(len(decide(hud+actual+back,im,0)),3)

    def test_replacement_uses_actual_living_slot(self):
        # The same portrait and icon can occupy different columns after a KO.
        rng=np.random.default_rng(7)
        ref=rng.integers(0,256,(432,768,3),dtype=np.uint8)
        other=rng.integers(0,256,ref.shape,dtype=np.uint8)
        blank=np.zeros_like(ref)
        for slot,x,button in ((0,92,45),(1,281,235),(2,478,426)):
            with patch.multiple(g,skill_times={},pending=None,front=other),patch.object(
                    g.Path,'is_file',return_value=True),patch.object(
                        g.tactics,'pic',side_effect=lambda name: ref if name=='scathach_relief' else other):
                im=blank.copy()
                im[332:364,button-16:button+16]=ref[332:364,219:251]
                self.assertFalse(g.replacement_skills(im,[1]*3,[],True))
                im[253:290,x-23:x+23]=ref[253:290,258:304]
                self.assertFalse(g.replacement_skills(im,[0]*3,[],True))
                self.assertFalse(g.replacement_skills(im,[1]*3,[],False))
                self.assertEqual(g.replacement_skills(im,[1]*3,[],True),
                                 [('技能斯卡哈闪避',button,349)])
                self.assertFalse(g.replacement_skills(im,[1]*3,[],True))

    def test_nested_skill_dialog_after_restart(self):
        acts=[('确认技能',510,254)]
        rows=[('技能使用',376,109),('取消',255,255),('决定',512,255)]
        cancel=[('取消未发起技能',255,255)]
        for previous in ('','取消遗留目标','取消技能目标不明确','技能指定第2位'):
            self.assertEqual(g.skill_dialog(acts,rows,previous,3),cancel)
        self.assertEqual(g.skill_dialog(acts,rows,'技能鉴识眼',3),acts)
        self.assertEqual(g.skill_dialog(acts,rows,'技能御主充能',3),acts)
        self.assertEqual(g.skill_dialog(acts,rows,'技能鉴识眼',20),cancel)
        self.assertFalse(g.skill_dialog(acts,rows,'确认技能',1))
        for i in range(len(rows)):
            self.assertFalse(g.skill_dialog(acts,rows[:i]+rows[i+1:],'',3))
        history=[]
        for label in ('取消遗留目标','取消未发起技能')*2:
            self.assertFalse(g.navigation_limit(history,label))
        self.assertTrue(g.navigation_limit(history,'取消遗留目标'))
        self.assertFalse(g.navigation_limit(history,'攻击'))
        self.assertFalse(history)

    def test_capture_retry_and_incompatible_device(self):
        frame=np.zeros((432,768,3),np.uint8)
        png=g.cv.imencode('.png',frame)[1].tobytes()
        raw=np.array([1920,1080,1],dtype='<u4').tobytes()+bytes(1920*1080*4)
        other=np.array([1280,720,1],dtype='<u4').tobytes()
        self.assertIsNone(g.decode_raw(other+raw[12:]))
        self.assertIsNone(g.decode_raw(raw[:-1]))
        for failure in (OSError('interrupted'),raw[:32]):
            with patch.multiple(g,raw_retry_at=0,scale=1),patch.object(
                    g.time,'monotonic',return_value=11) as clock,patch.object(
                    g,'adb',side_effect=[failure,png,png,raw]) as adb:
                self.assertEqual(g.capture().shape,(720,1280,3))
                self.assertEqual(g.scale,1)
                clock.return_value=100
                g.capture()
                self.assertEqual(adb.call_args.args[-1],'-p')
                clock.return_value=101
                self.assertEqual(g.capture().shape,(720,1280,3))
                self.assertEqual(g.scale,2.5)
                self.assertEqual(g.raw_retry_at,0)
        with patch.multiple(g,raw_retry_at=0,scale=1),patch.object(
                g,'adb',side_effect=[other,png,png]) as adb:
            g.capture()
            self.assertEqual(g.raw_retry_at,float('inf'))
            g.capture()
            self.assertEqual(adb.call_args.args[-1],'-p')

    def test_skill_region_and_full_screen_fallback(self):
        a=np.zeros((720,1280,3),np.uint8)
        def box(x,y):
            return [[x-125,y-130]]*4
        with patch.object(g,'ocr',create=True,return_value=([
                [box(625,180),'技能 使用',.99],[box(850,423),'决定',.85],
                [box(427,423),'取消',.3]],None)) as mock:
            self.assertEqual(g.read(a,(125,130,1160,480)),
                             [('技能使用',375,108),('决定',510,254)])
            self.assertEqual(mock.call_args.args[0].shape,(350,1035,3))
        rows=[('技能使用',375,108),('取消',255,254),('决定',511,254),('充能时间6',579,151)]
        with patch.object(g,'read',return_value=rows) as read:
            self.assertEqual(g.read_skill(a),rows)
            self.assertEqual(read.call_count,1)
        for i in range(len(rows)):
            partial=rows[:i]+rows[i+1:]
            with patch.object(g,'read',side_effect=[partial,rows]) as read:
                self.assertEqual(g.read_skill(a),rows)
                self.assertEqual(read.call_count,2)
                self.assertEqual(len(read.call_args.args),1)
            if i<3:
                self.assertFalse(g.skill_dialog([('确认技能',510,254)],partial,'技能充能',2))
        for warning in ('消耗圣晶石','是否付费','战败','使用令咒','删除账号','支付'):
            risky=rows+[(warning,384,190)]
            with patch.object(g,'read',side_effect=[risky]) as read:
                self.assertEqual(g.read_skill(a),risky)
                self.assertFalse(g.skill_dialog([('确认技能',510,254)],risky,'技能充能',2))

    def test_repeated_skill_reads_are_bound_to_label_and_original_panel(self):
        a=np.zeros((720,1280,3),np.uint8)
        rows=[('技能使用',375,108),('取消',255,254),('决定',511,254),('充能时间6',579,151),
              ('怪力A+等级10',327,150),('自身攻击力提升',300,190)]
        label='技能助战·怪力'
        cache={}
        with patch.object(g,'read',return_value=rows) as read:
            self.assertEqual(g.read_skill(a,label,cache),rows)
            a[:]=28  # translucent background
            a[:100]=238
            self.assertEqual(g.read_skill(a,label,cache),rows)
            self.assertEqual(read.call_count,1)
            a[300,600]=48  # small relative to frame two, large relative to the original
            self.assertEqual(g.read_skill(a,label,cache),rows)
            self.assertEqual(read.call_count,2)
            g.read_skill(a,'技能助战·动物会话',cache)
            self.assertEqual(read.call_count,3)
            self.assertEqual(list(cache),[label])
            for x,y in ((228,260),(320,244),(965,243),(383,294),(422,410),(905,410)):
                changed=a.copy()
                changed[y,x,0]=200
                self.assertFalse(g.same_skill_panel(g.skill_panel(a),g.skill_panel(changed)))
            self.assertIsNone(g.skill_panel(a[:600]))

    def test_risky_incomplete_or_fallback_prompts_are_never_reused(self):
        a=np.zeros((720,1280,3),np.uint8)
        rows=[('技能使用',375,108),('取消',255,254),('决定',511,254),('充能时间6',579,151),
              ('怪力A+等级10',327,150),('自身攻击力提升',300,190)]
        label='技能助战·怪力'
        cache={}
        for record in (rows+[('使用圣晶石',300,220)],rows[:-1],rows[:4]+rows[5:]):
            with patch.object(g,'read',return_value=record):
                self.assertEqual(g.read_skill(a,label,cache),record)
                self.assertFalse(cache)
        with patch.object(g,'read',side_effect=[rows[1:],rows]):
            g.read_skill(a,label,cache)
            self.assertFalse(cache)
        with patch.object(g,'read',return_value=rows):
            for i in range(28):
                g.read_skill(a,'技能测试'+str(i),cache)
            self.assertEqual(len(cache),24)
            self.assertNotIn('技能测试0',cache)
        a[216,412]=255
        warning=rows+[('支付',330,192)]
        with patch.object(g,'read',return_value=warning):
            observed=g.read_skill(a,'技能测试27',cache)
            self.assertEqual(observed,warning)
            self.assertFalse(g.skill_dialog([('确认技能',510,254)],observed,'技能测试27',2))

    def test_skill_recheck_and_deadlines(self):
        before=np.zeros((432,768,3),np.uint8)
        same=before.copy()
        same[50:72,30:80]=240
        self.assertFalse(g.skill_changed(before,same))
        for x,y in ((360,97),(130,153),(205,144),(250,250),(502,250)):
            different=before.copy()
            different[y:y+20,x:x+40]=240
            self.assertTrue(g.skill_changed(before,different))
        self.assertTrue(g.waiting_for_skill('技能御主充能',1))
        self.assertFalse(g.waiting_for_skill('技能御主充能',2))
        self.assertFalse(g.requested_skill('技能指定第2位',1))
        self.assertFalse(g.requested_skill('技能军师的指挥',12))
        self.assertTrue(g.waiting_for_skill('确认技能',4))
        self.assertFalse(g.waiting_for_skill('确认技能',5))
        self.assertFalse(g.waiting_for_skill('攻击',1))

    def test_wait_for_skill_np_animation(self):
        a=np.zeros((432,768,3),np.uint8)
        b=a.copy()
        a[408,478:483,2]=220
        b[408,478:542,2]=220
        self.assertTrue(g.np_changing(a,b))
        a=b.copy()
        a[408,542:544,2]=220
        self.assertFalse(g.np_changing(a,b))
        a[408,94:173,2]=220
        b[408,94:176,2]=220
        self.assertTrue(g.np_changing(a,b))

    def test_partial_prompt_blocks_attack_and_changed_prompt_loses_target(self):
        from portable_skills import SkillPlan
        plan=SkillPlan()
        plan.pending=object()
        im=np.zeros((432,768,3),np.uint8)
        with patch.multiple(g,pending=(2,1),master_plan=(596,2,1)),patch.object(
                g,'match',return_value=.99),patch.object(g,'buffs',return_value=[]),patch.object(
                g,'battle',return_value=[('攻击',680,360)]) as battle:
            self.assertEqual(g.local_actions(im,False,15),([],True))
            battle.assert_not_called()
            origin=g.revoke_prompt(plan)
            self.assertIsNone(plan.pending)
            self.assertIsNone(g.pending)
            self.assertIsNone(g.master_plan)
            rows=[('技能使用',375,108),('取消',255,254),('决定',511,254)]
            self.assertEqual(g.skill_dialog([('确认技能',510,254)],rows,origin,3),
                             [('取消未发起技能',255,254)])

    def test_waver_charge_after_both_attackers(self):
        im=np.zeros((432,768,3),np.uint8)
        now=g.time.monotonic()
        def decision(percent,wave=3,ready=(0,2),eye=True,master=True,finish=False):
            im[408,286:368,2]=0
            im[408,286:286+round(percent*.82),2]=212
            times={x:now for x in (45,97,150,288,341,426,478,532)}
            if not eye:times[235]=now
            if not master:times[596]=now
            with patch.multiple(g,skill_times=times,master_plan=None,pending=None,
                                identify_third=lambda a:'',active_role=lambda:'single',
                                tactical_wave=lambda a:wave,match=lambda a,b:1.),patch.object(
                                    g.party_ai,'own',False):
                result=g.combo(im,[1,1,1],ready,False,finish)
                target=g.pending[0] if g.pending else g.master_plan[1] if g.master_plan else None
                return (result[0][0],target) if result else None
        self.assertEqual(decision(94),('技能孔明单充',1))
        self.assertEqual(decision(94,eye=False),('展开御主技能',1))
        self.assertFalse(decision(94,wave=1))
        self.assertFalse(decision(94,finish=True))
        self.assertFalse(decision(94,eye=False,master=False))
        self.assertFalse(decision(75,eye=False))
        self.assertFalse(decision(65))
        self.assertFalse(decision(94,ready=(0,1,2)))
        im[408,478:552,2]=212
        self.assertEqual(decision(94,ready=(0,)),('展开御主技能',2))
        # Kintoki has 105% but his NP is being held for the boss. Eresh
        # should still be able to clear wave two at 98% plus one battery.
        im[408,94:174,2]=212
        self.assertEqual(decision(88,wave=2,ready=(2,)),('展开御主技能',0))
        self.assertEqual(decision(88,wave=2,ready=(2,),master=False),('技能孔明单充',0))
        self.assertIsNone(decision(88,wave=2,ready=(0,2)))

    def test_association_checks_charge_when_menu_opens(self):
        im=np.random.default_rng(596).integers(0,256,(432,768,3),dtype=np.uint8)
        now=g.time.monotonic()
        for hp,ready,allow in ((1,[0],False),(0,[],False),(1,[2],True)):
            with patch.multiple(g,skill_times={596:now},pending=None,charged=set(),ibuki_front=False,
                                master_plan=(596,0,now),refresh_third=lambda _:None,
                                target_title=im[:18,:18],skill_confirm=im[:18,:18],
                                atk=im[342:378,645:715]),patch.multiple(
                    g.tactics,pic=lambda _:im,gauges=lambda _:([hp,1,1],ready,False,False)):
                action=g.buffs(im)
                if allow:
                    self.assertEqual(action,[('技能御主充能',596,187)])
                    self.assertEqual(g.pending[0],0)
                else:
                    self.assertEqual(action,[('收起御主技能',716,185)])
                    self.assertIsNone(g.pending)
                    self.assertNotIn(596,g.skill_times)
                    self.assertIn('association_charge',g.skill_times)

    def test_partial_english_quest_badge(self):
        p=g.party_ai
        meta=dict(title='炎之村',war=106,section=12,phase=5,phases=[1,2,3,4,5],spot='东之村',
                  total=5,waves=1,end=[['A','archer',88033],['B','saber',61000]])
        rows=[('第六特异点',632,42),('第12节',418,134),('上次执行',476,69),
              ('炎之村',485,87),('Main',490,101),('QUes',546,102)]
        with patch.multiple(p,QUESTS={'1000619':meta},BOSSES={'1000619-5':meta},
                            mode='aoe',enemy='',quest_key='',scene_key='',waves=0),patch.object(
                                p,'_progress',return_value=5):
            p.plan(rows,None,(418,80))
            self.assertEqual((p.quest_key,p.mode,p.enemy),('1000619-5','aoe','archer'))
            p.plan(rows+[('故障',530,87)],None,(418,80))
            self.assertFalse(p.quest_key)

    def test_story_recommendation_uses_current_boss(self):
        r=server.Roster()
        r.add('a','A','single','saber',80,90,16)
        r.add('b','B','single','lancer',90,90,16)
        r.add('c','C','aoe','berserker',90,90,16)
        status=dict(activity='战斗',enemy='archer',key='1000619-4',mode='single')
        cfg=settings.validate({})
        self.assertEqual(r.suggest(cfg,status)['team'][0]['id'],'a')
        self.assertEqual(r.suggest(dict(cfg,enemy='archer',target='single'),status)['team'][0]['id'],'b')
        self.assertEqual(r.suggest(dict(cfg,mode='farm'),status)['team'][0]['id'],'c')
        self.assertEqual(r.suggest(cfg,dict(status,activity='结算'))['team'][0]['id'],'c')

    def test_skill_rollback_when_no_tap_was_sent(self):
        from portable_skills import SkillPlan
        with patch.multiple(g,master_plan=(596,2,10),pending=None,skill_times={596:10}):
            plan=SkillPlan()
            snapshot=g.skill_snapshot(plan)
            g.master_plan=None
            g.pending=(2,12)
            g.skill_times[235]=12
            plan.used[(1,'waver',3)]=12
            previous=g.restore_skills(snapshot)
            self.assertEqual(g.master_plan,(596,2,10))
            self.assertIsNone(g.pending)
            self.assertEqual(g.skill_times,{596:10})
            self.assertFalse(previous.used)

    def test_support_reversal_and_stale_page(self):
        p=g.party_ai
        self.assertFalse(p.ready_list([('助战选择',683,22),('列表更新',555,80)]))
        rows=[('等级100/100',84,222),('从者阿尔托莉雅·潘德拉贡宝具誓约胜利之剑等级3A',310,272)]
        self.assertTrue(p.ready_list(rows))
        with patch.multiple(p,quest_key='1000619-4',mode='single',enemy='archer',tries=2,
                            preferences={},borrowed_name='',borrowed_role='',own=False), patch.object(
                                p,'_identify',side_effect=lambda d:('single' if '冲田' in d else 'aoe','saber')):
            before=p.support_state()
            self.assertEqual(p.choose(rows,None),[('高等级助战',335,252)])
            p.restore_support(before)
            self.assertEqual(p.tries,2)
            self.assertEqual(p.borrowed_name,'')
            single=[('90/90',80,118),('从者冲田总司宝具无明三段突等级1',272,164)]
            self.assertEqual(p.choose(rows+single,None),[('高等级助战',335,148)])
            p.restore_support(before)
            p.preferences={'support':'single'}
            self.assertEqual(p.choose(rows,None)[0][0],'翻页找输出')

    def test_camelot_borrow_and_roster_agree(self):
        p=g.party_ai
        for key,enemy,cls,x,mode in (
                ('1000622-1','saber','avenger',380,'single'),
                ('1000623-4','rider','assassin',298,'single'),
                ('1000624-1','saber','avenger',380,'single'),
                ('1000626-2','demonGodPillar','rider',217,'single'),
                ('1000626-3','demonGodPillar','rider',217,'single'),
                ('1000626-4','rider','alterEgo',380,'aoe'),
                ('1000627-1','assassin','caster',257,'aoe'),
                ('1000630-1','saber','archer',136,'single'),
                ('1000630-2','archer','saber',95,'single'),
                ('1000631-2','saber','archer',136,'single'),
                ('1000631-3','lancer','saber',95,'single'),
                ('1000632-1','lancer','saber',95,'single')):
            with self.subTest(key=key),patch.multiple(
                    p,quest_key=key,enemy=enemy,mode=mode,preferences={},tries=0,
                    own=False,borrowed_name='',borrowed_role='',fixed_party=True),patch.object(
                        p,'_identify',side_effect=lambda d:(mode,'lancer' if '甲' in d else cls)):
                r=server.Roster()
                r.add('a','甲',mode,'lancer',100,100,16)
                r.add('b','乙',mode,cls,90,90,16)
                status=dict(activity='编队',enemy=enemy,key=key,mode=mode)
                self.assertEqual(r.suggest(settings.validate({}),status)['team'][0]['id'],'b')
                rows=[('100/100',80,130),('从者甲',240,177),('90/90',80,250),('从者乙',240,297)]
                self.assertEqual(p.choose(rows[:2],None)[0][1:],(x,77))
                p.tries=0
                self.assertEqual(p.choose(rows,None),[('高等级助战',335,280)])
                self.assertEqual((p.own,p.borrowed_name,p.borrowed_role),(False,'乙',mode))

    def test_camelot_duel_borrow_and_roster(self):
        p=g.party_ai
        self.assertEqual(p.duel_bonus('1000630-1','archer','support','超人俄里翁'),0)
        self.assertEqual(p.duel_bonus('1000630-1','archer','single','超人俄里翁'),0)
        self.assertEqual(p.duel_bonus('1000630-1','archer','support','俄里翁'),0)
        for key,enemy,cls,name,level in (
                ('1000630-1','saber','archer','俄里翁',90),
                ('1000630-2','archer','saber','狄俄斯库里',90),
                ('1000631-2','saber','archer','尤瑞艾莉',70),
                ('1000631-3','lancer','saber','齐格鲁德',90),
                ('1000632-1','lancer','saber','齐格鲁德',90)):
            with self.subTest(key=key),patch.multiple(
                    p,quest_key=key,enemy=enemy,mode='single',preferences={},tries=0,
                    own=False,borrowed_name='',borrowed_role='',fixed_party=True,
                    units=[('甲','一般宝具',cls,'single'),(name,'推荐宝具',cls,'single')]):
                rows=[('100/100',80,130),('从者甲',240,177),
                      (f'{level}/{level}',80,250),('从者'+name,240,297)]
                self.assertEqual(p.choose(rows,None),[('高等级助战',335,280)])
                r=server.Roster()
                r.add('a','甲','single',cls,100,100,16)
                r.add('b',name,'single',cls,level,level,7)
                status=dict(activity='编队',enemy=enemy,key=key,mode='single')
                self.assertEqual(r.suggest(settings.validate({}),status)['team'][0]['id'],'b')
                p.preferences={'support':'single'}
                self.assertEqual(p.choose(rows,None),[('高等级助战',335,160)])
                p.preferences={}
                p.quest_key='1000630-2' if key=='1000630-1' else '1000630-1'
                self.assertNotEqual(p.choose(rows[2:],None)[0][0],'高等级助战')

    def test_camelot_super_orion_is_a_critical_attacker_only_in_auto_duels(self):
        p=g.party_ai
        units=[('超人俄里翁','月女神的纯洁之爱','archer','support'),
               ('俄里翁','月女神的爱箭恋矢','archer','single'),
               ('尤瑞艾莉','女神的视线','archer','single'),
               ('金时','黄金冲击','berserker','single'),
               ('织田信胜','魔王回天','archer','support')]
        def row(name,np_name,y=130,level=90):
            return [(f'{level}/{level}',80,y),('从者'+name,238,y+47),
                    ('宝具'+np_name+'等级1',252,y+71)]
        def pick(rows,key='1000630-1',tries=0,**prefs):
            with patch.multiple(p,quest_key=key,enemy='saber',mode='single',units=units,
                                preferences=prefs,tries=tries,own=False,borrowed_name='',
                                borrowed_role='',fixed_party=True):
                action=p.choose(rows,None)
                return action[0][0],p.borrowed_name,p.borrowed_role,p.own
        orion=row('超人俄里翁','月女神的纯洁之爱')
        expected=('高等级助战','超人俄里翁','crit',False)
        for key in ('1000630-1','1000631-2'):
            self.assertEqual(pick(orion,key),expected)
            self.assertEqual(pick(orion+row('金时','黄金冲击',250,100),key,5),expected)
            normal=row('俄里翁','月女神的爱箭恋矢',250)
            self.assertEqual(pick(orion+normal,key),('高等级助战','俄里翁','single',False))
        self.assertEqual(pick(orion+row('尤瑞艾莉','女神的视线',250,70),'1000631-2')[1],'尤瑞艾莉')
        for rows in (row('','月女神的纯洁之爱'),orion[:2],row('超人俄里翁','月女神的爱箭恋矢'),
                     row('织田信胜','魔王回天'),row('超人俄里翁','月女神的纯洁之爱',level=70)):
            self.assertNotEqual(pick(rows)[0],'高等级助战')
        self.assertNotEqual(pick(orion,'1000629-2')[0],'高等级助战')
        for prefs in ({'support':'single'},{'support':'aoe'},{'support':'castoria'},
                      {'mode':'farm'},{'enemy':'saber','target':'single'}):
            self.assertNotEqual(pick(orion,**prefs)[0],'高等级助战')

    def test_support_diamond_layout(self):
        p=g.party_ai
        for compact,centers in ((True,[91,126,163,199,236,272,309,345,382]),
                                (False,[55,95,136,177,217,257,298,338,380])):
            im=np.zeros((432,768,3),np.uint8)
            for x in centers:
                for dy in range(-16,17):
                    edge=16-abs(dy)
                    im[77+dy,[x-edge,x+edge]]=190
            self.assertEqual(p.recommended_tab(im),compact)
            classes=[None,'saber','archer','lancer','rider','caster','assassin','berserker','alterEgo']
            with patch.object(p.Path,'is_file',return_value=False):
                self.assertEqual([p.tab_x(im,c) for c in classes],centers)
            with patch.multiple(p,quest_key='1000626-2',mode='single',tries=0,preferences={}):
                self.assertEqual(p.choose([],im)[0][1],centers[4])
            with patch.multiple(p,tries=0,preferences={'support':'aoe'}):
                self.assertEqual(p.choose([],im)[0][1],centers[7])
        self.assertFalse(p.recommended_tab(np.full_like(im,220)))

    def test_amon_and_ozymandias_routes(self):
        p=g.party_ai
        for key,mode,tabs in [('1000626-2','single',[217,298,257,338]),
                              ('1000626-3','single',[217,298,257,338]),
                              ('1000626-4','aoe',[380,217,338])]:
            with self.subTest(key=key),patch.multiple(
                    p,quest_key=key,mode=mode,preferences={},tries=0,own=False,
                    borrowed_name='',borrowed_role='',fixed_party=True):
                actions=[p.choose([],None)[0] for _ in range(len(tabs)*4)]
                self.assertEqual([x for _,x,y in actions if y==77],tabs)
                self.assertEqual(p.choose([],None),[])
                p.tries=4*len(tabs)
                self.assertEqual(p.choose([('客将从者',190,255)],None),[('剧情助战',324,285)])
                rows=[('100/100',80,130),('从者甲',240,177)]
                with patch.object(p,'_identify',return_value=(mode,'berserker')):
                    p.tries=0
                    self.assertEqual(p.choose(rows,None)[0][1],tabs[0])
                    p.tries=4*len(tabs)-4
                    self.assertEqual(p.choose(rows,None)[0][1],338)
                    self.assertEqual(p.choose(rows,None),[('高等级助战',335,160)])
                    p.preferences={'support':mode}
                    self.assertEqual(p.choose(rows,None),[('高等级助战',335,160)])

    def test_camelot_fallback_and_overrides(self):
        p=g.party_ai
        rows=[('100/100',80,130),('从者甲',240,177),('90/90',80,250),('从者乙',240,297)]
        with patch.multiple(p,quest_key='1000630-2',mode='single',enemy='archer',tries=4,
                            fixed_party=True,preferences={},own=False,borrowed_name='',borrowed_role=''),patch.object(
                                p,'_identify',side_effect=lambda d:('single','lancer' if '甲' in d else 'saber')):
            self.assertEqual(p.choose([],None),[('筛选狂阶',338,77)])
            p.tries=8
            self.assertEqual(p.choose([],None),[('筛选克制职阶',55,77)])
            p.tries=12
            self.assertEqual(p.choose([('客将从者',190,255)],None),[('剧情助战',324,285)])
            p.tries=0
            p.preferences={'enemy':'archer','target':'single'}
            self.assertEqual(p.choose(rows,None),[('高等级助战',335,160)])
            p.preferences={'support':'aoe'}
            self.assertEqual(p.choose(rows,None),[('筛选狂阶',338,77)])
            p.preferences={'support':'castoria'}
            with patch.object(p,'_identify',return_value=('support','caster')):
                self.assertEqual(p.choose([('90/90',80,130),('从者卡斯特',240,177)],None),
                                 [('高等级助战',335,160)])
                self.assertFalse(p.own)

    def test_profile(self):
        self.assertEqual(settings.validate({})['apples'],[])
        for cfg in (dict(runs=0),dict(party=16),dict(runs=True),dict(skill_cap=7),dict(np_cap=11),
                    dict(apples=['stone']),dict(deny=['id'],team=['id']),dict(auto_train=True),
                    dict(allow=['id'],train_ids=['other']),dict(buy=True)):
            with self.assertRaises(ValueError):
                settings.validate(cfg)
        with tempfile.TemporaryDirectory() as d, patch.object(settings,'LOCAL',Path(d)):
            self.assertTrue(settings.team_guard(settings.validate(dict(deny=['id']))))
            self.assertFalse(settings.team_guard(settings.validate({})))

    def test_privileged_prompts(self):
        for msg in ('确认购买','是否使用圣晶石回复体力','确认召唤','使用圣杯','是否续关','放弃续关'):
            self.assertTrue(g.danger_reason([(msg,10,10)]))
        self.assertFalse(g.danger_reason([('获得圣晶石',340,100)]))
        gate=fruit.AppleGate()
        rows=[('白银果实的消耗数：1个',315,95),('是否执行消耗白银果实来回复行动力',312,122)]
        label='确认苹果白银果实'
        with patch.object(fruit,'permitted',{'白银果实'}):
            self.assertFalse(gate.allows(label,rows,2))
            gate.sent('补体力白银果实',1)
            self.assertTrue(gate.allows(label,rows,2))
            self.assertFalse(gate.allows(label,rows+[('圣晶石',450,90)],2))
            gate.sent(label,2)
            self.assertFalse(gate.allows(label,rows,3))

    def test_loading_tips_are_not_results(self):
        im=np.zeros((432,768,3),np.uint8)
        tip=[('小贴士',385,117),('【特殊战利品】',384,188),
             ('当获得特殊战利品的时候',385,224),('加载中.',582,415)]
        for rows in (tip,tip[:-1],tip[1:]):
            self.assertTrue(g.loading_page(rows))
            self.assertFalse(g.decide(rows,im,65))
        self.assertFalse(g.loading_page([('小贴士',134,315),('获得的战利品',138,26)]))

    def test_revival_tip_is_a_no_input_state_not_a_loss(self):
        rows=[('小贴士',385,118),('【全灭状态的复活】',384,188),
              ('队伍全灭之后，使用“圣晶石”或者“令咒：灵基复原”',377,223),
              ('能够让队伍在生命值全满并且能量充能100%的状态下复活。',380,242),
              ('加载中.',582,414)]
        self.assertEqual(g.danger_reason(rows),'等待加载小贴士')
        self.assertTrue(g.skill_risk(rows))
        self.assertFalse(g.decide(rows,np.zeros((432,768,3),np.uint8),12))
        for scene in (rows[1:],rows[:-1],rows+[('决定',510,254)],rows+[('取消',256,254)],
                      rows+[('是否使用圣晶石续关',380,225)],rows+[('重新挑战',380,330)],
                      [('小贴士',325,44)]+rows[1:],rows[:-1]+[('加载中',65,220)]):
            self.assertEqual(g.danger_reason(scene),'战败')
        self.assertEqual(g.danger_reason([('使用圣晶石恢复',372,215)]),'圣晶石保护')

    def test_mark_repeat_and_restart(self):
        cfg=settings.validate(dict(mode='farm',quest='练习场',runs=2))
        rows=[('练习场',510,101),('AP20',430,145)]
        with tempfile.TemporaryDirectory() as d:
            f=farm.Farm(cfg,Path(d))
            self.assertTrue(f.reason())
            for wrong in (rows[:1],rows*2,[('别的练习场',510,101),rows[1]]):
                with self.assertRaises(ValueError):f.mark(wrong)
            f.mark(rows)
            for i in (1,2):
                self.assertFalse(f.allow('主线任务'))
                self.assertFalse(f.allow('开始任务'))
                self.assertFalse(f.choose(rows+[('是否继续挑战',420,215)]))
                self.assertEqual(f.choose(rows),[('指定关卡',510,113)])
                f.sent('指定关卡')
                self.assertTrue(f.allow('开始任务'))
                f.sent('开始任务')
                f=farm.Farm(cfg,Path(d))
                self.assertFalse(f.allow('开始任务'))
                self.assertFalse(f.allow('下一步'))
                f.observe([('战斗场次',492,14)],[],13)
                self.assertTrue(f.allow('下一步'))
                f.sent('下一步')
                f.sent('下一步')
                self.assertEqual(f.job['done'],i)
            self.assertFalse(f.choose(rows))
            self.assertTrue(f.reason())
            self.assertTrue(farm.Farm(dict(cfg,runs=3),Path(d)).reason())

    def test_russia_finale_routes_and_tree_resistance(self):
        p=g.party_ai
        units=[('坂田金时','黄金冲击','berserker','single'), ('奥斯曼狄斯','光辉之大复合神殿','rider','single'),
               ('迦摩','持爱却枯无恋也','assassin','single'), ('山中老人','死告天使','assassin','single'),
               ('光之高扬斯卡娅','灵裳重光','assassin','aoe'), ('雾都弃子','解体圣母','assassin','single')]
        def row(i,y=115):
            name,title,_,_=units[i]
            return [('100/100',88,y),('从者'+name,240,y+43),('宝具'+title+'等级2',233,y+69)]
        cases=[('3000124-1',21,1,'rider',380590,'survive'),('3000124-2',21,2,'rider',245005,'golem'),
               ('3000125-1',22,1,'rider',497751,'ivan'),('3000125-3',22,3,'caster',235273,'kadoc'),
               ('3000125-4',22,4,'rider',152189,'tree')]
        for key,section,phase,enemy,hp,tag in cases:
            q=dict(war=301,section=section,phase=phase,waves=1,end=[['首领',enemy,hp]])
            with self.subTest(key=key),patch.multiple(
                    p,quest_key=key,mode='single',waves=1,enemy=enemy,fixed_party=False,preferences={},
                    own=False,units=units,BOSSES={key:q},tries=0,borrowed_role='',borrowed_name='',borrowed_class=''):
                self.assertEqual(p.russia_finale(),tag)
                cls='rider' if tag=='kadoc' else 'assassin'
                self.assertEqual(p.choose(row(0),None)[0][:2],('筛选克制职阶',p.TABS[cls]))
                self.assertEqual(p.choose(row(4),None)[0][0],'翻页找输出')
                if tag=='tree':
                    self.assertEqual(p.choose(row(3),None)[0][0],'翻页找输出')
                    self.assertEqual(p.choose(row(5),None)[0][0],'高等级助战')
                    self.assertEqual(p.borrowed_name,'雾都弃子')
                    p.tries=4
                    self.assertEqual(p.choose(row(3),None)[0][0],'高等级助战')
                if tag=='kadoc':
                    self.assertEqual(p.choose(row(1),None)[0][0],'高等级助战')
                else:
                    self.assertEqual(p.choose(row(2),None)[0][0],'高等级助战')
                p.tries=9
                self.assertNotEqual(p.choose(row(4),None)[0][0],'高等级助战')
                for change in (dict(phase=0),dict(war=302),dict(waves=3),dict(section=1),
                               dict(end=[['首领',enemy,hp+1]]),dict(end=q['end']*2)):
                    with patch.dict(q,change):
                        self.assertFalse(p.russia_finale())
                for change in (dict(support='single'),dict(enemy='rider'),dict(party=2),
                               dict(auto_party=False),dict(mode='farm')):
                    with patch.object(p,'preferences',change):
                        self.assertFalse(p.russia_finale())

    def test_survival_and_kadoc_immunity_keep_ordinary_cards_playable(self):
        import portable_vision as vision
        import portable_skills as skills
        from test_portable import sample_hand
        from test_borrowed_portable import board
        p=g.party_ai
        for tag,key in (('survive','3000124-1'),('kadoc','3000125-3')):
            with self.subTest(tag=tag),patch.multiple(
                    p,quest_key=key,russia_finale=lambda:tag,own=False,borrowed_name='坂田金时',
                    borrowed_class='berserker',borrowed_role='single'),patch.object(g,'skill_times',{}):
                im,rows=sample_hand()
                one=[('1回合',559,56)]
                later=[('2回合',557,57)]
                with patch.object(vision,'np_slots',return_value=[2]) as slots, \
                     patch.object(vision,'enemy_gauges',return_value=(True,False)):
                    for extra in (one,[],one+later,one+[('2回合',230,250)]):
                        cards=vision.decide(rows+extra,im,quest=key,role='single')
                        self.assertEqual(len(cards),3)
                        self.assertTrue(all(c[0]=='普通指令卡' for c in cards))
                    slots.assert_not_called()
                    vision.decide(rows+later,im,quest=key,role='single')
                    self.assertEqual(slots.called,tag=='kadoc')
                im,rows=board(percent=70,wave='1/1')
                self.assertFalse(skills.SkillPlan().decide(rows+one,im,1))
                self.assertEqual(bool(skills.SkillPlan().decide(rows+later,im,1)),tag=='kadoc')
                nps=[('就绪宝具',523,113)]
                self.assertFalse(g.reserve_np(nps,3,False,'single',True))
                with patch.object(g,'future_turn',return_value=1):
                    self.assertTrue(g.wait_opening(im))
                self.assertFalse(g.reserve_np(nps,3,False,'single',True))
                with patch.object(g,'future_turn',return_value=2):
                    self.assertEqual(g.wait_opening(im),tag=='survive')
                self.assertEqual(g.reserve_np(nps,3,False,'single',True),[] if tag=='survive' else nps)
                with patch.object(g,'future_turn',side_effect=AssertionError('do not restart the opening')):
                    self.assertEqual(g.wait_opening(im),tag=='survive')
                g.skill_times.clear()
                self.assertFalse(g.reserve_np(nps,3,False,'single'))

    def test_russia_mixed_waves_look_for_two_damage_dealers(self):
        p = g.party_ai
        units = [('坂田金时','黄金冲击','berserker','single'),
                 ('坂田金时','夜狼死九黄金疾走','rider','single'),
                 ('莉莉丝','虚妄乃黑暗的女儿','berserker','single'),
                 ('摩根','业已无法抵达的理想乡','berserker','aoe'),
                 ('奥斯曼狄斯','光辉之大复合神殿','rider','single')]
        def row(name, title, lv=120, np=5, y=115):
            return [(f'{lv}/{lv}',88,y),('从者'+name,240,y+43),(f'宝具{title}等级{np}A',233,y+69)]
        weak = row('坂田金时','黄金冲击',lv=90,np=1)
        lilith = row('莉莉丝','虚妄乃黑暗的女儿',lv=100,np=3)
        cases = [('3000116-2',14,2,2,'caster',412090), ('3000117-1',15,1,3,'assassin',180044),
                 ('3000122-1',19,1,3,'assassin',249930), ('3000123-2',20,2,2,'berserker',340893),
                 ('3000123-3',20,3,2,'berserker',334805)]
        for key,section,phase,waves,enemy,hp in cases:
            q = dict(war=301,section=section,phase=phase,waves=waves,end=[['首领',enemy,hp]])
            with self.subTest(key=key), patch.multiple(
                    p, quest_key=key, mode='single', waves=waves, enemy=enemy, fixed_party=False,
                    preferences={}, own=False, units=units, BOSSES={key:q}, tries=0,
                    borrowed_name='', borrowed_role='', borrowed_class='', borrowed_levels=(10,10,10),
                    _can_switch=lambda:True, _ibuki_ready=lambda:True):
                self.assertEqual(p.choose(weak,None)[0][0], '筛选狂阶')
                self.assertEqual(p.choose(row('坂田金时','夜狼死九黄金疾走'),None)[0][0], '翻页找输出')
                self.assertEqual(p.choose(row('坂田金时','黄金冲击',np=2),None)[0][0], '翻页找输出')
                self.assertEqual(p.choose(lilith + row('坂田金时','黄金冲击',y=253),None),
                                 [('高等级助战',335,283)])
                self.assertTrue(p.ibuki_single_guest())
                self.assertEqual(p.choose(lilith,None)[0][0], '高等级助战')
                self.assertEqual(p.borrowed_name,'莉莉丝')
                self.assertTrue(p.ibuki_single_guest())
                with patch.object(p,'borrowed_levels',(10,10,9)):
                    self.assertFalse(p.ibuki_single_guest())
                p.tries=4
                self.assertEqual(p.choose(weak,None)[0][0], '高等级助战')
                p.tries=9
                self.assertNotEqual(p.choose(row('摩根','业已无法抵达的理想乡'),None)[0][0], '高等级助战')
                p.tries=0
                for change in (dict(war=302),dict(waves=1),dict(phase=5),dict(section=21),
                               dict(end=[['首领',enemy,hp+1]]),dict(end=q['end']*2)):
                    with patch.dict(q,change):
                        self.assertFalse(p.russia_mixed())
                for prefs in ({'mode':'farm'},{'support':'aoe'},{'enemy':'assassin'},{'party':2},{'auto_party':False}):
                    with patch.object(p,'preferences',prefs):
                        self.assertFalse(p.russia_mixed())
                with patch.object(p,'_ibuki_ready',return_value=False):
                    self.assertEqual(p.choose(weak,None)[0][0], '高等级助战')
                if enemy=='caster':
                    p.tries=4
                    self.assertEqual(p.choose([],None)[0][:2], ('筛选克制职阶',p.TABS['rider']))
                    self.assertEqual(p.choose(row('奥斯曼狄斯','光辉之大复合神殿'),None)[0][0], '高等级助战')

    def test_captain_search_prefers_golden_and_keeps_arts_team_fallback(self):
        p=g.party_ai
        key='3000114-2'
        group=[['杂兵','assassin',28000] for _ in range(100)]
        group[6]=['队长','assassin',260950]
        q=dict(war=301,section=12,phase=2,waves=1,end=group)
        units=[('阿尔托莉雅卡斯特','环抱着你的希望之星','caster','support'),
               ('坂田金时','黄金冲击','berserker','single'),('摩根','业已无法抵达的理想乡','berserker','aoe')]
        gold=[('120/120',88,115),('从者坂田金时',240,158),('宝具黄金冲击等级5A',233,184)]
        caster=[('90/90',88,115),('从者阿尔托莉雅·卡斯特',240,158),('宝具环抱着你的希望之星等级2',233,184)]
        with patch.multiple(p,quest_key=key,mode='aoe',waves=1,enemy='assassin',preferences={},
                            fixed_party=False,own=False,units=units,BOSSES={key:q},tries=0,
                            borrowed_name='',borrowed_class='',borrowed_role='',borrowed_levels=(10,10,10),
                            _can_switch=lambda:True,_ibuki_ready=lambda:True):
            self.assertEqual(p.choose(caster,None)[0][0],'筛选狂阶')
            self.assertEqual(p.choose(gold,None)[0][0],'高等级助战')
            self.assertEqual(p.borrowed_role,'single')
            self.assertTrue(p.ibuki_single_guest())
            with patch.object(p,'borrowed_levels',(10,9,10)):
                self.assertFalse(p.ibuki_single_guest())
            p.tries=4
            self.assertEqual(p.choose(gold[:-1]+[('宝具黄金冲击等级1',233,184)],None)[0][0],'查找术呆')
            self.assertEqual(p.choose(caster,None)[0][0],'高等级助战')
            self.assertEqual(p.borrowed_role,'ibuki_castoria')
            for change in (dict(phase=1),dict(section=13),dict(war=302),dict(waves=2),
                           dict(end=group[:-1]),dict(end=group[::-1])):
                with patch.dict(q,change):
                    self.assertFalse(p.russia_captain())
            for prefs in ({'mode':'farm'},{'support':'aoe'},{'enemy':'assassin'},{'party':2}):
                with patch.object(p,'preferences',prefs):
                    self.assertFalse(p.russia_captain())

    def test_reinforcement_objective_requires_live_selection(self):
        from unittest.mock import Mock
        p=g.party_ai
        im=np.zeros((432,768,3),np.uint8)
        reader=Mock()
        with patch.multiple(p,russia_captain=lambda:True),patch.object(g,'ocr',reader,create=True), \
                patch.multiple(g,skill_times={},wave_pair=lambda a:(1,1),remaining_enemies=lambda *a:94):
            self.assertEqual(g.tactical_wave(im),1)
            self.assertEqual(g.captain_action(im),[])
            with self.assertRaises(g.TacticHandoff):
                g.captain_guard(im)
            with patch.object(g,'remaining_enemies',return_value=97):
                self.assertEqual(g.captain_guard(im),[])
            reader.text_rec.assert_not_called()
            im[23:30,203:220]=(173,16,107)
            reader.text_rec.return_value=([('260,950',.98),('260950',.97),('',0),('',0)],None)
            with patch.object(g,'selected_bars',return_value=[300]):
                self.assertEqual(g.captain_action(im),[('锁定杀戮猎兵长',224,24)])
                self.assertEqual(g.tactical_wave(im),1)
            with patch.object(g,'selected_bars',return_value=[150]):
                self.assertEqual(g.captain_action(im),[])
                self.assertEqual(g.tactical_wave(im),3)
                im[23:30,203:220]=0
                self.assertEqual(g.tactical_wave(im),1)
            g.skill_times.clear()
            im[23:30,203:220]=(173,16,107)
            with patch.object(g,'selected_bars',return_value=[0]):
                for labels in [[('260,950',.97),('26,095',.97),('',0),('',0)],
                               [('260,950',.97),('260,950',.6),('杀戮猎兵',1),('杀戮猎兵',1)],[]]:
                    reader.text_rec.return_value=(labels,None)
                    self.assertEqual(g.captain_action(im),[])
                reader.text_rec.return_value=([('',0),('',0),('杀戮猎兵长',.96),('杀戮猎兵长',.97)],None)
                self.assertEqual(g.captain_action(im)[0][0],'锁定杀戮猎兵长')
                im[23:30,53:70]=(173,16,107)
                self.assertEqual(g.captain_action(im),[])
            with patch.object(g,'wave_pair',return_value=(1,2)):
                self.assertEqual(g.captain_action(im),[])

    def test_ghosts_do_not_hide_the_last_wave_avenger(self):
        key='3000115-3'
        group=[['幽灵','assassin',23000] for _ in range(11)]
        group[1]=['首领','avenger',147760]
        q=dict(war=301,section=13,phase=3,waves=3,end=group)
        with patch.multiple(g.party_ai,quest_key=key,mode='aoe',waves=3,preferences={},fixed_party=False,
                            own=True,borrowed_role='ibuki_castoria',BOSSES={key:q}), \
                patch.multiple(g,wave_pair=lambda a:(3,3),remaining_enemies=lambda a:11):
            self.assertEqual(g.tactical_wave(None),3)
            with patch.dict(q,phase=2):
                self.assertEqual(g.tactical_wave(None),1)
            with patch.object(g,'wave_pair',return_value=(2,3)):
                self.assertEqual(g.tactical_wave(None),2)
            with patch.object(g.party_ai,'preferences',{'mode':'farm'}):
                self.assertEqual(g.tactical_wave(None),1)

    def test_ibuki_party_route(self):
        p=g.party_ai
        key='1000701-1'
        group=[['甲','rider',50000],['乙','rider',30000]]
        units=[('阿尔托莉雅卡斯特','环抱着你的希望之星','caster','support'),
               ('阿尔托莉雅卡斯特','承继宿愿希望之剑','berserker','single'),
               ('摩根','业已无法抵达的理想乡','berserker','aoe')]
        morgan=[('100/100',80,130),('从者摩根',230,177)]
        def support(name='阿尔托莉雅·卡斯特',np_name='环抱着你的希望之星'):
            return [('90/90',80,250),('从者'+name,241,297),('宝具'+np_name+'等级2',268,321)]
        with tempfile.TemporaryDirectory() as d,patch.multiple(
                p,ROOT=Path(d),fixed_party=False,units=units,mode='aoe',enemy='rider',
                quest_key=key,BOSSES={key:{'end':group}},preferences={},tries=0,
                borrowed_name='',borrowed_role='',own=False):
            samples=Path(d)/'samples'
            samples.mkdir()
            rng=np.random.default_rng(15)
            def frame(number):
                im=rng.integers(0,135,size=(432,768,3),dtype=np.uint8)
                x=279+15*(number-1)
                im[26:34,x-5:x+6]=[0,195,216]
                return im
            first,fourteenth,last=map(frame,(1,14,15))
            def sample(name,im):
                p.cv.imencode('.png',im)[1].tofile(samples/name)
            sample('frame522.png',first)
            sample('frame521.png',last)
            marker=samples/'ibuki_ready'
            marker.touch()
            self.assertEqual(p.choose(morgan,None),[('高等级助战',335,160)])
            marker.unlink()
            sample('ibuki_party.png',fourteenth)
            self.assertEqual(p.choose(morgan,None),[('高等级助战',335,160)])
            marker.touch()
            with self.subTest('caster search and fallback'):
                self.assertEqual(p.choose(morgan,None),[('查找术呆',257,77)])
                for rows in (support(np_name='承继宿愿希望之剑'),support(np_name=''),
                             support(name='孔明')):
                    self.assertEqual(p.choose(rows,None),[('翻页找输出',350,351)])
                self.assertEqual(p.choose([],None),[('筛选狂阶',338,77)])
                self.assertEqual(p.choose(morgan,None),[('高等级助战',335,160)])
                self.assertFalse(p.own)
            with self.subTest('Castoria, OCR variant and XIV'):
                for row in (support(),support(name='阿尔托莉亚·卡斯特'),
                            support(np_name='环抱着你的希塑之星')):
                    self.assertEqual(p.choose(morgan+row,None),[('高等级助战',335,280)])
                    self.assertEqual(p.support_state()[:3],(0,True,'ibuki_castoria'))
                self.assertEqual(p.formation(first),[('切换水伊吹队',474,30)])
                self.assertEqual(p.formation(fourteenth),[('开始任务',700,403)])
                for x in (80,200):
                    wrong=fourteenth.copy()
                    wrong[121:206,x-47:x+47]=0
                    self.assertFalse(p.formation(wrong))
                wrong=fourteenth.copy()
                wrong[:40]=last[:40]
                self.assertEqual(p.formation(wrong),[('切换水伊吹队',474,30)])
                marker.unlink()
                self.assertFalse(p.formation(fourteenth))
                marker.touch()
            with self.subTest('manual settings and unsupported encounters'):
                for cfg in ({'support':'aoe'},{'party':2},{'mode':'farm'},{'enemy':'rider'},
                            {'auto_party':False}):
                    with patch.object(p,'preferences',cfg):
                        self.assertEqual(p.choose(morgan+support(),None),[('高等级助战',335,160)])
                with patch.object(p,'fixed_party',True):
                    self.assertEqual(p.choose(morgan+support(),None),[('高等级助战',335,160)])
                for k,end in (('',group),('1000628-1',group),(key,group[:1]),
                              (key,[group[0],['乙','foreigner',50]])):
                    with patch.multiple(p,quest_key=k,BOSSES={k:{'end':end}},tries=0):
                        self.assertNotEqual(p.choose(support(),None)[0][0],'查找术呆')
                        self.assertFalse(p.own)
                self.assertEqual(p.formation(first),[('开始任务',700,403)])
                with patch.multiple(p,mode='single',tries=5):
                    self.assertEqual(p.choose(support(),None),[('高等级助战',335,280)])
                    self.assertEqual((p.own,p.borrowed_role),(True,'castoria'))
                    self.assertEqual(p.formation(last),[('开始任务',700,403)])
                with patch.object(p,'preferences',{'support':'castoria'}):
                    self.assertEqual(p.choose(support(),None),[('高等级助战',335,280)])
                    self.assertEqual((p.own,p.borrowed_role),(True,'castoria'))

    def test_verified_party(self):
        im=np.zeros((432,768,3),np.uint8)
        im[26:34,484:494]=[0,195,216]
        rows=[('队伍确认',695,21),('第三',330,94)]+[('选择',x,183) for x in operations.SLOTS]
        self.assertEqual(operations.slot_position(rows,im,15,0),('编辑空位',70,183))
        editing=[('队伍编制',695,21),('队伍编队ⅩⅤ',385,14),rows[1],*rows[3:]]
        dim=im//3
        self.assertEqual(operations.slot_position(editing,dim,15,1),('编辑空位',190,183))
        for wrong in (14,1):
            with self.assertRaises(ValueError):operations.slot_position(editing,dim,wrong,1)
        with self.assertRaises(ValueError):operations.slot_position(rows,dim,15,0)
        for bad,n in ((rows[:-1],15),(rows,1),(rows[:1]+rows[2:],15)):
            with self.assertRaises(ValueError):operations.slot_position(bad,im,n,0)

    def test_public_api(self):
        http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        thread=threading.Thread(target=http.serve_forever,daemon=True)
        thread.start()
        def request(path,headers=None):
            conn=HTTPConnection('127.0.0.1',http.server_port,timeout=3)
            if headers is not None:
                conn.request('POST',path,json.dumps({'action':'invalid'}),headers)
            else:
                conn.request('GET',path)
            resp=conn.getresponse()
            resp.read()
            conn.close()
            return resp.status
        try:
            self.assertEqual(request('/'),200)
            for path in ('/../grind.log','/local/settings.json','/portraits/../preview.jpg','/server.py'):
                self.assertEqual(request(path),404)
            self.assertEqual(request('/api/command',{}),403)
            h={'X-Pilot-Token':server.TOKEN,'Content-Type':'application/json'}
            self.assertEqual(request('/api/command',dict(h,Origin='https://example.org')),403)
            with patch.object(server,'command') as command:
                # Send the headers and body separately. A rejected request
                # must get its status without waiting for the upload to finish.
                conn=HTTPConnection('127.0.0.1',http.server_port,timeout=3)
                try:
                    conn.putrequest('POST','/api/command')
                    conn.putheader('Content-Length','32')
                    conn.endheaders()
                    denied=conn.getresponse()
                    self.assertEqual(denied.status,403)
                    self.assertEqual(denied.read(),b'{}')
                finally:
                    conn.close()
                command.assert_not_called()
            self.assertEqual(request('/api/command',h),400)
        finally:
            http.shutdown()
            http.server_close()
            thread.join()


if __name__=='__main__':
    unittest.main()
