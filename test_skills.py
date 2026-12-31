"""Public synthetic fixtures for non-targeted skills. No game files needed."""
import unittest

import numpy as np
import cv2 as cv

from portable_skills import SkillPlan


def board():
    im = np.zeros((432, 768, 3), np.uint8)
    im[340:380, 646:715] = (250, 135, 0)
    im[350:370, 668:692] = 255
    rows = [('战斗场次', 491, 16), ('攻击', 681, 359),
            ('等级90诸葛孔明', 297, 423), ('等级90阿尔托莉雅', 494, 423)]
    return im, rows


def button(im, x, hues):
    hsv = np.full((33, 32, 3), (44, 40, 215), np.uint8)
    left = 0
    for n, hue in hues:
        hsv[:, left:left+n] = (hue, 216, 244)
        left += n
    im[332:365, x-16:x+16] = cv.cvtColor(hsv, cv.COLOR_HSV2BGR)


ATTACK = [(7, 3), (6, 10), (5, 21)]
BURST = [(6, 3), (6, 10), (10, 20)]
SWORD = [(3, 12), (14, 20)]
SHIELD = [(3, 3), (8, 12), (11, 20)]


class Skills(unittest.TestCase):
    def test_ozymandias_order(self):
        im, rows = board()
        rows[-1] = ('骑兵等级90奥斯曼狄斯', 490, 423)
        rows += [('3/3', 546, 16), ('还剩1名', 555, 37)]
        button(im, 426, ATTACK)
        tile=np.full((33,32,3),(69,60,235),np.uint8)
        im[332:365,462:494]=cv.cvtColor(tile,cv.COLOR_HSV2BGR)
        button(im, 532, SWORD)
        plan=SkillPlan()
        self.assertFalse(plan.decide(rows[:-2]+[('1/3',546,16),rows[-1]],im,0))
        self.assertFalse(plan.decide(rows[:-1]+[('还剩5名',555,37)],im,1))
        self.assertEqual([plan.decide(rows,im,t)[0][1] for t in (2,9,16)],[532,478,426])
        self.assertFalse(plan.decide(rows,im,23))
        self.assertFalse(SkillPlan().decide(rows[:3]+rows[4:],im,1))

    def test_taigong_burst_and_hold(self):
        im, rows = board()
        rows[-1] = ('骑宾等级90太公望', 490, 423)
        rows += [('212', 546, 16), ('还剩3名', 555, 37)]
        button(im, 426, [(20, 49)])
        button(im, 478, [(7, 4), (7, 159)])
        im[332:365, 476:494] = 40
        button(im, 532, SWORD)
        im[408, 478:546, 2] = 200
        plan = SkillPlan()
        self.assertEqual(plan.decide(rows, im, 0), [('技能思想键纹', 532, 349)])
        im[408, 478:560, 2] = 200
        self.assertEqual(plan.decide(rows, im, 6), [('技能原始兵法', 426, 349)])
        self.assertFalse(plan.decide(rows[:-1]+[('还剩6名', 555, 37)], im, 11))
        self.assertFalse(plan.decide(rows[:-2]+[('1/2', 546, 16), rows[-1]], im, 14))
        self.assertEqual(plan.decide(rows, im, 17), [('技能封神执行', 478, 349)])
        self.assertFalse(plan.decide(rows, im, 21))
        wrong = rows.copy()
        wrong[3] = ('等级90太公望', 490, 423)
        self.assertFalse(SkillPlan().decide(wrong, im, 1))
        dialog = [('技能使用', 375, 108), ('原始兵法A+等级1', 287, 151),
                  ('充能时间', 571, 151), ('取消', 255, 255), ('决定', 512, 255)]
        modal = im.copy()
        for center in (255, 512):
            modal[237:272, center-74:center+74] = 244
        for actual, expected in [(rows, True), (wrong, False), (board()[1], False)]:
            plan = SkillPlan()
            self.assertEqual(plan.decide(rows, im, 2), [('技能原始兵法', 426, 349)])
            self.assertEqual(bool(plan.decide(actual+dialog, modal, 5)), expected)

    def test_ibaraki(self):
        im, rows = board()
        rows[-1] = ('狂战士等级90茨木童子', 490, 423)
        button(im, 426, ATTACK)
        button(im, 532, SHIELD)
        plan = SkillPlan()
        self.assertFalse(plan.decide(rows, im, 0))
        im[386, 478:498, 0] = 200
        im[408, 478:560, 2] = 198
        self.assertEqual(plan.decide(rows, im, 1), [('技能变化', 532, 349)])
        self.assertEqual(plan.decide(rows, im, 4), [('技能鬼种之魔', 426, 349)])
        rows[-1] = ('枪兵等级90茨木童子', 490, 423)
        self.assertFalse(SkillPlan().decide(rows, im, 6))

    def test_order(self):
        im, rows = board()
        button(im, 235, ATTACK)
        button(im, 288, SHIELD)
        button(im, 341, ATTACK)
        button(im, 426, ATTACK)
        button(im, 478, BURST)
        button(im, 532, SWORD)
        plan = SkillPlan()
        im[408, 478:541, 2] = 198
        self.assertEqual([plan.decide(rows, im, t)[0][1] for t in (1, 5, 10)], [341, 288, 532])
        self.assertFalse(plan.decide(rows, im, 15))
        im[408, 478:560, 2] = 198
        im[332:365, 516:548] //= 3
        self.assertEqual(plan.decide(rows, im, 18)[0][1], 426)
        im[332:365, 410:442] //= 3
        self.assertEqual(plan.decide(rows, im, 22)[0][1], 478)
        self.assertFalse(plan.decide(rows, im, 120))

    def test_disabled_and_cooldown(self):
        im, rows = board()
        button(im, 341, ATTACK)
        plan = SkillPlan()
        self.assertFalse(plan.decide(rows+[('封印', 341, 343)], im, 0))
        self.assertTrue(plan.decide(rows, im, 1))
        im[332:365, 325:357] //= 3
        self.assertFalse(plan.decide(rows, im, 11))
        button(im, 341, ATTACK)
        self.assertFalse(plan.decide(rows, im, 23))
        self.assertTrue(plan.decide(rows, im, 72))

    def test_no_target_or_ambiguous_actor(self):
        im, rows = board()
        button(im, 235, ATTACK)
        button(im, 426, ATTACK)
        button(im, 478, SWORD)
        im[408, 478:560, 2] = 198
        self.assertFalse(SkillPlan().decide(rows, im, 1))
        button(im, 478, BURST)
        button(im, 532, SWORD)
        caster = rows[:-1]+[('魔术师', 419, 424), ('等级90阿尔托莉雅', 494, 423)]
        self.assertFalse(SkillPlan().decide(caster, im, 1))
        self.assertFalse(SkillPlan().decide(rows[:2], im, 1))

    def test_confirm_once(self):
        im, rows = board()
        button(im, 341, ATTACK)
        modal = im.copy()
        for center in (255, 512):
            modal[237:272, center-74:center+74] = 244
        dialog = rows + [('技能使用', 375, 108), ('军师的指挥A+等级10', 287, 151),
                         ('充能时间', 571, 151), ('取消', 255, 255), ('决定', 512, 255)]
        plan = SkillPlan()
        self.assertFalse(plan.decide(dialog, modal, 0))
        self.assertTrue(plan.decide(rows, im, 1))
        self.assertEqual(plan.decide(dialog, modal, 4), [('确认技能', 510, 254)])
        self.assertFalse(plan.decide(dialog, modal, 5))
        for text in ['支付', '使用令咒', '是否消耗圣晶石', '请选择对象', '续关', '复活', '战败']:
            plan = SkillPlan()
            plan.decide(rows, im, 1)
            self.assertFalse(plan.decide(dialog+[(text, 384, 196)], modal, 3))
            self.assertFalse(plan.decide(dialog, modal, 5))
        plan = SkillPlan()
        plan.decide(rows, im, 1)
        self.assertFalse(plan.decide(dialog, im, 5))
        self.assertFalse(plan.decide(dialog, modal, 20))


if __name__ == '__main__':
    unittest.main()
