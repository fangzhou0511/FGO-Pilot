"""Solomon routing uses synthetic public metadata and no game screenshots."""
import copy
import io
import json
import unittest
from unittest.mock import patch

import build_spots as spots
import party_ai as p
import tactics


def pillar(i=0):
    return dict(id=1000830+i, warId=108, type='event', chapterSubId=30+i,
                spotName='Ⅱ之座', name='情报室佛劳洛斯 最终战', phases=[1],
                flags=['raid','raidLastDay'], afterClear='close',
                releaseConditions=[dict(type='questClear',targetId=1000803+2*i),
                                   dict(type='raidDead',targetId=80038)])


class SolomonTests(unittest.TestCase):
    def test_solomon_login_can_surface_profile_updates_before_terminal(self):
        from recovery import ResumeIOS
        from logic import decide
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        rows=[('盖提亚的',384,176),('从者资料更新！',378,199),('关闭',264,339),('确认简介',504,339)]
        for text,key in [(rows[:-1],'1000822-1'),(rows[:2]+rows[-1:],'1000822-1'),
                         (rows,'1000821-1'),(rows+[('切换账号',384,227)],'1000822-1')]:
            s=ResumeIOS(True)
            s.phase='entering'
            self.assertEqual(s.decide(text,'剧情',story_key=key)[0],[])
            self.assertEqual(s.phase,'entering')
        s=ResumeIOS(True)
        s.phase='entering'
        self.assertEqual(s.decide(rows,'剧情',story_key='1000822-1'),(None,''))
        self.assertEqual(s.phase,'')
        self.assertEqual(decide(rows,im,0),[('关闭资料提示',264,339)])

    def test_optional_chapters_notice_requires_the_prologue_and_sole_close(self):
        from logic import decide
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        rows=[('终端',732,18),('亚种特异点（|～IV）所描绘的是，通关第1部后到',385,78),
              ('『第2部序章【序/2018年12月31日」』',385,112),('之前的断章故事。',380,144),
              ('而前往第2部故事的序章',385,211),('『第2部序章「序/2018年12月31日」』',385,244),
              ('无须通关亚种特异点（|～IV）',382,276),('即可开始。',380,310),('关闭',384,339)]
        self.assertEqual(decide(rows,im,1),[('关闭第二部序章说明',384,339)])
        for text in (rows[1:],rows[:-1],rows[:-3]+rows[-2:],rows[:5]+rows[6:],
                     rows+[('关闭',241,332)],rows+[('购买',484,332)],rows+[('前往',484,332)]):
            self.assertFalse(decide(text,im,1))

    def test_optional_preview_only_declines_a_replayable_download(self):
        from logic import decide
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        rows=[('播放影片',384,80),('[第1.5部预告］',385,145),('【下载资源大小：47.44MB】',385,179),
              ('是否播放该影片？',381,214),('之后也可以在图鉴中重新收看。',381,266),
              ('不收看',265,339),('收看',504,339)]
        self.assertEqual(decide(rows,im,1),[('跳过可回放预告',265,339)])
        for i in range(len(rows)):
            self.assertFalse(decide(rows[:i]+rows[i+1:],im,1))
        for other in (rows+[('支付',410,126)],rows+[('不收看',222,331)],
                      rows[:-2]+[('收看',265,339),('不收看',504,339)]):
            self.assertFalse(decide(other,im,1))

    def test_return_after_solomon_rechecks_last_ios(self):
        from recovery import ResumeIOS
        title=[('清除缓存',70,348),('区服选择',697,348),('点击屏幕',386,325)]
        menu=[('区服选择',385,80),('ios',384,176),('哔哩安卓',384,246),
              ('享游安卓',384,315),('上次选择',437,160)]
        def move(s,rows=title,activity='剧情',key='1000822-1'):
            return s.decide(rows,activity,story_key=key)
        self.assertIsNone(move(ResumeIOS(False))[0])
        self.assertIsNone(move(ResumeIOS(True),activity='战斗')[0])
        self.assertIsNone(move(ResumeIOS(True),key='1000821-1')[0])
        self.assertIsNone(move(ResumeIOS(True),title[:-1])[0])
        self.assertTrue(move(ResumeIOS(True),title+[('切换账号',202,8)])[1])
        s=ResumeIOS(True)
        for rows,label in ((title,'查看上次区服'),(menu,'确认上次iOS'),(title,'进入已核对区服')):
            if rows==menu:
                self.assertTrue(move(s,menu[:-1])[1])
            self.assertEqual(move(s,rows)[0][0][0],label)
            s.sent(label)
        self.assertEqual(move(s,[('终端',730,20)]),(None,''))
        self.assertFalse(s.phase)

    def test_new_title_after_prologue(self):
        from recovery import ResumeIOS
        title=[('清除缓存',72,348),('区服选择',696,348),('异闻带宇宙',440,328),('点击屏幕',384,366)]
        menu=[('区服选择',385,80),('iOS',384,176),('哔哩安卓',384,246),
              ('享游安卓',384,315),('上次选择',437,160)]
        def step(s,rows,key='3000008-1'):
            return s.decide(rows,'剧情',story_key=key)
        self.assertIsNone(step(ResumeIOS(False),title)[0])
        self.assertIsNone(step(ResumeIOS(True),title,'3000007-1')[0])
        for i in range(len(title)):
            self.assertIsNone(step(ResumeIOS(True),title[:i]+title[i+1:])[0])
        self.assertTrue(step(ResumeIOS(True),title+[('切换账号',112,92)])[1])
        s=ResumeIOS(True)
        self.assertEqual(step(s,title)[0],[('查看上次区服',697,348)])
        s.sent('查看上次区服')
        self.assertTrue(step(s,menu[:-1]+[('上次选择',437,225)])[1])
        self.assertEqual(step(s,menu)[0],[('确认上次iOS',384,176)])
        s.sent('确认上次iOS')
        self.assertEqual(step(s,title)[0],[('进入已核对区服',384,366)])
        s.sent('进入已核对区服')
        self.assertEqual(step(s,[('终端',731,20)]),(None,''))

    def test_credits_require_changed_lines_and_expire(self):
        from logic import EndingCredits
        import numpy as np
        im=np.full((432,768,3),249,np.uint8)
        def page(n,cols=(385,)):
            rows=[]
            for i in range(6):
                x,y=cols[i%len(cols)],50+45*i
                rows.append((f'制作成员{n+i}',x,y))
                im[y:y+8,x-12:x+12]=3
            return rows
        state=dict(key='1000822-1',activity='剧情')
        credits=EndingCredits()
        credits.observe(state,page(1),im,10)
        self.assertFalse(credits.moving(12))
        credits.observe(state,page(1),im,13)
        self.assertFalse(credits.moving(13))
        credits.observe(state,page(7,(265,503)),im,25)
        self.assertTrue(credits.moving(26))
        credits.observe(state,page(7,(265,503)),im,61)
        self.assertFalse(credits.moving(72))
        credits.observe(state,page(14),im,180)
        self.assertTrue(credits.moving(181))
        credits.observe(state,page(20),im,500)
        self.assertFalse(credits.moving(500))
        for bad in (dict(state,key='1000821-1'),dict(state,activity='战斗')):
            credits=EndingCredits()
            credits.observe(state,page(1),im,20)
            credits.observe(bad,page(7),im,25)
            self.assertFalse(credits.moving(25))
        for rows,frame in ((page(7)[:2],im),(page(7,(112,)),im),
                           (page(7)+[('健康游戏忠告',385,105)],im),
                           (page(7),np.zeros_like(im))):
            credits=EndingCredits()
            credits.observe(state,page(1),im,20)
            credits.observe(state,rows,frame,25)
            self.assertFalse(credits.moving(25))

    def test_last_ring_needs_name_counter_and_two_identical_one_hp_reads(self):
        import auto_grind as g
        import numpy as np
        from types import SimpleNamespace
        a=np.zeros((432,768,3),np.uint8)
        a[27:37,426:429]=230
        values=[('人王盖提亚',.98),('还剩1名',.97),('1',.98),('1',.96)]
        boss={'war':108,'section':14,'waves':1,'end':[['','caster',1000000]]}
        rec=SimpleNamespace(text_rec=lambda tiles:(values,0))
        with patch.multiple(p,quest_key='1000821-1',BOSSES={'1000821-1':boss},
                            preferences={},fixed_party=False), \
             patch.multiple(g,skill_times={},wave_pair=lambda _: (1,1)),patch.object(g,'ocr',rec,create=True):
            for index,value in enumerate((('魔神王盖提亚',.99),('还剩2名',.99),('11',.99),('1',.72))):
                old=values[index]
                values[index]=value
                self.assertFalse(g.king_last_point(a))
                values[index]=old
            with patch.object(p,'quest_key','1000818-2'):
                self.assertFalse(g.king_last_point(a))
            with patch.object(p,'preferences',{'mode':'farm'}):
                self.assertFalse(g.king_last_point(a))
            a[23:29,350:360,2]=210
            self.assertFalse(g.king_last_point(a))
            a[23:29,350:360,2]=0
            a[27:37,416:419]=243
            self.assertFalse(g.king_last_point(a))
            a[27:37,416:419]=0
            self.assertTrue(g.king_last_point(a))
            self.assertFalse(g.king_last_point(a))

    def test_pillar_finales_display_story_sections_without_changing_ids(self):
        for i in range(7):
            key=f'{1000830+i}-1'
            raw=dict(section=30+i,war=108,title='柱 最终战',waves=1,total=1,phase=1)
            with patch.object(p,'BOSSES',{key:raw,'1000837-1':raw}):
                self.assertEqual(p.encounter(key)['section'],3+i)
                self.assertEqual(raw['section'],30+i)
                self.assertEqual(p.encounter('1000837-1')['section'],30+i)
                raw['war']=308
                self.assertEqual(p.encounter(key)['section'],30+i)

    def test_finale_has_a_single_wide_hp_and_lower_charge_rail(self):
        import numpy as np
        a=np.zeros((432,768,3),np.uint8)
        for y in (38,47):
            a[y,53:414]=(120,161,184)
        a[23:30,48:344]=(48,5,190)
        a[51:59,85:125]=(28,200,247)
        with patch.object(p,'quest_key','1000831-1'):
            self.assertEqual(tactics.enemy_gauges(a),(False,False))
            a[51:59,85:135]=(67,73,248)
            self.assertEqual(tactics.enemy_gauges(a),(True,False))
            a[23:30,49:345]=0
            self.assertEqual(tactics.enemy_gauges(a),(True,True))
            a[51:59,95:135]=0
            self.assertEqual(tactics.enemy_gauges(a),(False,True))
            a[51:59,85:115]=(67,73,248)
            self.assertEqual(tactics.enemy_gauges(a),(True,True))
            with patch.object(p,'quest_key','1000802-1'):
                self.assertFalse(tactics.enemy_gauges(a)[0])
            a[47,53:414]=0
            self.assertFalse(tactics.enemy_gauges(a)[0])

    def test_last_side_seats_require_known_exit_and_active_destination(self):
        import numpy as np
        import solomon_map as sm
        im=np.zeros((432,768,3),np.uint8)
        im[279:288,:44]=(210,105,32)
        im[178:187,:44]=(36,97,197)
        im[77:86,:44]=(36,97,197)
        def choose(key='1000816-1',name='Ⅹ',x=386,y=250,arrows=()):
            return sm.between_seats(key,[(name+'之座',x,y)],im,arrows)
        self.assertEqual(choose(),[('平移所罗门地图',568,297,221,88,710)])
        self.assertIsNone(choose('1000815-1'))
        self.assertIsNone(choose(name='Ⅵ'))
        self.assertIsNone(choose(arrows=[(331,201)]))
        self.assertIsNone(choose(x=642))
        self.assertIsNone(choose('1000810-1','Ⅴ',545,245))
        im[178:187,:44]=(210,105,32)
        self.assertIsNone(choose())
        self.assertEqual(choose('1000810-1','Ⅴ',545,245),
                         [('平移所罗门地图',166,285,612,104,710)])
        im[77:86,:44]=(210,105,32)
        self.assertIsNone(choose('1000810-1','Ⅴ',545,245))

    def test_seventh_seat_dropped_stroke_requires_title_and_sidebar(self):
        import numpy as np
        import solomon_map as sm
        im=np.zeros((432,768,3),np.uint8)
        im[212:221,:44]=(210,105,32)
        im[245:254,:44]=(36,97,197)
        rows=[('生命院斯伯纳克',59,229)]
        def seen(title='生命院斯伯纳克最终战',section=None,spot='vi之座'):
            return sm.panel_seat(rows,im,title,section,spot)
        self.assertEqual(seen(),'vii之座')
        self.assertEqual(seen('vi生命院斯伯纳克',8),'vii之座')
        self.assertEqual(seen('vi生命院斯伯纳克',7),'vi之座')
        self.assertEqual(seen('窥觉星亚蒙最终战'),'vi之座')
        self.assertEqual(seen('生命院斯伯纳克讨伐战'),'vi之座')
        self.assertEqual(seen(spot='iv之座'),'iv之座')
        self.assertEqual(seen('生命院临终',8),'vi之座')
        rows.append(('制压',285,25))
        self.assertEqual(seen('生命院临终',8),'vi之座')
        rows.append(('无战斗',702,84))
        self.assertEqual(seen('生命院临终',8),'vii之座')
        self.assertEqual(seen('生命院临终',7),'vi之座')
        rows=rows[:1]
        im[245:254,:44]=(210,105,32)
        self.assertEqual(seen(),'vi之座')
        self.assertEqual(seen('生命院临终',8),'vii之座')
        rows.clear()
        self.assertEqual(seen('生命院临终',8),'vi之座')

    def test_post_pillar_pan_requires_status_and_changed_intermediate_view(self):
        import logic
        import numpy as np
        import solomon_map as sm
        base=[('管理室',66,25),('菜单',710,390),('终局特异点',635,42),
              ('冠位时间神殿所罗门',637,17),('情报室佛劳洛斯',56,61),
              ('观测所',56,94),('生命院',50,229)]
        here=base+[('川之座',424,244)]
        across=base+[('VI之座',548,76),('V之座',721,334)]
        im=np.ones((432,768,3),np.uint8)
        im[110:119,:44]=(214,105,33)
        im[144:153,:44]=(20,96,191)
        moved=im.copy()
        moved[73:365,131:687]=120
        a=[('平移所罗门地图',271,90,385,337,710)]
        b=[('平移所罗门地图',175,128,633,109,710)]
        with patch.object(p,'scene_key','1000806-1'),patch.object(p,'quest_key',''), \
             patch('portable_map._arrows',return_value=[]) as arrows:
            self.assertEqual(logic.decide(here,im,7),a)
            self.assertFalse(sm.pillar_map(here,im,1))
            self.assertFalse(sm.pillar_map(here,im[:,:,::-1],7))
            self.assertFalse(sm.pillar_map(here[:-1],im,7))
            self.assertFalse(sm.pillar_map(here,im*0,7))
            nav=logic.Navigation()
            nav.sent(a[0],10,im,p.scene_key)
            self.assertEqual(nav.observe(here,a,18,im,p.scene_key),([],''))
            arrows.return_value=[(719,236)]
            self.assertEqual(logic.decide(across,moved,7),b)
            self.assertEqual(nav.observe(across,b,18,im,p.scene_key),([],''))
            self.assertEqual(nav.observe(across,b,18,moved,'1000808-1'),([],''))
            self.assertEqual(nav.observe(across,b,18,moved,p.scene_key),(b,''))
            nav.sent(b[0],18,moved,p.scene_key)
            self.assertEqual(nav.observe(across,b,25,moved,p.scene_key),([],''))
            self.assertEqual(nav.observe(here,a,26,im,p.scene_key),([],''))
            mark=[('主线地图',222,245)]
            self.assertEqual(nav.observe(base,mark,30,moved,p.scene_key),(mark,''))
            self.assertFalse(nav.label)
            arrows.return_value=[]
            p.scene_key='1000808-1'
            here=base+[('IV之座',224,245)]
            im[144:153,:44]=(214,105,33)
            im[212:221,:44]=(20,96,191)
            self.assertEqual(logic.decide(here,im,7),[('平移所罗门地图',515,110,515,293,710)])
            self.assertFalse(logic.decide(here+[('御主任务',225,38)],im,7))
            arrows.return_value=[(410,193)]
            self.assertFalse(sm.pillar_map(here,im,7))
            arrows.return_value=[]
            p.scene_key='1000812-1'
            here=base+[('Ⅵ之座',384,245)]
            im[212:221,:44]=(214,105,33)
            im[245:254,:44]=(20,96,191)
            self.assertEqual(logic.decide(here,im,7),[('平移所罗门地图',586,219,168,220,710)])
            im[245:254,:44]=(214,105,33)
            self.assertFalse(sm.pillar_map(here,im,7))
            self.assertEqual(logic.decide(here[:4],im,9),[])
            p.scene_key=''
            with patch('logic.Path.is_file',return_value=True), \
                 patch('logic.cv.imread',return_value=im[:24,:24]), \
                 patch('logic.cv.matchTemplate',return_value=im), \
                 patch('logic.cv.minMaxLoc',return_value=(0,.95,(0,0),(390,335))):
                self.assertFalse(logic.route(here[:4],im,1))

    def test_solomon_seat_needs_its_own_badge_or_visible_arrow(self):
        import logic
        import numpy as np
        world=[('管理室',66,25),('菜单',710,390),('终局特异点',635,42),
               ('冠位时间神殿所罗门',637,17),('情报室佛劳洛斯',56,61),
               ('观测所',56,94),('生命院',50,229)]
        door=world+[('仪式原始圣门',385,248)]
        im=np.ones((432,768,3),np.uint8)
        with patch.object(p,'scene_key','1000802-4'),patch.object(p,'quest_key',''), \
             patch('portable_map._arrows',return_value=[(753,56)]):
            move=[('平移所罗门地图',569,272,321,275,710)]
            self.assertEqual(logic.decide(door,im,7),move)
            self.assertEqual(logic.decide(door,im,1),[])
            self.assertEqual(logic.decide(door+[('御主任务',224,38)],im,7),[])
            nav=logic.Navigation()
            self.assertEqual(nav.observe(door,move,10,im,p.scene_key),(move,''))
            nav.sent(move[0],10,im,p.scene_key)
            self.assertEqual(nav.observe(door,move,19,im,p.scene_key),([],''))
            marker=[('主线地图',423,123)]
            self.assertEqual(nav.observe(world,marker,20,im,p.scene_key),(marker,''))
            self.assertFalse(nav.label)
            self.assertEqual(logic.Navigation().observe(door+[('决定',355,272)],move,20,im,''),([],''))

        rows=world+[('川之座',424,244)]
        im[149:172,445:469]=(13,115,234)
        im[162:216,408:424]=(245,140,46)
        im[162:216,424:440]=244
        with patch.object(p,'scene_key','1000805-1'),patch.object(p,'quest_key',''):
            self.assertEqual(logic.decide(rows,im,9),[('主线地图',424,189)])
            self.assertEqual(logic.decide(rows+[('确定',333,288)],im,9),[])
            wrong=world+[('Ⅱ之座',424,244)]
            self.assertFalse(any(a[0]=='主线地图' for a in logic.decide(wrong,im,9)))
            im[149:172,445:469]=0
            self.assertFalse(any(a[0]=='主线地图' for a in logic.decide(rows,im,9)))

    def test_red_finale_panel_is_not_a_repeatable_raid(self):
        import logic
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        im[70:108,462:657]=(25,30,144)
        title='观测所佛钮司 最终战'
        q=dict(war=108,section=31,title=title,spot='Ⅲ之座',phases=[1],requires=[1000805])
        encounter=dict(q,waves=1,phase=1,total=1,end=[['target','caster',700000]])
        panel=[('关闭',66,26),('终局特异点',634,42),('所罗门',710,17),('川之座',212,292),
               ('观测所佛钮司最终战',520,86),('BOSS',488,102),('Battle',542,101),
               ('任务进行度',575,114),('AP15',489,130)]
        state={k:getattr(p,k) for k in ('scene_key','quest_key','mode','enemy','waves','own',
               'tries','borrowed_name','borrowed_role','borrowed_class','borrowed_levels')}
        with patch.multiple(p,QUESTS={'1000831':q},BOSSES={'1000831-1':encounter},
                            preferences={},**state),patch.object(logic,'quest',''):
            action=[('主线任务',503,96)]
            self.assertEqual(logic.decide(panel,im,15),action)
            self.assertEqual((p.quest_key,p.mode,p.enemy),('1000831-1','single','caster'))
            self.assertEqual(logic.Navigation().observe(panel,action,8,im,''),(action,''))
            self.assertEqual(logic.decide(panel[:5]+[('BossBattle',516,102)]+panel[7:],im,15),action)
            for bad in (panel[:-1],panel[1:],panel[:5]+panel[7:],
                        panel[:3]+[('Ⅱ之座',211,293)]+panel[4:],
                        panel[:4]+[('观测所佛钮司讨伐战',519,86)]+panel[5:],
                        panel+[('确定',379,320)],panel+[('自由关卡',517,205)],
                        panel+[('消耗圣晶石',389,196)],panel+[('AP15',480,248)]):
                self.assertEqual(logic.decide(bad,im,15),[],bad)
            self.assertEqual(logic.decide(panel,im[:,:,::-1].copy(),15),[])
            for meta in (dict(q,war=107),dict(q,requires=[]),dict(q,phases=[1,2])):
                with patch.object(p,'QUESTS',{'1000831':meta}):
                    self.assertEqual(logic.decide(panel,im,15),[])
            with patch.object(p,'BOSSES',{}):
                self.assertEqual(logic.decide(panel,im,15),[])

    def test_bond_tutorial_has_its_own_close_button(self):
        import logic
        import cv2 as cv
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        rows=[('在【终局特异点冠位时间神殿所罗门】的关卡中，',548,38),
              ('若己方从者的羁绊等级≥Lv.5时',504,62),
              ('攻击威力提升！',397,239),('和羁绊最深的从者们一起战斗吧！',369,394)]
        self.assertEqual(logic.decide(rows,im,6),[])
        tile=im[10:31,737:758]
        tile[:]=220
        for a,b in ((3,17),(17,3)):
            cv.line(tile,(a,3),(b,17),(20,20,20),2,cv.LINE_AA)
        close=[('关闭所罗门羁绊说明',747,20)]
        self.assertEqual(logic.decide(rows,im,6),close)
        for partial in (rows[1:],rows[1:2],rows[:2],rows+[('确认',390,360)],
                        rows+[('使用圣晶石',330,290)]):
            self.assertEqual(logic.decide(partial,im,6),[])
        self.assertEqual(logic.decide([('羁绊等级提升',385,125)],im,6)[0][0],'战斗结算')
        nav=logic.Navigation()
        nav.sent(('主线任务',502,152),1,im,'a')
        self.assertEqual(nav.observe(rows,close,3,im,'a'),(close,''))
        self.assertFalse(nav.label)

    def test_completion_banner_does_not_consume_a_map_attempt(self):
        import logic
        import numpy as np
        im=np.ones((432,768,3),np.uint8)
        nav=logic.Navigation()
        world=[('管理室',66,25),('菜单',711,395),('御主任务',325,349)]
        banner=[('御主任务',224,38),('完成',504,43),('1/1',267,47)]
        action=[('主线地图',383,205)]
        with patch.object(logic,'route',return_value=action):
            self.assertEqual(logic.decide(world,im,8),action)
            for overlay in (banner,banner[:1],banner[1:]):
                self.assertEqual(logic.decide(world+overlay,im,8),[])
                self.assertEqual(nav.observe(world+overlay,action,7,im,''),([],''))
        self.assertEqual(nav.observe(world,action,9,im,''),(action,''))
        self.assertFalse(nav.label)

    def test_only_final_pillars_enter_the_story_index(self):
        rows=[pillar(i) for i in range(7)]
        main=dict(pillar(),type='main',id=1000804,name='情报室，终结',chapterSubId=3)
        for changed in (dict(id=1000837),dict(type='free'),dict(warId=107),
                        dict(flags=['raid']),dict(afterClear='repeatLast'),
                        dict(phases=[1,2]),dict(releaseConditions=[])):
            with self.subTest(changed=changed):
                self.assertFalse(spots.in_story(108,dict(pillar(),**changed)))
        self.assertFalse(spots.in_story(107,pillar()))
        war=dict(id=108,longName='所罗门',lastQuestId=1000822,
                 spots=[dict(quests=[main,*rows,dict(pillar(),id=1000837)])])
        with patch.object(spots,'urlopen',return_value=io.StringIO(json.dumps(war))):
            _,_,index=spots.download(108)
        self.assertEqual(set(index),{str(r['id']) for r in [*rows,main]})
        self.assertEqual(index['1000836']['requires'],[1000815])

    def test_fill_only_missing_pillars_and_fail_before_save(self):
        source={str(k):dict(war=108,phases=[1]) for k in range(1000830,1000837)}
        data=dict(quests={'1000801':dict(war=108),'1000830':dict(war=108,custom=True),
                          '3001009':dict(war=308)},wars={'108':{},'308':{}})
        with patch.object(spots,'download') as download,patch.object(spots,'save') as save:
            download.return_value=('108',{},dict(list(source.items())[:5]))
            before=copy.deepcopy(data)
            with self.assertRaises(ValueError):
                spots.add_missing_pillars(data)
            self.assertEqual(data,before)
            save.assert_not_called()
            download.return_value=('108',{},source)
            spots.add_missing_pillars(data)
            spots.add_missing_pillars(data)
            self.assertTrue(set(source)<=data['quests'].keys())
            self.assertEqual(download.call_count,2)
            save.assert_called_once()
            for key,val in before['quests'].items():
                self.assertEqual(data['quests'][key],val)
            self.assertEqual(data['wars'],before['wars'])

    def test_pillar_support_route_needs_known_single_target(self):
        bosses={'1000831-1':dict(waves=1,end=[['target','caster',700000]])}
        with patch.multiple(p,BOSSES=bosses,preferences={},mode='single',enemy='caster',
                            quest_key='1000831-1',fixed_party=False,tries=0), \
             patch.object(p,'tab_x',side_effect=lambda im,cls:cls),patch.object(p,'_can_switch',return_value=False):
            self.assertEqual(p.choose([],None)[0][1],'rider')
            p.tries=4
            self.assertEqual(p.choose([],None)[0][1],'berserker')
            for changes in (dict(preferences={'support':'aoe'}),dict(preferences={'mode':'farm'}),
                            dict(quest_key='1000837-1'),dict(enemy='lancer'),dict(mode='aoe'),
                            dict(BOSSES={}),dict(fixed_party=True)):
                with patch.multiple(p,**changes,tries=0):
                    self.assertNotEqual(p.choose([],None)[0][1],'rider')

    def test_throne_opens_with_high_np_berserker_then_checks_riders(self):
        key='1000818-2'
        boss=dict(war=108,section=11,waves=1,end=[['target','caster',900000]])
        units=[('奥斯曼狄斯','光辉之大复合神殿','rider','single'),
               ('坂田金时','黄金冲击','berserker','single'),('坂田金时','夜狼死九黄金疾走','rider','single'),
               ('摩根','业已无法抵达的理想乡','berserker','aoe')]
        def row(i,lv=120,grade=5,y=128):
            n,t,_,_=units[i]
            return [(f'{lv}/{lv}',80,y),(f'从者{n}宝具{t}等级{grade}A',245,y+47)]
        with patch.multiple(p,BOSSES={key:boss},preferences={},mode='single',enemy='caster',own=False,
                            quest_key=key,fixed_party=False,tries=0,units=units,borrowed_name='',
                            borrowed_class='',borrowed_role=''), patch.object(p,'_can_switch',return_value=False), \
             patch.object(p,'tab_x',side_effect=lambda im,cls:cls):
            for rows in (row(0,90,1),row(1,90),row(1,120,1),row(2),row(3)):
                p.tries=0
                self.assertEqual(p.choose(rows,None)[0][1],'berserker')
            p.tries=0
            self.assertEqual(p.choose(row(0)+row(1,y=252),None)[0][0],'高等级助战')
            self.assertEqual((p.borrowed_name,p.borrowed_class),('坂田金时','berserker'))
            p.tries=4
            self.assertEqual(p.choose([],None)[0][0],'翻页找输出')
            self.assertEqual(p.choose(row(1,100,3),None)[0][0],'高等级助战')
            self.assertEqual(p.borrowed_class,'berserker')
            p.tries=6
            self.assertEqual(p.choose([],None)[0][1],'rider')
            self.assertEqual(p.choose(row(0,90,1),None)[0][0],'翻页找输出')
            self.assertEqual(p.choose(row(0,90,2),None)[0][0],'高等级助战')
            self.assertEqual(p.borrowed_name,'奥斯曼狄斯')
            p.tries=10
            self.assertEqual(p.choose(row(0,90,1),None)[0][0],'高等级助战')
            caster=[('90/90',80,128),('从者阿尔托莉雅·卡斯特宝具环抱着你的希望之星等级2',245,175)]
            with patch.object(p,'_can_switch',return_value=True),patch.object(p,'_portraits',return_value=(1,2)):
                p.tries=10
                self.assertEqual(p.choose(row(0,90,1),None)[0][1],'caster')
                self.assertEqual(p.choose(caster,None)[0][0],'高等级助战')
                self.assertEqual((p.own,p.borrowed_role),(True,'castoria'))
                with patch.object(p,'_can_switch',return_value=False),patch.object(p,'saved_party') as fallback:
                    self.assertEqual(p.formation(None),[])
                    fallback.assert_not_called()
                p.tries=10
                with patch.object(p,'_portraits',return_value=()):
                    self.assertEqual(p.choose(caster,None)[0][1],None)
            for bad in (dict(waves=2),dict(end=[['x','caster',700000]]),dict(war=301),dict(section=8)):
                with patch.object(p,'BOSSES',{key:dict(boss,**bad)}):
                    p.tries=0
                    self.assertEqual(p.choose([],None)[0][1],'rider')

    def test_finale_single_rider_precedes_berserker_and_ignores_aoe(self):
        bosses={'1000831-1':dict(waves=1,end=[['target','caster',700000]])}
        units=[('奥斯曼狄斯','光辉之大复合神殿','rider','single'),
               ('坂田金时','黄金冲击','berserker','single'),('摩根','业已无法抵达的理想乡','berserker','aoe')]
        def row(i,y,lv):
            n,t,_,_=units[i]
            return [(f'{lv}/{lv}',80,y),(f'从者{n}宝具{t}等级2',245,y+47)]
        with patch.multiple(p,BOSSES=bosses,preferences={},mode='single',enemy='caster',own=False,
                            quest_key='1000831-1',fixed_party=False,tries=0,units=units,borrowed_name='',
                            borrowed_class='',borrowed_role=''),patch.object(p,'_can_switch',return_value=False):
            self.assertEqual(p.choose(row(1,130,120)+row(0,251,90),None)[0][0],'高等级助战')
            self.assertEqual(p.borrowed_name,'奥斯曼狄斯')
            p.tries=5
            self.assertEqual(p.choose(row(1,130,120),None)[0][0],'高等级助战')
            self.assertEqual(p.borrowed_name,'坂田金时')
            p.tries=9
            self.assertEqual(p.choose(row(2,130,120),None)[0][0],'翻页找输出')


def future(phase):
    return dict(war=108,title='未来',section=12,phase=phase,total=2,waves=1,
                end=[['魔神王','beastI',1500000 if phase==2 else 1000000]])


class FutureTests(unittest.TestCase):
    def setUp(self):
        quests={i:dict(war=108,section=12,title='未来',spot='玉座',phases=[1,2])
                for i in ('1000819','1000825')}
        bosses={f'{i}-{phase}':future(phase) for i in quests for phase in (1,2)}
        bosses['1000825-1'].update(waves=0,end=[])
        self.ctx=patch.multiple(p,QUESTS=quests,BOSSES=bosses,PHASE_SPOTS={},preferences={},
                                mode='aoe',quest_key='',scene_key='',waves=0,enemy='',tries=0,
                                borrowed_role='',borrowed_name='',borrowed_class='',borrowed_levels=(),
                                own=False,fixed_party=False,_can_switch=lambda:True,_ibuki_ready=lambda:True)
        self.ctx.start()
        self.addCleanup(self.ctx.stop)

    def plan(self,phase=2):
        with patch.object(p,'_progress',return_value=phase):
            p.plan([('终局特异点',630,32),('未来',555,86),('第12节',415,133),('玉座',209,292)],None,(418,75))

    def test_opening_skips_guest_battery_and_nps_but_allows_regular_cards(self):
        import portable_vision as vision
        import portable_skills as skills
        from test_portable import sample_hand
        from test_borrowed_portable import board
        self.plan(1)
        im,rows=sample_hand()
        with patch.object(vision,'np_slots',return_value=[0,1,2]) as nps:
            cards=vision.decide(rows,im,quest=p.quest_key,role='single')
            self.assertEqual(len(cards),3)
            self.assertTrue(all(label=='普通指令卡' for label,x,y in cards))
            nps.assert_not_called()
            self.assertEqual(vision.decide(rows+[('圣晶石',378,230)],im,quest=p.quest_key),[])
        p.borrowed_name='坂田金时'
        p.borrowed_class='berserker'
        p.borrowed_role='single'
        im,rows=board(percent=70,wave='1/1')
        self.assertFalse(skills.SkillPlan().decide(rows,im,1))
        p.quest_key=''
        self.assertTrue(skills.SkillPlan().decide(rows,im,1))

    def test_opening_future_waits_for_charge_and_never_uses_the_duel_rule(self):
        import auto_grind as g
        self.plan(1)
        self.assertEqual(p.quest_key,'solomon/12-1')
        self.assertEqual(p.scene_key,p.quest_key)
        self.assertTrue(p.goetia_opening(p.quest_key))
        self.assertFalse(p.goetia_duel())
        self.assertEqual(p.encounter(p.quest_key),future(1))
        cards=[('石兵八阵',385,113),('就绪宝具',523,113)]
        self.assertEqual(g.reserve_np(cards,3,False,'single',True),[])
        self.plan()
        self.assertFalse(p.goetia_opening(p.quest_key))
        self.assertTrue(p.goetia_duel())
        self.assertEqual(g.reserve_np(cards,3,False,'single',True),cards)
        for bad in (dict(war=308),dict(section=13),dict(title='未来之星'),
                    dict(waves=2),dict(end=[['魔神王','beastI',1500000]])):
            with patch.dict(p.BOSSES,{'1000819-1':dict(future(1),**bad)}):
                self.plan(1)
                self.assertFalse(p.goetia_opening(p.quest_key))
                self.assertFalse(p.encounter('solomon/12-1'))
        with patch.dict(p.BOSSES,{'1000825-1':future(2)}):
            self.plan(1)
            self.assertFalse(p.goetia_opening(p.quest_key))

    def test_future_keeps_shared_fight_without_inventing_a_quest_id(self):
        self.plan()
        self.assertEqual((p.quest_key,p.scene_key),('solomon/12-2',)*2)
        self.assertEqual((p.mode,p.enemy,p.waves),('single','beastI',1))
        self.assertTrue(p.goetia_duel())
        self.assertEqual(p.encounter(p.quest_key),future(2))
        self.assertNotIn(p.quest_key,p.BOSSES)
        for changed in (dict(own=False,fixed_party=True),dict(preferences={'mode':'farm'}),
                        dict(preferences={'support':'single'}),dict(preferences={'enemy':'beastI'}),
                        dict(quest_key='1000819-1'),dict(enemy='caster'),dict(mode='aoe')):
            with patch.multiple(p,**changed):
                self.assertFalse(p.goetia_duel())
        self.plan(1)
        self.assertFalse(p.goetia_duel())
        p.BOSSES['1000825-2']['end'][0][2]=1000000
        self.plan()
        self.assertFalse(p.goetia_duel())
        self.assertFalse(p.encounter('solomon/12-2'))

    def test_future_only_borrows_caster_with_matching_np(self):
        self.plan()
        units=[('坂田金时','黄金冲击','berserker','single'),
               ('阿尔托莉雅卡斯特','承继宿愿希望之剑','berserker','single'),
               ('阿尔托莉雅卡斯特','环抱着你的希望之星','caster','support')]
        def row(i):
            n,t,_,_=units[i]
            return [('100/100',80,130),(f'从者{n}宝具{t}等级2',245,177)]
        with patch.object(p,'units',units),patch.object(p,'tab_x',return_value=257):
            self.assertEqual(p.choose(row(0),None),[('查找术呆',257,77)])
            self.assertEqual(p.choose(row(1),None)[0][0],'翻页找输出')
            p.tries=9
            self.assertFalse(p.choose(row(0),None))
            self.assertEqual(p.choose(row(2),None)[0][0],'高等级助战')
            self.assertTrue(p.own)
            self.assertEqual(p.borrowed_role,'ibuki_castoria')

    def test_defense_charge_uses_observed_np_and_targets_castoria(self):
        ready={45,97,150,235,288,341,426,478,532}
        def sequence(readings):
            buttons=ready.copy()
            actions=[]
            for pct in readings:
                step=tactics.defense_charge(buttons,pct)
                if step:
                    buttons.remove(step[0])
                    actions.append((step[0],step[2]))
            return actions
        self.assertEqual(sequence([0,30,60,80,90,100]),
                         [(235,2),(426,None),(478,2),(341,None),(288,None)])
        self.assertEqual(sequence([70,100]),[(235,2)])
        self.assertEqual(sequence([100]),[])
        self.assertIsNone(tactics.defense_charge({45,97,150,532},77))

    def test_only_protection_first_even_with_a_critical_chain(self):
        cards=[('石兵八阵',385,113),('就绪宝具',523,113),('伊吹御灵·八脉怒涛',246,113)]
        self.assertEqual(tactics.future_nps(1,cards,{}),cards[1:2])
        self.assertIsNone(tactics.future_nps(1,cards[:1],{}))
        self.assertEqual(tactics.future_nps(1,[],{523:1}),[])
        self.assertIsNone(tactics.future_nps(1,cards,{77:1,231:2,384:3}))
        for turn in (2,3):
            self.assertEqual(tactics.future_nps(turn,cards,{}),[])
        self.assertEqual(tactics.future_nps(4,cards,{}),cards)

    def test_resistance_turns_still_cover_water_ibuki(self):
        import auto_grind as g
        import numpy as np
        self.plan()
        p.own=True
        p.borrowed_role='ibuki_castoria'
        im=np.zeros((432,768,3),np.uint8)
        im[335:362]=255
        names=['等级90伊吹童子','诸葛孔明','阿尔托莉雅']
        with patch.multiple(g,skill_times={},pending=None,ibuki_front=False,master_plan=None,
                            frontline_names=lambda _:names,identify_third=lambda _:'术呆',
                            charge_digits=lambda a,i:{}):
            def cover(t=2):
                return g.ibuki_team(im,[1,1,1],[0,1],False,guard_turn=t)
            self.assertTrue(g.future_team())
            self.assertEqual(cover(),[('技能军师的忠言',288,349)])
            self.assertIsNone(g.pending)
            self.assertEqual(cover(),[('技能术呆蓝放',532,349)])
            self.assertEqual(g.pending[0],0)
            self.assertFalse(cover())
            im[335:362,275:301]=0
            im[335:362,519:545]=0
            g.skill_times.clear()
            self.assertFalse(cover(3))
            im[335:362]=255
            names[0]='太空埃列什基伽勒'
            self.assertFalse(cover())
            names[0]='伊吹童子'
            names[1]='其他'
            with patch.object(g,'guest_badge',side_effect=AssertionError('no relay on guard turns')):
                self.assertFalse(cover())
            names[1]='诸葛孔明'
            with patch.object(p,'quest_key','other'):
                self.assertFalse(cover())
            with patch.object(g,'ibuki_cleanup',side_effect=AssertionError('no cleanup on guard turns')), \
                 patch.object(g,'charge_estimates',side_effect=AssertionError('no battery estimate')):
                self.assertEqual(cover(3),[('技能军师的忠言',288,349)])
                self.assertEqual(cover(3),[('技能术呆蓝放',532,349)])

    def test_defensive_charge_and_association_use_slot_three(self):
        import auto_grind as g
        import numpy as np
        self.plan()
        p.own=True
        p.borrowed_role='ibuki_castoria'
        frame=np.zeros((432,768,3),np.uint8)
        frame[335:362,222:248]=255
        frame[408,478:545,2]=255
        names=('伊吹童子','诸葛孔明','阿尔托莉雅')
        with patch.multiple(g,skill_times={},pending=None,ibuki_front=False,master_plan=None,
                            frontline_names=lambda _:names,identify_third=lambda _:'术呆',
                            charge_digits=lambda a,i:{}):
            self.assertTrue(g.future_team())
            def act(ready):
                return g.ibuki_team(frame,[1,1,1],ready,False,protect=True)
            self.assertEqual(act([0]),[('技能孔明单充',235,349)])
            self.assertEqual(g.pending[0],2)
            self.assertEqual(act([0]),[('展开御主技能',716,185)])
            self.assertEqual(g.master_plan[:2],(596,2))
            self.assertEqual(g.master_plan[3],'charge_only')
            self.assertEqual(act([0,2]),[])
            with self.assertRaises(g.TacticHandoff):
                act([0])
            with patch.object(g,'frontline_names',return_value=('伊吹童子','玛修','阿尔托莉雅')):
                with self.assertRaises(g.TacticHandoff):
                    act([2])

    def test_stale_hand_cannot_approve_an_unprotected_attack(self):
        import auto_grind as g
        cards=[('就绪宝具',523,113),('伊吹御灵·八脉怒涛',246,113)]
        with patch.object(g,'skill_times',dict(future_turn=1,future_stamp=80)), \
             patch.object(g.time,'monotonic',return_value=85):
            self.assertEqual(g.future_hand(cards,{}),(cards[:1],True))
            with self.assertRaises(g.TacticHandoff):
                g.future_hand(cards[1:],{})
            g.skill_times['future_turn']=3
            self.assertEqual(g.future_hand(cards,{}),([],False))
            g.skill_times['future_stamp']=70
            with self.assertRaises(g.TacticHandoff):
                g.future_hand(cards,{})

    def test_turn_number_requires_consensus(self):
        import auto_grind as g
        import numpy as np
        from unittest.mock import Mock
        frame=np.zeros((432,768,3),np.uint8)
        frame[52:62,549:551]=230
        mock=Mock()
        with patch.object(g,'ocr',mock,create=True),patch.object(tactics,'pic',return_value=frame):
            self.assertEqual(g.future_turn(frame),1)
            mock.text_rec.assert_not_called()
            later=frame.copy()
            later[52:62,541:543]=230
            mock.text_rec.return_value=([('11回合',.99)]*2,None)
            self.assertEqual(g.future_turn(later),11)
            mock.text_rec.return_value=([('2回合',.98),('4回合',.99)],None)
            with self.assertRaises(g.TacticHandoff):
                g.future_turn(later)
