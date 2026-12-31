"""Portable battle fixtures drawn from arrays. No account, OCR engine or device."""
import unittest
from unittest.mock import patch

import cv2 as cv
import numpy as np

import portable_skills as p


def tag(im, x=500):
    im[233:250,x:x+60] = 234
    for start,end in ((6,9),(18,24),(37,43)):
        im[235:248,x+start:x+end] = (45,45,205)


def board(name='狂战士等级90坂田金时', percent=100, wave='3/3', count=1, badge=True):
    im = np.zeros((432,768,3),np.uint8)
    im[340:380,646:715] = (250,135,0)
    im[350:370,668:692] = 255
    for x in p.CENTERS[2]:
        im[333:362,x-13:x+13] = (235,150,58)
    if badge:
        tag(im)
    im[408,478:478+round(percent*.82),2] = 215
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


class PortableBorrowedTest(unittest.TestCase):
    def setUp(self):
        state=patch.multiple(p.party,borrowed_name='坂田金时',borrowed_class='berserker',
                             borrowed_role='single',own=False)
        state.start()
        self.addCleanup(state.stop)

    def test_support_confirmation_and_cooldown(self):
        im, rows = board()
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

    def test_precharge_then_read_np_before_buff(self):
        im, rows = board(percent=70)
        plan=p.SkillPlan()
        self.assertEqual(plan.decide(rows,im,1), [('技能助战·动物会话',478,349)])
        modal, prompt=dialog(im,rows,'动物会话 C 等级8')
        self.assertEqual(plan.decide(prompt,modal,3), [('确认技能',510,254)])
        self.assertFalse(plan.decide(rows,im,5))
        im, rows=board()
        self.assertEqual(plan.decide(rows,im,7), [('技能助战·怪力',426,349)])
        im, rows=board(percent=69)
        self.assertFalse(p.SkillPlan().decide(rows,im,1))
        im, rows=board(percent=98)
        self.assertEqual(p.SkillPlan().decide(rows,im,1), [('技能助战·动物会话',478,349)])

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
            self.assertFalse(p.SkillPlan().decide(rows+[(s,426,349)],im,1))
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
