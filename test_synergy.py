"""Cross-servant NP preparation. No templates or connection required."""
import tempfile
import unittest
from unittest.mock import patch

import borrowed_skills as b
import party_ai as party
import tactics
from session_state import Session


class Synergy(unittest.TestCase):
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
