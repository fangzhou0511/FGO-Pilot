"""Offline only. Local screenshot tests are skipped in a clean distribution."""
from pathlib import Path
import tempfile
import unittest

import cv2 as cv
import numpy as np
from training import TrainingSession, _count, _levels, _read


SAMPLES = Path(__file__).resolve().parent/'samples'


class Tests(unittest.TestCase):
    def test_blockers(self):
        self.assertEqual(TrainingSession(70,79,80).phase,'blocked')
        with tempfile.TemporaryDirectory() as root:
            session=TrainingSession(70,80,80,samples=root)
            self.assertEqual(session.phase,'blocked')
            self.assertFalse(session.step([('决定',504,354)],None))
        self.assertEqual(_levels([('77180',579,284)],80,True),77)
        self.assertIsNone(_levels([('77/90',579,284)],80,True))

    @unittest.skipUnless(all((SAMPLES/f'frame{n}.png').is_file()
                        for n in range(309,315)), 'no private calibration pages')
    def test_replay(self):
        frames = {n:_read(SAMPLES/f'frame{n}.png') for n in range(309,315)}
        initial = frames[310].copy()
        initial[112:228,233:759] = frames[314][112:228,233:759]
        start = [('从者强化',692,21),('强化用素材',288,101),('推荐选择',654,101),
                 ('请选择想在强化时使用的卡牌',332,76),('等级70/80',290,286)]
        rec = [('推荐素材选择',384,44),('经验值',374,70),('执行',504,379),
               ('关',479,263),('关闭',264,379)]
        preview = [('强化',684,404),('强化结果',290,250),('强化用素材',288,101),
                   ('请点击「强化」按钮',302,75),('等级70/80',290,286),('77180',579,284),
                   ('260,400',497,390),('251,174,343',485,416)]
        confirm = [('从者强化',385,84),('是否进行强化合成？',381,321),
                   ('取消',266,354),('决定',504,354),('260,400',456,240),('251,174,343',441,262)]
        def prepare():
            t=TrainingSession(70,80,80)
            self.assertTrue(t.step(start,initial))
            self.assertTrue(t.step(rec,frames[309]))
            return t
        t=prepare()
        self.assertTrue(t.step(preview,frames[310]))
        self.assertEqual(t.step(confirm,frames[311]),[('确认仅经验卡强化',504,354)])
        self.assertFalse(t.step(confirm,frames[311]))
        self.assertTrue(t.step([('经验值溢出',378,77),('关闭',384,338)],frames[313]))
        t.step([('从者强化',692,21),('等级80/80',290,286)],frames[314])
        self.assertEqual((t.phase,t.level),('done',80))
        bad = frames[310].copy()
        bad[112:168,234:286] = 245
        t=prepare()
        self.assertFalse(t.step(preview,bad))
        self.assertEqual(t.phase,'blocked')
        for bad in (confirm+[('圣晶石',404,140)],confirm[:-1],confirm[:-2]+[('1',455,240),confirm[-1]]):
            t=prepare()
            self.assertTrue(t.step(preview,frames[310]))
            self.assertFalse(t.step(bad,frames[311]))
            self.assertEqual(t.phase,'blocked')
        t=prepare()
        self.assertTrue(t.step(preview,frames[310]))
        altered=frames[311].copy()
        altered[108:160,118:167] = 0
        self.assertFalse(t.step(confirm,altered))
        self.assertEqual(t.phase,'blocked')

if __name__ == '__main__':
    unittest.main()
