"""Portable battle fixtures drawn from arrays. No account, OCR engine or device."""
import unittest
from unittest.mock import patch

import cv2 as cv
import numpy as np

import portable_skills as p
import portable_vision as v
from test_portable import sample_hand


def tag(im, x=500, y=233):
    im[y:y+17,x:x+60] = 234
    for start,end in ((6,9),(18,24),(37,43)):
        im[y+2:y+15,x+start:x+end] = (45,45,205)


def rescue_hand(*, crit=False, hp=26, badge=True):
    im, rows = sample_hand()
    rows = [('2/3' if s=='3/3' else s,x,y) for s,x,y in rows if crit or not s.startswith('100')]
    if badge:
        tag(im,534,65)
    im[386:389,478:478+hp]=(234,120,28)
    im[408,551:560]=(47,83,123)
    im[138:153,487:559]=(80,219,249)
    return im, rows


def charged_enemy(im,rows):
    im[23:30,202:205]=(5,15,207)
    im[43:50,247:300]=(34,40,220)
    if not any(s.startswith('还剩') for s,_,_ in rows):
        rows.append(('还剩1名',556,37))
    rows.append(('1,690',260,33))


def charged_hand(*,hp=65,crit=False):
    im,rows=rescue_hand(hp=hp,crit=crit)
    im[138:153,349:421]=(80,219,249)
    rows.append(('石兵八阵',385,152))
    charged_enemy(im,rows)
    return im,rows


def board(name='狂战士等级90坂田金时', percent=100, wave='3/3', count=1, badge=True):
    im = np.zeros((432,768,3),np.uint8)
    im[340:380,646:715] = (250,135,0)
    im[350:370,668:692] = 255
    for x in p.CENTERS[2]:
        im[333:362,x-13:x+13] = (235,150,58)
    if badge:
        tag(im)
    im[408,478:478+round(min(100,percent)*.82),2] = 215
    rows = [('战斗场次',491,16),(wave,546,16),('还剩%d名'%count,555,37),
            ('攻击',681,359),(name,494,423),(str(percent)+'%',540,399)]
    return im, rows


def dialog(im, rows, label='怪力 A+ 等级10'):
    modal=im.copy()
    modal[90:289,85:685]=30  # The dialog covers the original support tag.
    for center in (255,512):
        modal[237:272,center-74:center+74]=238
    return modal, rows+[('技能使用',375,108),(label,280,151),('充能时间6',571,151),
                        ('取消',255,255),('决定',512,255)]


def waver_board(percent=20, wave='3/3', *, trio=True, name='狂战士等级90坂田金时'):
    im,rows=board(name=name,percent=percent,wave=wave)
    im[333:362,222:248]=(235,150,58)
    rows.append(('魔术师等级90诸葛孔明',300,423))
    for x in ((94,286,478) if trio else (286,478)):
        im[386:389,x:x+65]=(234,120,28)
    return im,rows


def chooser(im,rows,centers=(195,384,573)):
    a=im.copy()
    a[68:364,85:682]=18
    a[107:124,341:425:2]=220
    for x in centers:
        a[166:289,x-60:x+60]=(210,131,90)
    return a,rows+[('请选择对象',384,116)]


class PortableBorrowedTest(unittest.TestCase):
    def setUp(self):
        state=patch.multiple(p.party,borrowed_name='坂田金时',borrowed_class='berserker',
                             borrowed_role='single',own=False)
        state.start()
        self.addCleanup(state.stop)

    def test_support_confirmation_and_cooldown(self):
        im, rows = board()
        im[331:365,514:550]=0  # Third skill already cooling.
        plan = p.SkillPlan()
        self.assertEqual(plan.decide(rows,im,1), [('技能助战·怪力',426,349)])
        modal, prompt = dialog(im,rows)
        self.assertEqual(plan.decide(prompt,modal,3), [('确认技能',510,254)])
        self.assertFalse(plan.decide(prompt,modal,4))
        self.assertFalse(plan.decide(rows,im,60))
        dim = im.copy()
        dim[330:364,409:443]//=3
        self.assertFalse(plan.decide(rows,dim,62))
        self.assertEqual(plan.decide(rows,im,66), [('技能助战·怪力',426,349)])

    def test_phantasmoon_third_skill_requires_verified_ally_chooser(self):
        with patch.multiple(p.party,borrowed_name='Phantasmoon',borrowed_class='pretender'):
            plan=p.SkillPlan()
            im,rows=waver_board(100,name='身披角色者等级112Phantasmoon')
            im[330:364,206:260]=0
            im[330:364,401:503]=0
            self.assertEqual(plan.decide(rows,im,1),[('技能助战·Blue Glass Moon',532,349)])
            modal,prompt=dialog(im,rows,'Blue Glass Moon EX 等级10')
            prompt.append(('获得暴击星＋己方单体的暴击星集中度提升',342,181))
            self.assertEqual(plan.decide(prompt,modal,3),[('确认技能',510,254)])
            pic,target=chooser(im,rows)
            self.assertEqual(plan.decide(target,pic,4),[('技能指定第3位',573,232)])
            self.assertFalse(plan.decide(target,pic,5))
            self.assertTrue(p.borrowed_skills.matches('技能助战·Red Star Vamp',
                dialog(im,rows,'Red Star Vamp EX 等级10')[1]))

    def test_lilith_recognizes_only_her_reviewed_resistance_drawback(self):
        with patch.multiple(p.party,borrowed_name='莉莉丝',borrowed_levels=(1,1,10)):
            im,rows=board(name='狂战士等级100莉莉丝',percent=50)
            modal,prompt=dialog(im,rows,'如丑陋之恋 C+ 等级10')
            good='宝具值增加＆精神异常耐性降低(3回合)【负面效果】'
            for effect in (good,'NP增加＆精神异常耐性下降（3回合）〖负面效果〗',
                           '负面效果',good+'生命值减少',good+'【负面效果】',good[5:]):
                plan=p.SkillPlan()
                self.assertEqual(plan.decide(rows,im,1),[('技能助战·如丑陋之恋',532,349)])
                action=plan.decide(prompt+[(effect,342,188)],modal,4)
                self.assertEqual(bool(action),effect==good or effect.startswith('NP增加'))
                if action:self.assertEqual(action,[('确认技能',510,254)])

    def test_precharge_then_read_np_before_buff(self):
        im, rows = board(percent=70)
        plan=p.SkillPlan()
        self.assertEqual(plan.decide(rows,im,1), [('技能助战·动物会话',478,349)])
        modal, prompt=dialog(im,rows,'动物会话 C 等级8')
        self.assertEqual(plan.decide(prompt,modal,3), [('确认技能',510,254)])
        self.assertFalse(plan.decide(rows,im,5))
        im, rows=board()
        self.assertEqual(plan.decide(rows,im,7), [('技能助战·天性的肉体',532,349)])
        modal, prompt=dialog(im,rows,'天性的肉体 A 等级10')
        self.assertEqual(plan.decide(prompt,modal,9), [('确认技能',510,254)])
        self.assertEqual(plan.decide(rows,im,11), [('技能助战·怪力',426,349)])
        im, rows=board(percent=49)
        self.assertFalse(p.SkillPlan().decide(rows,im,1))
        for percent in (50,69,98):
            im, rows=board(percent=percent)
            self.assertEqual(p.SkillPlan().decide(rows,im,1), [('技能助战·动物会话',478,349)])

    def test_waver_charge_then_reread_before_self_charge(self):
        for title,trio in [('鉴识眼 A 等级10',True),('时钟塔的奇宝 EX 等级10',False)]:
            im,rows=waver_board(trio=trio)
            plan=p.SkillPlan()
            self.assertEqual(plan.decide(rows,im,1), [('技能孔明单充',235,349)])
            modal,prompt=dialog(im,rows,title)
            self.assertEqual(plan.decide(prompt,modal,3), [('确认技能',510,254)])
            self.assertFalse(plan.decide(prompt,modal,4))
            pic,target=chooser(im,rows,(195,384,573) if trio else (290,478))
            self.assertEqual(plan.decide(target,pic,5), [('技能指定第3位',573 if trio else 478,232)])
            self.assertFalse(plan.decide(target,pic,6))
            self.assertFalse(plan.decide(rows,im,7))
            im,rows=waver_board(percent=50,trio=trio)
            self.assertEqual(plan.decide(rows,im,8), [('技能助战·动物会话',478,349)])

    def test_waver_thresholds_and_living_checks(self):
        for np_value,first in [(19,None),(20,235),(49,235),(50,478),(69,478),(70,235),(99,235),(100,532)]:
            im,rows=waver_board(np_value)
            actions=p.SkillPlan().decide(rows,im,1)
            self.assertEqual(actions[0][1] if actions else None,first)
        im,rows=waver_board(50)
        plan=p.SkillPlan()
        self.assertEqual(plan.decide(rows,im,1), [('技能助战·动物会话',478,349)])
        modal,prompt=dialog(im,rows,'动物会话 C 等级8')
        self.assertEqual(plan.decide(prompt,modal,3), [('确认技能',510,254)])
        im,rows=waver_board(80)
        self.assertEqual(plan.decide(rows,im,6), [('技能孔明单充',235,349)])
        im,rows=waver_board(20,wave='2/3')
        self.assertFalse(p.SkillPlan().decide(rows,im,1))
        im[386:389,504:560]=0
        self.assertEqual(p.SkillPlan().decide(rows,im,1), [('技能孔明单充',235,349)])
        im,rows=waver_board()
        for left in (286,478):
            bad=im.copy()
            bad[386:389,left:left+82]=0
            self.assertFalse(p.SkillPlan().decide(rows,bad,1))
        for x in (235,478):
            self.assertFalse(p.SkillPlan().decide(rows+[('剩余1',x,349)],im,1))
        self.assertFalse(p.SkillPlan().decide(rows[:-1],im,1))
        im[233:250,500:560]=0
        self.assertFalse(p.SkillPlan().decide(rows,im,1))

    def test_waver_chooser_requires_fresh_and_matching_confirmation(self):
        im,rows=waver_board()
        pic,target=chooser(im,rows)
        self.assertFalse(p.SkillPlan().decide(target,pic,1))
        for title in ('军师的忠言','鉴识眼改','时钟塔的奇宝伪'):
            plan=p.SkillPlan()
            self.assertTrue(plan.decide(rows,im,1))
            modal,prompt=dialog(im,rows,title)
            self.assertFalse(plan.decide(prompt,modal,3))
            self.assertFalse(plan.decide(target,pic,4))
        modal,prompt=dialog(im,rows,'鉴识眼 A 等级6')
        plan=p.SkillPlan()
        self.assertTrue(plan.decide(rows,im,1))
        self.assertTrue(plan.decide(prompt,modal,3))
        wrong_skill,wrong_prompt=dialog(im,rows,'军师的忠言')
        self.assertFalse(plan.decide(wrong_prompt,wrong_skill,4))
        self.assertFalse(plan.decide(target,pic,5))
        wrong=[(s.replace('坂田金时','摩根'),x,y) for s,x,y in target]
        for actual,frame,t in [(wrong,pic,5),(target,pic,20),(target,im,5),
                               (target,chooser(im,rows,(290,478))[0],5),
                               (target+[('是否支付圣晶石',380,212)],pic,5),
                               (target+[('选择目标',330,220)],pic,5)]:
            plan=p.SkillPlan()
            self.assertTrue(plan.decide(rows,im,1))
            self.assertTrue(plan.decide(prompt,modal,3))
            self.assertFalse(plan.decide(actual,frame,t))

    def test_waver_must_observe_cooldown_before_another_charge(self):
        im,rows=waver_board()
        plan=p.SkillPlan()
        self.assertTrue(plan.decide(rows,im,1))
        modal,prompt=dialog(im,rows,'鉴识眼 A 等级6')
        self.assertTrue(plan.decide(prompt,modal,3))
        pic,target=chooser(im,rows)
        self.assertTrue(plan.decide(target,pic,5))
        self.assertFalse(plan.decide(rows,im,60))
        cooling,low=waver_board(10)
        self.assertFalse(plan.decide(low+[('剩余2',235,349)],cooling,62))
        self.assertEqual(plan.decide(rows,im,65), [('技能孔明单充',235,349)])

    def test_ciel_redraw_only_after_name_and_prompt(self):
        with patch.multiple(p.party,borrowed_name='谜之代行者C.I.E.L',borrowed_class='moonCancer',
                            ciel_duel=lambda:True):
            im,rows=waver_board(35,'2/2',name='月之癌等级100C.I.E.L')
            im[332:364,405:446]=0
            for title,decision in [('原理血戒 B 等级10','确认技能'),('相位滑剑 B+ 等级10','取消')]:
                plan=p.SkillPlan()
                self.assertEqual(plan.decide(rows,im,1),[('技能助战·原理血戒',532,349)])
                modal,prompt=dialog(im,rows,title)
                self.assertTrue(plan.decide(prompt,modal,3)[0][0].startswith(decision))

    def test_waver_charges_multiple_confirmed_attackers_then_uses_their_buffs(self):
        cases = [('摩根','berserker','aoe','狂战士等级100摩根','1/3','渴望的魅力'),
                 ('赫拉克勒斯','berserker','single','狂战士等级90赫拉克勒斯','3/3','勇猛'),
                 ('斯卡哈','lancer','single','枪兵等级90斯卡哈','1/1','弑神'),
                 ('谜之代行者C.I.E.L','moonCancer','single','月之癌等级100C.I.E.L','2/2','相位滑剑')]
        for name,cls,role,display,wave,buff in cases:
            with self.subTest(name=name), patch.multiple(
                    p.party,borrowed_name=name,borrowed_class=cls,borrowed_role=role):
                im,rows=waver_board(70,wave,name=display)
                im[332:364,405:550]=0  # No alternate self-charge buttons available.
                plan=p.SkillPlan()
                self.assertEqual(plan.decide(rows,im,1), [('技能孔明单充',235,349)])
                modal,prompt=dialog(im,rows,'鉴识眼 A 等级10')
                self.assertEqual(plan.decide(prompt,modal,3), [('确认技能',510,254)])
                pic,target=chooser(im,rows)
                self.assertEqual(plan.decide(target,pic,5), [('技能指定第3位',573,232)])
                im,rows=waver_board(100,wave,name=display)
                self.assertEqual(plan.decide(rows,im,8)[0][0], '技能助战·'+buff)

    def test_waver_uses_skill_levels_but_does_not_assume_upgrade(self):
        levels=(10,6,9)
        im,rows=waver_board(100,name='狂战士等级100摩根')
        with patch.multiple(p.party,borrowed_name='摩根',borrowed_role='aoe'), \
             patch.object(p.party,'borrowed_levels',levels,create=True), \
             patch.object(p.borrowed_skills,'waver_target',wraps=p.borrowed_skills.waver_target) as target, \
             patch.object(p.borrowed_skills,'plan',wraps=p.borrowed_skills.plan) as prepare:
            self.assertEqual(p.SkillPlan().decide(rows,im,1), [('技能助战·渴望的魅力',426,349)])
            self.assertFalse(target.call_args.kwargs['boost'])
            self.assertEqual(target.call_args.kwargs['levels'],levels)
            self.assertEqual(prepare.call_args.kwargs['levels'],levels)
            self.assertEqual(target.call_args.args[-1],{1,2,3})

    def test_waver_fills_only_verified_damage_dealer_charge_gaps(self):
        for name,cls,display,percent in [('摩根','berserker','狂战士等级100摩根',40),
                                         ('水伊吹','berserker','狂战士等级90伊吹童子',20),
                                         ('棉被王','saber','剑士等级90阿尔托莉雅',40)]:
            with self.subTest(name=name), patch.multiple(
                    p.party,borrowed_name=name,borrowed_class=cls,borrowed_role='aoe'):
                im,rows=waver_board(percent,name=display)
                # Isolate Waver + the untargeted battery. With Morgan S2
                # also available even her two minimum rolls add up to 30.
                if name=='摩根':
                    im[332:364,464:492]=0
                for levels in ((),(1,1,1)):
                    with patch.object(p.party,'borrowed_levels',levels,create=True):
                        self.assertFalse(p.SkillPlan().decide(rows,im,1))
                with patch.object(p.party,'borrowed_levels',(10,10,10),create=True):
                    plan=p.SkillPlan()
                    self.assertEqual(plan.decide(rows,im,1), [('技能孔明单充',235,349)])
                    modal,prompt=dialog(im,rows,'鉴识眼 A 等级10')
                    self.assertEqual(plan.decide(prompt,modal,3), [('确认技能',510,254)])
                    pic,target=chooser(im,rows)
                    self.assertEqual(plan.decide(target,pic,5), [('技能指定第3位',573,232)])
                    im,rows=waver_board(percent+30,name=display)
                    self.assertTrue(plan.decide(rows,im,8)[0][0].startswith('技能助战·'))

    def test_morgan_lake_then_waver_then_charisma(self):
        with patch.multiple(p.party,borrowed_name='摩根',borrowed_role='aoe',borrowed_levels=(10,10,10)):
            for trio,title in ((True,'湖之加护 C'),(False,'阿瓦隆妖精 C')):
                with self.subTest(trio=trio):
                    def frame(n):
                        return waver_board(n,name='狂战士等级100摩根',trio=trio)
                    plan=p.SkillPlan()
                    im,rows=frame(20)
                    self.assertEqual(plan.decide(rows,im,1),[('技能助战·湖之加护/阿瓦隆妖精',478,349)])
                    modal,prompt=dialog(im,rows,title+' 等级10')
                    prompt.append(('己方单体的NP增加',314,185))
                    self.assertEqual(plan.decide(prompt,modal,3),[('确认技能',510,254)])
                    pic,target=chooser(im,rows,(195,384,573) if trio else (290,478))
                    expected=[('技能指定第3位',573 if trio else 478,232)]
                    self.assertEqual(plan.decide(target,pic,5),expected)
                    self.assertFalse(plan.decide(target,pic,6))
                    self.assertFalse(plan.decide(rows,im,7))  # No credit until the gauge changed.
                    im,rows=frame(40)
                    self.assertEqual(plan.decide(rows,im,8),[('技能孔明单充',235,349)])
                    modal,prompt=dialog(im,rows,'时钟塔的奇宝 EX')
                    self.assertTrue(plan.decide(prompt,modal,10))
                    pic,target=chooser(im,rows,(195,384,573) if trio else (290,478))
                    self.assertEqual(plan.decide(target,pic,12),expected)
                    im,rows=frame(70)
                    self.assertEqual(plan.decide(rows,im,14),[('技能助战·渴望的魅力',426,349)])
            for levels in ((), (1,1,1)):
                with patch.object(p.party,'borrowed_levels',levels):
                    im,rows=frame(39)
                    self.assertFalse(p.SkillPlan().decide(rows,im,1))
                    im,rows=frame(40)
                    self.assertEqual(p.SkillPlan().decide(rows,im,1)[0][1],478)

    def test_kama_only_targets_herself_on_a_verified_healthy_final_wave(self):
        title='女神的恩惠 B 等级10'
        cost='付与己方单体最大HP减少1000的状态(永续)【负面效果】'
        oc='使用宝具时充能阶段上升1级(1次·3回合)'
        heal='自身的HP回复[等级10]'
        with patch.multiple(p.party,borrowed_name='迦摩',borrowed_class='assassin'):
            im,rows=waver_board(100,name='暗匿者等级90迦摩')
            im[330:364,210:260]=0
            im[330:364,453:506]=0
            for text in (cost,cost.replace('1000','2000'),cost+'自身退场',cost+'生命值减少',cost+'圣晶石'):
                plan=p.SkillPlan()
                label='技能助战·女神的恩惠'
                self.assertEqual(plan.decide(rows,im,1),[(label,426,349)])
                modal,prompt=dialog(im,rows,title)
                prompt.extend([(text,350,178),(oc,350,197),(heal,280,216)])
                pic,target=chooser(im,rows)
                if text==cost:
                    self.assertEqual(plan.decide(prompt,modal,3),[('确认技能',510,254)])
                    self.assertEqual(plan.decide(target,pic,4),[('技能指定第3位',573,232)])
                    self.assertNotIn((label,426,349),plan.decide(rows,im,99))
                else:
                    self.assertNotIn(('确认技能',510,254),plan.decide(prompt,modal,3))
                    self.assertFalse(plan.decide(target,pic,4))
            im[386:389,511:559]=0
            self.assertNotIn((label,426,349),p.SkillPlan().decide(rows,im,1))

    def test_borrowed_arts_and_quick_require_name_effect_and_verified_targets(self):
        cases=[('水伊吹','berserker','aoe','狂战士等级90伊吹童子',100,'夏日啦啦队队长 C','己方单体的技指令卡性能提升'),
               ('斯卡哈','lancer','single','枪兵等级90斯卡哈',80,'原初之卢恩','己方单体的迅指令卡性能提升及NP增加')]
        for name,cls,role,display,n,title,effect in cases:
            with self.subTest(name=name),patch.multiple(
                    p.party,borrowed_name=name,borrowed_class=cls,borrowed_role=role):
                im,rows=waver_board(n,name=display)
                im[330:364,210:260]=0
                im[330:364,405:450]=0
                im[330:364,510:554]=0
                for caption,body in ((title,effect),('无关技能',effect),(title,'己方全体的NP增加'),
                                     (title,effect+'自身退场')):
                    plan=p.SkillPlan()
                    self.assertEqual(plan.decide(rows,im,1)[0][1],478)
                    modal,prompt=dialog(im,rows,caption+' 等级10')
                    prompt.append((body,339,183))
                    pic,target=chooser(im,rows)
                    if (caption,body)==(title,effect):
                        self.assertEqual(plan.decide(prompt,modal,3),[('确认技能',510,254)])
                        self.assertEqual(plan.decide(target,pic,4),[('技能指定第3位',573,232)])
                    else:
                        self.assertNotIn(('确认技能',510,254),plan.decide(prompt,modal,3))
                        self.assertFalse(plan.decide(target,pic,4))
                if n==80:
                    plan=p.SkillPlan()
                    self.assertTrue(plan.decide(rows,im,1))
                    modal,prompt=dialog(im,rows,title)
                    old=prompt+[('己方单体的迅指令卡性能提升',335,184)]
                    self.assertEqual(plan.decide(old,modal,3),[('取消未发起技能',255,254)])

    def test_borrowed_target_no_reuse_when_formation_changes(self):
        with patch.multiple(p.party,borrowed_name='斯卡哈',borrowed_class='lancer',borrowed_role='single'):
            im,rows=waver_board(50,name='枪兵等级90斯卡哈')
            plan=p.SkillPlan()
            self.assertEqual(plan.decide(rows,im,1),[('技能孔明单充',235,349)])
            modal,prompt=dialog(im,rows,'鉴识眼 A 等级10')
            self.assertEqual(plan.decide(prompt,modal,3),[('确认技能',510,254)])
            pic,target=chooser(im,rows)
            self.assertEqual(plan.decide(target,pic,4),[('技能指定第3位',573,232)])
            im,rows=waver_board(80,name='枪兵等级90斯卡哈')
            self.assertEqual(plan.decide(rows,im,6),[('技能助战·原初之卢恩补充',478,349)])
            modal,prompt=dialog(im,rows,'原初之卢恩')
            prompt.append(('己方单体的迅指令卡性能提升及NP增加',340,183))
            self.assertTrue(plan.decide(prompt,modal,8))
            pic,target=chooser(im,rows,(290,478))
            pic[386:389,94:176]=0
            self.assertFalse(plan.decide(target,pic,9))
            pic,target=chooser(im,rows)
            self.assertFalse(plan.decide(target,pic,10))

    def test_waver_requires_live_class_and_same_counter(self):
        with patch.object(p.party,'borrowed_name','赫拉克勒斯'):
            for display in ('等级90赫拉克勒斯','骑兵等级90赫拉克勒斯','狂战士等级90摩根'):
                im,rows=waver_board(70,name=display)
                self.assertFalse(p.SkillPlan().decide(rows,im,1))
            im,rows=waver_board(70,'2/3',name='狂战士等级90赫拉克勒斯')
            self.assertFalse(p.SkillPlan().decide(rows,im,1))
            im[386:389,504:560]=0
            self.assertEqual(p.SkillPlan().decide(rows,im,1), [('技能孔明单充',235,349)])
        im,rows=waver_board(70)
        modal,prompt=dialog(im,rows,'鉴识眼 A 等级10')
        pic,target=chooser(im,rows)
        for source,replacement in [('3/3','1/1'),('3/3','2/3'),('3/3',''),('还剩1名','还剩5名')]:
            for phase in ('prompt','target'):
                plan=p.SkillPlan()
                self.assertEqual(plan.decide(rows,im,1), [('技能孔明单充',235,349)])
                if phase=='target':
                    self.assertTrue(plan.decide(prompt,modal,3))
                actual=prompt if phase=='prompt' else target
                changed=[(s.replace(source,replacement),x,y) for s,x,y in actual]
                self.assertFalse(plan.decide(changed,modal if phase=='prompt' else pic,5))
                self.assertFalse(plan.decide(target,pic,6))

    def test_waver_cannot_switch_attackers_or_roles_in_dialog(self):
        im,rows=waver_board(70)
        modal,prompt=dialog(im,rows,'鉴识眼 A 等级10')
        pic,target=chooser(im,rows)
        for phase in ('prompt','target'):
            for changes in ({'borrowed_name':'赫拉克勒斯'},{'borrowed_role':'aoe'},{'own':True}):
                plan=p.SkillPlan()
                self.assertEqual(plan.decide(rows,im,1), [('技能孔明单充',235,349)])
                if phase=='target':
                    self.assertTrue(plan.decide(prompt,modal,3))
                actual=prompt if phase=='prompt' else target
                if 'borrowed_name' in changes:
                    actual=[(s.replace('坂田金时','赫拉克勒斯'),x,y) for s,x,y in actual]
                with patch.multiple(p.party,**changes):
                    self.assertFalse(plan.decide(actual,modal if phase=='prompt' else pic,5))
                self.assertFalse(plan.decide(target,pic,6))

    def test_heal_after_rescuing_early_np(self):
        im,rows=board(percent=15,wave='2/2')
        im[386:389,478:497]=(234,120,28)
        plan=p.SkillPlan()
        self.assertEqual(plan.decide(rows,im,1),[('技能助战·天性的肉体',532,349)])
        modal,prompt=dialog(im,rows,'天性的肉体 A 等级10')
        self.assertEqual(plan.decide(prompt,modal,3),[('确认技能',510,254)])
        self.assertFalse(plan.decide(rows,im,7))
        im[386:389,497:551]=(234,120,28)
        self.assertFalse(p.SkillPlan().decide(rows,im,1))

    def test_low_hp_early_buff_requires_verified_skill(self):
        im, rows=board(percent=165,wave='2/3')
        im[386:389,478:504]=(234,120,28)
        plan=p.SkillPlan()
        self.assertEqual(plan.decide(rows,im,1), [('技能助战·怪力',426,349)])
        modal,prompt=dialog(im,rows)
        self.assertEqual(plan.decide(prompt,modal,3), [('确认技能',510,254)])
        self.assertFalse(plan.decide(rows,im,5))
        for text in ('无法行动','技能封印','剩余'):
            self.assertFalse(p.SkillPlan().decide(rows+[(text,426,349)],im,1))
        im[386:389,504:544]=(234,120,28)
        self.assertFalse(p.SkillPlan().decide(rows,im,1))

    def test_rescue_only_uses_borrowed_np(self):
        for crit in (True,False):
            im,rows=rescue_hand(crit=crit)
            im[138:153,210:282]=(80,219,249)
            rows.append(('其他宝具',246,152))
            actions=v.decide(rows,im,role='single')
            self.assertEqual([a for a in actions if a[2]==113], [('就绪宝具',523,113)])
            self.assertEqual(len(actions),3)
            self.assertEqual(actions[0][2],113)
        for params in ({'hp':65},{'hp':0},{'badge':False}):
            im,rows=rescue_hand(**params)
            self.assertTrue(all(y==300 for _,_,y in v.decide(rows,im,role='single')))
        im,rows=rescue_hand(crit=True)
        for params in ({'role':'aoe'},{'role':'single','own':True}):
            self.assertTrue(all(y==300 for _,_,y in v.decide(rows,im,**params)))
        im[138:153,487:559]=0
        im[138:153,210:282]=(80,219,249)
        self.assertTrue(all(y==300 for _,_,y in v.decide(rows+[('其他宝具',246,152)],im,role='single')))

    def test_rescue_obeys_disabled_and_selected_cards(self):
        im,rows=rescue_hand()
        for text in ('无法行动','宝具封印','行动一'):
            actions=v.decide(rows+[(text,523,124)],im,role='single')
            self.assertEqual(len(actions),2 if text=='行动一' else 3)
            self.assertTrue(all(y==300 for _,_,y in actions))
        rows.extend([('行动一',77,306),('行动二',231,306)])
        self.assertEqual(v.decide(rows,im,role='single'), [('就绪宝具',523,113)])

    def test_weak_charged_enemy_saves_waver_charge_and_borrowed_buff(self):
        for percent,expected in [(70,'技能孔明单充'),(100,'技能助战·怪力')]:
            im,rows=waver_board(percent,'2/3')
            charged_enemy(im,rows)
            self.assertFalse(p.SkillPlan().decide(rows,im,1))
            uncertain=rows[:-1]
            self.assertEqual(p.SkillPlan().decide(uncertain,im,1)[0][0],expected)
            im[386:389,504:560]=0
            self.assertEqual(p.SkillPlan().decide(rows,im,1)[0][0],expected)

    def test_hold_burst_requires_a_playable_attacker_buster_in_the_selected_hand(self):
        im,rows=charged_hand()
        self.assertEqual(v.np_slots(rows,im),[1,2])
        tagged=rows+[('助战',110,251)]
        expected=[('普通指令卡',x,300) for x in (77,384,691)]
        self.assertEqual(v.decide(tagged,im,role='single'),expected)
        portrait=im.copy()
        portrait[85:108,474:511]=im[261:284,57:94]
        self.assertEqual(v.decide(rows,portrait,role='single'),expected)
        # Conflicting portrait information marks the card as a helper's.
        portrait[85:108,348:385]=im[261:284,57:94]
        low,low_rows=charged_hand(hp=26)
        crit,crit_rows=charged_hand(crit=True)
        non_red=im.copy()
        non_red[320:362,41:113]=(220,90,0)
        for actual,frame in [(rows,im),(tagged,portrait),(tagged,non_red),
                             (tagged+[('抵抗',121,216)],im),
                             (tagged+[('无法行动',691,303)],im),
                             (tagged+[('行动一',384,306)],im),
                             (low_rows+[('助战',110,251)],low),
                             (crit_rows+[('助战',568,251)],crit)]:
            self.assertEqual([x for _,x,y in v.decide(actual,frame,role='single') if y==113],[385,523])

    def test_hold_burst_requires_same_enemy_hp_and_early_wave(self):
        im,rows=charged_hand()
        rows.append(('助战',110,251))
        for source,replacement in [('1,690','2,001'),('1,690',''),('还剩1名','还剩2名'),('2/3','3/3')]:
            actual=[(s.replace(source,replacement),x,y) for s,x,y in rows]
            self.assertEqual([x for _,x,y in v.decide(actual,im,role='single') if y==113],[385,523])
        for actual in (rows+[('1,234',260,33)],[(s,410 if y==33 else x,y) for s,x,y in rows]):
            self.assertEqual([x for _,x,y in v.decide(actual,im,role='single') if y==113],[385,523])

    def test_correct_class_badge_and_name_required(self):
        for display in ('骑兵等级90坂田金时','狂战士等级90摩根',''):
            im, rows=board(name=display)
            self.assertFalse(p.SkillPlan().decide(rows,im,1))
        im, rows=board(badge=False)
        self.assertFalse(p.SkillPlan().decide(rows+[('助战',531,242)],im,1))
        tag(im,309)
        self.assertFalse(p.SkillPlan().decide(rows,im,1))
        tag(im)
        self.assertFalse(p.SkillPlan().decide(rows,im,1))
        im, rows=board()
        self.assertFalse(p.SkillPlan().decide(rows+[('助战',340,240)],im,1))
        for params in ({'own':True},{'borrowed_role':'support'},{'borrowed_role':'npc'},
                       {'borrowed_name':''},{'borrowed_class':'rider'}):
            with patch.multiple(p.party,**params):
                self.assertFalse(p.SkillPlan().decide(rows,im,1))

    def test_single_target_held_and_sealed_buttons_ignored(self):
        for wave,count in [('1/2',1),('2/3',3),('1/1',10)]:
            im, rows=board(wave=wave,count=count)
            self.assertFalse(p.SkillPlan().decide(rows,im,1))
        im, rows=board(wave='212')
        for s in ('封印','剩余1','禁用'):
            self.assertFalse(p.SkillPlan().decide(rows+[(s,426,349),(s,532,349)],im,1))
        self.assertTrue(p.SkillPlan().decide(rows,cv.resize(im,(1280,720)),1))

    def test_aoe_and_melusine_alias(self):
        with patch.multiple(p.party,borrowed_name='摩根',borrowed_role='aoe'):
            im, rows=board('狂战士等级100摩根',percent=80,wave='1/3')
            self.assertEqual(p.SkillPlan().decide(rows,im,1), [('技能助战·渴望的魅力',426,349)])
        with patch.multiple(p.party,borrowed_name='梅柳齐娜',borrowed_class=''):
            im, rows=board('等级100妖精骑士兰斯洛特',percent=80)
            self.assertFalse(p.SkillPlan().decide(rows,im,1))
            rows.append(('枪兵',414,423))
            plan = p.SkillPlan()
            self.assertEqual(plan.decide(rows,im,1), [('技能助战·龙之心',426,349)])
            self.assertFalse(plan.decide(rows,im,10))
            im, rows=board('枪兵等级100梅柳齐娜',percent=35)
            self.assertFalse(p.SkillPlan().decide(rows,im,1))

    def test_confirm_identity_again_and_deny_partial_or_protected_dialogs(self):
        im, rows=board()
        im[331:365,514:550]=0
        modal, prompt=dialog(im, rows)
        self.assertFalse(p.SkillPlan().decide(prompt,modal,1))
        wrong=[('狂战士等级90摩根',x,y) if y==423 else (s,x,y) for s,x,y in prompt]
        for actual, picture, now in [(wrong,modal,4),(prompt[:-1],modal,4),
                                     (prompt,im,4),(prompt,modal,16)]:
            plan=p.SkillPlan()
            self.assertTrue(plan.decide(rows,im,1))
            self.assertFalse(plan.decide(actual,picture,now))
        for text in ('是否消耗圣晶石','请选择对象','支付','负面效果','己方单体','换装宝具'):
            plan=p.SkillPlan()
            self.assertTrue(plan.decide(rows,im,1))
            self.assertFalse(plan.decide(prompt+[(text,340,188)],modal,4))
            self.assertFalse(plan.decide(prompt,modal,5))

    def test_cancel_only_complete_verified_stale_variant(self):
        with patch.object(p.party,'borrowed_name','源赖光'):
            im, rows=board('狂战士等级90源赖光',percent=80)
            plan=p.SkillPlan()
            self.assertEqual(plan.decide(rows,im,1), [('技能助战·雷神之显',478,349)])
            modal, prompt=dialog(im,rows,'魔力放出（雷）A等级10')
            self.assertFalse(plan.decide(prompt,modal,1.5))
            self.assertEqual(plan.decide(prompt,modal,4), [('取消未发起技能',255,254)])
            self.assertFalse(plan.decide(prompt,modal,5))
            self.assertFalse(plan.decide(rows,im,9))


if __name__=='__main__':
    unittest.main()
