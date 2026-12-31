"""Synthetic OCR controls only. No images, OCR engine or device required."""
import unittest

from babylonia_choices import choose, is_branch, KEYS


CASES = (
    ('1000712-4','赞同魁札尔·科亚特尔。','不赞同魁札尔·科亚特尔。',2),
    ('1000714-1','伊什塔尔。','埃列什基伽勒。',2),
    ('1000714-2','不用想也知道是伊什塔尔小姐……！','经过深思熟虑决定是埃列什基伽勒……！',1),
    ('1000714-4','洁癖……我不是很明白。大概是伊什塔尔吧？','埃列什基伽勒。',2),
    ('1000714-5','油(脂)与肉与伊什塔尔。','对肝脏有益的埃列什基伽勒。',2),
    ('1000714-6','埃列什基伽勒没有错。','我没兴趣。那是，你该尽的职责',2),
)
HEAD = [('跳过',714,23), ('自动',731,375), ('记录',732,342)]


def board(top,bottom):
    return [(top,380,149),(bottom,388,216)]


class ChoicesTest(unittest.TestCase):
    def test_complete_truth_table(self):
        self.assertEqual(KEYS,{case[0] for case in CASES})
        for key,top,bottom,answer in CASES:
            pair=board(top,bottom)
            for other in KEYS:
                with self.subTest(key=key,other=other):
                    expected=[('剧情分支',*pair[answer-1][1:])] if key==other else []
                    self.assertEqual(choose(HEAD+pair[::-1],other),expected)
            self.assertTrue(is_branch(pair,key))

    def test_negation_and_exact_words(self):
        key,yes,no,_=CASES[0]
        for a,b in ((yes,yes),(no,no),(no,yes),(yes,'不'+no),(yes,no[:-3]),
                    (yes,'赞成魁札尔·科亚特尔。'),(yes,'8'+no),(yes,'别'+yes)):
            self.assertFalse(choose(board(a,b),key))
        self.assertFalse(choose([(yes,384,161),('不',302,222),(yes,390,222)],key))
        self.assertEqual(choose(board(yes.replace('·','・'),'不 赞同 魁札尔科亚特尔'),key),
                         [('剧情分支',388,216)])
        _,top,bottom,_=CASES[5]
        self.assertFalse(choose(board(top.replace('没有','有'),bottom),CASES[5][0]))
        self.assertFalse(choose(board(top,bottom.replace('没','')),CASES[5][0]))

    def test_incomplete_ocr_disables_skip_but_never_clicks(self):
        for key,top,bottom,_ in CASES:
            for item in board(top,bottom):
                self.assertTrue(is_branch(HEAD+[item],key))
                self.assertFalse(choose(HEAD+[item],key))
        self.assertFalse(is_branch(HEAD+[('伊什塔尔',96,313),('埃列什基伽勒',302,359)],'1000714-1'))
        self.assertFalse(is_branch(HEAD,'1000714-1'))
        self.assertFalse(is_branch(HEAD+board('伊什塔尔','埃列什基伽勒'),'1000714-3'))

    def test_bad_positions_repeats_and_third_button(self):
        key,a,b,_=CASES[4]
        pair=board(a,b)
        for controls in ([(a,384,10),(b,384,82)],[(a,384,335),(b,384,387)],
                         [(a,384,140),(b,384,153)],[(a,384,112),(b,384,268)],
                         [(a,225,144),(b,225,217)],[(a,322,144),(b,451,217)],
                         pair+pair,pair+[(b,345,333)],pair+[('另一个选项',384,269)],
                         board(b,a),[(a,384,158),(b,384,158)]):
            self.assertFalse(choose(controls,key))

    def test_branch_takes_priority_over_skip(self):
        import numpy as np
        from unittest.mock import patch
        import logic
        frame=np.zeros((432,768,3),dtype=np.uint8)
        key,a,b,_=CASES[0]
        pair=board(a,b)
        with patch.multiple(logic.party_ai,scene_key=key,quest_key=key):
            self.assertEqual(logic.decide(HEAD+pair,frame,1),[('剧情分支',388,216)])
            self.assertFalse(logic.decide(HEAD+pair[:1],frame,65))
            self.assertFalse(logic.decide(HEAD+pair+[('消耗圣晶石',312,354)],frame,1))
            logic.party_ai.scene_key='1000714-2'
            self.assertFalse(logic.decide(HEAD+pair,frame,1))
            logic.party_ai.scene_key=''
            self.assertEqual(logic.decide(HEAD+pair,frame,1),[('剧情分支',388,216)])

    def test_navigation_does_not_resend_branch(self):
        from logic import Navigation
        import numpy as np
        frame=np.zeros((432,768,3),dtype=np.uint8)
        key,a,b,_=CASES[0]
        nav=Navigation()
        nav.sent(('主线任务',515,106),10,frame,key)
        rows=HEAD+board(a,b)
        acts=choose(rows,key)
        self.assertEqual(nav.observe(rows,acts,15,frame,key),(acts,''))
        nav.sent(acts[0],15,frame,key)
        self.assertFalse(nav.observe(rows,acts,20,frame,key)[0])
        nav.sent(('主线任务',515,106),40,frame,key)
        self.assertEqual(nav.observe(rows,acts,45,frame,key),(acts,''))

    def test_other_ui_and_risk_words_do_not_authorize_action(self):
        key,a,b,_=CASES[1]
        for text in ('圣晶石','消耗','是否使用','支付','确认','取消','任务开始','战斗开始','队伍确认',
                     '技能使用','助战选择','通信失败','请选择对象','领取','继续召唤','引继','兑换'):
            with self.subTest(text=text):
                self.assertFalse(choose(board(a,b)+[(text,383,350)],key))

    def test_missing_or_invalid_binding(self):
        key,a,b,_=CASES[0]
        for marker in ('',None,'1000712','1000712-5','1000714-3','1000712-4 ',[]):
            self.assertFalse(choose(board(a,b),marker))
        for rows in (None,42,[],[('x',)],[(a,None,88)],[(a,384,float('nan'))],
                     [(a,384,180),(b,384,450)],board(a,b)+[(None,384,200)]):
            self.assertFalse(choose(rows,key))


if __name__=='__main__':
    unittest.main()
