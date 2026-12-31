"""No real screenshots or private profile needed."""
import unittest
from unittest.mock import patch
import borrowed_skills as b


class NPPrep(unittest.TestCase):
    k = ('坂田金时', 'berserker')

    def test_bind_class_and_live_name(self):
        self.assertEqual(b.identify('坂田金时', '', '狂战士等级120坂田金时'), self.k)
        self.assertEqual(b.identify('坂田金时', 'berserker', '等额120坂田金时'), self.k)
        self.assertIsNone(b.identify('坂田金时', '', '等级90坂田金时'))
        self.assertIsNone(b.identify('坂田金时', 'berserker', '骑兵等级90坂田金时'))
        self.assertIsNone(b.identify('坂田金时', 'berserker', '狂战士等级90摩根'))
        self.assertEqual(b.identify('妖精骑士兰斯洛特','lancer','枪兵等级100梅柳齐娜'),('梅柳齐娜','lancer'))

    def test_babylonia_support_battle_names(self):
        jack=b.identify('雾都弃子','assassin','暗匿者等级90杰克')
        ciel=b.identify('谜之代行者C.I.E.L','moonCancer','等级100C.I.E.L')
        self.assertEqual(b.plan(jack,'single',3,[2],100,{1,2,3}),(1,'技能助战·雾夜的凶杀'))
        self.assertIsNone(b.plan(jack,'single',3,[],90,{1,2,3}))
        self.assertEqual(b.plan(ciel,'single',3,[2],100,{1,2,3}),(2,'技能助战·相位滑剑'))
        self.assertIsNone(b.plan(ciel,'single',3,[],90,{1,2,3}))

    def test_hold_then_buff_without_wasting_battery(self):
        def next_step(wave, pct, slots, danger=False):
            return b.plan(self.k, 'single', wave, [2] if pct>=100 else [], pct, slots, danger)
        self.assertIsNone(next_step(1, 105, {1,2}))
        self.assertEqual(next_step(3, 105, {1,2}), (1,'技能助战·怪力'))
        self.assertIsNone(next_step(3, 105, {2}))
        self.assertIsNone(next_step(3, 49, {1,2}))
        self.assertEqual(next_step(3, 50, {1,2}), (2,'技能助战·动物会话'))
        self.assertEqual(next_step(3, 65, {1,2}), (2,'技能助战·动物会话'))
        self.assertEqual(next_step(3, 70, {1,2}), (2,'技能助战·动物会话'))
        self.assertEqual(next_step(2, 100, {1,2}, True)[0],1)
        self.assertIsNone(b.plan(self.k, 'single', 1, [0,2], 100, {1}, True))
        self.assertIsNone(b.plan(self.k, 'castoria', 3, [2], 100, {1}))
        self.assertIsNone(b.plan(None, 'single', 3, [2], 100, {1}))

    def test_golden_preparation(self):
        self.assertFalse(b.kintoki_waver(19,True))
        self.assertTrue(b.kintoki_waver(20,True))
        self.assertFalse(b.kintoki_waver(42,False))
        self.assertFalse(b.kintoki_waver(65,True))
        self.assertTrue(b.kintoki_waver(95,False))
        self.assertFalse(b.kintoki_waver(100,True))
        def step(pct,slots):
            return b.plan(self.k,'single',3,[2] if pct>=100 else [],pct,slots)
        self.assertEqual(step(65,{1,2,3}),(2,'技能助战·动物会话'))
        self.assertIsNone(step(95,{1,3}))
        self.assertEqual(step(100,{1,2,3}),(3,'技能助战·天性的肉体'))
        self.assertEqual(step(100,{1,2}),(1,'技能助战·怪力'))
        self.assertIsNone(step(100,{2}))
        self.assertNotEqual(b.plan(('坂田金时','rider'),'single',3,[2],100,{3}),(3,'技能助战·天性的肉体'))

    def test_local_mhx_rechecks_badge_and_title_after_waver(self):
        import auto_grind as g
        import numpy as np
        im = np.zeros((432,768,3), dtype=np.uint8)
        with patch.multiple(g.party_ai, borrowed_name='谜之女主角X', borrowed_class='assassin',
                            borrowed_role='single', own=False), patch.object(g, 'ocr', create=True) as ocr, \
                patch.object(g.Path, 'is_file', return_value=True), patch.object(g, 'guest_badge') as badge, \
                patch.multiple(g, skill_times={}, pending=None, tactical_wave=lambda _:3,
                               bright_button=lambda a,x:True):
            ocr.text_rec.return_value = ([('暗匿者',.99), ('等级90女主角X',.99)], None)
            def step(level):
                return g.borrowed_step(im, [1]*3, [2] if level==100 else [], False,
                                       waver=235 not in g.skill_times, guest_pct=level)
            badge.return_value = False
            self.assertFalse(step(70))
            badge.return_value = True
            self.assertEqual(step(70), [('技能孔明支援输出',235,349)])
            self.assertEqual(g.pending[0], 2)
            self.assertFalse(step(99))
            first = step(100)
            self.assertEqual(first, [('技能助战·支援炮击XEX',426,349)])
            self.assertIsNone(g.pending)
            controls = [('技能使用',385,100), ('取消',250,250), ('决定',510,254), ('充能时间7',545,147)]
            def dialog(title):
                return g.skill_dialog([('确认技能',510,254)], controls+[(title,258,147)], first[0][0], 1)
            self.assertEqual(dialog('支援炮击 EX 等级10'), [('取消未发起技能',250,250)])
            self.assertEqual(dialog('支援炮击XEX EX 等级10'), [('确认技能',510,254)])
            self.assertEqual(step(100), [('技能助战·银河流星剑XEX',532,349)])
            self.assertFalse(step(100))

    def test_local_kintoki_and_waver_recheck_after_every_tap(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),dtype=np.uint8)
        with patch.multiple(g.party_ai,borrowed_name='坂田金时',borrowed_class='berserker',
                            borrowed_role='single',own=False),patch.object(g,'ocr',create=True) as ocr, \
                patch.object(g.Path,'is_file',return_value=True),patch.object(g.tactics,'pic',return_value=im), \
                patch.multiple(g,skill_times={},pending=None,tactical_wave=lambda _:3,
                               match=lambda *args:1.,bright_button=lambda a,x:True):
            ocr.text_rec.return_value=([('狂战士',.99),('等级120坂田金时',.99)],None)
            def step(level):
                im[408,478:560]=0
                im[408,478:478+round(level*.82)]=255
                return g.borrowed_step(im,[1]*3,[2] if level>=100 else [],False,waver=235 not in g.skill_times)
            self.assertEqual(step(29),[('技能孔明支援金时',235,349)])
            self.assertEqual(g.pending[0],2)
            self.assertEqual(step(59),[('技能助战·动物会话',478,349)])
            self.assertFalse(step(89))
            self.assertEqual(step(100),[('技能助战·天性的肉体',532,349)])
            self.assertEqual(step(100),[('技能助战·怪力',426,349)])
            self.assertFalse(step(100))
            g.skill_times.clear()
            self.assertEqual(step(65),[('技能助战·动物会话',478,349)])
            self.assertEqual(step(95),[('技能孔明支援金时',235,349)])
            g.skill_times.clear()
            ocr.text_rec.return_value=([('骑兵',.99),('等级90坂田金时',.99)],None)
            self.assertFalse(step(35))

    def test_borrowed_low_hp_prioritizes_single_np_and_its_buff(self):
        import auto_grind as g
        cards=[('兽冠',246,113),('石兵八阵',385,113),('就绪宝具',523,113)]
        self.assertEqual(g.reserve_np(cards,2,False,'single',rescue=True),cards[-1:])
        self.assertEqual(g.reserve_np(cards,1,False,'single',True,rescue=True),cards[1:])
        self.assertEqual(g.reserve_np(cards[:2],2,False,'single',rescue=True),cards[:1])
        self.assertEqual(g.reserve_np(cards,2,False,'single'),cards[:1])
        self.assertEqual(g.reserve_np(cards,3,False,'single',rescue=True),cards)
        self.assertEqual(b.plan(self.k,'single',2,[0,2],100,{1,2},rescue=True),(1,'技能助战·怪力'))
        self.assertIsNone(b.plan(self.k,'single',2,[0,2],100,{2},rescue=True))
        self.assertIsNone(b.plan(self.k,'single',2,[0],45,{1,2},rescue=True))

    def test_low_hp_requires_tag_and_blue_bar_in_same_view(self):
        import numpy as np
        from tactics import rescue_single
        for top,left,h,w in [(233,500,17,59),(65,534,14,51)]:
            a=np.zeros((432,768,3),dtype=np.uint8)
            probe=lambda:rescue_single(a,False,'single')
            a[386:389,478:505]=(156,72,2)
            self.assertFalse(probe())
            a[top:top+h,left:left+w]=255
            a[top:top+h,left:left+w:5]=[0,0,225]
            self.assertTrue(probe())
            self.assertFalse(rescue_single(a,False,'aoe'))
            self.assertFalse(rescue_single(a,True,'single'))
            a[386:389,478:539]=(156,72,2)
            self.assertFalse(probe())
            a[386:389]=0
            self.assertFalse(probe())

    def test_mixed_and_wave_choice(self):
        m = ('摩根','berserker')
        self.assertEqual(b.plan(m,'aoe',1,[0,2],100,{1}),(1,'技能助战·渴望的魅力'))
        self.assertIsNone(b.plan(m,'aoe',2,[0,2],100,{1}))
        self.assertEqual(b.plan(m,'aoe',3,[],80,{1})[0],1)
        self.assertEqual(b.plan(('梅柳齐娜','lancer'),'single',3,[2],100,{1,3}),(1,'技能助战·龙之心'))
        self.assertIsNone(b.plan(('梅柳齐娜','lancer'),'single',3,[2],100,{3}))
        self.assertIsNone(b.plan(('宫本武藏','berserker'),'aoe',3,[2],100,{1,2,3}))

    def test_title_and_controls(self):
        from auto_grind import skill_dialog
        rows=[('技能使用',375,109),('怪力A+等级10',260,151),('充能时间5',580,150),
              ('自身的攻击力大幅提升[等级10]（1回合）',319,192),('取消',255,254),('决定',512,254)]
        prompt=[('确认技能',510,254)]
        label='技能助战·怪力'
        self.assertEqual(skill_dialog(prompt,rows,label,1),prompt)
        self.assertNotEqual(skill_dialog(prompt,rows,label,13),prompt)
        self.assertFalse(skill_dialog(prompt,rows+[('圣晶石',211,188)],label,1))
        self.assertFalse(skill_dialog(prompt,rows[:-1],label,1))
        self.assertFalse(b.matches(label,rows[:2]))
        rows[1]=('怪力（伪）A+ 等级10',260,151)
        self.assertEqual(skill_dialog(prompt,rows,label,1),[('取消未发起技能',255,254)])
        rows[1]=('魔力放出（逆鳞） EX 等级10',300,151)
        self.assertFalse(b.matches('技能助战·魔力放出',rows))
        self.assertTrue(b.matches('技能助战·魔力放出/魔力放出（逆鳞）',rows))

    def test_long_skill_body_does_not_extend_title_or_hide_a_warning(self):
        from auto_grind import skill_dialog
        rows=[('技能使用',375,109),('RedStarVampEX等级10',320,151),('充能时间6',581,150),
              ('自身的技指令卡性能提升',412,170),('取消',255,254),('决定',512,254)]
        label=b.PREFIX+'Red Star Vamp'
        confirm=[('确认技能',510,254)]
        self.assertEqual(skill_dialog(confirm,rows,label,1),confirm)
        self.assertFalse(skill_dialog(confirm,rows+[('支付',412,170)],label,1))
        self.assertFalse(b.matches(label,rows+[('充能时间',563,154)]))
        self.assertFalse(b.matches(label,rows[:1]+[('RedStarVampEX等级10',320,170)]+rows[2:]))
        parts=rows[:1]+[('Vamp EX 等级10',382,152),('Red Star',236,149)]+rows[2:]
        self.assertTrue(b.matches(label,parts))
        self.assertFalse(b.matches(label,parts+[('（伪）',312,150)]))

    def test_relief_saber_verifies_skill_before_confirmation(self):
        from auto_grind import skill_dialog
        prompt=[('确认技能',510,254)]
        rows=[('技能使用',375,109),('龙之炉心B等级6',260,151),('充能时间6',580,150),
              ('取消',255,254),('决定',512,254)]
        self.assertEqual(skill_dialog(prompt,rows,'技能龙之炉心',1),prompt)
        rows[1]=('龙之心EX等级10',260,151)
        self.assertEqual(skill_dialog(prompt,rows,'技能龙之炉心',1),[('取消未发起技能',255,254)])

    def test_selected_class_survives_rollback(self):
        import party_ai as p
        with patch.object(p,'borrowed_class','rider'):
            snap=p.support_state()
            p.borrowed_class='berserker'
            p.restore_support(snap)
            self.assertEqual(p.borrowed_class,'rider')
