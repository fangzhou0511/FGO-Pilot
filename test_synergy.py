"""Cross-servant NP preparation. No templates or connection required."""
import tempfile
import unittest
from unittest.mock import patch

import borrowed_skills as b
import party_ai as party
import tactics
from session_state import Session


class Synergy(unittest.TestCase):
    def test_talos_wait_for_attack_resist_removal(self):
        import auto_grind as g
        with patch.object(party,'quest_key','3000603-2'),patch.object(g,'skill_times',{}), \
             patch.object(g,'future_turn',side_effect=[1,2,3]):
            for _ in range(2):
                self.assertTrue(g.wait_opening(object()))
                self.assertFalse(g.reserve_np([('单体宝具',523,113)],3,False,'single',True))
            self.assertFalse(g.wait_opening(object()))
            self.assertFalse(g.wait_opening())
            party.quest_key='3000603-3'
            g.skill_times.clear()
            self.assertFalse(g.wait_opening())

    def test_guest_label_baseline(self):
        rows=[('客将从者',190,138),('从者',165,180),('宫本武藏',247,175),
              ('宝具',165,200),('六道五轮·俱利伽罗天象等级5',313,198)]
        with patch.multiple(party,quest_key='3000602-2',preferences={},mode='single',
                            borrowed_name='',borrowed_class='',borrowed_role='',tries=0,own=False):
            self.assertEqual(party.choose(rows,None),[('剧情助战',324,168)])
            self.assertEqual(party.borrowed_name,'宫本武藏')
            self.assertEqual(party.choose(rows[:-1],None),[])
            self.assertEqual(party.choose(rows+[('取消',260,300)],None),[])

    def test_farm_ibuki_waver_with_damage_guest(self):
        import auto_grind as g
        import numpy as np
        im=np.full((432,768,3),255,np.uint8)
        names=('等级90伊吹童子','诸葛孔明','吉尔伽美什')
        with patch.object(g,'ocr',create=True) as reader,patch.object(party,'quest_key',''), \
             patch.object(party,'borrowed_name',''),patch.object(party,'borrowed_role','aoe'), \
             patch.object(party,'preferences',{'mode':'farm'}), patch.object(g,'stage',return_value=3), \
             patch.object(g,'frontline_names',return_value=names) as labels, \
             patch.object(g,'charge_estimates',return_value={0:90}) as gauge, \
             patch.object(g,'skill_times',{45:100}),patch.object(g,'pending',None):
            reader.text_rec.return_value=([('狂战士',.95)],)
            def step():return g.farm_links(im,[.8,.7,.2],[0] if gauge.return_value[0]==100 else [],101)
            self.assertEqual(step()[0][1],341)
            gauge.return_value={0:100}
            self.assertEqual(step()[0][1],97)
            self.assertEqual(g.pending[0],0)
            gauge.return_value={0:80}
            self.assertEqual(step()[0][1],235)
            self.assertEqual(step()[0][1],150)
            labels.return_value=('伊吹童子','','吉尔伽美什')
            self.assertIsNone(step())
            g.skill_times.clear()
            self.assertEqual(step()[0][1],45)
            reader.text_rec.return_value=([('剑士',.98)],)
            self.assertIsNone(step())

    def test_farm_links_recheck_each_partner(self):
        import auto_grind as g
        import numpy as np
        im=np.full((432,768,3),255,np.uint8)
        with patch.object(g,'ocr',create=True) as reader,patch.object(party,'quest_key',''), \
             patch.object(party,'preferences',{'mode':'farm'}),patch.object(party,'own',False), \
             patch.object(party,'borrowed_name','坂田金时'),patch.object(party,'borrowed_role','single'), \
             patch.object(g,'guest_badge',return_value=True) as badge,patch.object(g,'stage',return_value=3), \
             patch.object(g,'frontline_names',return_value=('伊吹童子','诸葛孔明','坂田金时')), \
             patch.object(g,'charge_estimates',return_value={0:80,1:20,2:70}), \
             patch.object(g,'skill_times',{45:99,341:99}),patch.object(g,'pending',None), \
             patch.object(g,'read_guest',return_value=b.KINTOKI),patch.object(g,'borrowed_step',return_value=[('协同',235,349)]) as plan:
            reader.text_rec.return_value=([('狂战士',.95)],)
            self.assertEqual(g.farm_links(im,[1,1,1],[],100)[0][0],'协同')
            self.assertTrue(plan.call_args.kwargs['waver'])
            badge.return_value=False
            self.assertEqual(g.farm_links(im,[1,1,1],[],100)[0][1],235)
            self.assertEqual(g.pending[0],0)
            plan.assert_called_once()
            party.quest_key='special'
            self.assertIsNone(g.farm_links(im,[1,1,1],[],100))

    def test_support_np_title_is_unique_within_exact_name(self):
        with patch.object(party,'units',[('吉尔伽美什','天地乖离开辟之星','archer','aoe'),
                                         ('吉尔伽美什','王之号炮','caster','aoe')]):
            detail='从者吉尔伽美什宝具天地乘离开辟之星等级1'
            self.assertEqual(party._identify(detail),('aoe','archer'))
            self.assertEqual(party._identify('吉尔伽美什宝具天地乘离'),('aoe',''))
            party.units.append(('吉尔伽美什','天地乘离开辟之剑','saber','aoe'))
            self.assertEqual(party._identify(detail),('aoe',''))

    def test_mhx_defence_down_and_attack_after_waver(self):
        key = b.identify('谜之女主角X', 'assassin', '暗匿者等级90女主角X')
        self.assertEqual(key, ('谜之女主角X', 'assassin'))
        self.assertEqual(b.identify('女主角Ｘ', 'assassin', '等级90谜之女主角X'), key)
        self.assertIsNone(b.identify('谜之女主角X', 'assassin', '狂战士等级90女主角X'))
        self.assertIsNone(b.identify('谜之女主角X', 'assassin', '暗匿者等级90女主角X〔Alter〕'))
        self.assertIsNone(b.identify('谜之女主角X', '', '等级90女主角X'))
        self.assertFalse(b.waver_target(key, 'single', 3, [], 69, {1,2,3}))
        self.assertTrue(b.waver_target(key, 'single', 3, [], 70, {1,2,3}))
        self.assertIsNone(b.plan(key, 'single', 3, [], 99, {1,2,3}))
        self.assertIsNone(b.plan(key, 'single', 1, [2], 100, {1,2,3}))
        self.assertEqual(b.plan(key, 'single', 3, [2], 100, {1,2,3}),
                         (1, b.PREFIX+'支援炮击XEX'))
        self.assertEqual(b.plan(key, 'single', 3, [2], 100, {2,3}),
                         (3, b.PREFIX+'银河流星剑XEX'))
        self.assertIsNone(b.plan(key, 'single', 3, [2], 100, {2}))

    def test_mhx_qualified_titles_include_ex_in_the_skill_name(self):
        for name, rank in [('支援炮击XEX', 'EX'), ('银河流星剑XEX', 'A')]:
            def matches(s):
                return b.matches(b.PREFIX + name, [(s,265,148),('充能时间7',545,147)])
            self.assertTrue(matches(name + ' ' + rank + ' 等级10'))
            self.assertTrue(matches(name + ' 等级10'))
            self.assertFalse(matches(name[:-3] + ' ' + rank + ' 等级10'))
            self.assertFalse(matches(name + '（伪） ' + rank))
            self.assertFalse(matches(name[:-2] + ' 等级10'))
            self.assertFalse(matches('剑士之星 C++ 等级10'))

    def test_prologue_arts_before_second_np(self):
        xs=tactics.XS
        roles=dict(zip(xs,['helper']*3+['attacker']*2))
        colors=dict(zip(xs,'GBBBG'))
        crits=dict(zip(xs,(0,20,10,20,10)))
        values=dict(zip(xs,(.5,.9,.8,1.4,1.1)))
        def choose():
            return tactics.duo_arts((231,691,537),roles,colors,crits,values)
        self.assertEqual(choose(),(384,231,537))
        crits[691]=80
        self.assertFalse(choose())
        crits[691]=10
        colors[537]='G'
        self.assertFalse(choose())

    def test_prologue_fallback_names_and_break_bar(self):
        import auto_grind as g
        import numpy as np
        from types import SimpleNamespace
        im=np.zeros((432,768,3),np.uint8)
        def recognize(crops):
            if len(crops)==2:return ([('玛修',.92),('达·芬奇',.96)],)
            return ([('皇女',.92),('皇女',.91),('皇',.96)],)
        fake=SimpleNamespace(text_rec=recognize)
        with patch.object(g,'ocr',fake,create=True),patch.object(g,'frontline_names',return_value=('玛修','','')), \
                patch.object(g,'wave_pair',return_value=(1,1)),patch.object(g,'selected_bars',return_value=[300]), \
                patch.object(tactics,'_enemy_bars',return_value=[(96,),(398,)]):
            self.assertEqual(g.prologue_names(im),['玛修','达芬奇'])
            self.assertFalse(g.princess_target(im))
            im[23:30,203:222]=(114,140,10)
            self.assertTrue(g.princess_target(im))
            with patch.object(g,'selected_bars',return_value=[150]):
                self.assertFalse(g.princess_target(im))
            with patch.object(g,'frontline_names',return_value=('','孔明','')):
                self.assertEqual(g.prologue_names(im),['玛修','孔明'])
        self.assertFalse(g.battle_loading(im))
        im[423]=222
        self.assertEqual(g.local_actions(im,False,2),([],True))

    def test_break_tutorial_needs_text_and_visible_close_cross(self):
        import cv2 as cv
        import logic
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        rows=[('在战斗中将出现拥有特殊HP血槽的敌人。',223,336),('Break',268,188),
              ('削减了HP血槽',508,143),('需要多次削减其血槽才可将其击败。',382,366)]
        self.assertFalse(logic.decide(rows,im,6))
        im[6:35,733:762]=220
        for x,y in ((740,754),(754,740)):cv.line(im,(x,13),(y,27),(20,20,20),2,cv.LINE_AA)
        self.assertEqual(logic.decide(rows,im,6),[('关闭多血条说明',747,20)])
        self.assertFalse(logic.decide(rows[:-1],im,6))
        self.assertFalse(logic.decide(rows+[('是否购买',382,230)],im,6))

    def test_fixed_caster_uses_real_slot_and_rechecks_charge(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        def step(ready=(),hp=(.97,0,0)):
            return g.solo_guest_step(im,hp,ready,12)
        with patch.multiple(party,quest_key='3000103-2',borrowed_name='坂田金时',
                            borrowed_class='berserker',own=True), \
                patch.multiple(g,skill_times={},pending=None,bright_button=lambda a,x:True), \
                patch.object(g,'ocr',create=True) as engine, \
                patch.object(g,'charge_estimates',return_value={0:50}) as percent, \
                patch.object(g,'guest_badge',return_value=True) as badge, \
                patch.object(g,'wave_pair',return_value=(1,1)) as wave:
            engine.text_rec.return_value=([('魔术师',.99),('等级80阿维斯布隆',.91)],0)
            self.assertFalse(step(hp=(1,1,0)))
            wave.return_value=(1,2)
            self.assertFalse(step())
            wave.return_value=(1,1)
            badge.return_value=False
            self.assertFalse(step())
            badge.return_value=True
            for cls,conf,name in (('魔术师',.74,'阿维斯布隆'),('狂战士',.99,'阿维斯布隆'),
                                  ('魔术师',.99,'诸葛孔明')):
                engine.text_rec.return_value=([(cls,conf),(name,.99)],0)
                self.assertFalse(step())
            engine.text_rec.return_value=([('魔术师',.99),('等级80阿维斯布隆',.91)],0)
            self.assertEqual(step(),[(b.PREFIX+'高速咏唱',97,349)])
            self.assertFalse(step())
            percent.return_value={0:99}
            self.assertFalse(step())
            percent.return_value={0:100}
            self.assertEqual(step([0]),[(b.PREFIX+'数秘术',45,349)])
            self.assertFalse(step([0]))
            g.skill_times.clear()
            self.assertEqual(step([0]),[(b.PREFIX+'数秘术',45,349)])
            self.assertIsNone(g.pending)
            party.quest_key='3000103-1'
            g.skill_times.clear()
            self.assertFalse(step([0]))

    def test_fixed_caster_confirms_only_the_requested_title(self):
        for title,rank in (('高速咏唱','B+'),('数秘术','B')):
            rows=[(title+rank+'等级10',261,152),('充能时间6',585,152)]
            self.assertTrue(b.matches(b.PREFIX+title,rows))
            self.assertFalse(b.matches(b.PREFIX+'其他',rows))
            self.assertFalse(b.matches(b.PREFIX+title,rows[:1]))

    def test_mash_survival_formation(self):
        import auto_grind as g
        import logic
        rows=[('队伍确认',695,21),('返回',65,25),('单骑出击',384,27),('盾兵',44,128),
              ('能力',110,211),('弱化',110,224),('关',531,409),('开始任务',700,402)]
        for x in (201,321,449,570,690):
            rows.extend([('出击限制',x,213),('仅限特定成员',x,228),('能够出击',x,243)])
        with patch.object(party,'quest_key','3000102-3'),patch.object(
                party,'formation',side_effect=AssertionError('normal party')), \
                patch.object(g,'read',side_effect=lambda f:f):
            action=[('开始任务',700,402)]
            self.assertEqual(logic.launch_formation(rows,None),action)
            self.assertEqual(g.recheck_formation(rows,None),action)
            for i in range(len(rows)):
                self.assertFalse(g.recheck_formation(rows[:i]+rows[i+1:],None))
            for cover in ('攻略提示','取消','恢复行动力','圣晶石','是否支付'):
                self.assertFalse(g.recheck_formation(rows+[(cover,381,183)],None))
            party.quest_key='3000102-2'
            self.assertFalse(logic.launch_formation(rows,None))

    def test_solo_name_retry_on_snow(self):
        import auto_grind as g
        import numpy as np
        frame=np.zeros((432,768,3),np.uint8)
        with patch.object(party,'quest_key','3000102-3'),patch.object(g,'pending',None), \
                patch.object(g,'skill_times',{}),patch.object(g,'bright_button',return_value=True), \
                patch.object(g,'ocr',create=True) as engine:
            engine.text_rec.side_effect=[
                ([('再级35玛修',.74),('',0),('',0)],0),([('玛修',.99),('',0)],0)]
            self.assertEqual(g.mash_survival(frame,(.95,0,0),8),[('技能玛修防护',45,349)])

    def test_mash_survival_protects_only_mash(self):
        import auto_grind as g
        def step(hp=(1,0,0)):
            return g.mash_survival(None,hp,8)
        with patch.object(party,'quest_key','3000102-3'),patch.object(g,'pending',None), \
                patch.object(g,'skill_times',{}),patch.object(g,'bright_button',return_value=True), \
                patch.object(g,'prologue_names',return_value=('等级70玛修','')) as names:
            self.assertFalse(step((1,1,0)))
            self.assertFalse(step((0,0,0)))
            names.return_value=('等级90诸葛孔明','','')
            self.assertFalse(step())
            names.return_value=('等级70玛修','','')
            self.assertEqual(step(),[('技能玛修防护',45,349)])
            self.assertIsNone(g.pending)
            self.assertEqual(step(),[('技能玛修补充',97,349)])
            self.assertEqual(g.pending,(0,8))
            self.assertFalse(step())
            party.quest_key='3000103-2'
            g.skill_times.clear()
            self.assertFalse(step())

    def test_fixed_guest_pair_rechecked_on_fresh_frame(self):
        import auto_grind as g
        import logic
        rows=[('队伍确认',695,21),('返回',65,25),('双人战',384,27),
              ('盾兵',44,128),('魔术师',164,126),('40级',54,322),('90级',173,322),
              ('出击成员固定',81,213),('出击成员固定',201,213),
              ('关',531,409),('战斗开始',700,402)]
        for x in (321,449,570,690):
            rows.extend([('只有助战',x,220),('可以出击',x,236)])
        with patch.object(party,'quest_key','3000007-1'),patch.object(
                party,'formation',side_effect=AssertionError('normal party')), \
                patch.object(g,'read',side_effect=lambda f:f):
            action=[('开始任务',700,402)]
            self.assertEqual(logic.launch_formation(rows,None),action)
            self.assertEqual(g.recheck_formation(rows,None),action)
            for i in range(len(rows)):
                self.assertFalse(g.recheck_formation(rows[:i]+rows[i+1:],None))
            for cover in ('是否支付','攻略提示','取消','恢复行动力','圣晶石'):
                self.assertFalse(g.recheck_formation(rows+[(cover,381,183)],None))
            party.quest_key='3000006-1'
            self.assertFalse(logic.launch_formation(rows,None))

    def test_second_guest_is_damage_dealer(self):
        import numpy as np
        from pathlib import Path
        im=np.zeros((432,768,3),np.uint8)
        owners=dict(zip(tactics.XS,[1,1,1,1,2]))
        for x in tactics.XS:im[257:293,x-29:x+4,2]=220 if owners[x]==1 else 82
        with patch.object(tactics,'SAMPLES',Path('missing-test-input')):
            roles=tactics.card_roles(im,owners,'prologue_pair',local=True)
            self.assertEqual(list(roles.values()),['helper']*4+['attacker'])
            im[257:293,48:81,2]=81
            self.assertFalse(any(tactics.card_roles(im,owners,'prologue_pair',local=True).values()))

    def test_prologue_pair_preserves_vinci_burst(self):
        import numpy as np
        import auto_grind as g
        im=np.zeros((432,768,3),np.uint8)
        im[334:366,:365]=255
        pct={1:50}
        with patch.multiple(g,skill_times={},pending=None,master_plan=None,
                            frontline_names=lambda _:('等级40玛修','90达芬奇',''),
                            guest_badge=lambda a,i:i<2,princess_target=lambda _:True,
                            charge_estimates=lambda a,r,s:pct,wave_pair=lambda a:(1,2)), patch.object(
                                party,'quest_key','3000007-1'):
            step=lambda ready=():g.prologue_step(im,[1,1,0],ready,False,4)
            self.assertEqual(step(),[('锁定皇女',224,24)])
            self.assertEqual(step(),[('技能达芬奇自充',341,349)])
            pct[1]=90
            self.assertEqual(step(),[('技能玛修补充',97,349)])
            self.assertEqual(g.pending,(1,4))
            self.assertEqual(step([1]),[('技能达芬奇宝威',235,349)])
            self.assertEqual(step([1]),[('技能玛修防护',45,349)])
            self.assertEqual(step([1]),[])
            with patch.object(g,'wave_pair',return_value=(1,1)):
                im[42:51,247:258]=(0,170,255)
                self.assertEqual(step([1]),[])
                im[42:51,258:269]=(0,170,255)
                self.assertEqual(step([1]),[('技能术达芬奇持续充能',288,349)])
                self.assertEqual(step([1]),[])
                g.skill_times.pop(288)
                im[42:51,247:280]=(0,0,245)
                self.assertEqual(g.prologue_step(im,[0,1,0],[],False,5),[('技能术达芬奇持续充能',288,349)])
            g.skill_times.clear()
            party.quest_key='3000006-1'
            self.assertEqual(step([1]),[])
            cards=[('就绪宝具',385,113)]
            self.assertEqual(g.reserve_np(cards,1,False,''),[])
            self.assertEqual(g.reserve_np(cards,1,False,'',True),cards)
            self.assertEqual(g.reserve_np(cards,1,False,'',rescue=True),cards)
            self.assertEqual(g.reserve_np(cards,3,False,''),cards)
            party.quest_key='3000005-1'
            self.assertEqual(step([1]),[('技能达芬奇宝威',235,349)])
            self.assertEqual(g.prologue_step(im,[1,1,1],[1],False,7),[])
            with patch.object(g,'frontline_names',return_value=('玛修','诸葛孔明','')):
                self.assertEqual(step(),[])
            party.quest_key='3000004-1'
            self.assertIsNone(step())

    def test_eresh_inherits_arts_buff_after_ibuki_leaves(self):
        import numpy as np
        import auto_grind as g
        im=np.zeros((432,768,3),np.uint8)
        im[333:367,:555]=232
        names=('等级90太空埃列什基伽勒','90诸葛孔明','90阿尔托莉雅')
        with patch.multiple(g,skill_times={},pending=None,ibuki_front=True,master_plan=None,
                            frontline_names=lambda _:names,guest_badge=lambda a,i:i==2,
                            castoria_evidence=lambda a,n:n.endswith('阿尔托莉雅'),
                            tactical_wave=lambda _:3,lineup=lambda _:True,
                            charge_estimates=lambda a,r,s:{0:80}), patch.multiple(
                party,own=True,borrowed_role='ibuki_castoria',borrowed_class='caster',
                borrowed_levels=(10,10,10),_ibuki_ready=lambda:True,fixed_party=False,
                quest_key='solomon/12-2',preferences={}):
            def step(ready):
                return g.ibuki_team(im,[1,1,1],ready,False)
            self.assertEqual(step([1,2]),[('技能术呆群充',426,349)])
            self.assertFalse(g.ibuki_front)
            self.assertEqual(step([1,2]),[('技能术呆单充',478,349)])
            self.assertEqual(g.pending[0],0)
            self.assertEqual(step([0,1,2]),[('技能术呆蓝放',532,349)])
            self.assertEqual(g.pending[0],0)
            self.assertEqual(step([0,1,2]),[('技能孔明宝威',235,349)])
            self.assertIsNone(step([0,1,2]))
            self.assertTrue(g.eresh_relay_active())
            g.skill_times.pop(478)
            with patch.object(party,'borrowed_levels',()):
                self.assertIsNone(step([1,2]))
            g.skill_times.clear()
            im[330:370,:555]=0
            self.assertIsNone(step([0,1,2]))
            im[330:370,:555]=232
            for change in (dict(guest_badge=lambda a,i:False),dict(lineup=lambda a:False),
                           dict(castoria_evidence=lambda a,n:False),
                           dict(frontline_names=lambda _:('埃列什基伽勒',*names[1:])),
                           dict(frontline_names=lambda _:(names[0],'梅林',names[2]))):
                with patch.multiple(g,**change):
                    g.skill_times.clear()
                    self.assertIsNone(step([0,1,2]))
                    self.assertFalse(g.eresh_relay_active())

    def test_eresh_relay_np_order_is_local_to_the_verified_hand(self):
        import auto_grind as g
        from time import monotonic
        cards=[('石兵八阵',385,113),('兽冠',246,113),('就绪宝具',523,113)]
        with patch.multiple(g,skill_times={}), patch.multiple(party,quest_key='solomon/12-2'):
            def order(wave=3):
                return g.reserve_np(cards,wave,True,'ibuki_castoria',intact=False)
            self.assertEqual(order(),cards)
            g.skill_times['eresh_relay']=(party.quest_key,monotonic())
            self.assertEqual(order(),[cards[0],cards[2],cards[1]])
            self.assertEqual(order(1),cards)
            unknown=[cards[0],('就绪宝具',246,113),cards[2]]
            self.assertEqual(g.reserve_np(unknown,3,True,'ibuki_castoria',intact=False),unknown)
            with patch.object(party,'quest_key','other'):
                self.assertEqual(order(),cards)
            g.skill_times['eresh_relay']=(party.quest_key,monotonic()-20)
            self.assertEqual(order(),cards)

    def test_guest_reread_requires_two_full_names_and_same_level(self):
        import auto_grind as g
        from unittest.mock import Mock
        im=g.np.zeros((432,768,3),g.np.uint8)
        chosen='妖精骑士兰斯洛特'
        noisy='等100妖精骑士兰斯洛持'
        clean='等100'+chosen
        actor=('梅柳齐娜','lancer')
        def read(first=noisy,second=clean,third=clean,score=.85,kind='枪宾',conf=.71,
                 badge=True,strict=False,slot=2):
            engine=Mock()
            engine.text_rec.side_effect=[([(kind,conf),(first,.89)],None),
                                         ([(second,score),(third,.91)],None)]
            with patch.object(g,'ocr',engine,create=True), patch.object(g,'guest_badge',return_value=badge):
                key=g.read_guest(im,slot,chosen,'lancer',require_class=strict)
                return key,engine.text_rec.call_count
        self.assertEqual(read(),(actor,2))
        self.assertEqual(read(first=clean),(actor,1))
        self.assertEqual(read(second='等级100'+chosen,slot=1),(actor,2))
        self.assertEqual(read(kind='枪兵',conf=.98,strict=True,slot=0),(actor,2))
        for case in [dict(first='等级100坂田金时'),dict(first='等级100兰斯洛持'),
                     dict(first='等级100妖精骑士崔斯坦'),dict(score=.72),dict(second=noisy),
                     dict(third=noisy),dict(third='等120'+chosen),dict(first='等90妖精骑士兰斯洛持'),
                     dict(first='妖精骑士兰斯洛持'),dict(badge=False),dict(strict=True),
                     dict(kind='剑士',conf=.98),dict(second='等级100兰斯洛特')]:
            with self.subTest(case=case):
                self.assertIsNone(read(**case)[0])

    def test_lancer_melusine_pairs_stars_with_waver_without_switching_np(self):
        actor=('梅柳齐娜','lancer')
        self.assertEqual(b.identify('妖精骑士兰斯洛特','lancer','枪兵等级100兰斯洛特'),actor)
        self.assertEqual(b.plan(actor,'single',3,[2],100,{1,2,3}),(1,b.PREFIX+'龙之心'))
        self.assertEqual(b.plan(actor,'single',3,[2],100,{2,3}),(2,b.PREFIX+'佩里舞者'))
        self.assertIsNone(b.plan(actor,'single',3,[],35,{2,3}))
        self.assertIsNone(b.plan(actor,'single',3,[2],100,{3}))
        self.assertIsNone(b.plan(actor,'single',1,[2],100,{2,3}))
        self.assertTrue(b.waver_target(actor,'single',3,[2],100,{2,3},boost=True))
        self.assertFalse(b.identify('妖精骑士兰斯洛特','lancer','剑士等级100兰斯洛特'))

    def test_kama_overcharge_needs_a_ready_healthy_assassin(self):
        actor=('迦摩','assassin')
        def target(healthy=True,**kw):
            args=dict(key=actor,role='single',wave=3,ready=[2],percent=100,available={1,3},
                      hp_safe=healthy)
            args.update(kw)
            return b.target_self(**args)
        self.assertEqual(target(),b.PREFIX+'女神的恩惠')
        self.assertEqual(b.targeted_slot(actor),1)
        self.assertFalse(target(False))
        self.assertFalse(target(key=('迦摩','avenger')))
        self.assertFalse(target(wave=1))
        self.assertFalse(target(role='aoe'))
        self.assertFalse(target(ready=[],percent=99))
        self.assertFalse(target(available={1,2,3}))
        self.assertFalse(target(rescue=True))
        self.assertFalse(target(danger=True))
        self.assertFalse(b.target_self(actor,'single',3,[2],100,{1}))
        self.assertEqual(b.plan(actor,'single',3,[2],100,{1,2,3})[0],2)
        self.assertIsNone(b.plan(actor,'single',3,[2],100,{1,3}))
        self.assertEqual(b.plan(actor,'single',3,[],63,{1,3},levels=(10,0,10))[0],3)

    def test_ozymandias_pairs_success_rate_before_privilege(self):
        actor=('奥斯曼狄斯','rider')
        for pct,ready in ((35,[]),(80,[]),(100,[2])):
            args=(actor,'single',3,ready,pct,{1,2,3})
            self.assertEqual(b.plan(*args),(3,b.PREFIX+'太阳神的加护'))
            self.assertFalse(b.master_bridge(*args,waver=True))
            self.assertFalse(b.waver_target(*args))
        self.assertEqual(b.plan(actor,'single',3,[],55,{1,2}),(2,b.PREFIX+'皇帝特权'))
        self.assertEqual(b.plan(actor,'single',3,[2],100,{1,2}),(2,b.PREFIX+'皇帝特权'))
        self.assertEqual(b.plan(actor,'single',3,[2],100,{1,3})[0],1)
        self.assertIsNone(b.plan(actor,'single',3,[2],100,{3}))
        self.assertIsNone(b.plan(actor,'single',1,[],45,{1,2,3}))
        self.assertTrue(b.waver_target(actor,'single',3,[],75,{1,2}))
        self.assertFalse(b.matches(b.PREFIX+'皇帝特权',[('皇帝特权（伪）',320,151),('充能时间',543,149)]))

    def test_archer_charge_depends_on_actual_skill(self):
        chloe=('克洛伊·冯·爱因兹贝伦','archer')
        self.assertEqual(b.charge_amount(chloe,3,'吻魔',30,(1,1,6)),40)
        self.assertTrue(b.waver_target(chloe,'single',3,[],20,{2,3},levels=(1,1,10)))
        self.assertFalse(b.waver_target(chloe,'single',3,[],20,{2,3},levels=(1,1,6)))
        self.assertTrue(b.master_bridge(chloe,'single',3,[],20,{2,3},levels=(1,1,6),waver=True))
        self.assertIsNone(b.plan(chloe,'single',3,[],50,{2,3},levels=(1,1,6)))
        self.assertEqual(b.plan(chloe,'single',3,[],50,{2,3},levels=(1,1,10))[0],3)
        self.assertEqual(b.plan(chloe,'single',3,[2],100,{2,3})[0],2)
        archer=('阿尔托莉雅·潘德拉贡','archer')
        self.assertEqual(b.identify(*archer,'弓兵等级90阿尔托莉雅'),archer)
        self.assertIsNone(b.identify(*archer,'剑士等级90阿尔托莉雅'))
        self.assertIsNone(b.identify(*archer,'魔术师等级90阿尔托莉雅'))
        self.assertIsNone(b.plan(archer,'single',1,[],75,{1,2,3}))
        for pct in (45,70,90):
            args=(archer,'single',3,[],pct,{1,2,3})
            self.assertFalse(b.waver_target(*args))
            self.assertFalse(b.master_bridge(*args,waver=True))
            self.assertEqual(b.plan(*args),(1,b.PREFIX+'夏日水花飞溅！'))
        self.assertTrue(b.waver_target(archer,'single',3,[],75,{2,3}))
        self.assertFalse(b.waver_target(archer,'single',3,[],45,{2,3}))
        self.assertEqual(b.plan(archer,'single',3,[2],100,{2,3}),(3,b.PREFIX+'沙滩之花'))
        self.assertIsNone(b.plan(archer,'single',3,[2],100,{2}))
        orion=('俄里翁','archer')
        self.assertIsNone(b.identify(*orion,'弓兵等级90超人俄里翁'))
        self.assertEqual(b.plan(orion,'single',3,[2],100,{1,2,3}),(1,b.PREFIX+'女神的宠爱'))

    def test_phantasmoon_rechecks_the_two_batteries_before_spending_waver(self):
        actor=b.PHANTASMOON
        self.assertEqual(b.identify('Phantasmoon','pretender','者等级112phantasmoon'),actor)
        self.assertEqual(b.identify('Phantasmoon','','身披角色者等级112Phantasmoon'),actor)
        self.assertIsNone(b.identify('Phantasmoon','pretender','魔术师等级112Phantasmoon'))
        self.assertEqual(b.charge_amount(actor,1,'地球心律',20,(10,7,6)),30)
        self.assertIsNone(b.plan(actor,'single',1,[],67,{1,2,3}))
        self.assertFalse(b.waver_target(actor,'single',3,[],67,{1,2,3}))
        self.assertFalse(b.master_bridge(actor,'single',3,[],67,{1,2,3}))
        self.assertEqual(b.plan(actor,'single',3,[],67,{1,2,3})[0],1)
        self.assertEqual(b.plan(actor,'single',3,[],87,{2,3})[0],2)
        self.assertFalse(b.waver_target(actor,'single',3,[],87,{2,3}))
        self.assertTrue(b.waver_target(actor,'single',3,[],50,{2,3}))
        self.assertTrue(b.master_bridge(actor,'single',3,[],40,{2,3},waver=True))
        self.assertFalse(b.master_bridge(actor,'single',3,[],40,{3},waver=True))
        self.assertIsNone(b.target_self(actor,'single',3,[],99,{3}))
        self.assertIsNone(b.target_self(actor,'single',3,[2],100,{2,3}))
        self.assertEqual(b.target_self(actor,'single',3,[2],100,{3}),b.PREFIX+'Blue Glass Moon')
        self.assertEqual(b.targeted_slot(actor),3)
        self.assertEqual(b.targeted_slot(('摩根','berserker')),2)

    def test_hidden_guest_never_spends_monster_strength_by_icon(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        shared=im[331:365,409:443]
        def matches(a,b):return float(a.shape[:2] in ((59,120),(34,34)))
        with patch.multiple(g,LOCAL_PROFILE=True,match=matches,guest_badge=lambda im,i:i==2,
                            verify_charge=lambda a,r:r,refresh_third=lambda im:None,
                            borrowed_step=lambda *a:[],replacement_skills=lambda *a:[],
                            ibuki_team=lambda *a:None,arts_team=lambda *a:[],lineup=lambda _:False,
                            skill_times={},charged=set(),pending=None,master_plan=None,ibuki_front=False,
                            skills=[('全体攻击提升',426,shared)],frontline_names=lambda _:('','','')), \
             patch.multiple(g.tactics,pic=lambda _:im,gauges=lambda _:([1,1,1],[],False,False)), \
             patch.multiple(party,own=False,borrowed_role='single',borrowed_class='berserker',
                            borrowed_name='坂田金时',quest_key='',fixed_party=False):
            self.assertEqual(g.buffs(im),[])
            self.assertNotIn(426,g.skill_times)
            party.borrowed_name=''
            self.assertEqual(g.buffs(im),[('技能全体攻击提升',426,349)])

    def test_guest_attack_icon_is_not_a_party_buff(self):
        import auto_grind as g
        hp=[1,1,1]
        names=('等级90太空埃列什基伽勒','等级90诸葛孔明','等级120坂田金时')
        with patch.multiple(party,own=False,borrowed_role='single',borrowed_name='坂田金时',
                            borrowed_class='berserker',fixed_party=False,preferences={}), \
             patch.multiple(g,LOCAL_PROFILE=True,guest_badge=lambda im,i:i==2,
                            live_guest_class=lambda im:'berserker',frontline_names=lambda im:names):
            self.assertEqual(g.protected_guests(None,hp),{2})
            self.assertTrue(g.named_front(None,hp))
            with patch.object(g,'guest_badge',side_effect=lambda im,i:i==0):
                self.assertEqual(g.protected_guests(None,hp),{0})
                self.assertFalse(g.named_front(None,hp))
            with patch.object(g,'guest_badge',return_value=False):
                self.assertEqual(g.protected_guests(None,hp),{2})
                self.assertFalse(g.named_front(None,hp))
            for changed in (('',*names[1:]),(names[0],'等级80梅林',names[2]),
                            (*names[:2],'等级90摩根')):
                with patch.object(g,'frontline_names',return_value=changed):
                    self.assertFalse(g.named_front(None,hp))
            self.assertFalse(g.named_front(None,[1,0,1]))
            self.assertFalse(g.protected_guests(None,[1,1,0]))
            with patch.object(party,'borrowed_class','rider'):
                self.assertFalse(g.named_front(None,hp))
            with patch.object(party,'own',True):
                self.assertFalse(g.protected_guests(None,hp))
                self.assertFalse(g.named_front(None,hp))
            with patch.object(party,'fixed_party',True):
                self.assertFalse(g.named_front(None,hp))
            with patch.object(party,'borrowed_name','未登记的从者'):
                self.assertFalse(g.protected_guests(None,hp))

    def test_three_matching_cards_after_np_compare_all_candidates(self):
        from itertools import permutations
        same=(77,231,384)
        roles=dict(zip(tactics.XS,['attacker']*3+['helper']*2))
        owners=dict(zip(tactics.XS,[77,77,77,537,691]))
        # Ibuki has two Arts (40%, 80%) and a Quick (50%). Keep her
        # Brave Chain and spend the higher-value Arts in third position.
        values=tactics.weighted(dict(zip(tactics.XS,[1.4,1.8,.8*1.5,1.65,1.1])),roles)
        for xs in permutations(tactics.XS):
            self.assertEqual(list(tactics.after_np('伊吹御灵·八脉怒涛',same,xs,values,roles,owners)[:2]),
                             [77,231])
        with patch.dict(values,{384:3.5,537:4.1}):
            self.assertEqual(tactics.after_np('黄金冲击',same,tactics.XS,values,roles,owners),[231,384])
        with patch.dict(roles,{537:'attacker'}),patch.dict(owners,{537:77}),patch.dict(values,{537:3.5}):
            self.assertEqual(tactics.after_np('黄金冲击',same+(537,),tactics.XS,values,roles,owners),
                             [231,537])

    def test_single_damage_card_after_np_retains_critical_weight(self):
        xs=[537,231,77,384,691]
        roles=dict(zip(tactics.XS,['helper']*4+['attacker']))
        owners=dict(zip(tactics.XS,[1,1,1,2,3]))
        values=tactics.weighted(dict(zip(tactics.XS,[.8*1.2,1,1,1.5*1.1,.8*1.6])),roles)
        def choose(title='伊吹御灵·八脉怒涛',same=(691,)):
            return tactics.after_np(title,same,xs,values,roles,owners)
        self.assertEqual(choose(),[537,691])
        self.assertEqual(choose('黄金冲击'),[537,691])
        self.assertEqual(choose('石兵八阵',(77,231,384)),[537,691])
        with patch.dict(roles,{384:'attacker'}),patch.dict(owners,{384:3}):
            self.assertEqual(choose('单体宝具',(384,691)),[384,691])
        # If the Quick hit is resisted and a helper has a 40% Arts crit,
        # two helpers now have better expected damage.
        with patch.dict(values,{691:values[691]*.5,231:values[231]*1.4}):
            self.assertNotIn(691,choose())
        # Preserve an existing matched NP Brave Chain, including its order.
        with patch.dict(roles,{537:'attacker',231:'attacker'}),patch.dict(owners,{537:3,231:3}):
            self.assertEqual(choose('单体宝具',(537,231))[:2],xs[:2])

    def test_water_arts_first_wave_keeps_two_large_batteries(self):
        import auto_grind as g
        import numpy as np
        key='1000718-4'
        group=[['敌人','lancer',127346]]*2
        a=np.full((432,768,3),255,np.uint8)
        names=('伊吹童子','诸葛孔明','阿尔托莉雅')
        gauge={0:60,1:0,2:20}
        wave=1
        with patch.multiple(party,BOSSES={key:{'end':group,'waves':3}},quest_key=key,mode='aoe',
                            preferences={},own=True,fixed_party=False,_ibuki_ready=lambda:True,
                            borrowed_role='ibuki_castoria',borrowed_levels=(10,10,10)), \
             patch.multiple(g,skill_times={},pending=None,master_plan=None,ibuki_front=False,
                            frontline_names=lambda _:names,identify_third=lambda _:'术呆',
                            tactical_wave=lambda _:wave,wave_pair=lambda _:(wave,3),
                            charge_estimates=lambda *args:gauge,ibuki_cleanup=lambda *a:False):
            def act(pct):
                gauge[0]=pct
                return g.ibuki_team(a,[1,1,1],[0] if pct==100 else [],False)
            self.assertEqual(act(60)[0][1],45)
            self.assertEqual(act(60)[0][1],478)
            self.assertEqual(g.pending[0],0)
            self.assertEqual(act(80)[0][1],341)
            self.assertEqual(act(90)[0][1],288)
            self.assertEqual(act(100)[0][1],97)
            self.assertEqual(act(100)[0][1],532)
            self.assertFalse(act(100))
            first=g.skill_times.copy()
            wave=2
            self.assertEqual(act(55),[('展开御主技能',716,185)])
            self.assertEqual(g.master_plan[:2],(596,0))
            self.assertEqual(g.master_plan[-1],'charge_only')
            self.assertEqual(act(75)[0][1],426)
            self.assertFalse(act(100))
            wave=3
            self.assertEqual(act(33)[0][1],150)
            self.assertEqual(act(73)[0][1],235)
            self.assertEqual(g.pending[0],0)
            wave=2
            with patch.object(g,'skill_times',first):
                self.assertEqual(act(60)[0][1],150)
                self.assertNotIn(596,g.skill_times)
                self.assertNotIn(426,g.skill_times)

    def test_three_wave_refund_is_independent_of_boss_hp(self):
        key='3000104-1'
        enemies=[['enemy','assassin',hp] for hp in (50778,92954,51938)]
        entry=dict(waves=3,end=enemies)
        with patch.multiple(party,BOSSES={key:entry},quest_key=key,mode='aoe',own=True,
                            preferences={},fixed_party=False,borrowed_role='ibuki_castoria'):
            self.assertFalse(party.durable_ibuki_boss())
            self.assertTrue(party.ibuki_three_waves())
            for changes in (dict(own=False),dict(fixed_party=True),dict(mode='single'),
                            dict(quest_key=''),dict(borrowed_role='aoe'),
                            dict(preferences={'mode':'farm'}),dict(preferences={'support':'single'})):
                with patch.multiple(party,**changes):
                    self.assertFalse(party.ibuki_three_waves())
            for changes in (dict(waves=2),dict(end=enemies[:1]),dict(end=[]),
                            dict(end=enemies+[['unknown','beastII',100]])):
                with patch.dict(entry,changes):
                    self.assertFalse(party.ibuki_three_waves())

    def test_water_opening_rejects_uncertain_plans(self):
        plan=tactics.arts_opening
        pool={150,235,288,341,426,478,596}
        for x in pool-{596}:
            self.assertIsNone(plan(1,pool-{x},60,(30,20)))
        for pct in (59,70,100):
            self.assertIsNone(plan(1,pool,pct,(30,20)))
        self.assertIsNone(plan(1,pool,60,(30,19)))
        self.assertIsNone(plan(2,pool,55,(30,20)))
        self.assertIsNone(plan(2,{150,235,426},55,(30,20)))
        self.assertIsNone(plan(3,pool,60,(30,20)))

    def test_shield_only_spends_a_complete_plan(self):
        pool={235,288,341,426,478,596}
        plan=tactics.shield_charge
        levels=(30,20)
        self.assertIsNone(plan(pool,20,levels,0))
        self.assertIsNone(plan(pool,100,levels,3))
        self.assertIsNone(plan({288,478},69,levels,1))
        self.assertIsNone(plan({478},85,(20,10),1))
        self.assertEqual(plan({478},85,levels,1),(478,'术呆单充',2))
        self.assertEqual(plan({235},70,levels,1),(235,'孔明单充',2))
        self.assertEqual(plan(pool,20,levels,3),(235,'孔明单充',2))
        self.assertEqual(plan(pool,20,levels,1),(341,'军师的指挥',None))
        self.assertEqual(plan({596},80,levels,1),(596,'御主充能',2))

    def test_ibuki_rechecks_only_the_missing_lead_in_a_verified_arts_team(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        with patch.object(g,'ocr',create=True) as reader, \
             patch.multiple(party,own=True,borrowed_role='ibuki_castoria',fixed_party=False,
                            _ibuki_ready=lambda:True), \
             patch.multiple(g,guest_badge=lambda *_:True,castoria_evidence=lambda *_:True,
                            skill_times={},ibuki_front=False):
            duplicates=[('90伊吹童子',.96),('90伊吹童子',.98)]
            lead=('', '等级90诸葛孔明', '等级90阿尔托莉雅')
            reader.text_rec.return_value=duplicates,None
            self.assertEqual(g.recheck_ibuki(im),'90伊吹童子')
            for readings in (duplicates[:1],duplicates+[('90伊吹童子',.96)],
                             [duplicates[0],('80伊吹童子',.96)],
                             [duplicates[0],('90伊吹童子',.85)],
                             [('90阿尔托莉雅',.99)]*2,[('90伊吹童子Alter',.99)]*2,
                             [('伊吹童子',.99)]*2):
                reader.text_rec.return_value=readings,None
                self.assertFalse(g.recheck_ibuki(im))
            with patch.object(g,'frontline_names',return_value=lead), \
                 patch.object(g,'recheck_ibuki',return_value='') as recheck:
                self.assertEqual(g.ibuki_team(im,[1]*3,[0],False),[])
                recheck.assert_called_once()
                self.assertFalse(g.ibuki_front)
                with patch.object(g,'guest_badge',return_value=False):
                    self.assertEqual(g.ibuki_team(im,[1]*3,[0],False),[])
                recheck.assert_called_once()
                with patch.object(g,'frontline_names',return_value=('太空埃列什基伽勒',*lead[1:])), \
                     patch.object(g,'eresh_relay',return_value=[('接替',426,349)]) as relay:
                    self.assertEqual(g.ibuki_team(im,[1]*3,[0],False),[('接替',426,349)])
                    relay.assert_called_once()
                with patch.object(party,'fixed_party',True):
                    self.assertIsNone(g.ibuki_team(im,[1]*3,[0],False))
                recheck.assert_called_once()

    def test_golem_defense_heal_and_strip_have_separate_turn_limits(self):
        skill=tactics.golem_skill
        self.assertEqual(skill('survive',1,[1]*3,[],{},False,{}),596)
        self.assertIsNone(skill('survive',2,[1]*3,[],{2:89},False,{596:1}))
        self.assertEqual(skill('survive',2,[.5,1,.9],[],{},False,{596:1}),650)
        self.assertIsNone(skill('survive',3,[.3,1,.9],[],{},True,{596:1,650:2}))
        self.assertEqual(skill('golem',1,[1]*3,[],{2:80},False,{}),650)
        self.assertIsNone(skill('golem',1,[1]*3,[2],{2:100},False,{}))
        self.assertIsNone(skill('golem',1,[1]*3,[],{2:79},False,{}))
        self.assertEqual(skill('golem',2,[1]*3,[],{},False,{}),544)
        self.assertEqual(skill('golem',4,[.4,1,1],[],{},True,{544:2}),596)
        self.assertEqual(skill('golem',4,[.4,1,1],[],{},True,{544:2,596:4}),650)
        self.assertIsNone(skill('golem',4,[.4,1,1],[],{},False,{544:2,650:4}))
        self.assertEqual(skill('golem',5,[1]*3,[],{},False,{544:2,650:4}),544)
        for tag in ('ivan','tree','kadoc',''):
            self.assertIsNone(skill(tag,1,[.2]*3,[],{2:89},True,{}))
        self.assertIsNone(skill('golem',0,[1]*3,[],{},True,{}))

    def test_golem_menu_does_not_reuse_the_uniforms_target(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        with patch.multiple(g,skill_times={},pending=(1,0),master_plan=None,match=lambda *a:1,
                            wave_pair=lambda _:(1,1),np_obscured=lambda _:False,
                            future_turn=lambda *_:1,charge_estimates=lambda *a:{2:83}), \
             patch.object(tactics,'pic',return_value=im):
            self.assertEqual(g.golem_step(im,'golem',[1]*3,[],False,10),[('展开御主技能',716,185)])
            self.assertIsNone(g.pending)
            self.assertEqual(g.master_plan,(650,None,10,'golem'))
            self.assertTrue({544,596,650}.issubset(g.skill_times))
            self.assertFalse(g.golem_step(im,'golem',[1]*3,[],False,20))
            g.skill_times.clear()
            with patch.object(g,'future_turn',side_effect=g.TacticHandoff('回合不明')):
                self.assertFalse(g.golem_step(im,'survive',[1]*3,[],False,1))
            with patch.object(g,'wave_pair',return_value=(1,2)):
                self.assertFalse(g.golem_step(im,'survive',[1]*3,[],False,1))
            with patch.object(g,'np_obscured',return_value=True):
                self.assertFalse(g.golem_step(im,'survive',[1]*3,[],False,1))

    def test_golem_requires_all_three_icons_and_the_requested_title(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        for x in (544,596,650):
            im[166:168,x-14:x+14]=185
            im[207,x-14:x+14]=165
        im[171:202,580:612]=215
        self.assertEqual(tactics.outfit_slots(im),{596})
        with patch.object(g,'wave_pair',return_value=(1,1)):
            self.assertEqual(g.golem_panel(im,596,'survive'),[('技能御主魔偶防御',596,187)])
            self.assertEqual(g.golem_panel(im,650,'golem'),[('收起御主技能',716,185)])
            self.assertFalse(g.golem_panel(im,596,'ivan'))
            im[166:168,528:562]=0
            self.assertFalse(g.golem_panel(im,596,'golem'))
        def dialog(title):
            rows=[('技能使用',375,108),(title,257,152),('充能时间',571,151),
                  ('取消',255,255),('决定',512,255)]
            return g.skill_dialog([('确认技能',510,254)],rows,'技能御主魔偶防御',1.5)
        self.assertEqual(dialog('魔偶防御等级10'),[('确认技能',510,254)])
        for title in ('灵子转让等级3','魔偶蓄力等级10','魔偶防御（伪）等级10'):
            self.assertEqual(dialog(title),[('取消未发起技能',255,255)])
        self.assertFalse(dialog('消耗圣晶石'))

    def test_purple_bar_warns_about_charge_but_cannot_authorize_cleanup(self):
        import numpy as np
        # Same enemy at any of the three HUD positions. A depleted first
        # bar still has another life, even with a four-digit HP reading.
        with patch.object(party, 'quest_key', '3000115-3'):
            for x in (96,247,398):
                im = np.zeros((432,768,3),np.uint8)
                im[23:30,x-47:x-40] = (164,15,94)
                self.assertEqual(tactics.enemy_gauges(im),(False,False))
                self.assertEqual([i for i,*_ in tactics._enemy_bars(im)],[x])
                self.assertEqual(tactics.cleanup_hp(im,lambda _:self.fail('not a final bar')),0)
                im[43:50,x:x+30] = (15,44,240)
                self.assertEqual(tactics.enemy_gauges(im),(True,False))
                rows=[('还剩1名',556,36),('1,800',x,32)]
                self.assertFalse(tactics.lone_charged_hp(im,rows=rows))
                self.assertFalse(tactics.lone_charged_hp(im,rows=rows,drain=True))
                im[23:30,x-47:x-40] = (23,12,172)
                self.assertEqual(tactics.enemy_gauges(im),(True,True))
                self.assertEqual(tactics.lone_charged_hp(im,rows=rows),1800)

    def test_purple_bar_requires_a_dark_rail_and_adjacent_columns(self):
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        im[43:50,96:149]=(0,0,240)
        im[23:30,49:51]=(167,23,99)
        im[21,:]=255
        self.assertFalse(list(tactics._enemy_bars(im)))
        im[21,:]=0
        im[23:30,50]=0
        im[23:30,51]=(167,23,99)
        self.assertFalse(list(tactics._enemy_bars(im)))
        im[23:30,49:60]=(196,180,245)
        self.assertFalse(list(tactics._enemy_bars(im)))
        im[23:30,49:60]=(167,23,99)
        im[23:30,201:231]=(30,0,170)
        self.assertEqual([x for x,*_ in tactics._enemy_bars(im)],[96,247])
        self.assertEqual(tactics.enemy_gauges(im),(True,False))

    def test_ibuki_rechecks_the_threat_and_castoria_after_each_skill(self):
        import auto_grind as g
        import numpy as np
        key='1000718-1'
        group=[['甲','lancer',139399],['乙','berserker',274427],['丙','lancer',139399]]
        a=np.full((432,768,3),255,np.uint8)
        names=('伊吹童子','诸葛孔明','阿尔托莉雅')
        pct={0:60,1:0,2:20}
        with patch.multiple(party,BOSSES={key:{'end':group}},quest_key=key,mode='aoe',
                            preferences={},own=True,fixed_party=False,_ibuki_ready=lambda:True,
                            borrowed_role='ibuki_castoria',borrowed_levels=(10,10,10)), \
             patch.multiple(g,skill_times={},pending=None,master_plan=None,ibuki_front=False,
                            frontline_names=lambda _:names,identify_third=lambda _:'术呆',
                            tactical_wave=lambda _:3,charge_estimates=lambda *args:pct), \
             patch.object(tactics,'_enemy_bars',return_value=[(96,None,None,False)]) as bars:
            def act(ready=()):
                return g.ibuki_team(a,[1,1,1],ready,True)
            self.assertEqual(act()[0][1],45)  # HP warning alone is insufficient.
            g.skill_times.clear()
            bars.return_value=[(96,None,None,True)]
            for change in (dict(fixed_party=True),dict(preferences={'support':'manual'}),
                           dict(preferences={'mode':'farm'}),dict(quest_key='')):
                with patch.multiple(party,**change):
                    self.assertEqual(act()[0][1],45)
                    g.skill_times.clear()
            self.assertEqual(act()[0][1],341)
            pct[2]=30
            self.assertEqual(act()[0][1],426)
            pct[2]=60
            self.assertEqual(act()[0][1],478)
            self.assertEqual(g.pending[0],2)
            pct[2]=80
            self.assertEqual(act(),[('展开御主技能',716,185)])
            self.assertEqual(g.master_plan[:2],(596,2))
            self.assertEqual(g.master_plan[-1],'charge_only')
            self.assertNotIn('shield_np',g.skill_times)
            self.assertEqual(act((0,2))[0][1],45)
            self.assertEqual(g.skill_times['shield_np'][0],key)
            self.assertNotIn(235,g.skill_times)
            self.assertNotIn(150,g.skill_times)
            cards=[('就绪宝具',x,113) for x in (246,385,523)]
            self.assertEqual([c[1] for c in g.reserve_np(cards,1,True,'ibuki_castoria',True)],
                             [385,523,246])
            bars.return_value*=2
            self.assertEqual(act((0,2)),[('技能孔明宝威',235,349)])
            self.assertEqual(g.pending[0],2)
            self.assertNotEqual(act((0,2)),[('技能孔明宝威',235,349)])

    def test_castoria_still_charges_water_after_a_confirmed_middle_replacement(self):
        import auto_grind as g
        import numpy as np
        a=np.zeros((432,768,3),np.uint8)
        a[335:362,220:360]=255
        a[335:362,465:491]=255
        names=('伊吹童子','太空埃列什基伽勒','阿尔托莉雅')
        with patch.multiple(party,quest_key='1000718-1',mode='aoe',preferences={},own=True,
                            fixed_party=False,_ibuki_ready=lambda:True,borrowed_role='ibuki_castoria',
                            borrowed_levels=(10,10,10)), \
             patch.multiple(g,skill_times={},pending=None,master_plan=None,ibuki_front=False,
                            frontline_names=lambda _:names,identify_third=lambda _:'术呆',
                            tactical_wave=lambda _:3,charge_estimates=lambda *args:{0:85},
                            guest_badge=lambda im,i:i==2):
            def act():
                return g.ibuki_team(a,[1,1,1],[],True)
            with patch.object(g,'guest_badge',return_value=False):
                self.assertIsNone(act())
            self.assertEqual(act(),[('技能术呆单充',478,349)])
            self.assertEqual(g.pending[0],0)
            self.assertFalse(g.ibuki_front)
            self.assertEqual(set(g.skill_times),{478})

    def test_lilith_uses_verified_charge_then_quick_then_charm(self):
        self.assertEqual(b.identify('莉莉丝','berserker','等桑100莉莉丝'),b.LILITH)
        self.assertIsNone(b.identify('莉莉丝','berserker','骑兵等级90莉莉丝'))
        top=(1,1,10)
        for levels,minimum in ((top,20),((10,10,6),30),((10,10,9),24),((),40)):
            need=lambda pct:b.waver_target(b.LILITH,'single',3,[],pct,{3},levels=levels)
            self.assertFalse(need(minimum-1))
            self.assertTrue(need(minimum))
            self.assertFalse(need(minimum+30))
        def step(pct,available,wave=3):
            return b.plan(b.LILITH,'single',wave,[2] if pct>=100 else [],pct,available,levels=top)
        self.assertIsNone(step(100,{1,2,3},1))
        self.assertIsNone(step(49,{1,2,3}))
        self.assertEqual(step(50,{1,2,3}),(3,b.PREFIX+'如丑陋之恋'))
        self.assertEqual(step(100,{1,2,3})[0],3)
        self.assertEqual(step(100,{1,2})[0],2)
        self.assertEqual(step(100,{1})[0],1)
        self.assertIsNone(step(99,{1,2}))

    def test_water_kintoki_party_is_for_confirmed_mixed_waves(self):
        key='1000720-2'
        q=dict(war=107,waves=2,end=[['敌人','saber',232454]])
        with patch.multiple(party,quest_key=key,BOSSES={key:q},mode='single',waves=2,
                            own=False,borrowed_role='single',borrowed_name='坂田金时',
                            borrowed_class='berserker',borrowed_levels=(10,10,10),
                            preferences={},fixed_party=False,_can_switch=lambda:True,
                            _ibuki_ready=lambda:True,_selected=lambda *a:False,
                            _portraits=lambda *a:[1,1]):
            self.assertEqual(party.formation(None),[('切换水伊吹队',474,30)])
            with tempfile.TemporaryDirectory() as folder:
                session=Session(folder)
                session.begin()
                session.sent('高等级助战',party)
                session.sent('开始任务',party)
                self.assertEqual(session.state['party'],'XIV')
                self.assertFalse(session.state['own'])
                self.assertEqual(session.state['role'],'single')
            with patch.multiple(party,borrowed_name='莉莉丝',borrowed_levels=(1,1,10)):
                self.assertTrue(party.ibuki_single_guest())
            for change in (dict(borrowed_class='rider'),dict(borrowed_name='坂田金时〔骑〕'),
                           dict(borrowed_name='莉莉丝',borrowed_levels=(10,10,9)),
                           dict(borrowed_levels=()),dict(borrowed_levels=(10,5,10)),
                           dict(own=True),dict(quest_key=''),dict(mode='aoe'),
                           dict(_ibuki_ready=lambda:False),dict(fixed_party=True),
                           dict(preferences={'support':'single'}),dict(preferences={'mode':'farm'})):
                with patch.multiple(party,**change):
                    self.assertFalse(party.ibuki_single_guest())
            for change in (dict(waves=1),dict(end=q['end']*2),
                           dict(end=[['敌人','foreigner',232454]])):
                with patch.dict(q,change):
                    self.assertFalse(party.ibuki_single_guest())

    def test_water_kintoki_divides_the_batteries(self):
        import auto_grind as g
        import numpy as np
        im=np.full((432,768,3),245,np.uint8)
        state={0:60,1:0,2:20}
        def pct(im,ready,slots=(0,1,2)):
            return {i:state[i] for i in slots}
        labels=['等级90伊吹童子','等级90诸葛孔明','等级120坂田金时']
        with patch.multiple(party,ibuki_single_guest=lambda:True,_ibuki_ready=lambda:True,own=False,quest_key='1000720-2',
                            borrowed_role='single',borrowed_class='berserker',borrowed_name='坂田金时',
                            borrowed_levels=(10,10,10),waves=2), \
             patch.multiple(g,skill_times={},pending=None,master_plan=None,ibuki_front=False,
                            match=lambda *a:1.,lineup=lambda _:False,frontline_names=lambda _:labels,
                            guest_badge=lambda *a:True,charge_estimates=pct,
                            wave_pair=lambda _:(1,2),tactical_wave=lambda _:1), \
             patch.object(g,'ocr',create=True) as ocr,patch.object(g.Path,'is_file',return_value=True), \
             patch.object(tactics,'pic',return_value=im):
            ocr.text_rec.return_value=([('狂战士',.99),('等级120坂田金时',.99)],None)
            def step(ready=()):
                return g.ibuki_team(im,[1,1,1],ready,False)
            self.assertEqual(step(),[('技能水伊吹群攻强化',45,349)])
            self.assertEqual(step(),[('技能双输出军师的指挥',341,349)])
            state.update({0:70,1:10,2:30})
            self.assertEqual(step(),[('技能水伊吹自充',150,349)])
            state[0]=100
            with patch.multiple(party,waves=1,russia_captain=lambda:True), \
                 patch.multiple(g,wave_pair=lambda _:(1,1),skill_times=g.skill_times.copy()):
                self.assertFalse(step((0,)))
                self.assertFalse({97,235,478}&g.skill_times.keys())
                self.assertEqual(g.reserve_np([('就绪宝具',246,113),('就绪宝具',523,113)],
                                              1,False,'single'),[('就绪宝具',246,113)])
                with patch.object(g,'tactical_wave',return_value=3):
                    self.assertEqual(step((0,))[0][1],288)
                    with patch.object(g,'borrowed_step',return_value=[]):
                        self.assertEqual(step((0,2)),[('技能水伊吹蓝红强化',97,349)])
                        self.assertEqual(g.pending[0],2)
            for key in ('3000123-2','3000123-3'):
                with patch.multiple(party,quest_key=key,russia_mixed=lambda:True), \
                     patch.multiple(g,skill_times=g.skill_times.copy(),pending=None):
                    self.assertFalse(step((0,)))
                    self.assertFalse({97,235,478}&g.skill_times.keys())
                    with patch.multiple(g,wave_pair=lambda _:(2,2),tactical_wave=lambda _:3,
                                        borrowed_step=lambda *a,**kw:[]):
                        self.assertEqual(step((0,2))[0][1],288)
                        self.assertEqual(step((0,2)),[('技能水伊吹蓝红强化',97,349)])
                        self.assertEqual(g.pending[0],2)
                with patch.multiple(party,quest_key=key,russia_mixed=lambda:False), \
                     patch.multiple(g,skill_times=g.skill_times.copy(),pending=None):
                    self.assertEqual(step((0,)),[('技能水伊吹蓝红强化',97,349)])
                    self.assertEqual(g.pending[0],0)
            self.assertEqual(step((0,)),[('技能水伊吹蓝红强化',97,349)])
            self.assertEqual(g.pending[0],0)
            self.assertEqual(step((0,)),[])
            self.assertNotIn(235,g.skill_times)
            self.assertNotIn(478,g.skill_times)
            state[0]=40
            with patch.multiple(g,wave_pair=lambda _:(2,2),tactical_wave=lambda _:3):
                self.assertEqual(step(),[('技能双输出军师的忠言',288,349)])
                state[2]=40
                self.assertEqual(step(),[('技能孔明支援金时',235,349)])
                self.assertEqual(g.pending[0],2)
                state[2]=70
                self.assertEqual(step(),[('技能助战·动物会话',478,349)])
                state[2]=100
                self.assertEqual(step((2,))[0][1],532)
                self.assertEqual(step((2,))[0][1],426)
                self.assertFalse(step((2,)))
                self.assertIsNone(g.master_plan)
                with patch.object(party,'borrowed_name','莉莉丝'):
                    labels[2]='等级100莉莉丝'
                    ocr.text_rec.return_value=([('狂战士',.99),(labels[2],.99)],None)
                    for x in (97,426,478,532):g.skill_times.pop(x,None)
                    for x in (532,478,426):
                        self.assertEqual(step((2,))[0][1],x)
                    self.assertEqual(step((2,)),[])
                    self.assertNotIn(97,g.skill_times)
                g.skill_times.clear()
                labels[2]='等级90其他从者'
                self.assertNotEqual(step((2,)),[('技能双输出军师的忠言',288,349)])

    def test_arts_chains_after_castoria_and_during_goetia_resistance(self):
        owners=dict(zip(tactics.XS,[0,1,0,2,0]))
        roles=dict(zip(tactics.XS,['helper','helper','helper','attacker','helper']))
        colors=dict(zip(tactics.XS,'BBRRG'))
        crits={x:0 for x in tactics.XS}
        values=dict(zip(tactics.XS,[1,1,1.5,2,1]))
        def plan(np=(523,),same=(77,384,691)):
            return tactics.defense_arts(np,owners,roles,colors,crits,values,same)
        self.assertEqual(plan(),(231,77))
        self.assertFalse(plan((246,)))
        self.assertFalse(plan((385,)))
        self.assertFalse(plan(()))
        self.assertFalse(plan((385,523,246)))
        self.assertEqual(plan((385,523)),(77,))
        with patch.dict(colors,{231:'G'}):
            self.assertFalse(plan())
        with patch.dict(crits,{537:100}):
            self.assertFalse(plan())
        with patch.dict(colors,{537:'B'}):
            self.assertEqual(set(plan()),{231,537})
            self.assertEqual(set(plan((),())),{77,231,537})
            self.assertEqual(plan((523,246)),(231,))
        with patch.dict(colors,{77:'B',231:'B',691:'B'}):
            self.assertEqual(set(plan((),())),{77,231,691})
            with patch.dict(owners,{231:0}):
                self.assertFalse(plan((),()))
                self.assertFalse(plan())

    def test_quick_and_mighty_apply_crit_once_and_cap_at_100(self):
        power=tactics.first_card_power
        colors={1:'R',2:'G',3:'B'}
        crits={1:100,2:90,3:0}
        values={1:3.,2:.8*1.9,3:1.}
        self.assertAlmostEqual(power((1,2,3),values,crits,colors),4+2.92+2.28)
        self.assertAlmostEqual(power((2,1,3),values,crits,colors),2.6+4.6+2.28)
        colors[1]='B'
        values[1]=2.
        self.assertAlmostEqual(power((2,1,3),values,crits,colors),1.6+2.4+1.68)
        self.assertAlmostEqual(power((1,2,3),values,crits,colors),2+.96*1.9+1.4)

    def test_three_red_vs_guaranteed_damage_critical(self):
        xs=tactics.XS
        faces=dict(zip(xs,[0,1,2,1,0]))
        roles=dict(zip(xs,['helper','attacker','','attacker','helper']))
        values=dict(zip(xs,[1.8031,4.7082,3.04,3.363,2.4966]))
        crits=dict(zip(xs,[30,40,100,0,20]))
        colors=dict(zip(xs,'BRGRR'))
        def pick(enabled):
            return tactics.select(values,faces,crits,colors,roles=roles,bonuses=enabled)
        self.assertEqual(pick(False),(691,537,231))
        self.assertEqual(pick(True),(537,384,231))
        # Invalid card evidence must not enable an inferred Quick bonus.
        colors[384]='unknown'
        self.assertEqual(pick(True),pick(False))

    def test_brave_and_guaranteed_damage_chains(self):
        xs=tactics.XS
        owners=dict(zip(xs,[1,1,1,1,2]))
        colors=dict(zip(xs,'BRBGB'))
        crits=dict.fromkeys(xs,0)
        values=dict(zip(xs,[1.,1.5,1.,.8,1.9]))
        hand=tactics.select(values,owners,crits,colors)
        self.assertEqual({owners[x] for x in hand},{1})
        self.assertEqual({colors[x] for x in hand},{'R','B','G'})
        crits.update({77:100,231:100,384:100})
        self.assertEqual(set(tactics.select(values,owners,crits,colors)),{77,231,384})

    def test_team_arts_requires_multiple_live_enemies(self):
        import numpy as np
        image=np.zeros((432,768,3),np.uint8)
        image[301,537-63,0]=1
        owners=dict(zip(tactics.XS,[2,1,2,1,0]))
        crits=dict(zip(tactics.XS,[40,10,10,20,90]))
        def sim(crop,template):
            if isinstance(template,str):
                return float(template==('red' if crop[0,0,0] else 'blue'))
            return 0.
        def turn():
            return tactics.optimize(image,[],tactics.XS,'red','blue','advantage',
                                    role='ibuki_castoria',ibuki_team=True)[1]
        best=(537,77,691)
        with patch.multiple(tactics,faces=lambda _:owners,rate=lambda _,x:crits[x],sim=sim,
                            pic=lambda _:image,select=lambda *a,**k:best,
                            enemy_gauges=lambda _:(False,False),
                            card_roles=lambda *a,**k:{x:'helper' if owners[x] else '' for x in owners},
                            _enemy_bars=lambda _:iter(range(3))):
            self.assertEqual(turn(),(231,77,691))
            with patch.object(tactics,'_enemy_bars',lambda _:iter(range(1))):
                self.assertEqual(turn(),best)
            with patch.object(tactics,'enemy_gauges',lambda _:(True,False)):
                self.assertEqual(turn(),best)

    def test_three_servant_arts_keeps_ibuki_critical(self):
        owners=dict(zip(tactics.XS,[2,1,2,1,0]))
        roles=dict(zip(tactics.XS,['helper']*4+['attacker']))
        colors=dict(zip(tactics.XS,'BBBRB'))
        values=dict(zip(tactics.XS,[1.4,1.1,1.1,1.8,3.8]))
        crits=dict(zip(tactics.XS,[40,10,10,20,90]))
        def choose(best=(537,77,691)):
            return tactics.team_arts(best,owners,roles,colors,crits,values)
        self.assertEqual(choose(),(231,77,691))
        self.assertFalse(choose((77,384,691)))
        self.assertFalse(choose((77,231,691)))
        for data,change in ((colors,{691:'R'}),(colors,{231:'G'}),(roles,{691:''}),
                            (crits,{537:80}),(crits,{537:30,231:0})):
            with patch.dict(data,change):
                self.assertFalse(choose())

    def test_ibuki_all_helper_hand_builds_arts_for_both_supports(self):
        faces=dict(zip(tactics.XS,[0,1,1,0,0]))
        roles=dict.fromkeys(tactics.XS,'helper')
        colors=dict(zip(tactics.XS,'BRBBB'))
        values=dict(zip(tactics.XS,[1.3,2.25,1.6,1.2,1.3]))
        crits=dict(zip(tactics.XS,[30,50,60,20,30]))
        def choose(nps=(246,)):
            return tactics.helper_arts(nps,faces,roles,colors,crits,values)
        pair=choose()
        self.assertEqual(len(pair),2)
        self.assertEqual(pair[-1],384)
        self.assertEqual({faces[x] for x in pair},{0,1})
        self.assertTrue(all(colors[x]=='B' for x in pair))
        self.assertEqual(len(choose(())),3)
        self.assertFalse(choose((523,)))
        self.assertFalse(choose((385,246)))
        with patch.dict(colors,{384:'R'}):
            self.assertFalse(choose())
        with patch.dict(roles,{77:'attacker'}):
            self.assertFalse(choose())
        with patch.dict(roles,{231:''}):
            self.assertFalse(choose())
        with patch.dict(crits,{231:100}):
            self.assertFalse(choose())
        with patch.dict(crits,{77:100,537:100,691:100}):
            self.assertFalse(choose())

    def test_elite_reinforcements_use_damage_batteries_before_self_charge(self):
        import auto_grind as g
        key='1000718-2'
        group=[['敌人','berserker',65892] for i in range(6)]
        with patch.multiple(party,quest_key=key,mode='aoe',preferences={},fixed_party=False,
                            own=True,borrowed_role='ibuki_castoria',BOSSES={key:dict(waves=1,end=group)}), \
             patch.object(g,'wave_pair',return_value=(1,1)) as pair, \
             patch.object(g,'remaining_enemies',return_value=6) as count:
            self.assertTrue(g.ibuki_reinforcements(None))
            for n in (None,0,2,3,7):
                count.return_value=n
                self.assertFalse(g.ibuki_reinforcements(None))
            count.return_value=4
            for changes in (dict(fixed_party=True),dict(quest_key=''),dict(preferences={'mode':'farm'}),
                            dict(preferences={'support':'single'}),dict(own=False),dict(mode='single')):
                with patch.multiple(party,**changes):
                    self.assertFalse(g.ibuki_reinforcements(None))
            pair.return_value=(1,3)
            self.assertFalse(g.ibuki_reinforcements(None))
            pair.return_value=(1,1)
            group[0][-1]=26170
            self.assertFalse(g.ibuki_reinforcements(None))
        skills={341,235,288,150,97,426,478,532}
        def step(gauge,boost=True):
            return tactics.ibuki_step(0,skills,gauge,team=True,reinforcements=True,np_boost=boost)
        self.assertEqual(step(60),(341,'军师的指挥',None))
        skills.remove(341)
        self.assertEqual(step(70),(235,'孔明单充',0))
        self.assertEqual(step(100),(235,'孔明宝威',0))
        self.assertNotEqual(step(100,False)[0],235)
        skills.remove(235)
        self.assertEqual(step(100),(426,'术呆群充',None))
        skills.remove(426)
        self.assertEqual(step(100),(97,'水伊吹蓝红强化',0))
        skills.remove(97)
        self.assertEqual(step(100),(532,'术呆蓝放',0))
        skills.remove(532)
        self.assertIsNone(step(100))
        self.assertEqual(step(42),(150,'水伊吹自充',None))
        self.assertEqual(tactics.ibuki_step(0,{150,341,235,426},60,team=True)[0],150)

    def test_waver_and_bride_route_the_charge_with_damage_first(self):
        import auto_grind as g
        import numpy as np
        im=np.full((432,768,3),245,np.uint8)
        def plan(gauge,full=False):
            g.skill_times.clear()
            g.skill_times.update(dict.fromkeys((45,97,150,288,341,426,478,532),g.time.monotonic()))
            with patch.object(g,'charge_estimates',return_value={0:100,1:35,2:gauge}):
                return g.combo(im,[1,1,1],[0,2] if full else [0],False)
        with patch.multiple(g,skill_times={},pending=None,master_plan=None,guest_badge=lambda *a:True,
                            identify_third=lambda _:'花嫁尼禄',tactical_wave=lambda _:3,
                            match=lambda a,b:1.0,borrowed_step=lambda *a,**k:[]), \
             patch.object(tactics,'pic',return_value=im), \
             patch.multiple(party,own=False,borrowed_role='single',borrowed_name='尼禄【新娘】'):
            self.assertEqual(plan(85),[('技能孔明支援输出',235,349)])
            self.assertEqual(g.pending[0],2)
            self.assertEqual(plan(100,True),[('技能孔明宝威',235,349)])
            with patch.object(g,'guest_badge',return_value=False):
                self.assertFalse(plan(100,True))
            with patch.object(party,'borrowed_name','尼禄'):
                self.assertFalse(plan(100,True))

    def test_ibuki_conserves_only_one_safe_turn_per_wave(self):
        import auto_grind as g
        from unittest.mock import Mock
        key='1000715-4'
        group=[['甲','rider',172475],['乙','rider',110334]]
        frame=self.last_mob()
        frame[43:50,247:275]=0
        frame[23:30,201:211]=(32,12,200)
        ocr=Mock()
        with patch.multiple(party,BOSSES={key:dict(end=group,waves=3)},quest_key=key,mode='aoe',
                            preferences={},fixed_party=False,own=True,borrowed_role='ibuki_castoria'), \
             patch.object(g,'skill_times',{}),patch.object(g,'ocr',ocr,create=True), \
             patch.object(g,'wave_pair',return_value=(2,3)) as pair:
            def hold(first='13,231',second='13231',count='还剩1名',hp=(.6,.56,.65)):
                ocr.text_rec.return_value=([(count,.99),(first,.99),(second,.96)],None)
                return g.ibuki_cleanup(frame,hp)
            self.assertFalse(hold(count='还剩2名'))
            self.assertFalse(hold(second='1323'))
            self.assertFalse(hold(first='113,231',second='113231'))
            self.assertFalse(hold(hp=(.3,1.,1.)))
            self.assertFalse(hold(first='15,001',second='15001'))
            frame[43:50,247:275]=(30,30,230)
            self.assertFalse(hold())
            frame[43:50,247:275]=0
            for changes in (dict(fixed_party=True),dict(quest_key=''),dict(preferences={'mode':'farm'}),
                            dict(own=False),dict(borrowed_role='castoria')):
                with patch.multiple(party,**changes):
                    self.assertFalse(hold())
            self.assertTrue(hold())
            self.assertFalse(hold())
            self.assertEqual(g.ibuki_hand_hp(frame),13231)
            ocr.text_rec.return_value=([('还剩1名',.99),('13,231',.99),('1,231',.99)],None)
            self.assertFalse(g.ibuki_hand_hp(frame))
            ocr.text_rec.return_value=([('还剩1名',.99),('13,231',.99),('13,231',.99)],None)
            with patch.object(g.time,'monotonic',return_value=g.skill_times['cleanup',2][-1]+9):
                self.assertFalse(g.ibuki_hand_hp(frame))
            pair.return_value=(3,3)
            self.assertFalse(g.ibuki_hand_hp(frame))
            self.assertFalse(hold())
            self.assertTrue(hold('2,782','2782'))

    def test_middle_wave_puts_a_confirmed_ibuki_crit_before_her_np(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        im[23:30,349:441]=(40,5,192)
        for x in (96,287,478):im[386:389,x:x+71]=(234,120,28)
        state={150:35,478:9,341:15,288:20,532:29}
        np_card=[('伊吹御灵·八脉怒涛',246,113)]
        pair=[('普通指令卡',537,300),('普通指令卡',231,300)]
        group=[['敌人A','lancer',98000],['敌人B','lancer',130000]]
        with patch.multiple(party,own=True,borrowed_role='ibuki_castoria',preferences={},
                            BOSSES={'test':dict(end=group,waves=3)},quest_key='test',mode='aoe',fixed_party=False), \
             patch.multiple(g,ibuki_front=True,skill_times=state,wave_pair=lambda a:(2,3),
                            match=lambda *_:.84),patch.object(g.time,'monotonic',return_value=44), \
             patch.object(g,'ocr',create=True) as ocr,patch.object(tactics,'faces',return_value={}), \
             patch.object(tactics,'np_cards',return_value=[231]),patch.object(tactics,'rate',return_value=100):
            def plan(count='还剩1名',hp='93,220',cards=pair):
                ocr.text_rec.return_value=([(count,.99),('93,220',.97),(hp,.98)],None)
                return g.ibuki_prehit(im,np_card,cards)
            self.assertEqual(plan(),pair+np_card)
            with patch.object(party,'BOSSES',{}):self.assertFalse(plan())
            with patch.dict(party.BOSSES['test'],waves=2):self.assertFalse(plan())
            self.assertFalse(plan('还剩2名'))
            self.assertFalse(plan(hp='3,220'))
            self.assertFalse(plan(cards=pair[:1]))
            self.assertFalse(plan(cards=[pair[0]]*2))
            for number in (235,426,596):
                with patch.dict(state,{number:28}):self.assertFalse(plan())
            with patch.dict(state,{150:2}):self.assertFalse(plan())
            with patch.object(tactics,'rate',return_value=30):self.assertFalse(plan())
            with patch.object(g,'match',return_value=.4):self.assertFalse(plan())
            with patch.object(g,'wave_pair',return_value=(2,2)):self.assertFalse(plan())
            with patch.object(party,'fixed_party',True):self.assertFalse(plan())
            with patch.object(party,'preferences',{'support':'castoria'}):self.assertFalse(plan())
            with patch.object(g,'ibuki_front',False):self.assertFalse(plan())
            im[43:50,398:451]=(30,30,246)
            self.assertFalse(plan())

    def test_opening_chain_demands_verified_guest_and_two_advantaged_busters(self):
        best=(384,691,537)
        owners=dict.fromkeys(best,77)
        roles=dict.fromkeys(best,'attacker')
        colors=dict(zip(best,'RBR'))
        def hold(hp=65537,picks=best,weak=best):
            return tactics.guest_opener(hp,picks,owners,roles,colors,set(weak))
        self.assertTrue(hold())
        self.assertFalse(hold(70001))
        self.assertFalse(hold(0))
        self.assertFalse(hold(weak=best[:2]))
        self.assertFalse(hold(picks=(384,691,384)))
        self.assertFalse(hold(picks=(691,384,537)))
        for table,value in ((owners,231),(roles,'helper'),(roles,''),(colors,'G')):
            with patch.dict(table,{537:value}):self.assertFalse(hold())

    def test_opening_enemy_checked_before_attack_and_again_on_hand(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        im[23:30,349:441]=(40,5,192)
        for x in (96,287,478):im[386:389,x:x+71]=(234,120,28)
        state={45:10,341:12}
        labels=('等级90伊吹童子','等级90诸葛孔明','等级120坂田金时')
        with patch.multiple(party,quest_key='stage',waves=3,ibuki_single_guest=lambda:True,
                            borrowed_name='坂田金时',borrowed_class='berserker'), \
             patch.multiple(g,skill_times=state,wave_pair=lambda a:(1,3),guest_badge=lambda *_:True), \
             patch.object(g,'ocr',create=True) as ocr,patch.object(g.time,'monotonic',return_value=41):
            def read(count='还剩1名',second='65,537'):
                ocr.text_rec.return_value=([(count,.99),('65,537',.97),(second,.98)],None)
            def plan(names=labels,hp=(1,1,1)):
                self.assertEqual(g.split_damage(im,hp,[0],names,set(),100,40),[])
                return g.split_hand_hp(im)
            read()
            self.assertFalse(plan(labels[:2]+('等级90坂田金时',)))
            self.assertFalse(plan(hp=(1,1,.4)))
            self.assertFalse(tactics.cleanup_hp(im,ocr.text_rec))
            self.assertEqual(plan(),65537)
            for count,second in (('还剩2名','65,537'),('还剩1名','5,537')):
                read(count,second)
                self.assertFalse(g.split_hand_hp(im))
            read()
            with patch.object(g.time,'monotonic',return_value=49):
                self.assertFalse(plan())
            with patch.object(g,'wave_pair',return_value=(2,3)):
                self.assertFalse(g.split_hand_hp(im))
            im[43:50,398:451]=(30,30,246)
            self.assertFalse(g.split_hand_hp(im))

    def test_ibuki_cleanup_demands_advantaged_damage_cards(self):
        best=(384,537,691)
        crits={384:100,537:60,691:100}
        colors={384:'R',537:'B',691:'R'}
        roles=dict.fromkeys(best,'')
        def spend(hp=2782,effective=best):
            return tactics.normal_finish(hp,best,crits,colors,roles,set(effective))
        self.assertTrue(spend())
        self.assertFalse(spend(hp=0))
        self.assertFalse(spend(effective=()))
        self.assertTrue(spend(hp=13231))
        roles[691]='helper'
        self.assertFalse(spend(hp=13231))
        roles[384]='helper'
        self.assertFalse(spend())

    def test_ibuki_saves_battery_when_damage_buffs_cover_the_gap(self):
        def plan(pct,skills,amount=30,final=True,boost=True):
            return tactics.ibuki_step(0,skills,pct,team=True,final=final,
                                      np_boost=boost,caster_charge=(amount,15))[0]
        pool={150,235,288,341,426,478}
        self.assertEqual(plan(60,pool),341)
        self.assertEqual(plan(70,pool-{341}),426)
        self.assertEqual(plan(100,pool-{341,426}),235)
        self.assertEqual(plan(60,pool-{235}),341)
        self.assertEqual(plan(60,pool-{235},25),150)
        self.assertEqual(plan(40,pool,20),341)
        self.assertEqual(plan(39,pool,20),150)
        self.assertEqual(plan(68,pool-{341,426}),150)
        self.assertEqual(plan(70,pool-{341,426}),235)
        self.assertEqual(plan(60,pool,final=False),150)
        self.assertEqual(plan(60,pool,boost=False),150)

    def test_ibuki_uses_wavers_dual_purpose_charge_on_the_last_wave(self):
        def step(np,buttons=(150,235,288,478),**kw):
            options=dict(team=True,final=True,np_boost=True)
            options.update(kw)
            return tactics.ibuki_step(0,buttons,np,**options)
        for pct in (70,79,80,84,90,99):
            self.assertEqual(step(pct),(235,'孔明单充',0))
            self.assertEqual(step(pct,{235,288,478},caster_charge=(25,15)),(235,'孔明单充',0))
        self.assertEqual(step(84,{235,288,341,426,478})[0],341)
        self.assertEqual(step(84,{235,288,426,478})[0],426)
        self.assertEqual(step(84,{235,478},final=False)[0],478)
        self.assertEqual(step(84,{235,478},np_boost=False)[0],478)
        self.assertEqual(step(84,{478,288})[0],478)
        self.assertEqual(step(84,team=False)[0],150)
        self.assertEqual(step(69)[0],150)
        self.assertEqual(step(100),(235,'孔明宝威',0))
        self.assertEqual(step(100,{288,478},support_np=(80,60)),(478,'术呆单充',1))
        self.assertIsNone(step(100,{288,478},support_np=(40,60)))

    def test_waver_tops_up_support_chain_with_ibuki_already_full(self):
        def step(gauges,final=True,team=True,buttons=(288,)):
            return tactics.ibuki_step(0,buttons,100,team=team,final=final,
                                      np_boost=True,support_np=gauges)
        for gauges in ((90,100),(100,99),(90,90)):
            self.assertEqual(step(gauges),(288,'孔明补齐辅助宝具',None))
        for gauges in ((),(100,100),(89,100),(45,89)):
            self.assertIsNone(step(gauges))
        self.assertIsNone(step((90,100),final=False))
        self.assertIsNone(step((90,100),team=False))
        self.assertEqual(step((90,100),buttons={288,426})[0],426)
        self.assertEqual(step((90,100),buttons={288,341})[0],341)
        self.assertEqual(step((100,100),buttons={235,288}),(235,'孔明宝威',0))

    def test_castoria_transfers_only_enough_for_the_support_np(self):
        def plan(gauges,skills=(478,),level=10,threat=False):
            return tactics.ibuki_step(0,skills,100,team=True,final=True,danger=threat,
                                      caster_charge=b.castoria_charge((10,level,10)),
                                      support_np=gauges)
        self.assertEqual(plan((80,100)),(478,'术呆单充',1))
        self.assertEqual(plan((100,85),level=6),(478,'术呆单充',2))
        self.assertIsNone(plan((100,84),level=6))
        self.assertEqual(plan((85,82),threat=True),(478,'术呆单充',2))
        self.assertEqual(plan((85,82)),(478,'术呆单充',1))
        self.assertEqual(plan((72,100),(288,478)),(288,'孔明补齐辅助宝具',None))
        self.assertEqual(plan((82,100),(478,)),(478,'术呆单充',1))
        self.assertEqual(plan((92,80),(288,478)),(288,'孔明补齐辅助宝具',None))
        for values in ((69,68),(100,100),(),(80,)):
            self.assertIsNone(plan(values,(288,478)))
        self.assertIsNone(plan((89,100),level=0))
        self.assertEqual(plan((90,100),level=0),(478,'术呆单充',1))
        self.assertEqual(tactics.ibuki_step(0,{478},80,team=True,final=True,support_np=(85,100)),
                         (478,'术呆单充',0))

    def test_ibuki_support_chain_gate_and_skill_title(self):
        import auto_grind as g
        import numpy as np
        key='1000715-1'
        group=[['甲','caster',66000],['乙','caster',240100],['丙','caster',66000]]
        a=np.zeros((432,768,3),np.uint8)
        a[335:362,275:301]=255
        a[408,286:360,2]=255
        modal=[('技能使用',376,109),('取消',255,254),('决定',510,254),('充能时间6',550,150)]
        names=('伊吹童子','诸葛孔明','阿尔托莉雅')
        with patch.multiple(party,BOSSES={key:{'end':group}},quest_key=key,mode='aoe',
                            preferences={},own=True,fixed_party=False,_ibuki_ready=lambda:True,
                            borrowed_role='ibuki_castoria'), \
                patch.multiple(g,skill_times={},pending=None,ibuki_front=False,
                               frontline_names=lambda _:names,identify_third=lambda _:'术呆',
                               tactical_wave=lambda _:3,charge_digits=lambda a,i:{}):
            def act():
                return g.ibuki_team(a,[1,1,1],[0,2],False)
            for change in (dict(quest_key=''),dict(fixed_party=True),dict(preferences={'mode':'farm'}),
                           dict(BOSSES={key:{'end':[group[0],group[2]]}})):
                with patch.multiple(party,**change):
                    self.assertFalse(act())
            with patch.object(g,'tactical_wave',return_value=1):
                self.assertFalse(act())
            cast=act()
            self.assertEqual(cast,[('技能孔明补齐辅助宝具',288,349)])
            self.assertIsNone(g.pending)
            def prompt(title):
                return g.skill_dialog([('确认技能',510,254)],modal+[(title,303,151)],cast[0][0],2)
            self.assertEqual(prompt('军师的忠言 A+ 等级6'),[('确认技能',510,254)])
            self.assertEqual(prompt('军师的指挥 A+ 等级10'),[('取消未发起技能',255,254)])
            self.assertFalse(act())
            self.assertEqual(tactics.ibuki_nps({0,2},3,False),[2,0])
            self.assertEqual(tactics.ibuki_nps({0,1,2},3,False),[1,2,0])
            a[335:362,275:301]=0
            a[335:362,465:491]=255
            a[408,286:360,2]=0
            a[408,286:352,2]=255
            with patch.object(party,'borrowed_levels',(10,10,10)):
                self.assertEqual(act(),[('技能术呆单充',478,349)])
                self.assertEqual(g.pending[0],1)
                self.assertFalse(act())
                g.skill_times.clear()
                a[408,478:544,2]=255
                self.assertEqual(g.ibuki_team(a,[1,1,1],[0,1],False),[('技能术呆单充',478,349)])
                self.assertEqual(g.pending[0],2)

    def test_np_seal_floats_but_never_locks_busters(self):
        import numpy as np
        for x in (246,385,523):
            for y in (121,125,129):
                frame=np.zeros((432,768,3),np.uint8)
                yy,xx=np.mgrid[-10:11,-10:11]
                badge=frame[y-10:y+11,x-52:x-31]
                badge[abs(xx-yy)<=1]=(25,51,216)
                frame[117:137:2,x-22:x+49]=220
                self.assertFalse(tactics.sealed_np(frame,x))
                badge[abs(xx+yy)<=1]=(25,51,216)
                self.assertEqual(tactics.locked_cards(frame),{x})
                self.assertFalse(tactics.unable(frame,x,303))
                frame[117:137,x-22:x+49]=0
                self.assertFalse(tactics.sealed_np(frame,x))
                frame[117:137:2,x-22:x+49]=220
                badge[:]=(25,51,216)
                self.assertFalse(tactics.sealed_np(frame,x))

    def test_np_seal_survives_a_gold_glint_but_needs_a_red_core(self):
        import numpy as np
        yy,xx=np.mgrid[-10:11,-10:11]
        cross=(np.abs(np.abs(xx)-np.abs(yy))<=2)
        for x in (246,385,523):
            for y in (121,126,129):
                frame=np.zeros((432,768,3),np.uint8)
                badge=frame[y-10:y+11,x-52:x-31]
                frame[117:137:2,x-22:x+49]=225
                badge[cross]=(70,158,248)
                self.assertFalse(tactics.sealed_np(frame,x))
                badge[cross & (abs(yy)<=5)]=(24,69,215)
                self.assertEqual(tactics.locked_cards(frame),{x})
                frame[117:137,x-22:x+49]=0
                self.assertFalse(tactics.sealed_np(frame,x))
                frame[117:137:2,x-22:x+49]=225
                badge[~cross]=(70,158,248)
                self.assertFalse(tactics.sealed_np(frame,x))

    def test_partial_np_and_second_normal_fill_one_slot(self):
        import numpy as np
        frame=np.zeros((432,768,3),np.uint8)
        for x,y,strokes in ((246,127,[10]),(691,306,[4,17])):
            patchbox=frame[y-11:y+12,x-30:x+26]
            patchbox[3:19:2,:34]=255
            for i in strokes:patchbox[i,42:]=255
        played=tactics.played_cards(frame)
        self.assertEqual(played,{246:1,691:2})
        nps=[('兽冠',246,113),('就绪宝具',523,113)]
        values=dict(zip(tactics.XS,(6,1,3,2,9)))
        self.assertEqual(tactics.restricted_hand(nps,values,{},{},{},{},{523},played),([],[77]))

    def test_close_only_np_notice_and_bound_alternating_retry(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        rows=[('无法使用宝具',385,203),('关闭',384,268)]
        self.assertFalse(g.close_np_notice(im,rows))
        im[251:285,335:435]=210
        close=g.close_np_notice(im,rows)
        self.assertEqual(close,[('关闭无法使用宝具',384,268)])
        for bad in (rows[:-1],rows[1:],rows+[('消耗圣晶石',323,241)],
                    rows+[('支付',300,258)],[rows[0],('关闭',502,268)]):
            self.assertFalse(g.close_np_notice(im,bad))
        attempts=[]
        np_card=[('就绪宝具',523,113)]
        for _ in range(2):
            self.assertTrue(g.card_attempts(attempts,np_card))
            self.assertTrue(g.card_attempts(attempts,close))
        self.assertFalse(g.card_attempts(attempts,np_card))
        self.assertTrue(g.card_attempts(attempts,[('攻击',680,360)]))
        self.assertTrue(g.card_attempts(attempts,np_card))

    def test_enkidu_upgraded_charge_and_divine_combo(self):
        key=('恩奇都','lancer')
        def step(percent,level):
            return b.plan(key,'single',3,[2] if percent==100 else [],percent,{1,3},
                          levels=(10,10,level))
        self.assertIsNone(step(49,10))
        self.assertIsNone(step(59,6))
        self.assertEqual(step(60,6),(3,'技能助战·民之睿智'))
        self.assertEqual(step(50,10),(3,'技能助战·民之睿智'))
        self.assertEqual(step(100,10),(1,'技能助战·变容'))
        self.assertTrue(b.waver_target(key,'single',3,[],20,{3},levels=(10,10,10)))
        self.assertFalse(b.waver_target(key,'single',3,[],20,{3},levels=(10,10,6)))
        def prompt(title):
            return b.matches(step(50,10)[1],[(title,330,152),('充能时间10',567,152)])
        self.assertTrue(prompt('民之睿智 A+ 等级10'))
        self.assertFalse(prompt('完全的形态 A 等级10'))

    def test_sigurd_is_a_single_saber_with_free_support(self):
        units=[('俄里翁','月女神的爱箭恋矢','archer','single'),
               ('阿尔托莉雅','阳光璀璨胜利之剑','archer','single'),
               ('尤瑞艾莉','女神的视线','archer','single'),
               ('坂田金时','黄金冲击','berserker','single'),
               ('超人俄里翁','月女神的纯洁之爱','archer','support')]
        def row(n,lv,rank,y=117):
            name,np,*_=units[n]
            return [(f'{lv}/{lv}',88,y),('从者'+name,230,y+44),('宝具'+np+'等级'+str(rank),236,y+69)]
        for key,(section,phase,hp) in [('3000203-1',(2,1,614900)),('3000203-2',(2,2,614900)),
                                        ('3000207-3',(6,3,279500))]:
            boss=dict(war=302,section=section,phase=phase,waves=1,end=[['','saber',hp]])
            with patch.multiple(party,quest_key=key,mode='single',waves=1,enemy='saber',fixed_party=False,
                                preferences={},own=False,units=units,BOSSES={key:boss},tries=0,
                                borrowed_role='',borrowed_name='',borrowed_class=''):
                self.assertTrue(party.sigurd_duel())
                self.assertEqual(party.choose(row(3,120,5),None)[0][1],party.TABS['archer'])
                for bad in (row(2,70,4),row(4,120,5),row(2,70,50),
                            row(2,70,5)[:2]+[('宝具未知等级5',236,186)]):
                    party.tries=1
                    self.assertEqual(party.choose(bad,None)[0][0],'翻页找输出')
                for i,lv,np in [(0,90,1),(2,70,5)]:
                    result=party.choose(row(1,120,5)+row(i,lv,np,238),None)
                    self.assertEqual(result[0][0],'高等级助战')
                    self.assertEqual((party.borrowed_name,party.borrowed_role),(units[i][0],'single'))
                for change in (dict(fixed_party=True),dict(own=True),dict(waves=2),dict(enemy='rider'),
                               dict(quest_key='3000213-5'),dict(quest_key='3000207-4'),
                               dict(preferences={'support':'aoe'}),dict(preferences={'mode':'repeat'}),
                               dict(preferences={'enemy':'saber'}),dict(BOSSES={key:dict(boss,end=boss['end']*2)}),
                               dict(BOSSES={key:dict(boss,phase=4)})):
                    with self.subTest(change=change),patch.multiple(party,**change):
                        self.assertFalse(party.sigurd_duel())

    def test_orion_holds_male_bonus_until_np_and_does_not_spend_evade(self):
        def step(available,ready=True,wave=3,duel=True):
            return b.plan(b.ORION,'single',wave,[2] if ready else [],100 if ready else 99,
                          available,sigurd=duel)
        self.assertIsNone(step({1,2,3},False))
        self.assertEqual(step({1,2,3})[0],1)
        label=step({2,3})[1]
        self.assertEqual(label,b.PREFIX+'移情别恋之楔')
        self.assertTrue(b.matches(label,[('移情别恋之楔 A+ 等级10',330,150),('充能时间5',550,151)]))
        for wrong in ('心眼（伪）','女神的宠爱','移情别恋之楔·改'):
            self.assertFalse(b.matches(label,[(wrong,330,150),('充能时间5',550,151)]))
        self.assertIsNone(step({3}))
        self.assertIsNone(step({2},duel=False))
        self.assertIsNone(step({2},wave=2))

    def test_euryale_drain_is_only_budgeted_against_a_verified_lone_target(self):
        actor=b.EURYALE
        for lv,n in enumerate((18,18,19,20,21,22,23,24,25,27),1):
            self.assertEqual(b.charge_amount(actor,1,'汲取',18,(lv,1,1)),n)
        def step(meter,duel=True,levels=(10,10,10)):
            return b.plan(actor,'single',3,[2] if meter==100 else [],meter,{1,2,3},levels=levels,sigurd=duel)
        def fill(meter,duel=True,levels=(10,10,10)):
            return b.waver_target(actor,'single',3,[],meter,{1,2,3},levels=levels,sigurd=duel)
        self.assertFalse(fill(42))
        self.assertTrue(fill(43))
        self.assertFalse(fill(43,levels=()))
        self.assertFalse(fill(43,False))
        self.assertIsNone(step(73,False))
        self.assertIsNone(step(73,levels=()))
        self.assertIsNone(step(72))
        self.assertEqual(step(73),(1,b.PREFIX+'汲取'))
        self.assertEqual(step(100),(3,b.PREFIX+'女神的反复无常'))
        self.assertTrue(b.master_bridge(actor,'single',3,[],23,{1},levels=(10,10,10),waver=True,sigurd=True))
        self.assertFalse(b.master_bridge(actor,'single',3,[],23,{1},levels=(),waver=True,sigurd=True))

    @patch.dict(party.BOSSES,{key:{'end':[['目标','avenger',1]]} for key in party.AVENGER_DUELS})
    def test_ciel_redraw_requires_automatic_avenger_duel(self):
        with patch.multiple(party,preferences={},fixed_party=False,own=False,
                            quest_key='1000714-5',enemy='avenger',mode='single'):
            for key in ('1000714-5','1000715-5','1000715-6'):
                with patch.object(party,'quest_key',key):
                    self.assertTrue(party.ciel_duel())
            for change in (dict(quest_key='1000709-3'),dict(quest_key=''),dict(own=True),
                           dict(mode='aoe'),dict(enemy='ruler'),dict(fixed_party=True),
                           dict(preferences={'support':'single'}),dict(preferences={'mode':'repeat'}),
                           dict(preferences={'enemy':'avenger'}),dict(BOSSES={}),
                           dict(BOSSES={'1000714-5':{'end':[['','avenger',1]]*2}})):
                with self.subTest(change=change),patch.multiple(party,**change):
                    self.assertFalse(party.ciel_duel())

    def test_ciel_no_early_redraw_or_predicted_regen(self):
        def step(pct,slots,wave=3,duel=True):
            return b.plan(b.CIEL,'single',wave,[2] if pct==100 else [],pct,slots,
                          ciel_duel=duel,levels=(10,10,10))
        self.assertIsNone(step(35,{1,2,3},duel=False))
        self.assertIsNone(step(35,{1,2,3},wave=1))
        self.assertIsNone(step(-1,{1,2,3}))
        self.assertEqual(step(35,{1,2,3}),(1,'技能助战·人类魔力工厂'))
        self.assertEqual(step(35,{2,3}),(3,'技能助战·原理血戒'))
        self.assertEqual(step(65,{2}),(2,'技能助战·相位滑剑'))
        self.assertFalse(b.waver_target(b.CIEL,'single',3,[],65,{2}))
        self.assertTrue(b.waver_target(b.CIEL,'single',3,[],85,{2}))
        self.assertEqual(step(100,{2,3}),(2,'技能助战·相位滑剑'))
        self.assertIsNone(step(100,{3}))

    def test_local_ciel_recheck_charge_before_waver_or_master(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),dtype=np.uint8)
        with patch.multiple(party,borrowed_name=b.CIEL[0],borrowed_class=b.CIEL[1],
                            borrowed_role='single',own=False,ciel_duel=lambda:True), \
                patch.object(g,'ocr',create=True) as ocr,patch.object(g.Path,'is_file',return_value=True), \
                patch.object(g.tactics,'pic',return_value=im), \
                patch.multiple(g,skill_times={},pending=None,master_plan=None,tactical_wave=lambda _:3,
                               match=lambda *args:1.,bright_button=lambda a,x:True):
            ocr.text_rec.return_value=([('月之癌',.99),('等级100C.I.E.L',.99)],None)
            def step(pct):
                return g.borrowed_step(im,[1]*3,[2] if pct==100 else [],False,guest_pct=pct,
                                       waver=235 not in g.skill_times,allow_master=True)
            self.assertEqual(step(50),[('技能助战·人类魔力工厂',426,349)])
            self.assertEqual(step(50),[('技能助战·原理血戒',532,349)])
            self.assertIsNone(g.master_plan)
            self.assertEqual(step(80),[('技能孔明支援输出',235,349)])
            self.assertEqual(g.pending[0],2)
            self.assertEqual(step(100),[('技能助战·相位滑剑',478,349)])
            self.assertFalse(step(100))

    @staticmethod
    def last_mob():
        import numpy as np
        frame=np.zeros((432,768,3),np.uint8)
        frame[386:389,478:554]=(234,120,28)
        frame[23:30,201:205]=(32,12,200)
        frame[43:50,247:275]=(30,30,230)
        return frame

    def test_save_single_burst_only_on_corroborated_low_hp(self):
        frame=self.last_mob()
        def decide(hp='1,690',count='还剩1名',extra=(),wave=2,own=False,role='single'):
            rows=[(hp,264,32),(count,556,37),*extra]
            return tactics.hold_burst(frame,wave,own,role,rows=rows)
        self.assertEqual(tactics.enemy_gauges(frame),(True,True))
        self.assertTrue(decide())
        self.assertTrue(decide('2000',wave=1))
        for hp in ('16,900','2001','1,69','0','-80','1.6万',''):
            self.assertFalse(decide(hp))
        for changes in (dict(count='还剩11名'),dict(extra=[('还剩2名',556,37)]),
                        dict(extra=[('16900',265,31)]),dict(wave=3),dict(wave=0),
                        dict(own=True),dict(role='aoe')):
            self.assertFalse(decide(**changes))
        for region,color in (
                ((slice(386,389),slice(500,554)),0),  # attacker low
                ((slice(23,30),slice(50,75)),(32,12,200)),  # another bar
                ((slice(23,30),slice(205,225)),(32,12,200)),  # not a sliver
                ((slice(43,50),slice(247,275)),0)):  # no immediate threat
            frame=self.last_mob()
            frame[region]=color
            self.assertFalse(decide())

    def test_cleanup_rechecks_digits_and_actual_wave(self):
        import auto_grind as g
        frame=self.last_mob()
        with patch.object(g,'ocr',create=True) as engine, \
                patch.object(g,'wave_pair',return_value=(2,3)) as pair, \
                patch.object(g,'active_role',return_value='single'),patch.object(party,'own',False):
            def decide(number='1690',score=.99,emergency=False):
                engine.text_rec.return_value=([('还剩1久',.9),('1,690',.98),(number,score)],None)
                return g.hold_for_boss(frame,2,True,emergency)
            self.assertTrue(decide())
            self.assertFalse(decide('11690'))
            self.assertFalse(decide(score=.75))
            self.assertFalse(decide(emergency=True))
            for counter in ((1,1),(2,2),(3,3),(0,0)):
                pair.return_value=counter
                self.assertFalse(decide())

    def test_waver_drain_requires_two_advantaged_busters_and_healthy_front(self):
        frame=self.last_mob()
        frame[23:30,201:280]=(32,12,200)
        for x in (97,288,478):
            frame[386:389,x:x+40]=(234,120,28)
        owners=dict(zip(tactics.XS,[1,3,2,3,1]))
        roles={x:('attacker' if owners[x]==3 else 'helper') for x in tactics.XS}
        colors=dict(zip(tactics.XS,'BRBRB'))
        def decide(hp='41,428',count='还剩1名',weak=(231,537)):
            return tactics.drain_pair(frame,owners,roles,colors,weak,{231:6,537:8},
                                      rows=[(hp,261,32),(count,556,37)])
        with patch.object(tactics,'np_cards',return_value=[231,537]) as faces:
            self.assertEqual(decide(),[231,537])
            self.assertEqual(decide('45000'),[231,537])
            for hp in ('45,001','41,42','2000','141,428','-800','0'):
                self.assertFalse(decide(hp))
            self.assertFalse(decide(count='还剩11名'))
            self.assertFalse(decide(weak=(537,)))
            with patch.dict(roles,{231:'helper'}):
                self.assertFalse(decide())
            with patch.dict(colors,{537:'G'}):
                self.assertFalse(decide())
            faces.return_value=[231]
            self.assertFalse(decide())
            faces.return_value=[231,537]
            frame[386:389,310:356]=0
            self.assertFalse(decide())

    def test_waver_charge_delay_rechecks_hp(self):
        frame=self.last_mob()
        def read(value,confidence=.99):
            def ocr(crops):
                return [('还剩1久',.88),('41,428',.96),(value,confidence)],None
            return tactics.lone_charged_hp(frame,read=ocr,drain=True)
        self.assertEqual(read('41,428'),41428)
        self.assertEqual(read('41428'),41428)
        self.assertFalse(read('1,428'))
        self.assertFalse(read('41,428',.85))
        frame[43:50,247:275]=0
        self.assertFalse(read('41,428'))

    def test_recheck_truncated_portable_enemy_count(self):
        import auto_grind as g
        frame=self.last_mob()
        rows=[('还剩1',551,38),('1,690',264,32)]
        with patch.object(g,'ocr',create=True) as engine:
            for rec in ([],[('还剩11名',.99)],[('还剩1',1.)],[('还剩1名',.73)]):
                engine.text_rec.return_value=(rec,None)
                self.assertIs(g.portable_battle_rows(frame,rows),rows)
            engine.text_rec.return_value=([('还剩1久',.91)],None)
            corrected=g.portable_battle_rows(frame,rows)
            self.assertEqual(rows[0][0],'还剩1')
            self.assertTrue(tactics.hold_burst(frame,2,False,'single',rows=corrected))
            conflict=rows+[('还剩2名',556,37)]
            self.assertIs(g.portable_battle_rows(frame,conflict),conflict)

    def test_clipped_support_levels_can_use_a_last_wave_battery(self):
        kama=('迦摩','assassin')
        def decide(percent,level=0,available=(2,3),wave=3):
            return b.plan(kama,'single',wave,[2] if percent>=100 else [],percent,available,
                          levels=(0,0,level))
        self.assertIsNone(decide(49))
        for percent in (50,67,68,69,70):
            self.assertEqual(decide(percent),(3,'技能助战·天魔波旬'))
        self.assertIsNone(decide(68,level=1))
        self.assertEqual(decide(68,level=2)[0],3)
        self.assertIsNone(decide(98,available=(2,)))
        self.assertEqual(decide(100)[0],2)
        self.assertIsNone(decide(68,wave=1))
        self.assertIsNone(decide(68,wave=0))
        self.assertIsNone(b.plan(('摩根','berserker'),'aoe',3,[],70,{1}))
        self.assertIsNone(b.plan(('伊吹童子','berserker'),'aoe',1,[],55,{3}))
        self.assertIsNone(b.plan(('迦摩','avenger'),'aoe',3,[],59,{3}))
        self.assertFalse(b.waver_target(kama,'single',3,[],25,{3}))
        self.assertFalse(b.master_bridge(kama,'single',3,[],35,{3},waver=True))

    def test_post_rescue_heal_does_not_wait_for_another_np(self):
        def plan(wave,pct,skill_set,low=True):
            return b.plan(b.KINTOKI,'single',wave,[2] if pct>=100 else [],
                          pct,skill_set,rescue=low,levels=(10,10,10))
        for wave in (1,2,3):
            for gauge in (0,15,45):
                self.assertEqual(plan(wave,gauge,{2,3}),(3,'技能助战·天性的肉体'))
                self.assertIsNone(plan(wave,gauge,{2}))
                self.assertIsNone(plan(wave,gauge,{2,3},False))
        self.assertEqual(plan(1,100,{1,2,3})[0],1)
        self.assertEqual(plan(3,100,{1,2,3})[0],3)
        self.assertEqual(plan(3,50,{1,2,3})[0],3)
        self.assertEqual(plan(3,50,{1,2})[0],2)
        self.assertIsNone(plan(0,0,{3}))

    def test_bright_snow_between_gauges_is_not_a_caption(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        im[342:380,645:715]=141
        # 304 bright pixels in the same strip as a skill subtitle.
        im[391:407,375:394]=207
        im[391:407,380:382]=196
        self.assertFalse(g.np_obscured(im))
        self.assertFalse(g.wait_caption('确认技能',6,im))
        self.assertTrue(g.waiting_for_skill('确认技能',1,im))
        self.assertFalse(g.waiting_for_skill('确认技能',6,im))
        # Interrupted or strongly varying white may still be text.
        im[397:402,380:382]=69
        self.assertTrue(g.wait_caption('技能指定第1位',6,im))
        im[397:402,380:382]=174
        self.assertTrue(g.wait_caption('确认技能',6,im))

    def test_voice_caption_does_not_become_a_false_charge_request(self):
        import auto_grind as g
        import numpy as np
        frame=np.zeros((432,768,3),np.uint8)
        frame[342:380,645:715]=141
        frame[392:395,370:378]=238
        self.assertFalse(g.np_obscured(frame))
        frame[393:405,370:395:3]=232
        self.assertTrue(g.np_obscured(frame))
        request=[('技能孔明支援金时',235,349)]
        with patch.object(g,'match',return_value=0.) as match, patch.object(g,'buffs',return_value=request) as buffs:
            self.assertEqual(g.local_actions(frame,True,3),([],False))
            buffs.assert_not_called()
            self.assertEqual(g.local_actions(frame,False,6),(request,False))
            match.return_value=1.
            self.assertEqual(g.local_actions(frame,True,3),(request,True))
            frame[393:405,370:395]=0
            match.return_value=0.
            self.assertEqual(g.local_actions(frame,True,3),(request,False))

    def test_long_caption_after_skill_confirmation_or_target(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        im[342:380,645:715]=141
        im[393:405,370:395:3]=232
        with patch.object(g,'match',return_value=0), patch.object(g,'buffs') as buffs:
            for label in ('确认技能','技能指定第3位'):
                for age in (5.0,5.13,8.9):
                    self.assertTrue(g.wait_caption(label,age,im))
                    waiting=g.waiting_for_skill(label,age,im)
                    self.assertTrue(waiting)
                    self.assertEqual(g.local_actions(im,waiting,age),([],False))
                self.assertFalse(g.waiting_for_skill(label,9,im))
                self.assertFalse(g.wait_caption(label,-1,im))
            buffs.assert_not_called()
            for label in ('攻击','技能军师的忠言','关闭','普通指令卡'):
                self.assertFalse(g.wait_caption(label,5.1,im))
            im[342:380,645:715]=40
            self.assertFalse(g.wait_caption('确认技能',5.13,im))
            im[342:380,645:715]=141
            im[391:407,368:400]=0
            self.assertFalse(g.waiting_for_skill('确认技能',5.13,im))
            self.assertTrue(g.waiting_for_skill('确认技能',4.9,im))

    def test_star_flash_on_incoming_guest_does_not_fake_np(self):
        import auto_grind as g
        import numpy as np
        import portable_skills as portable
        a=np.zeros((432,768,3),np.uint8)
        living=patch.object(tactics,'living',return_value=[0,1,2])
        with living,patch.object(g,'charge_digits',return_value={}):
            for x in (94,286,478):
                a[408,x+77:x+82,2]=238
            a[408,286:368,2]=216
            a[408,478:494,2]=195
            self.assertEqual(tactics.gauges(a)[1],[1])
            self.assertEqual(g.charge_estimates(a,[1]),{0:0,1:100,2:20})
            self.assertEqual(portable._percent(a,[],2),20)
            self.assertTrue(b.waver_target(b.KINTOKI,'single',3,[],20,{2},levels=(10,10,10)))
            a[408,478:560,2]=207
            a[408,505:507,2]=0
            self.assertEqual(tactics.gauges(a)[1],[1,2])

    def test_correct_gauge_only_with_corroborated_digits(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        for x,length in zip((94,286,478),(27,59,56)):
            im[408,x:x+length,2]=255
        with patch.object(g,'ocr',create=True) as rec:
            rec.text_rec.return_value=([('30%',.94),('70%',.97),('70%',.99)],None)
            self.assertEqual(g.charge_estimates(im,[]),{0:30,1:70,2:70})
            rec.text_rec.return_value=([('90%',.99),('70%',.60),('10.0%',.99)],None)
            self.assertEqual(g.charge_estimates(im,[]),{0:33,1:72,2:68})
            rec.text_rec.return_value=([('99%',.92)],None)
            self.assertEqual(g.verify_charge(im,[2]),[])
            im[408,478:560,2]=255
            rec.text_rec.return_value=([('100%',.95)],None)
            self.assertEqual(g.charge_estimates(im,[],(2,))[2],99)
            self.assertEqual(g.charge_estimates(im,[2],(2,))[2],100)

    def test_last_wave_bridge(self):
        use=lambda pct,lv,**kw:b.master_bridge(b.KINTOKI,'single',3,[],pct,{1,2},levels=lv,**kw)
        self.assertFalse(use(9,(1,6,1),waver=True))
        self.assertTrue(use(10,(1,6,1),waver=True))
        self.assertTrue(use(20,(1,6,1),waver=True))
        self.assertFalse(use(20,(1,10,1),waver=True))
        self.assertFalse(use(20,(),waver=True))
        self.assertTrue(use(40,(1,6,1)))
        self.assertFalse(use(60,(1,6,1)))
        self.assertFalse(b.master_bridge(b.KINTOKI,'single',2,[],20,{2},levels=(1,6,1),waver=True))
        self.assertFalse(b.master_bridge(b.KINTOKI,'single',3,[2],20,{2},levels=(1,6,1),waver=True))
        kama=('迦摩','assassin')
        self.assertTrue(b.waver_target(kama,'single',3,[],20,{3},levels=(1,1,10)))
        self.assertFalse(b.waver_target(kama,'single',3,[],20,{3},levels=(1,1,6)))
        self.assertEqual(b.plan(kama,'single',3,[],50,{3},levels=(1,1,10))[0],3)
        self.assertEqual(b.plan(kama,'single',3,[2],100,{2,3},levels=(1,1,10))[0],2)

    def test_waver_and_master_backup_then_charge(self):
        import auto_grind as g
        import numpy as np
        frame=np.zeros((432,768,3),dtype=np.uint8)
        with patch.multiple(party,borrowed_name='坂田金时',borrowed_class='berserker',
                            borrowed_role='single',own=False,borrowed_levels=(10,6,10)), \
             patch.object(g,'ocr',create=True) as rec, patch.object(g.Path,'is_file',return_value=True), \
             patch.object(g.tactics,'pic',return_value=frame), \
             patch.multiple(g,skill_times={},master_plan=None,pending=None,tactical_wave=lambda _:3,
                            match=lambda *args:1.,bright_button=lambda im,x:True):
            rec.text_rec.return_value=([('狂战士',.99),('等级90坂田金时',.99)],None)
            def step(value):
                return g.borrowed_step(frame,[1]*3,[2] if value==100 else [],False,
                                       guest_pct=value,waver=235 not in g.skill_times,
                                       allow_master=596 not in g.skill_times)
            self.assertEqual(step(20),[('展开御主技能',716,185)])
            self.assertEqual(g.master_plan[:2],(596,2))
            g.master_plan=None
            self.assertEqual(step(40),[('技能孔明支援金时',235,349)])
            self.assertEqual(g.pending[0],2)
            self.assertEqual(step(70),[('技能助战·动物会话',478,349)])
            self.assertFalse(step(90))
            self.assertEqual(step(100),[('技能助战·天性的肉体',532,349)])
            self.assertEqual(step(100),[('技能助战·怪力',426,349)])
            self.assertFalse(step(100))

    def test_bridge_must_match_outfit_and_target(self):
        import auto_grind as g
        import numpy as np
        frame=np.random.default_rng(438).integers(0,256,(432,768,3),dtype=np.uint8)
        ref=frame.copy()
        now=g.time.monotonic()
        with patch.multiple(g,skill_times={596:now},pending=None,charged=set(),ibuki_front=False,
                            master_plan=None,refresh_third=lambda _:None,
                            target_title=frame[:18,:18],skill_confirm=frame[:18,:18],
                            master_icons={596:frame[170:204,579:613]},atk=frame[342:378,645:715]), patch.multiple(
                                g.tactics,pic=lambda _:ref,gauges=lambda _:([1,1,1],[],False,False)):
            g.master_plan=(596,2,now,'charge_only')
            self.assertEqual(g.buffs(frame),[('技能御主充能',596,187)])
            self.assertEqual(g.pending[0],2)
            g.pending=None
            ref[170:204,579:613]=255-ref[170:204,579:613]
            g.master_plan=(596,2,now,'charge_only')
            self.assertEqual(g.buffs(frame),[('收起御主技能',716,185)])
            self.assertIsNone(g.pending)

    def test_reinforcements_reserve_waver_for_the_boss(self):
        def step(pct,buttons,**options):
            return tactics.ibuki_step(0,buttons,pct,team=True,**options)
        buttons={235,288,341,426}
        self.assertEqual(step(56,buttons),(426,'术呆群充',None))
        buttons.remove(426)
        self.assertEqual(step(86,buttons),(341,'军师的指挥',None))
        buttons.remove(341)
        self.assertEqual(step(96,buttons),(288,'军师的忠言',None))
        self.assertIsNone(step(100,{235}))
        self.assertEqual(step(100,{235},final=True,np_boost=True),(235,'孔明宝威',0))
        # Recompute after a blocked or smaller-than-expected first charge.
        self.assertEqual(step(89,buttons),(235,'孔明单充',0))
        self.assertEqual(step(86,{235,341,288,478}),(478,'术呆单充',0))
        self.assertEqual(step(86,{235,341,288,478},caster_charge=(20,10))[0],341)
        self.assertEqual(step(86,{235,288,341},final=True)[0],341)
        self.assertEqual(step(86,{235,288},final=True)[0],235)

    def test_ibuki_keeps_large_battery_for_later(self):
        for pct,skill in [(90,341),(80,478),(79,426),(70,426),(69,150),(30,150)]:
            self.assertEqual(tactics.ibuki_step(0,{150,341,426,478},pct,team=True)[0],skill)
        self.assertEqual(tactics.ibuki_step(0,{341,426,478},79,team=True)[0],426)
        # A Lv6 second skill supplies only 15. Don't spend it at 80%.
        self.assertEqual(tactics.ibuki_step(0,{150,478},80,team=True,caster_charge=(25,15))[0],150)
        self.assertEqual(tactics.ibuki_step(0,{150,478},85,team=True,caster_charge=(25,15))[0],478)


    def test_skill_levels_and_recheck(self):
        for level, amount in [(1,30),(6,40),(9,46),(10,50)]:
            levels=(1,level,1)
            threshold=100-30-amount
            want=lambda pct:b.waver_target(b.KINTOKI,'single',3,[],pct,{1,2},levels=levels)
            self.assertFalse(want(threshold-1))
            self.assertTrue(want(threshold))
            self.assertEqual(b.plan(b.KINTOKI,'single',3,[],threshold+30,{1,2},levels=levels)[0],2)
            self.assertIsNone(b.plan(b.KINTOKI,'single',3,[],99,{1},levels=levels))
            self.assertEqual(b.plan(b.KINTOKI,'single',3,[2],100,{1,2},levels=levels)[0],1)
        for lv in ((),(1,0,1),(1,True,1),(1,11,1),("1","2","3"),None):
            self.assertEqual(b.castoria_charge(lv),(20,10))
            self.assertIsNone(b.level_bonus(lv,2))
        self.assertTrue(b.waver_target(b.KINTOKI,'single',3,[],20,{2}))
        self.assertIsNone(b.plan(b.KINTOKI,'single',3,[],80,{1}))

    def test_waver_boost_and_held_single(self):
        self.assertFalse(b.waver_target(b.KINTOKI,'single',1,[],70,{2},boost=True))
        self.assertTrue(b.waver_target(b.KINTOKI,'single',1,[],70,{2},rescue=True))
        self.assertFalse(b.waver_target(b.KINTOKI,'single',3,[2],100,{2}))
        self.assertTrue(b.waver_target(b.KINTOKI,'single',3,[2],100,{2},boost=True))
        self.assertFalse(b.waver_target(None,'single',3,[2],100,{2},boost=True))
        self.assertFalse(b.waver_target(b.KINTOKI,'npc',3,[2],100,{2},boost=True))

    def test_morgan_two_skills_and_waver(self):
        m=('摩根','berserker')
        lv=(10,10,10)
        step=lambda pct:b.target_self(m,'aoe',3,[],pct,{1,2},levels=lv,waver=True)
        self.assertFalse(step(19))
        self.assertEqual(step(20),'技能助战·湖之加护/阿瓦隆妖精')
        self.assertFalse(step(40))
        self.assertTrue(b.waver_target(m,'aoe',3,[],40,{1},levels=lv))
        self.assertFalse(b.waver_target(m,'aoe',3,[],70,{1},levels=lv))
        self.assertEqual(b.plan(m,'aoe',3,[],70,{1},levels=lv)[0],1)
        self.assertFalse(b.target_self(m,'aoe',3,[],20,{1,2},levels=(10,6,10),waver=True))
        self.assertFalse(b.target_self(m,'aoe',2,[0],20,{1,2},levels=lv,waver=True))

    def test_targeted_boosts(self):
        s=('斯卡哈','lancer')
        self.assertFalse(b.waver_target(s,'single',3,[],50,{2,3}))
        self.assertTrue(b.waver_target(s,'single',3,[],50,{2,3},targeted=True))
        self.assertFalse(b.waver_target(s,'single',3,[],49,{2,3},targeted=True))
        self.assertFalse(b.target_self(s,'single',3,[],79,{2,3}))
        self.assertIsNone(b.target_self(s,'single',3,[],80,{2,3},waver=True))
        self.assertEqual(b.target_self(s,'single',3,[],80,{2,3}),'技能助战·原初之卢恩补充')
        self.assertIsNone(b.plan(s,'single',3,[],80,{3}))
        self.assertEqual(b.plan(s,'single',3,[2],100,{3})[0],3)
        for cls in ('berserker','saber'):
            label=b.target_self(('伊吹童子',cls),'aoe',3,[2],100,{2})
            self.assertEqual(label,'技能助战·夏日啦啦队队长' if cls=='berserker' else None)

    def test_castoria_levels_and_ibuki(self):
        self.assertEqual(b.castoria_charge((6,6,10)),(25,15))
        select=lambda levels:tactics.ibuki_step(0,{478,426},80,team=True,
                                               caster_charge=b.castoria_charge(levels))
        self.assertEqual(select((10,10,10))[0],478)
        self.assertEqual(select((10,6,10))[0],426)
        self.assertEqual(select(())[0],426)
        self.assertEqual(tactics.ibuki_step(0,{235},100,team=True,final=True,np_boost=True),
                         (235,'孔明宝威',0))
        self.assertIsNone(tactics.ibuki_step(0,{235},100,team=True,np_boost=True))

    def test_upgraded_waver_title_required_for_damage(self):
        from auto_grind import skill_dialog
        ok=[('确认技能',510,254)]
        rows=[('技能使用',375,109),('鉴识眼A等级10',260,151),('充能时间5',580,150),
              ('取消',255,254),('决定',512,254)]
        self.assertEqual(skill_dialog(ok,rows,'技能孔明宝威',1),[('取消未发起技能',255,254)])
        self.assertEqual(skill_dialog(ok,rows,'技能孔明支援输出',1),ok)
        rows[1]=('时钟塔的奇宝EX等级10',260,151)
        self.assertEqual(skill_dialog(ok,rows,'技能孔明宝威',1),ok)
        self.assertFalse(skill_dialog(ok,rows+[('圣晶石',211,188)],'技能孔明宝威',1))

    def test_rank_and_story_titles(self):
        from auto_grind import skill_dialog
        ok=[('确认技能',510,254)]
        rows=[('技能使用',375,109),('原初之卢恩等级10',260,151),('充能时间5',580,150),
              ('取消',255,254),('决定',512,254)]
        charge='技能助战·原初之卢恩补充'
        self.assertNotEqual(skill_dialog(ok,rows,charge,1),ok)
        self.assertEqual(skill_dialog(ok,rows,'技能助战·原初之卢恩',1),ok)
        self.assertEqual(skill_dialog(ok,rows+[('NP增加',290,195)],charge,1),ok)
        for title,label in [('阿瓦隆妖精','技能术呆单充'),('湖之加护','技能术呆单充'),
                            ('圣剑锻造','技能术呆蓝放'),('选定之剑','技能术呆蓝放')]:
            rows[1]=(title+'A等级10',260,151)
            self.assertEqual(skill_dialog(ok,rows,label,1),ok)
        for title in ('真圆集结誓约之星','环抱着你的希望之星'):
            self.assertTrue(party._ibuki_castoria('阿尔托莉雅卡斯特',title,'support','caster'))
            self.assertFalse(party._ibuki_castoria('阿尔托莉雅卡斯特',title,'single','berserker'))

    def test_castoria_before_vlad_on_verified_front(self):
        from auto_grind import reserve_np
        cards=[('血染的王鬼',246,113),('就绪宝具',385,113),('就绪宝具',523,113)]
        self.assertEqual(reserve_np(cards,3,True,'castoria',intact=True),cards[::-1])
        self.assertEqual(reserve_np(cards,3,True,'castoria',intact=False),cards)
        self.assertEqual(reserve_np(cards,1,True,'castoria'),cards[1:2])
        unknown=[('就绪宝具',246,113),cards[-1]]
        self.assertEqual(reserve_np(unknown,3,True,'castoria'),unknown)

    def test_levels_follow_confirmed_selection_only(self):
        with tempfile.TemporaryDirectory() as root, patch.multiple(
                party,borrowed_levels=(10,6,9),borrowed_name='坂田金时',borrowed_role='single'):
            snap=party.support_state()
            party.borrowed_levels=()
            party.restore_support(snap)
            session=Session(root)
            session.sent('高等级助战',party)
            self.assertEqual(Session(root).state['support_levels'],[10,6,9])
            session.sent('退出失效助战',party)
            self.assertEqual(Session(root).state['support_levels'],[])
            session.sent('高等级助战',party)
            session.sent('主线任务',party)
            self.assertEqual(Session(root).state['support_levels'],[])

    def test_only_the_matching_story_archer_is_selected(self):
        def line(name,np,y,split=False):
            anchor=[('客将从者',190,y)]
            if split:
                return anchor+[('从者',165,y+42),(name,280,y+41),('宝具',165,y+62),(np+'等级4A',298,y+63)]
            return anchor+[('从者'+name,250,y+41),('宝具'+np+'等级4',282,y+67)]
        valk=line('布伦希尔德','直至死亡拆散两人',118)
        guest=line('拿破仑','高歌凯旋之虹弓',252,True)
        cases=[('3000207-4',6,4,[('saber',307450)]),
               ('3000213-4',12,4,[('lancer',124072),('saber',167700)]),
               ('3000213-5',12,5,[('saber',237575)])]
        for key,section,phase,foes in cases:
            q=dict(war=302,waves=1,section=section,phase=phase,end=[['',c,h] for c,h in foes])
            with patch.multiple(party,quest_key=key,mode='single' if len(foes)==1 else 'aoe',
                    waves=1,enemy='saber',fixed_party=False,preferences={},own=False,BOSSES={key:q},
                    tries=0,borrowed_role='',borrowed_name='',borrowed_class='',borrowed_levels=()):
                self.assertTrue(party.napoleon_required())
                for bad in (valk,guest[:-1],line('拿破仑','黄金冲击',138),guest+line('拿破仑','高歌凯旋之虹弓',118),
                            [('120/120',69,118)]+guest,[('取消',380,340)]+guest):
                    self.assertEqual(party.choose(bad,None),[])
                    self.assertEqual(party.support_state(),(0,False,'','','',()))
                good=guest if section==6 else valk+guest
                self.assertEqual(party.choose(good,None),[('剧情助战',324,282)])
                self.assertEqual(party.support_state()[1:5],(False,'aoe','拿破仑','archer'))
                self.assertEqual(party.choose(line('拿破仑','高歌凯旋之虹弓',137),None),[('剧情助战',324,167)])
                for change in [dict(BOSSES={key:dict(q,war=301)}),dict(BOSSES={key:dict(q,phase=3)}),
                               dict(BOSSES={key:dict(q,end=[])}),dict(waves=3),dict(quest_key='3000207-3'),
                               dict(preferences={'mode':'farm'}),dict(preferences={'support':'single'})]:
                    with patch.multiple(party,**change):
                        self.assertFalse(party.napoleon_required())

    def test_napoleon_checks_team_np_and_charge_separately(self):
        key=b.identify('拿破仑','archer','弓兵等级80拿破仑')
        self.assertEqual(key,('拿破仑','archer'))
        self.assertIsNone(b.identify('拿破仑','archer','枪兵等级80布伦希尔德'))
        step=lambda pct,slots,ready=(),wave=3:b.plan(key,'aoe',wave,ready,pct,slots,levels=(10,10,8),ally_damage=True)
        self.assertEqual(b.charge_amount(key,3,'可能性之光',20,(10,10,8)),27)
        self.assertTrue(b.waver_target(key,'aoe',3,[],43,{3},levels=(10,10,8)))
        self.assertFalse(b.waver_target(key,'aoe',3,[],42,{3},levels=(10,10,8)))
        self.assertIsNone(step(72,{1,2,3}))
        self.assertEqual(step(73,{1,2,3},[0]),(3,b.PREFIX+'可能性之光'))
        self.assertEqual(step(100,{1,2,3},[2]),(1,b.PREFIX+'凯旋的魅力'))
        self.assertIsNone(step(100,{3},[2]))
        self.assertIsNone(step(35,{1,2,3},[1]))
        self.assertIsNone(b.plan(key,'aoe',3,[0],35,{1,2,3}))
        self.assertIsNone(step(35,{1,2,3},[0],1))
        self.assertEqual(step(35,{1,2,3},[0])[0],1)
        label=step(35,{2,3},[0])[1]
        for title in ('火力支援（炮） B+','宏伟军团 A'):
            self.assertTrue(b.matches(label,[(title+' 等级10',330,150),('充能时间5',550,151)]))
        self.assertFalse(b.matches(label,[('火力支援 B+',330,150),('充能时间5',550,151)]))

    def test_skill_lessons_require_instructions_and_visible_close(self):
        import auto_grind as g
        import cv2 as cv
        import logic
        import numpy as np
        import portable_vision as vision
        im=np.zeros((432,768,3),np.uint8)
        im[13:410,18:750]=(226,236,241)
        im[64:67,45:410]=(116,67,34)
        im[360:371,91:682]=(15,23,155)
        im[6:35,733:762]=220
        for x,y in ((740,754),(754,740)):cv.line(im,(x,13),(y,27),(20,20,20),2,cv.LINE_AA)
        rows=[('关于魔偶技能',129,43),('将使用魔偶技能来进行战斗。',171,114),
              ('①点击魔偶技能图标，将显示能够',565,188),('②点击处于激活状态的图标',543,280),
              ('活用魔偶技能，将战斗向优势方向推进吧！',391,370)]
        inset=[('攻击',680,360),('战斗场次',490,19),('战斗菜单',710,115)]
        self.assertEqual(logic.decide(rows+inset,im,6),[('关闭魔偶说明',747,20)])
        other=[(s.replace('魔偶技能','御主技能'),x,y) for s,x,y in rows]
        self.assertEqual(logic.decide(other,im,6),[('关闭战斗教程',747,20)])
        self.assertEqual(vision.screen(rows+inset,im),'blocked')
        with patch.object(g,'buffs',side_effect=AssertionError('不能操作教学插图')):
            self.assertEqual(g.local_actions(im,False,5),([],False))
        self.assertTrue(logic.same_lesson(im,im.copy(),747,20))
        self.assertFalse(logic.same_lesson(im,im,740,20))
        for i in range(len(rows)):
            damaged=rows.copy()
            del damaged[i]
            self.assertEqual(logic.battle_lesson(damaged+inset,im),[])
        for risk in ('确认','取消','是否开始','消耗','圣晶石','购买','放弃','兑换','决定','使用令咒','下一页'):
            self.assertFalse(logic.decide(rows+[(risk,380,322)],im,6))
        for modified in ([(s,x,155) for s,x,y in rows],rows[:1]+other[1:],
                         [(s.replace('魔偶技能','召唤'),x,y) for s,x,y in rows]):
            self.assertFalse(logic.decide(modified+inset,im,6))
        for y,b,x,r in ((6,35,733,762),(63,69,41,411),(351,387,54,712),(22,59,33,254)):
            bad=im.copy()
            bad[y:b,x:r]=0
            self.assertFalse(logic.same_lesson(im,bad,747,20))
            self.assertFalse(logic.decide(rows+inset,bad,6))
        self.assertIsNone(logic.battle_lesson(inset,np.zeros_like(im)))

    def test_bright_borrowed_np_rechecks_current_gauge_actor_and_title(self):
        import auto_grind as g
        import numpy as np
        from unittest.mock import Mock
        im=np.full((432,768,3),222,np.uint8)
        im[133:171,476:573]=(80,219,249)
        im[408,551:560]=(47,83,123)
        self.assertFalse(g.np_title(im,523))
        names=('等级90伊吹童子','等级90诸葛孔明','等级120坂田金时')
        ocr=Mock()
        def recognize(title='黄金冲击',score=.998,percent=116,party_names=names):
            ocr.text_rec.return_value=([('黄金冲击',.99),(title,score)],None)
            with patch.object(g,'charge_digits',return_value={2:percent}):
                return g.glint_guest_np(im,party_names)
        with patch.multiple(party,own=False,fixed_party=False,borrowed_name='坂田金时',
                            borrowed_class='berserker',borrowed_role='single'), \
             patch.object(g,'ocr',ocr,create=True):
            self.assertEqual(recognize(),'黄金冲击')
            self.assertFalse(recognize('黄金冲'))
            self.assertFalse(recognize('夜狼死九·黄金疾走'))
            self.assertFalse(recognize(score=.78))
            self.assertFalse(recognize(percent=99))
            self.assertFalse(recognize(party_names=(*names[:2],'等级90诸葛孔明')))
            for key,value in (('borrowed_class','rider'),('own',True),('fixed_party',True),('borrowed_role','support')):
                with patch.object(party,key,value):
                    self.assertFalse(recognize())
            with patch.object(tactics,'unable',return_value=True):
                self.assertFalse(recognize())
            with patch.object(tactics,'hand_meter',return_value=False):
                self.assertFalse(recognize())
            im[133:171,476:573]=220
            self.assertFalse(recognize())

    def test_two_attackers_after_gold_spark(self):
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        owners=dict(zip(tactics.XS,[77,77,384,384,77]))
        roles=dict(zip(tactics.XS,['','','helper','helper','']))
        raw=dict(zip(tactics.XS,[1.,1.5*1.3,1.8,1.8,.8*1.1]))
        def play():
            scores=tactics.dual_np_values(im,raw,owners,roles)
            return tactics.after_np('黄金冲击',(),list(tactics.XS),scores,roles,owners)
        self.assertEqual(play(),[77,231])
        # Keep superior affinity, guaranteed criticals and genuine guest chains.
        with patch.dict(raw,{77:.5,231:1.3,384:2.}):
            self.assertEqual(play(),[384,231])
        with patch.dict(raw,{384:2.}):
            self.assertEqual(play(),[384,231])
        with patch.dict(roles,{x:'' for x in tactics.XS}):
            self.assertEqual(tactics.dual_np_values(im,raw,owners,roles),raw)
        with patch.dict(owners,{77:7}):
            self.assertEqual(tactics.dual_np_values(im,raw,owners,roles),tactics.weighted(raw,roles))
        scores=tactics.dual_np_values(im,raw,owners,roles)
        self.assertCountEqual(tactics.after_np('黄金冲击',[77,691],[231,384],scores,roles,owners),[77,691])

    def test_portable_golden_spark_checks_badge_gauge_seals_and_wave(self):
        from test_portable import sample_hand
        import portable_vision as v
        im,rows=sample_hand()
        im[125:181,461:584]=220
        im[142:169,478:568]=(80,219,249)
        im[408,551:560]=(47,83,123)
        proof=[('黄金冲击',524,158),('+助战',559,75),('等级120坂田金时',487,423),
               ('狂战士',420,424),('116%',540,401)]
        def read(extra=(),base=rows):
            return v.decide(base+proof+list(extra),im,role='single')
        self.assertEqual(v.np_slots(rows+proof,im),[2])
        self.assertEqual(read()[0][1:],(523,113))
        for counter in ('1/3','113','2/3','213'):
            early=[(s.replace('3/3',counter),x,y) for s,x,y in rows]
            self.assertTrue(all(y==300 for _,_,y in read(base=early)))
        for counter in ('1/1','2/2','212','3/3'):
            boss=[(s.replace('3/3',counter),x,y) for s,x,y in rows]
            self.assertEqual(read(base=boss)[0][1:],(523,113))
        for i in range(len(proof)):
            self.assertFalse(v.np_slots(rows+proof[:i]+proof[i+1:],im))
        for text,x,y in (('宝具封印',523,124),('无法行动',523,124),('圣晶石',270,155)):
            self.assertFalse(v.np_slots(rows+proof+[(text,x,y)],im))
        self.assertTrue(all(y==300 for _,_,y in read([('还剩8名',554,37)])))
        with patch.object(v,'played_cards',return_value={523:1}):
            self.assertFalse(any(y==113 for _,_,y in read()))
        im[408,551:560]=235
        self.assertFalse(v.np_slots(rows+proof,im))

    def test_two_attackers_without_private_portraits(self):
        from test_portable import sample_hand
        import portable_vision as v
        im,rows=sample_hand()
        rows=rows[:3]+[('黄金冲击',524,158),('+助战',559,75),('等级120坂田金时',487,423),
                       ('狂战士',420,424),('116%',540,401),('等级90诸葛孔明',298,423),
                       ('等级90伊吹童子',106,423)]
        im[125:181,461:584]=220
        im[142:169,478:568]=(80,219,249)
        im[408,551:560]=(47,83,123)
        cards=[]
        for x,c,r,o in zip(v.XS,'BRBBG',(0,30,80,80,10),(77,77,384,384,77)):
            cards.append(v.Card(x,c,r,o,1.9))
            if o==77:im[249:303,x-31:x+31]=(220,160,63)
            else:
                im[249:303,x-31:x+31]=(58,67,42)
                im[289:303,x-31:x+31]=(12,173,221)
        with patch.object(v,'inspect_cards',return_value=cards),patch.object(v,'np_cards',return_value=[]):
            def pick(extra=rows):
                return [x for _,x,_ in v.decide(extra,im,role='single')]
            self.assertEqual(pick(),[523,77,231])
            self.assertEqual(pick(rows[:-1]),[523,384,231])
            im[249:303,46:108]=211
            self.assertEqual(pick(),[523,384,231])

    def test_lord_cycle(self):
        def step(team,buttons=(),ready=(),pct=(60,0,20),hp=(1,1,1),spent=(),cd=None,final=True):
            return tactics.lord_order(team,final,buttons,ready,pct,hp,False,spent,cd or {})
        self.assertEqual(step(13,[45,478])[0],45)
        self.assertIsNone(step(13,[478,426,532]))
        self.assertEqual(step(12,[478,426])[0],426)
        self.assertEqual(step(13,[235],pct=(80,0,40),final=False)[2],0)
        self.assertEqual(step(13,[235])[2],2)
        self.assertEqual(step(12,pct=(70,10,90)),(596,'充能',2))
        self.assertIsNone(step(12,ready=[2],pct=(80,10,100)))
        self.assertEqual(step(13,pct=(0,0,50),cd={478:2}),(650,'梅杰德之眼',2))
        self.assertIsNone(step(13,pct=(0,0,49),cd={478:2}))
        self.assertEqual(step(13,hp=(1,1,.2))[0],544)
        self.assertIsNone(step(13,hp=(0,1,.2)))
        self.assertIsNone(step(13,[150],ready=[0],final=False))
        self.assertEqual(step(13,[150],ready=[0])[0],150)
        for title in ('Finis Dracon EX','Rex Miroir A','Ynys Gutrin -','梅杰德之眼','欧西里斯之尘'):
            name=title.rsplit(' ',1)[0]
            self.assertTrue(b.matches(b.PREFIX+name,[(title,322,150),('充能时间',530,151)]))

    def test_lord_party_bindings(self):
        with patch.multiple(party,quest_key='3000204-4',mode='single',own=False,fixed_party=False,
                            preferences={},borrowed_class='berserker',borrowed_name='坂田金时',
                            borrowed_role='single',_can_switch=lambda:True,_portraits=lambda n:(1,2)), \
             patch('pathlib.Path.is_file',return_value=True),patch.object(party,'BOSSES',
                   {'3000204-4':dict(war=302,waves=3,end=[('x','berserker',123456)])}):
            self.assertEqual(party.lord_team(),13)
            with patch.object(party,'borrowed_class','rider'):self.assertFalse(party.lord_team())
            with patch.object(party,'fixed_party',True):self.assertFalse(party.lord_team())
            with patch.dict(party.preferences,party=5),patch.object(party,'_can_switch',return_value=False):
                self.assertFalse(party.lord_team())
            with patch.multiple(party,mode='aoe',borrowed_name='领主洛格雷斯',borrowed_class='saber',borrowed_role='aoe'):
                party.BOSSES['3000204-4']['end']*=2
                self.assertEqual(party.lord_team(),12)
                party.BOSSES['3000204-4']['end'].append(('y','archer',12345))
                self.assertFalse(party.lord_team())

    def test_apple_item_picker_never_targets_quartz(self):
        import fruit
        rows=[('行动力回复',384,32),('消耗道具回复行动力',384,49),('关闭',384,371)]
        for name,y,rate in [('圣晶石',88,100),('黄金果实',177,100),('白银果实',266,50)]:
            rows.extend([(name,309,y),('3个持有',545,y),(f'消耗1个，回复行动力{rate}%（+60）',384,y+36)])
        with patch.object(fruit,'permitted',set(fruit.NAMES)):
            self.assertEqual(fruit.apple_list(rows),[('补体力白银果实',309,266)])
            for i in range(len(rows)):self.assertFalse(fruit.apple_list(rows[:i]+rows[i+1:]))
            for word in ('购买','决定','确认','圣晶石','使用圣晶石','是否执行','支付'):
                self.assertFalse(fruit.apple_list(rows+[(word,309,266)]))
            rows[-2]=('①个持有',553,265)
            self.assertEqual(fruit.apple_list(rows),[('补体力黄金果实',309,177)])
            fruit.permitted.remove('白银果实')
            self.assertEqual(fruit.apple_list(rows),[('补体力黄金果实',309,177)])
            fruit.permitted.clear()
            self.assertFalse(fruit.apple_list(rows))

    def test_single_gold_apple_confirmation(self):
        import fruit
        rows=[('行动力回复',384,32),('消耗1个黄金果实',385,131),('回复行动力100%（+120）',382,154),
              ('是否执行？',380,177),('当前行动力：11/120',386,221),('回复后行动力：',333,244),
              ('131/120',463,244),('取消',264,338),('决定',504,339)]
        gate=fruit.AppleGate()
        label='确认苹果黄金果实'
        self.assertFalse(gate.allows(label,rows,10))
        gate.sent('补体力黄金果实',10)
        self.assertTrue(gate.allows(label,rows,12))
        self.assertFalse(gate.allows(label,rows,55))
        self.assertEqual(fruit.fruit(rows),[(label,504,339)])
        for i in range(len(rows)):
            self.assertFalse(gate.allows(label,rows[:i]+rows[i+1:],12))
        for word in ('圣晶石','购买','白银果实','支付','决定','消耗2个黄金果实'):
            self.assertFalse(gate.allows(label,rows+[(word,504,339)],12))

    def test_golem_uses_its_own_diamond(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        sample=np.random.default_rng(23).integers(0,256,im.shape,dtype=np.uint8)
        with patch('pathlib.Path.is_file',return_value=True),patch.object(tactics,'pic',return_value=sample):
            self.assertFalse(g.golem_button(im))
            im[167:205,699:735]=sample[167:205,699:735]
            self.assertTrue(g.golem_button(im))

    def test_ivan_waits_for_actual_invincibility(self):
        import auto_grind as g
        from unittest.mock import Mock
        import numpy as np
        im=np.random.default_rng(5).integers(0,255,(432,768,3),dtype=np.uint8)
        with patch.object(party,'russia_finale',return_value='golem'),patch.object(g,'wave_pair',return_value=(1,1)), \
             patch.object(tactics,'pic',return_value=im),patch('pathlib.Path.is_file',return_value=True), \
             patch.object(g,'ocr',Mock(),create=True):
            self.assertEqual(g.ivan_window(im),'invincible')
            other=im.copy()
            other[58:79,149:286]=0
            g.ocr.text_rec.return_value=([('7,281',.99)]*2,0)
            self.assertEqual(g.ivan_window(other),'chip')
            g.ocr.text_rec.return_value=([('7,281',.99),('17,281',.99)],0)
            self.assertFalse(g.ivan_window(other))
            with patch.object(party,'russia_finale',return_value='tree'):
                self.assertFalse(g.ivan_window(im))

    def test_strip_risk_distinguishes_effect_wave_and_trigger(self):
        self.assertTrue(tactics.strip_risk('3000124-2',1,False))
        self.assertFalse(tactics.strip_risk('3000124-2',2,True))
        self.assertTrue(tactics.strip_risk('3000420-1',2,False))
        self.assertFalse(tactics.strip_risk('3000318-1',1,False))
        self.assertTrue(tactics.strip_risk('3000318-1',1,True))
        self.assertFalse(tactics.strip_risk('3000218-2',1,True))
        with patch.multiple(party,preferences={'mode':'story'},QUESTS={'3000124':dict(phases=[1,2,3])},
                            BOSSES={'3000124-2':dict(war=301,waves=1)}):
            self.assertEqual(party.retry_key(dict(activity='战败',mode='single',key='3000124-2')),'3000124-2')

    def test_golem_can_field_max_battery_kintoki(self):
        q=dict(war=301,section=21,phase=2,waves=1,end=[['首领','rider',245005]])
        with patch.multiple(party,preferences={},quest_key='3000124-2',waves=1,mode='single',BOSSES={'3000124-2':q},
                enemy='rider',fixed_party=False,own=False,borrowed_name='坂田金时',
                borrowed_class='berserker',borrowed_role='single',borrowed_levels=(10,10,10)), \
             patch.object(party,'_can_switch',return_value=True),patch.object(party,'_ibuki_ready',return_value=True):
            self.assertTrue(party.ibuki_single_guest())
            party.borrowed_levels=(10,9,10)
            self.assertFalse(party.ibuki_single_guest())

    def test_ivan_opener_without_hand_badge(self):
        import auto_grind as g
        cards=[('伊吹',246,113),('金时',523,113)]
        with patch.object(party,'borrowed_name','坂田金时'),patch.object(party,'russia_finale',return_value='golem'),patch.object(party,'ibuki_single_guest',return_value=True), \
             patch.object(g,'skill_times',{'ivan_turn':1,'ivan_pair':100}):
            self.assertEqual(g.ivan_opening(cards,False,False,103),cards[1:])
            self.assertEqual(g.ivan_opening(cards,False,False,114),cards)
            self.assertEqual(g.ivan_opening(cards,True,True,104),cards)
            g.skill_times['ivan_turn']=2
            self.assertEqual(g.ivan_opening(cards,True,False,104),cards)

    def test_ivan_charm_after_kintoki_and_reserve(self):
        import auto_grind as g
        key='3000124-2'
        q=dict(war=301,section=21,phase=2,waves=1,end=[['首领','rider',245005]])
        with patch.multiple(party,preferences={},quest_key=key,waves=1,mode='single',BOSSES={key:q},
                enemy='rider',fixed_party=False,own=False,borrowed_name='',tries=0,borrowed_role='',
                retry_stage=key,retry_support='坂田金时',borrowed_class='',
                units=[('迦摩','持爱却枯无恋也','assassin','single')]), \
             patch.object(party,'_can_switch',return_value=True),patch.object(party,'_ibuki_ready',return_value=True):
            rows=[('90/90',88,115),('从者迦摩',240,158),('宝具持爱却枯无恋也等级1',233,184)]
            self.assertEqual(party.choose(rows,None)[0][0],'高等级助战')
            self.assertTrue(party.ibuki_single_guest())
            party.quest_key='3000125-1'
            self.assertFalse(party.ibuki_single_guest())
        with patch.object(g,'frontline_names',return_value=('','领主洛格雷斯','')),patch.object(g,'skill_times',{}), \
             patch.object(g,'bright_button',return_value=True):
            self.assertEqual(g.lord_reserve(None,[1,1,1],[],False,50),[('技能Finis Dracon',235,349)])

    def test_ivan_break_keeps_second_damage_np(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        im[36:38,200:203]=(202,30,155)
        im[26:28,224:227]=(24,0,162)
        cards=[('冠呆',385,113),('迦摩',523,113)]
        def read(cells):return [('21,072',.99)]*2,0
        with patch.object(party,'russia_finale',return_value='golem'),patch.object(g,'frontline_names',return_value=('','领主洛格雷斯','迦摩')) as names:
            self.assertEqual(g.ivan_break(im,cards,read),cards[:1])
            self.assertEqual(g.ivan_break(im,cards,lambda c:([('21,072',.99),('121,072',.99)],0)),cards)
            names.return_value=('','诸葛孔明','迦摩')
            self.assertEqual(g.ivan_break(im,cards,read),cards)
            names.return_value=('','领主洛格雷斯','迦摩')
            im[36:38,200:203]=0
            self.assertEqual(g.ivan_break(im,cards,read),cards)

    def test_costume_receipt_only(self):
        import logic
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        rows=[('灵衣开放',384,58),('「玛修·基列莱特」的灵衣，',380,107),('「奥特瑙斯」已经开放。',382,134),('关闭',384,361)]
        self.assertEqual(logic.decide(rows,im,0),[('关闭灵衣开放提示',384,361)])
        rows[1:3]=[('「玛修·基列莱特」的灵衣，',380,130),('「奥特瑙斯（改建型）」已经开放。',382,156)]
        self.assertEqual(logic.decide(rows,im,0),[('关闭灵衣开放提示',384,361)])
        for i in (1,2,3):
            self.assertFalse(logic.decide(rows[:i]+rows[i+1:],im,0))
        for label in ('关闭','是否使用圣晶石','决定'):
            self.assertFalse(logic.decide(rows+[(label,530,360)],im,0))

    def test_costume_lesson_requires_both_arrows_and_cross(self):
        import cv2 as cv,logic,numpy as np
        im=np.full((432,768,3),220,np.uint8)
        rows=[('关于灵衣固定',128,44),('灵衣将自动变换',149,192),('技能图标',388,192),
              ('任务结束之后',619,192),('剧情与战斗',384,370)]
        for x in (250,487):im[107:145,x:x+44]=(0,190,255)
        self.assertFalse(logic.battle_lesson(rows,im))
        for a,b in ((3,17),(17,3)):cv.line(im,(737+a,10+3),(737+b,10+17),(20,20,20),2,cv.LINE_AA)
        self.assertEqual(logic.battle_lesson(rows,im),[('关闭战斗教程',747,20)])
        self.assertTrue(logic.same_lesson(im,im,747,20))
        self.assertFalse(logic.battle_lesson(rows+[('取消',410,218)],im))
        changed=im.copy()
        changed[107:145,250:294]=220
        self.assertFalse(logic.same_lesson(im,changed,747,20))

        rows=[('占星的旅途',119,45),('将玛修作为',298,90),('牵绊点数',260,112),
              ('占星的旅途',168,145),('作为助战时无效',235,188),('队伍确认',357,221),('开始任务',358,376)]
        changed[225:345,525:660]=40
        self.assertEqual(logic.battle_lesson(rows,changed),[('关闭战斗教程',747,20)])
        self.assertFalse(logic.battle_lesson(rows[0:4],changed))
        self.assertFalse(logic.battle_lesson(rows+[('确认',530,280)],changed))

    def test_skip_dialog_and_lord_reporting(self):
        import auto_grind as g
        rows=[('跳过',715,24),('是否跳过该段剧情？',380,191),('否',272,336),('是',497,336),('自动',735,380)]
        self.assertTrue(g.story_skip_prompt(rows))
        background=rows[:4]+[('记录',734,344),('背景对白',81,362),('另一行',101,396)]
        self.assertTrue(g.story_skip_prompt(background))
        for extra in [('是',50,365),('使用圣晶石',101,396),('提示',370,250)]:
            self.assertFalse(g.story_skip_prompt(background+[extra]))
        self.assertFalse(g.story_skip_prompt(rows+[('使用',350,310)]))
        self.assertFalse(g.story_skip_prompt(rows[:3]+[('是',272,336),rows[-1]]))
        for number,expected in ((12,'XII'),(13,'XIII')):
            with tempfile.TemporaryDirectory() as root,patch.object(party,'lord_team',return_value=number), \
                 patch.multiple(party,preferences={},fixed_party=False,own=False):
                session=Session(root)
                session.sent('开始任务',party)
                self.assertEqual(session.state['party'],expected)

    def test_lord_sub_in_standard_party(self):
        import auto_grind as g
        with patch.multiple(party,quest_key='3000125-3',borrowed_role='single',borrowed_name='奥斯曼狄斯',
                            own=False,fixed_party=False),patch.object(party,'_can_switch',return_value=True):
            self.assertTrue(g.reserve_lord_enabled())
            party.fixed_party=True
            self.assertFalse(g.reserve_lord_enabled())
            party.fixed_party=False
            with patch.object(party,'lord_team',return_value=13):
                self.assertFalse(g.reserve_lord_enabled())

    def test_split_chapter_ce_receipt(self):
        import logic
        import numpy as np
        rows=[('终端',734,18),('章节通关奖励',384,80),('概念礼装【异端的雅嘎',375,200),
              ('已发送至礼物盒',384,223),('关闭',384,338)]
        im=np.zeros((432,768,3),np.uint8)
        self.assertEqual(logic.decide(rows,im,0),[('关闭章节奖励提示',384,338)])
        self.assertFalse(logic.decide(rows[:2]+rows[3:],im,0))
        self.assertFalse(logic.decide(rows+[('领取',460,338)],im,0))

    def test_olympus_mash_front(self):
        import auto_grind as g
        rows=[('编成限制',384,58),('请将玛修设置为首发队员。',378,150),('关闭',384,360)]
        with patch.multiple(party,quest_key='3000602-1',preferences={},fixed_party=False), \
             patch.object(party,'_can_switch',return_value=True), \
             patch.object(party,'_portraits',return_value=(1,2)), \
             patch.object(party,'_selected',return_value=False):
            self.assertEqual(g.formation_notice(rows),[('关闭玛修首发说明',384,360)])
            self.assertEqual(party.formation(None),[('切换玛修队',429,30)])
            self.assertEqual(g.formation_notice(rows+[('决定',510,360)]),[])
            with tempfile.TemporaryDirectory() as root:
                from pathlib import Path
                session=Session(Path(root))
                session.state.update(key=party.quest_key,activity='编队')
                session.sent('开始任务',party)
                self.assertEqual(session.state['party'],'XI')
            party.quest_key='3000531-1'
            self.assertEqual(g.formation_notice(rows),[])
            party.quest_key='3000605-2'
            live=rows+[('队伍确认',696,21),('返回',65,25)]
            self.assertEqual(g.formation_notice(live),[('关闭玛修首发说明',384,360)])
            self.assertEqual(g.formation_notice(live+[('取消',263,335)]),[])
            with patch.object(party,'mash_required_for',party.quest_key):
                self.assertEqual(party.formation(None),[('切换玛修队',429,30)])
                party.quest_key='3000605-3'
                self.assertFalse(party.mash_required())

    def test_nordic_mash_front_only(self):
        import auto_grind as g
        rows=[('编成限制',384,57),('限制对象从者不可作为候补队员出击',384,150),('关闭',384,360)]
        self.assertEqual(g.formation_notice(rows),[('关闭候补限制',384,360)])
        self.assertEqual(g.formation_notice(rows+[('取消',265,360)]),[])
        self.assertEqual(g.formation_notice([('无法满足编成条件。',384,57)]),[])
        self.assertIsNone(g.formation_notice([('队伍确认',690,25)]))
        with patch.multiple(party,BOSSES={'3000207-4':dict(war=302,section=6,phase=4,waves=1,
                            end=[('test','saber',307450)])},quest_key='3000207-4',enemy='saber',waves=1,mode='single',
                            preferences={},borrowed_name='拿破仑',own=False,borrowed_role='single'), \
             patch.object(party,'_can_switch',return_value=True), \
             patch.object(party,'_portraits',return_value=(1,2)) as refs, \
             patch.object(party,'_selected',return_value=False):
            self.assertEqual(party.formation(None),[('切换玛修队',429,30)])
            refs.return_value=()
            self.assertEqual(party.formation(None),[])
            party.quest_key=''
            refs.return_value=(1,2)
            self.assertEqual(party.formation(None),[('切换群攻队',279,30)])

    def test_nordic_unknown_solo(self):
        import logic
        rows=[('返回',65,25),('单骑出击',383,27),('队伍确认',696,22),('+助战',99,118),
              ('Unknown',81,183),('自动使用',494,400),('关',531,409),('开始任务',700,403)]
        for x in (200,320,450,570,690):
            rows.extend([('非编成对象',x,213),('仅限助战',x,228),('可出击',x,243)])
        with patch.object(party,'quest_key','3000208-2'):
            self.assertEqual(logic.launch_formation(rows,None),[('开始任务',700,403)])
            for i in range(len(rows)):
                self.assertFalse(logic.launch_formation(rows[:i]+rows[i+1:],None))
            for text in ('关闭','圣晶石','编成限制'):
                self.assertFalse(logic.launch_formation(rows+[(text,380,180)],None))
            party.quest_key='3000208-3'
            self.assertFalse(logic.launch_formation(rows,None))

    def test_nordic_solo_burst(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        with patch.multiple(g,skill_times={},pending=None,master_plan=None), \
             patch.object(g,'wave_pair',return_value=(1,2)) as wave, \
             patch.object(g,'bright_button',return_value=True),patch.object(g,'match',return_value=1), \
             patch.object(g.tactics,'pic',return_value=im):
            def act(hp,ready):
                return g.nordic_solo_step(im,[hp,0,0],ready,100)
            self.assertEqual(act(1,[])[0][1],97)
            self.assertFalse(act(1,[0]))
            self.assertEqual(act(.7,[])[0][1],150)
            act(.7,[])
            self.assertEqual(g.master_plan,(544,0,100))
            wave.return_value=(2,2)
            self.assertEqual(act(.9,[0])[0][1],45)
            for x in (650,596):
                act(.9,[0])
                self.assertEqual(g.master_plan,(x,0,100))
            self.assertFalse(act(.9,[0]))

    def test_unknown_guest_and_heal_target(self):
        import auto_grind as g
        import numpy as np
        with patch.multiple(party,quest_key='3000208-2',preferences={},own=False,tries=0,
                            borrowed_name='',borrowed_role='',borrowed_class=''):
            rows=[('客将从者',189,138),('从者',163,177),('Unknown',254,175),('宝具',164,199)]
            self.assertEqual(party.choose(rows,None),[('剧情助战',324,168)])
            self.assertFalse(party.choose(rows+[('关闭',360,344)],None))
        im=np.zeros((432,768,3),np.uint8)
        with patch.multiple(g,pending=(0,100),target_sent_at=0),patch.object(g.time,'monotonic',return_value=103), \
             patch.object(g,'match',return_value=1),patch.object(g.tactics,'living',return_value=[0]), \
             patch.object(g.tactics,'target_x',return_value=384),patch.object(g.cv,'imwrite'):
            self.assertEqual(g.buffs(im),[('技能指定第1位',384,232)])

    def test_dim_wisdom_icon(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        im[342:355,143:155]=(170,80,160)
        self.assertFalse(g.bright_button(im,150))
        self.assertTrue(g.dantes_wisdom(im))
        self.assertFalse(g.dantes_wisdom(im//2))

    def test_announcement_close_only(self):
        import logic
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        rows=[('游戏公告',384,22),('X',747,22),('公告',190,326),('限时推荐召唤',299,397)]
        self.assertEqual(logic.decide(rows,im,0),[('关闭游戏公告',747,22)])
        for extra in [[('确认',390,210)],[('购买',310,330)],[('取消',218,250)]]:
            self.assertFalse(logic.decide(rows+extra,im,0))
        self.assertFalse(logic.decide(rows[:2],im,0))
        self.assertFalse(logic.decide(rows[:1]+rows[2:]+[('X',300,150)],im,0))

    def test_guide_needs_both_diagonals(self):
        import logic
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        rows=[('游玩指引',56,109),('最新情报',57,154),('查找攻略',56,200),('兑换道具',585,82)]
        for i in range(23):im[13+i,734+i]=255
        self.assertFalse(logic.decide(rows,im,0))
        for i in range(23):im[13+i,756-i]=255
        self.assertEqual(logic.decide(rows,im,0),[('关闭游玩指引',745,24)])
        self.assertFalse(logic.decide(rows[:2],im,0))
        self.assertFalse(logic.decide(rows+[('确定',380,300)],im,0))

    def test_three_portraits_faint_hp(self):
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        for x in (195,384,573):im[165:290,x-46:x+46]=190
        with patch.object(tactics,'living',return_value=[0,1]),patch.object(tactics,'pic',return_value=im), \
             patch.object(tactics,'sim',return_value=.733) as score:
            self.assertEqual([tactics.target_x(im,i) for i in range(3)],[195,384,573])
            score.return_value=.4
            self.assertIsNone(tactics.target_x(im,0))
            score.return_value=.733
            im[165:290,510:645]=0
            self.assertIsNone(tactics.target_x(im,2))
            im[165:290,640:655]=190
            self.assertIsNone(tactics.target_x(im,2))

    def test_master_wardrobe(self):
        import mystic_codes as m
        import numpy as np
        rng=np.random.default_rng(51)
        refs={n:rng.integers(0,256,(31,31,3),dtype=np.uint8) for n in m.ICONS}
        for code,(_,icons,titles) in m.CODES.items():
            im=np.zeros((432,768,3),np.uint8)
            for x,n,skill in zip(m.BUTTONS,icons,titles):
                im[172:203,x-15:x+16]=refs[n]
                self.assertIn(skill,m.title(code,x).split('/'))
            self.assertEqual(m.identify(im,refs),(1 if code==110 else code,set(m.BUTTONS)))
            if code==40:
                self.assertTrue(m.eye_lit(im,refs[609]))
                self.assertFalse(m.eye_lit(im//2,refs[609]))
            im[:,500:630]=0
            self.assertIsNone(m.identify(im,refs))
        self.assertEqual(m.action(20,'burst',2),(544,None))
        self.assertEqual(m.action(20,'save',2),(596,None))
        self.assertEqual(m.action(210,'heal',1),(596,1))
        self.assertEqual(m.action(210,'burst',1),(544,None))
        self.assertEqual(m.action(110,'save',0),(650,0))
        self.assertEqual(m.action(30,'charge',2),(596,2))
        self.assertEqual(m.action(40,'cleanse',1),(596,1))
        self.assertEqual(m.action(40,'save',0),(544,0))
        self.assertIsNone(m.action(40,'burst',2))

    def test_master_cd_breakpoints(self):
        import mystic_codes as m
        names=['伊吹童子','诸葛孔明','阿尔托莉雅·卡斯特']
        def decide(pct,cd):
            return m.reduction(names,[1,1,1],[pct,99,99],[],cd)
        self.assertEqual(decide(60,{(0,2):2}),(0,2))
        self.assertEqual(decide(70,{(1,0):1}),(1,0))
        self.assertIsNone(decide(59,{(0,2):1}))
        self.assertIsNone(decide(90,{(0,2):3}))
        self.assertIsNone(decide(100,{(2,0):1}))
        self.assertEqual(decide(75,{(2,0):1}),(2,0))

    def test_master_panel_does_not_mistake_atlas_for_heal(self):
        import auto_grind as g
        import mystic_codes as m
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        with patch.multiple(g,skill_times={},pending=None,master_plan=None), \
             patch.object(g.tactics,'outfit_slots',return_value={544,596}), \
             patch.object(m,'refs',return_value={609:im}),patch.object(m,'eye_lit',return_value=True), \
             patch.object(m,'identify',return_value=(40,set(m.BUTTONS))),patch.object(g,'master_cd',return_value=2):
            self.assertEqual(g.master_panel(im,[.12,1,1],[],100,(544,0,98)),[('技能御主欧西里斯之尘',544,187)])
            self.assertEqual(g.pending,(0,100))
            self.assertEqual(g.master_panel(im,[1,1,1],[],105,(650,1,102,'adaptive','reduce',235)),
                             [('技能御主梅杰德之眼',650,187)])
            self.assertEqual(g.pending,(1,105))
            self.assertEqual(g.skill_times['cd_refresh'],235)
            self.assertEqual(g.master_panel(im,[1,1,1],[],109,(596,0,106,'charge_only')),
                             [('收起御主技能',716,185)])
            self.assertIsNone(g.pending)

    def test_master_confirmation_type(self):
        import auto_grind as g
        rows=[('取消',255,255),('决定',510,254),('充能时间',550,152),('幻想强化等级6',303,151)]
        with patch.object(g,'skill_controls',return_value=True):
            act=[('确认技能',510,254)]
            self.assertEqual(g.skill_dialog(act,rows,'技能御主瞬间强化/幻想强化',1),act)
            self.assertNotEqual(g.skill_dialog(act,rows,'技能御主梅杰德之眼',1),act)

    def test_master_swap_requires_ordered_frames(self):
        import mystic_codes as m
        import numpy as np
        import json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td,patch.object(m,'ROOT',Path(td)/'master_icons'):
            folder=Path(td)/'master_plans'/'9999999-1'
            folder.mkdir(parents=True)
            points=[(180,180),(480,180),(380,360)]
            (folder/'plan.json').write_text(json.dumps(dict(wave=1,turn=2,action='swap',points=points)))
            a=np.random.default_rng(4).integers(0,256,(432,768,3),dtype=np.uint8)
            for i,(x,y) in enumerate(points):
                m.cv.imencode('.png',a)[1].tofile(str(folder/f'{i}.png'))
                a[y-23:y+23,x-23:x+23]=255
            m.script.cache_clear()
            frames=m.script('9999999-1')[3]
            rows=[('请选择交换对象',380,80),('确定',380,360)]
            for i,(im,x,y) in enumerate(frames):
                self.assertEqual(m.swap_step(im,rows,frames,i)[0][1:],(x,y))
                self.assertFalse(m.swap_step(im,rows,frames,(i+1)%3))
                self.assertFalse(m.swap_step(im,rows+[('支付',230,200)],frames,i))
            self.assertFalse(m.swap_step(frames[2][0],rows[:1],frames,2))
            self.assertIsNone(m.script('../other'))
            self.assertIsNone(m.action(40,'swap',0))
            self.assertEqual(m.action(30,'shuffle',0),(650,None))
            m.script.cache_clear()

    def test_faint_hp_requires_matching_np_frame_and_blue_bar(self):
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        im[388,481:488]=(220,85,0)
        with patch.object(tactics,'pic',return_value=im),patch.object(tactics,'sim',side_effect=[.95,.86,.733,.92]):
            self.assertEqual(tactics.living(im),[0,1,2])
        with patch.object(tactics,'pic',return_value=im),patch.object(tactics,'sim',side_effect=[.95,.86,.733,.4]):
            self.assertEqual(tactics.living(im),[0,1])

    def test_master_live_cd_request_on_ibuki(self):
        import numpy as np
        import auto_grind as g
        import mystic_codes as m
        im=np.zeros((432,768,3),np.uint8)
        with patch.multiple(g,LOCAL_PROFILE=True,skill_times={150:1,'outfit':40},master_plan=None,pending=None,
             charged=set(),attack_lit=lambda _:True,attack_visible=lambda _:True,wait_opening=lambda _:False,
             future_team=lambda:False,match=lambda *_:1,tactical_wave=lambda _:3,castoria_evidence=lambda *_:True,
             frontline_names=lambda _:('伊吹童子','诸葛孔明','阿尔托莉雅'),charge_estimates=lambda *_:{0:60,1:30,2:0}), \
             patch.object(g,'ocr',create=True),patch.object(g.time,'monotonic',return_value=150), \
             patch.object(g.tactics,'pic',return_value=im),patch.object(m,'refs',return_value={609:im}), \
             patch.object(g.tactics,'gauges',return_value=([1,1,1],[],False,False)), \
             patch.object(g,'master_cd',return_value=2) as cd,patch.object(m,'impaired',return_value=False), \
             patch.multiple(party,quest_key='9999999-1',russia_finale=lambda:'',own=True):
            self.assertEqual(g.adaptive_master(im),[('展开御主技能',716,185)])
            self.assertEqual(g.master_plan,(650,0,150,'adaptive','reduce',150))
            with patch.object(m,'identify',return_value=(40,set(m.BUTTONS))),patch.object(m,'eye_lit',return_value=True), \
                 patch.object(g.tactics,'outfit_slots',return_value={544,596}):
                cd.return_value=0
                self.assertEqual(g.master_panel(im,[1,1,1],[],151,g.master_plan),[('收起御主技能',716,185)])
                self.assertNotIn('cd_refresh',g.skill_times)

    def test_guest_frontline_notice(self):
        import auto_grind as g
        rows=[('队伍确认',695,22),('助战编制条件',384,59),('请将支援从者设置为首发队员。',378,150),
              ('+助战',336,231),('+助战',427,231),('消耗值',51,362),('关闭',384,361)]
        self.assertEqual(g.formation_notice(rows),[('关闭助战首发说明',384,361)])
        for case in (rows[:-1],rows[:2]+rows[3:],rows+[('确定',530,360)],rows+[rows[-1]]):
            self.assertEqual(g.formation_notice(case),[])
        self.assertIsNone(g.formation_notice([rows[0]]))

    def test_story_guest_registry(self):
        import story_guests as s
        self.assertEqual((len(s.PHASES),len(s.POLICY)),(79,37))
        self.assertEqual(s.identify('3000213-5','等级80拿破仑'),'拿破仑')
        self.assertIsNone(s.identify('3000213-5','等级80孔明'))
        self.assertIsNone(s.identify('3000213-3','等级80拿破仑'))
        self.assertEqual(s.identify('3000801-4','玛修'),'阿尔托莉雅·卡斯特')
        for key,names in s.PHASES.items():
            for name in names:
                self.assertEqual(s.identify(key,name),name)

    def test_story_napoleon_charge_then_burst(self):
        import story_guests as s
        for avail,full,expected in [({1,2,3},False,3),({1,2,3},True,1),({2,3},True,2)]:
            self.assertEqual(s.plan('拿破仑',avail,full,False,False,True,85)[0],expected)
        self.assertIsNone(s.plan('拿破仑',{3},True,True,False,True,100))
        self.assertIsNone(s.plan('曼迪卡尔多',{2},True,True,True,True,100))

    def test_forced_archer_trailing_ocr_noise(self):
        import auto_grind as g
        from unittest.mock import Mock
        import numpy as np
        im=np.zeros((432,768,3),dtype=np.uint8)
        engine=Mock()
        with patch.object(party,'quest_key','3000213-5'), patch.object(g,'ocr',engine,create=True), \
             patch.object(g.Path,'is_file',return_value=True), patch.object(g,'pending',None), \
             patch.object(g,'skill_times',{}), patch.object(g,'guest_badge',side_effect=lambda _,i:i==1), \
             patch.object(g,'frontline_names',return_value=('','等级80拿破仑享','')), \
             patch.object(g,'bright_button',return_value=True), patch.object(g,'tactical_wave',return_value=3):
            engine.text_rec.return_value=([('等级80拿破仑',.91),('等级80拿破仑享',.87)],0)
            self.assertEqual(g.story_step(im,[0,1,0],[1],False,100),[])
            engine.text_rec.return_value=([('等级80拿破仑',.91)]*2,0)
            self.assertEqual(g.story_step(im,[0,1,0],[1],False,100),[(b.PREFIX+'凯旋的魅力',235,349)])
            self.assertEqual(g.story_step(im,[0,1,0],[1],False,110),[(b.PREFIX+'火力支援（炮）',288,349)])

    def test_story_battery_waits_for_hud_before_attack(self):
        import auto_grind as g
        with patch.object(party,'quest_key','3000213-5'):
            self.assertTrue(g.waiting_for_skill('确认技能',9))
            self.assertFalse(g.waiting_for_skill('确认技能',12))
            self.assertFalse(g.waiting_for_skill('技能指定第3位',9))
        with patch.object(party,'quest_key','3000213-3'):
            self.assertFalse(g.waiting_for_skill('确认技能',9))

    def test_sin_mash_duo_locks_and_notices(self):
        import auto_grind as g
        import logic
        rows=[('返回',65,25),('双人战',384,27),('队伍确认',695,21),('盾兵',44,128),
              ('枪兵',164,126),('关',531,409),('开始任务',700,403)]
        for x in (321,449,570,690):
            rows.extend([('限定2骑',x,220),('出击',x,235)])
        with patch.multiple(party,quest_key='3000305-2',borrowed_name='莲偶'):
            for title,body in [('编成限制','请将玛修设置为首发队员。'),
                               ('编成条件','要进行本关卡请从持有从者中选择1骑并从支援从者中选择1骑进行编队')]:
                dlg=[(title,384,57),(body,384,150),('限定2骑',323,220),('出击',321,236),('关闭',384,360)]
                self.assertEqual(g.formation_notice(dlg),[('关闭双人战说明',384,360)])
                self.assertFalse(g.formation_notice(dlg+[('确定',500,350)]))
                self.assertFalse(logic.launch_formation(rows+dlg,None))
            self.assertEqual(logic.launch_formation(rows,None),[('开始任务',700,403)])
            self.assertFalse(logic.launch_formation(rows[:-1],None))
            with patch.object(party,'borrowed_name','孔明'):
                self.assertFalse(logic.launch_formation(rows,None))

    def test_map_marker_behind_open_quest_panel(self):
        import logic
        import numpy as np
        rows=[('人智统合真国SIN',650,16),('关闭',66,26),('任务进行度',574,114),
              ('第4节',418,135),('异境的魔兽',496,86),('AP12',489,131)]
        im=np.zeros((432,768,3),np.uint8)
        with patch.object(logic.Path,'is_file',return_value=True), patch.object(logic.cv,'imread',return_value=im[:36,:58]), \
             patch.object(logic.cv,'minMaxLoc',return_value=(0,.89,(0,0),(298,179))), \
             patch.object(party,'plan') as plan, patch('portable_map.locate',return_value=(418,79)) as locate:
            self.assertEqual(logic.route(rows,im),[('主线任务',503,101)])
            plan.assert_called_once_with(rows,im,(418,79))
            locate.return_value=None
            self.assertFalse(logic.route(rows,im))

    def test_sin_break_objective_requires_both_enemies(self):
        import auto_grind as g
        from unittest.mock import Mock
        import numpy as np
        key='3000310-2'
        q=dict(war=303,waves=1,end=[('A','saber',183062),('B','berserker',605880)])
        im=np.zeros((432,768,3),np.uint8)
        engine=Mock()
        with patch.multiple(party,quest_key=key,BOSSES={key:q},preferences={},fixed_party=False), \
             patch.object(g,'wave_pair',return_value=(1,1)),patch.object(g,'ocr',engine,create=True), \
             patch.object(g,'selected_bars',return_value=[300]) as marked:
            engine.text_rec.return_value=([('重瞳',.97),('兰陵王',.93)],0)
            self.assertEqual(g.sin_focus(im),[('锁定重瞳',224,24)])
            marked.return_value=[150]
            self.assertFalse(g.sin_focus(im))
            marked.return_value=[300]
            engine.text_rec.return_value=([('重瞳',.97),('其他',.93)],0)
            self.assertFalse(g.sin_focus(im))
            with patch.object(party,'preferences',{'support':'aoe'}):
                self.assertFalse(party.sin_break())
            q['waves']=3
            self.assertFalse(party.sin_break())

    def test_sleep_text_and_partial_hand(self):
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        for x,y in ((246,124),(523,124),(77,303),(384,303)):
            im[y-6:y+6,x-14:x+27]=235
        def read(crops):
            self.assertEqual(len(crops),4)
            return [('无法行动',.99),('行动二',.96),('不能行动',.99),('无法行动',.64)],0
        rows=tactics.hand_labels(im,read)
        self.assertEqual(tactics.locked_cards(im,rows),{246,77})
        self.assertEqual(tactics.played_cards(im,rows),{523:2})
        self.assertFalse(tactics.hand_labels(im,None))
        self.assertFalse(tactics.hand_labels(im,lambda crops:([],0)))

    def test_double_lord_failure_changes_only_same_quest(self):
        key='3000313-3'
        with patch.multiple(party,quest_key=key,mode='aoe',enemy='berserker',preferences={},
                            fixed_party=False,tries=0,retry_support='领主洛格雷斯',retry_stage=key), \
             patch.object(party,'_can_switch',return_value=True),patch.object(party,'_ibuki_ready',return_value=True), \
             patch.object(party,'_ibuki_group',return_value=True),patch.object(party,'lord_route',return_value=12), \
             patch.object(party,'tab_x',return_value=257):
            self.assertEqual(party.choose([],None),[('查找术呆',257,77)])
            party.tries=0
            party.retry_stage='3000313-2'
            self.assertNotEqual(party.choose([],None),[('查找术呆',257,77)])

    def test_enemy_wipe_is_story_only_with_clean_dialogue(self):
        import auto_grind as g
        import numpy as np
        rows=[('跳过',715,24),('玛修',44,314),('敌人全灭。 暂时能确保安全了。',200,362),('自动',735,382)]
        self.assertFalse(g.danger_reason(rows))
        self.assertEqual(g.decide(rows,np.zeros((432,768,3),np.uint8),0),[('剧情跳过',715,24)])
        for bad in (rows[1:],rows+[('是否使用1个圣晶石续关？',384,133)],rows+[('我方全灭',735,382)]):
            self.assertEqual(g.danger_reason(bad),'战败')

    def test_recenter_map_requires_two_fresh_markers(self):
        import logic
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        rows=[('管理室',66,25),('菜单',712,392),('人智统合真国SIN',652,16)]
        nav=logic.Navigation()
        nav.sent(('主线地图',170,236),0,im,'old')
        act=[('主线地图',466,105)]
        with patch('portable_map.locate',return_value=(466,105)):
            for t in (1,6):
                self.assertEqual(nav.observe(rows,act,t,im+50,'old'),([],''))
            self.assertEqual(nav.observe(rows,act,9,im+50,'old'),(act,''))
            nav.sent(act[0],9,im+50,'old')
            self.assertEqual(nav.observe(rows,act,19,im+50,'old'),([],''))
            self.assertIn('导航未确认',nav.observe(rows,act,56,im+50,'old')[1])

    def test_master_strip(self):
        import mystic_codes as m
        self.assertEqual(m.cooldowns('剩余3/3/3'), (3,3,3))
        self.assertEqual(m.cooldowns('剩余-/11/-'), (0,11,0))
        self.assertIsNone(m.cooldowns('剩余3/3'))
        self.assertIsNone(m.cooldowns('剩余3/?/1'))
        self.assertFalse(m.needs_panel(596,(0,11,0),None))
        self.assertFalse(m.needs_panel(0,(3,3,3),None))
        self.assertTrue(m.needs_panel(544,(0,11,0),None))
        self.assertFalse(m.needs_panel(544,None,frozenset()))
        self.assertTrue(m.needs_panel(650,None,{650}))
        self.assertFalse(m.needs_panel(596,None,{650}))

    def test_master_one_read_for_four_requests(self):
        import auto_grind as g
        import numpy as np
        from unittest.mock import Mock
        im=np.zeros((432,768,3),np.uint8)
        reader=Mock()
        reader.text_rec.return_value=([('剩余3/3/3',.96)]*2,0)
        requests=iter([544,596,650,0,None])
        def plan(*args):
            x=next(requests)
            if x is None:return [('攻击',680,360)],False
            g.master_plan=(x,0,1)
            return [('展开御主技能',716,185)],False
        with patch.object(g,'ocr',reader,create=True),patch.object(g,'master_plan',None),patch.object(g,'skill_times',{}),patch.object(g,'plan_actions',plan),patch.object(g,'info'):
            self.assertEqual(g.local_actions(im,False,0)[0][0][0],'攻击')
            reader.text_rec.assert_called_once()

    def test_break_budget(self):
        xs=tactics.XS[:3]
        colors=dict.fromkeys(xs,'R')
        roles=dict.fromkeys(xs,'attacker')
        crits=dict.fromkeys(xs,100)
        estimate=tactics.break_budget(xs,colors,roles,crits,set(xs),set())
        self.assertGreater(estimate,22000)
        self.assertLess(tactics.break_budget(xs,colors,roles,dict.fromkeys(xs,50),set(),set()),22000)
        self.assertEqual(tactics.break_budget(xs,colors,dict.fromkeys(xs,'helper'),crits,set(xs),set()),0)

    def test_break_hp_evidence(self):
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        im[23:30,351:435]=(20,10,200)
        im[23:30,351:361]=(200,28,145)
        read=lambda cells:([('8,200',.99)]*2,0)
        self.assertFalse(tactics.break_hp(im,read))
        im[36:39,351:354]=(200,28,145)
        self.assertEqual(tactics.break_hp(im,read),8200)
        self.assertFalse(tactics.break_hp(im,lambda cells:([('8,200',.99),('8,209',.99)],0)))
        im[23:30,200:284]=(20,10,200)
        self.assertFalse(tactics.break_hp(im,read))

    def test_qin_retry(self):
        key='3000320-2'
        with patch.multiple(party,quest_key=key,mode='single',enemy='ruler',preferences={},
                            fixed_party=False,tries=0,retry_support='莉莉丝',retry_stage=key), \
             patch.object(party,'_can_switch',return_value=True),patch.object(party,'_portraits',return_value=[1,2]), \
             patch.object(party,'tab_x',return_value=257):
            self.assertEqual(party.choose([],None),[('查找术呆',257,77)])
            party.tries=0
            party.retry_stage=''
            self.assertNotEqual(party.choose([],None),[('查找术呆',257,77)])

    def test_qin_all_tab(self):
        with patch.multiple(party,quest_key='3000320-2',mode='single',enemy='ruler',preferences={},
                            fixed_party=False,tries=0,retry_stage=''),patch.object(party,'tab_x',return_value=91), \
             patch.multiple(party,borrowed_name='',borrowed_class='',borrowed_role='',own=False):
            self.assertEqual(party.choose([],None),[('筛选克制职阶',91,77)])
            rows=[('100/102',80,240),('从者贞德〔Alter〕',240,285),('宝具咆哮吧，吾之愤怒等级3',260,311)]
            self.assertEqual(party.choose(rows,None),[('高等级助战',335,270)])
            self.assertEqual(party.borrowed_class,'avenger')

    def test_qin_plan(self):
        self.assertNotIn(235,tactics.qin_order(1,True))
        self.assertIn(235,tactics.qin_order(1,False))
        self.assertEqual(tactics.qin_order(2,False),(97,532,235))
        self.assertEqual(tactics.qin_order(3,True),())

    def test_sin_tree_no_forced_arts_retry(self):
        with patch.multiple(party,quest_key='3000320-4',mode='single',enemy='assassin',preferences={},
                            fixed_party=False,tries=0,retry_support='坂田金时',retry_stage='3000320-4'), \
             patch.object(party,'_can_switch',return_value=True),patch.object(party,'_portraits',return_value=[]), \
             patch.object(party,'tab_x',return_value=257):
            self.assertNotEqual(party.choose([],None),[('查找术呆',257,77)])

    def test_mayall_red(self):
        with patch.multiple(party,quest_key='3000320-4',mode='single',enemy='assassin',preferences={},
                            fixed_party=False,tries=0,retry_support='坂田金时',retry_stage='3000320-4'), \
             patch.object(party,'_can_switch',return_value=True),patch.object(party,'_portraits',return_value=[1,2]), \
             patch.object(party,'tab_x',return_value=345),patch.object(party.Path,'is_file',return_value=True):
            self.assertEqual(party.lord_route(),13)
            self.assertEqual(party.choose([],None),[('筛选克制职阶',345,77)])

    def test_mayall_caster(self):
        with patch.multiple(party,quest_key='3000320-4',mode='single',enemy='assassin',preferences={},
                            fixed_party=False,tries=0,borrowed_name='',borrowed_class='',borrowed_role='',own=False), \
             patch.object(party,'_can_switch',return_value=True),patch.object(party,'_portraits',return_value=[1,2]), \
             patch.object(party,'tab_x',side_effect=lambda im,c:c),patch.object(party.Path,'is_file',return_value=True):
            self.assertEqual(party.choose([],None)[0][1],'caster')
            rows=[('100/100',80,240),('从者水妃摩根',240,285),('宝具孵化希望夏之水镜等级2',260,311)]
            self.assertEqual(party.choose(rows,None),[('高等级助战',335,270)])
            self.assertEqual(party.lord_team(),13)
            self.assertEqual(party.borrowed_class,'caster')
            self.assertEqual(party.borrowed_role,'aoe')

    def test_india_locked(self):
        import auto_grind as g,logic
        with patch.object(party,'quest_key','3000403-1'):
            prompt=[('编成条件',384,59),('要进行本关卡',384,192),('需要设置3骑从者',384,216),('作为首发队员',384,239),('关闭',384,360)]
            self.assertEqual(g.formation_notice(prompt),[('关闭印度编成条件',384,360)])
            self.assertFalse(g.formation_notice(prompt+[('圣晶石',390,250)]))
            fixed=[('受限',384,27),('队伍确认',695,21),('返回',65,25),('关',531,409),('战斗开始',700,403),('盾兵',44,126)]
            fixed.extend(('出击成员固定',x,213) for x in (200,320,450))
            self.assertEqual(logic.launch_formation(fixed,None),[('开始任务',700,402)])
            self.assertFalse(logic.launch_formation(fixed[:-1],None))
            edit=fixed[-3:]+[('盾兵',45,127),('编成限制',384,21),('只可选择玛修',384,48),('取消',85,408),('决定',700,402)]
            self.assertEqual(g.formation_notice(edit),[('印度限定队确认',700,402)])
            self.assertFalse(g.formation_notice(edit[:-1]))

    def test_india_scathach_refund(self):
        nps=[('兽冠',246,113),('贯穿死翔之枪',523,113)]
        colors={77:'G',231:'B',384:'R'}
        crits={77:100,231:100,384:100}
        pick=tactics.india_refund
        self.assertEqual(pick(nps,[77,231],colors,crits),([nps[1]],[77,231]))
        self.assertEqual(pick(nps,[231,384],colors,crits),([nps[1]],[384,231]))
        self.assertFalse(pick(nps,[77],colors,crits))
        self.assertFalse(pick(nps[:1],[77,231],colors,crits))
        self.assertFalse(pick(nps,[77,231],colors,{77:10,231:20}))

    def test_atlantis_fixed_mash(self):
        import auto_grind as g,logic,story_guests
        rows=[('仅限先发',383,27),('队伍确认',696,21),('返回',65,24),('关',531,409),
              ('盾兵',45,127),('裁定者',164,128),('骑宾',284,126),('战斗开始',700,403),
              ('出击成员固定',200,212),('出击成员固定',321,213)]
        for x in (449,570,689):rows.extend([('限定3骑',x,220),('出击',x,236)])
        dlg=[('编制限制',384,58),('请将玛修设置为首发队员。',378,216),('关闭',384,360)]
        with patch.object(party,'quest_key','3000505-3'):
            self.assertEqual(g.formation_notice(dlg),[('关闭玛修首发说明',384,360)])
            self.assertEqual(logic.launch_formation(rows,None),[('开始任务',700,402)])
            self.assertFalse(logic.launch_formation(rows+dlg,None))
            for i in range(len(rows)):
                self.assertFalse(logic.launch_formation(rows[:i]+rows[i+1:],None))
            for name in ('夏洛克·福尔摩斯','莱昂纳多·达·芬奇'):
                self.assertEqual(story_guests.identify(party.quest_key,name),name)

    def test_atlantis_corday(self):
        import logic
        rows=[('返回',65,25),('单骑出击',383,27),('队伍确认',696,22),('自动使用',494,400),
              ('关',531,409),('助战',105,118),('暗匿者',44,128),('战斗开始',700,403)]
        for x in (200,320,450,570,690):
            rows.extend([('非编成对象',x,213),('仅限助战',x,228),('可出击',x,243)])
        with patch.object(party,'quest_key','3000506-1'):
            self.assertEqual(logic.launch_formation(rows,None),[('开始任务',700,403)])
            for i in range(len(rows)):
                self.assertFalse(logic.launch_formation(rows[:i]+rows[i+1:],None))
            self.assertFalse(logic.launch_formation(rows+[('圣晶石',320,220)],None))

    def test_atlantis_orion_corday(self):
        import logic
        rows=[('返回',65,25),('双人战',385,26),('队伍确认',696,21),('关',531,409),
              ('+助战',99,118),('+助战',220,117),('暗匿者',164,127),('100级',49,322),
              ('45级',174,322),('战斗开始',700,403),('出击成员固定',80,212),('出击成员固定',200,212)]
        for x in (321,449,570,690):
            rows.extend([('只有助战',x,220),('可以出击',x,236)])
        for key in logic.ATLANTIS_DUO:
            with patch.object(party,'quest_key',key):
                if key=='3000516-2':
                    rows[5:7]=[('+助战',220,117)]
                if key=='3000506-3':
                    self.assertFalse(logic.launch_formation(rows,None))
                    rows[8]=('75级',173,323)
                    rows[5:6]=[('+',206,117),('助战',225,117)]
                self.assertEqual(logic.launch_formation(rows,None),[('开始任务',700,402)])
                for i in range(len(rows)):
                    self.assertFalse(logic.launch_formation(rows[:i]+rows[i+1:],None))
        with patch.object(party,'quest_key','3000007-1'):
            self.assertFalse(logic.launch_formation(rows,None))

    def test_atlantis_single_guest(self):
        import logic
        for key,(level,hp) in logic.ATLANTIS_SOLO.items():
            rows=[('返回',65,25),('单骑出击',383,27),('队伍确认',696,22),('自动使用',494,400),
                  ('关',531,409),('+助战',99,118),(level,49,322),(hp,106,338),('战斗开始',700,403)]
            for x in (200,320,450,570,690):
                rows.extend([('非编成对象',x,213),('仅限助战',x,228),('可出击',x,243)])
            with patch.object(party,'quest_key',key):
                self.assertEqual(logic.launch_formation(rows,None),[('开始任务',700,403)])
                for i in range(len(rows)):
                    self.assertFalse(logic.launch_formation(rows[:i]+rows[i+1:],None))
                self.assertFalse(logic.launch_formation(rows+[('圣晶石',320,220)],None))


class SupportRouting(unittest.TestCase):
    def test_guest_without_stage_requires_matching_class(self):
        import auto_grind as g
        import numpy as np
        from unittest.mock import Mock
        im=np.zeros((432,768,3),dtype=np.uint8)
        engine=Mock()
        with (patch.multiple(party,quest_key='',preferences={},borrowed_name='宫本武藏',borrowed_class='saber'),
              patch.object(g,'ocr',engine,create=True),patch.object(g.Path,'is_file',return_value=True),
              patch.object(g,'guest_badge',return_value=True),patch.object(g,'skill_times',{}),
              patch.object(g,'frontline_names',return_value=('','','等级90宫本武藏')),
              patch.object(g,'bright_button',return_value=True),patch.object(g,'pending',None),
              patch.object(g,'tactical_wave',return_value=3)):
            engine.text_rec.return_value=([('狂战士',.95)],0)
            self.assertFalse(g.story_step(im,[0,0,1],[2],False,100))
            engine.text_rec.return_value=([('剑士',.95)],0)
            for t,skill in [(100,'第五势'),(105,'天眼'),(110,'无空')]:
                self.assertEqual(g.story_step(im,[0,0,1],[2],t==110,t)[0][0],b.PREFIX+skill)

    def test_machine_handoff(self):
        import session_state as s
        for key in ('3000607-2','3000614-2','3000622-3'):
            self.assertTrue(s.machine_handoff('主线任务',key))
            self.assertTrue(s.machine_handoff('开始任务',key))
            self.assertFalse(s.machine_handoff('战斗结算',key))
        for key in ('3000606-5','3000607-1','3000622-1',''):
            self.assertFalse(s.machine_handoff('主线任务',key))

    def test_olympus_launch(self):
        import logic
        rows=[('受限',384,27),('队伍确认',695,21),('返回',65,25),('关',531,409),
              ('剑士',164,127),('枪兵',284,128),('出击成员固定',200,213),
              ('出击成员固定',321,213),('战斗开始',700,403)]
        with patch.object(party,'quest_key','3000607-1'):
            self.assertEqual(logic.launch_formation(rows,None),[('开始任务',700,402)])
            for row in rows:
                self.assertFalse(logic.launch_formation([r for r in rows if r!=row],None))

    def test_olga_support_binding(self):
        rows=[('等级100/100',86,120),('从者',160,164),('U－奥尔加玛丽',290,164),
              ('宝具',160,188),('既已过去的人理之终等级5',310,188)]
        with (patch.multiple(party,preferences={},tries=0,mode='aoe',own=False,borrowed_name='',
                            borrowed_class='',borrowed_role='',enemy='lancer',fixed_party=False,quest_key='3000204-4'),
              patch.object(party,'lord_route',return_value=12),
              patch.object(party,'units',[('u奥尔加玛丽','既已过去的人理之终','unBeastOlgaMarie','aoe')])):
            self.assertEqual(party.choose(rows,None),[('高等级助战',335,150)])
            self.assertTrue(party.olga_team())
            self.assertEqual(party.lord_team(),12)
            party.borrowed_class='caster'
            self.assertFalse(party.olga_team())
            party.tries=0
            self.assertNotEqual(party.choose(rows[:-1],None)[0][0],'高等级助战')

    def test_olga_before_borrow(self):
        import auto_grind as g
        import numpy as np
        from unittest.mock import Mock
        rows=[('助战选择',692,21),('等级120/120',86,120),('从者',160,164),
              ('Ｕ－奥尔加玛丽',290,164),('宝具',160,188),('既已过去的人理之终等级5',310,188)]
        head=[('关闭',65,25),('Ｕ－奥尔加玛丽',330,81)]
        detail=head+[('究极宣言 EX',340,160),('核能设施 B',340,230)]
        self.assertTrue(g.olga_row(rows,120))
        self.assertFalse(g.olga_row(rows,240))
        page=rows+[(s,x,v+120) for s,x,v in rows[1:]]
        with (patch.object(party,'olga_team',return_value=True) as enabled,
              patch.object(g,'capture',return_value=None),
              patch.object(g,'same_olga_row',return_value=True) as same,
              patch.object(g,'inspect_olga',side_effect=['support','attack','support','support','support','support'])):
            self.assertEqual(g.select_olga(None,page,120),(240,'attack'))
            self.assertEqual(g.select_olga(None,page,120),(120,'support'))
            same.return_value=False
            self.assertIsNone(g.select_olga(None,page,120))
            enabled.return_value=False
            self.assertEqual(g.select_olga(None,page,120),(120,'support'))
        self.assertFalse(g.olga_detail(detail+[('天衣无缝 EX',330,290)]))
        self.assertFalse(g.olga_detail(detail[:-1]))
        self.assertFalse(g.olga_detail(detail+[('是否',200,200)]))
        self.assertEqual(g.olga_detail(head+[('空前绝后',330,130),('惊天动地',330,222)])[0],'attack')
        im=np.zeros((432,768,3),dtype=np.uint8)
        swap=im.copy()
        swap[125:134,170:191]=255
        with (patch.object(g,'tap',return_value=True) as tap,patch.object(g,'focus',return_value=True),
              patch.object(g,'stop',Mock(wait=Mock(return_value=False))),patch.object(g.Path,'exists',return_value=False),
              patch.object(g,'small',side_effect=lambda x:x),patch.object(g,'capture',return_value=im) as cap,
              patch.object(g,'read',side_effect=[head+[('技能',310,110)],detail,rows,detail,rows])):
            self.assertEqual(g.inspect_olga(im,rows,120),'support')
            self.assertEqual([c.args[0][0] for c in tap.call_args_list],['查看所长助战详情','查看持有技能','返回助战列表'])
            cap.side_effect=[im,im,swap,swap]
            self.assertIsNone(g.inspect_olga(im,rows,120))

    def test_olga_three_waves(self):
        buttons={45,97,150,235,288,341,426,478,532}
        spent={'olga_form':'attack'}
        def step(w,ready,pct):
            return tactics.olga_order(w==3,buttons,ready,pct,[1]*3,False,spent,wave=w)
        self.assertEqual(step(1,[0],[100,0,0])[0],45)
        for x in (45,97,341,288,235):
            move=step(1,[],[70,20,20])
            self.assertEqual(move[0],x)
            if x==235:self.assertEqual(move[2],0)
            spent[x]=1
        self.assertIsNone(step(1,[0],[100,20,20]))
        self.assertEqual(step(2,[],[70,40,40])[0],478)
        spent[478]=1
        self.assertIsNone(step(2,[2],[70,40,100]))
        self.assertEqual(step(3,[0],[100,40,20])[0],426)
        spent[426]=1
        self.assertEqual(step(3,[0,2],[100,40,100])[0],150)
        spent[150]=1
        self.assertIsNone(step(3,[0,2],[100,40,100]))
        hand=[('np',x,113) for x in (385,246,523)]
        for w,xs in enumerate(([246],[523],[523,246]),1):
            self.assertEqual([p[1] for p in tactics.olga_chain(hand,w)],xs)
        self.assertEqual(tactics.olga_chain(hand[1:2],3),hand[1:2])

    def test_olga_burst_window(self):
        def move(enemy,*,np=100,ready=True,hp=1,used=(),wave=2,form='attack',danger=False):
            spent={'olga_form':form,**dict.fromkeys(used,1)}
            plan=tactics.olga_order(wave==3,{426,478,532},[2] if ready else [],
                                    [70,40,np],[hp,1,1],danger,spent,wave=wave,
                                    enemy_hp=enemy,guest_np=np)
            return plan[0] if plan else None
        self.assertIsNone(move(18000))
        self.assertIsNone(move(0))
        self.assertEqual(move(40000),532)
        self.assertEqual(move(125000,np=0,ready=False,used=(532,)),478)
        self.assertEqual(move(125000,np=300,used=(532,478)),426)
        self.assertEqual(move(125000,np=99),426)
        self.assertEqual(move(125000,hp=.30),426)
        self.assertEqual(move(125000,used=(478,)),426)
        self.assertEqual(move(125000,form='support'),426)
        self.assertEqual(move(20000,danger=True),426)
        self.assertEqual(move(20000,wave=3,np=20,ready=False,used=(478,)),426)
        self.assertEqual(move(125000,wave=3),532)
        self.assertIsNone(move(125000,wave=1))

    def test_olga_target_hp(self):
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        for x in (96,398):im[23:30,x-49:x+43,2]=200
        def read(*values):
            return tactics.olga_enemy_hp(im,lambda crops: ([(v,.99) for v in values],None))
        self.assertEqual(read('12,123','12123','120,500','120500'),120500)
        self.assertEqual(read('12,123','12123','120,500','20,500'),0)
        self.assertEqual(read('12,123','12123'),0)

    def test_olga_forms(self):
        import auto_grind as g
        def plan(form,ready,available=(426,478,532),final=False):
            return tactics.olga_order(final,set(available),ready,[70,15,100],[1]*3,False,
                                      {'olga_form':form} if form else {})
        self.assertFalse(plan(None,[2],[532]))
        self.assertEqual(plan(None,[2])[0],426)
        self.assertEqual(plan(None,[])[0],478)
        self.assertEqual(plan('support',[2])[1],'助战·核能设施')
        self.assertEqual(plan('support',[0,2])[1],'助战·终极U')
        self.assertNotEqual(plan('support',[0,2],final=True)[0],532)
        self.assertEqual(plan('attack',[0,2])[1],'助战·天衣无缝')
        for form,skills in tactics.OLGA_SKILLS.items():
            for x,title in skills.items():
                label=b.PREFIX+'/'.join(v[x] for v in tactics.OLGA_SKILLS.values())
                rows=[(title+' EX 等级10',330,150),('充能时间',548,150)]
                self.assertEqual(g.confirmed_olga_form(label,rows),form)
                self.assertIsNone(g.confirmed_olga_form(label,rows[:1]))
                self.assertIsNone(g.confirmed_olga_form(b.PREFIX+'未知',rows))

    def test_olga_charge_guards(self):
        def plan(available,ready,hp=1):
            return tactics.olga_order(False,set(available),ready,[72,18,55],[1,1,hp],False,{'olga_form':'attack'})
        self.assertEqual(plan([478,532],[2])[0],532)
        self.assertEqual(plan([478,532],[])[0],478)
        self.assertFalse(plan([532],[2]))
        self.assertFalse(plan([478,532],[],.2))
        self.assertEqual(plan([235],[]),(235,'领主单充',0))

    def test_kintoki_rider_only(self):
        import auto_grind as g
        from unittest.mock import Mock
        import numpy as np
        im=np.zeros((432,768,3),dtype=np.uint8)
        engine=Mock()
        with (patch.object(g,'ocr',engine,create=True),patch.object(g,'skill_times',{}),
              patch.object(g,'bright_button',return_value=True)):
            engine.text_rec.return_value=([('狂战士',.96),('80坂田金时',.95)],0)
            self.assertFalse(g.rider_kintoki(im,1,1,[],100))
            engine.text_rec.return_value=([('骑兵',.96),('80坂田金时',.95)],0)
            self.assertEqual(g.rider_kintoki(im,1,1,[],100)[0][0],b.PREFIX+'动物会话')
            self.assertEqual(g.rider_kintoki(im,1,1,[1],103)[0][0],b.PREFIX+'千里疾走')

    def test_short_guest_ocr(self):
        import auto_grind as g
        from unittest.mock import Mock
        import numpy as np
        engine=Mock()
        im=np.zeros((432,768,3),dtype=np.uint8)
        with (patch.object(party,'quest_key','3000607-2'),patch.object(g,'ocr',engine,create=True),
              patch.object(g.Path,'is_file',return_value=True),patch.object(g,'guest_badge',return_value=True),
              patch.object(g,'skill_times',{}),patch.object(g,'frontline_names',return_value=('','','')),
              patch.object(g,'bright_button',return_value=True),patch.object(g,'pending',None),
              patch.object(g,'charge_estimates',return_value={2:50}),patch.object(g,'tactical_wave',return_value=1)):
            bad=([('买级80凯妮斯',.77)]*2,0)
            engine.text_rec.side_effect=[bad,([('80凯妮斯',.99),('30凯妮斯',.92)],0),bad,([('80凯妮斯',.99)]*2,0)]
            self.assertFalse(g.story_step(im,[0,0,1],[],False,100))
            self.assertEqual(g.story_step(im,[0,0,1],[],False,100)[0][0],b.PREFIX+'怪力')

    def test_dual_guest_cost(self):
        import auto_grind as g
        rows=[('无法变更支援从者的配置',384,48),('编成限制',384,21),('队伍编制',695,22),
              ('出击成员固定',200,213),('出击成员固定',321,213),('决定',700,402),('取消',85,408)]
        self.assertFalse(g.formation_notice(rows+[('109/108',594,416)]))
        self.assertEqual(g.formation_notice(rows+[('105/108',594,416)]),[('确认双固定支援编队',700,402)])

    def test_special_party_overlay(self):
        import auto_grind as g
        rows=[('自动编成执行确认',384,50),('不进行自动编成',212,362),('详细设定',384,362),
              ('自动编成',557,362),('该关卡为不使用通常编队设置',384,92),('的特殊关卡。',360,112),('是否进行自动编队？',380,190)]
        with patch.object(party,'quest_key','3000607-1'):
            self.assertEqual(g.formation_notice(rows),[('特殊关卡自动编成',556,362)])
            self.assertEqual(g.formation_notice(rows[:-1]),[])
            self.assertEqual(g.formation_notice(rows+[('消耗圣晶石',380,215)]),[])

    def test_stage_ocr_suffix(self):
        if not party.QUESTS:self.skipTest('requires local quest database')
        self.assertEqual(party._candidates('汝乃躬耕星辰之丰饶川qulest',306,6,5),['3000606-5'])

    def test_single_guest_without_stage(self):
        rows=[('客将从者',180,138),('从者',159,180),('宫本武藏',244,179),
              ('宝具',162,201),('六道五轮·俱利伽罗天象',320,201)]
        with patch.multiple(party,preferences={},tries=0,own=False,borrowed_role='',
                            borrowed_name='',borrowed_class=''),patch.object(party,'_auto_encounter',return_value=''):
            self.assertEqual(party.choose(rows,None),[('剧情助战',324,168)])
            self.assertEqual(party.borrowed_class,'saber')
            for extra in [('等级90/90',88,238),('取消',300,200),('客将从者',180,258)]:
                self.assertIsNone(party.solo_guest(rows+[extra]))

    def test_art_marker_and_mode(self):
        import numpy as np
        im=np.random.default_rng(15).integers(0,200,(432,768,3),dtype=np.uint8)
        im[200:206,113:117]=(125,250,250)
        ref=party.ce_strip(im,118).copy()
        self.assertTrue(party.ce_matches(im,120,ref))
        self.assertFalse(party.ce_matches(im,238,ref))
        rows=[('等级100/100',87,118),('从者',161,164),('阿尔托莉雅·卡斯特',300,164),
              ('宝具',161,184),('环抱着你的希望之星',300,184)]
        with patch.multiple(party,preferences={'mode':'farm','farm_bonus':'bond'},tries=0,
                            own=False,borrowed_role='',borrowed_name='',borrowed_class=''),patch.object(
                            party,'bonus_reference',return_value=ref),patch.object(party,'_identify',return_value=('support','caster')):
            self.assertEqual(party.choose(rows,im),[('高等级助战',335,148)])
            im[199:208,110:121]=0
            self.assertFalse(party.ce_matches(im,118,ref))
            self.assertNotEqual(party.choose(rows,im)[0][0],'高等级助战')
            party.preferences['mode']='story'
            self.assertEqual(party.bonus_goal(),'power')
