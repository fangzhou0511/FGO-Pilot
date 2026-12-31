"""Synthetic fixtures for the public build. No emulator or game images needed."""
import io
from pathlib import Path
import unittest
from unittest.mock import patch

import cv2 as cv
import numpy as np

import portable_vision as pv


def sample_hand():
    a = np.zeros((432, 768, 3), np.uint8)
    rows = [('返回', 720, 410), ('战斗场次', 491, 14), ('3/3', 545, 15)]
    rng = np.random.default_rng(113)
    icons = [rng.integers(0, 240, (46, 68, 3), dtype=np.uint8) for _ in range(3)]
    shades = {'R': (15, 15, 220), 'B': (220, 90, 0), 'G': (0, 220, 40)}
    for x, label, owner in zip(pv.XS, 'RGBRB', [0, 1, 0, 2, 0]):
        a[251:297, x-34:x+34] = icons[owner]
        a[320:362, x-36:x+36] = shades[label]
        if not owner:
            a[220:232, x-33:x+4] = rng.integers(0, 255, (12, 37, 3), dtype=np.uint8)
            rows.append(('100％', x-6, 226))
    a[405:412, 713:729] = 235
    return a, rows


def test_layout_and_masks():
    im, rows = sample_hand()
    assert pv.screen(rows, im) == 'cards'
    for wrong in (im[:, :635], im[:, :, 0], None, im.astype(float)):
        assert not pv.decide(rows, wrong)
    assert pv.normalize(cv.resize(im, (1280, 720))).shape == im.shape
    for label in ('是否消耗', '续关', '购买', '圣晶石', '取消', '请选择对象',
                  '技能使用', '使用令咒', '引继', '支付', '重新连接', '关闭'):
        modal = rows + [(label, 350, 210)]
        assert pv.screen(modal, im) == 'blocked'
        assert not pv.decide(modal, im, ready={0, 1, 2})
        assert not pv.np_slots(modal, im)
    assert pv.screen([('助战选择', 693, 22), ('职阶倾向', 170, 27)], im) == 'support'
    assert pv.screen([('队伍确认', 693, 22), ('先发成员', 45, 72)], im) == 'formation'
    assert not pv.decide([('攻击', 680, 360)], im)


def test_card_order():
    im, rows = sample_hand()
    cards = pv.inspect_cards(rows, im)
    assert ''.join(c.color for c in cards) == 'RGBRB'
    assert [c.critical for c in cards] == [100, 0, 100, 0, 100]
    assert {x for _, x, _ in pv.decide(rows, im)} == {77, 384, 691}
    assert not pv.np_slots(rows, im, ready={0, 1, 2})
    dim=im.copy()
    dim[408,359:368]=(28,70,120)
    dim[408,551:560]=(47,83,123)
    assert not pv.np_slots(rows,dim)
    for x in pv.NP_X:
        dim[138:153,x-36:x+36]=(80,219,249)
    assert pv.np_slots(rows,dim)==[1,2]
    dim[408,359:368]=(120,120,120)
    assert pv.np_slots(rows,dim)==[2]
    for x in (246, 523):
        im[138:153, x-36:x+36] = (80, 219, 249)
        rows.append(('宝具名称', x, 152))
    assert pv.np_slots(rows, im) == [0, 2]
    assert all(y == 300 for _, _, y in pv.decide(rows, im))
    other = [(s, x, y) for s, x, y in rows if not s.startswith('100')]
    assert [y for _, _, y in pv.decide(other, im)] == [113, 113, 300]
    waver = other + [('石兵八阵', 523, 151)]
    assert [x for _, x, y in pv.decide(waver, im) if y == 113] == [523, 246]
    for quest in ('1000709-2','1000709-3','1000711-2'):
        assert [x for _, x, y in pv.decide(waver, im, quest=quest) if y == 113] == [246]
    assert [x for _, x, y in pv.decide(waver, im, quest='1000712-4') if y == 113] == [523,246]
    assert [x for _, x, y in pv.decide(other+[('石兵八阵', 523, 420)], im) if y == 113] == [246, 523]
    early = [(s.replace('3/3', '1/3'), x, y) for s, x, y in other]
    assert [y for _, _, y in pv.decide(early, im)] == [113, 300, 300]
    for text in ('还剩6久','还剩８名','还剩 9 名','还剩4'):
        crowd = other+[(text,554,37)]
        assert [x for _,x,y in pv.decide(crowd,im,role='aoe') if y==113] == [523]
        assert [x for _,x,y in pv.decide(crowd,im,role='single') if y==113] == [246]
        assert [x for _,x,y in pv.decide(crowd,im,own=True) if y==113] == []
        solo = im.copy()
        solo[138:153,210:282] = 0
        assert pv.np_slots(crowd,solo) == [2]
        assert all(y==300 for _,_,y in pv.decide(crowd,solo,role='single'))
    assert pv.early_np([1,2],2,False,'aoe',[1]) == [2]
    assert pv.early_np([1,2],2,False,'single',[1]) == []
    assert pv.early_np([1,2],2,False,'single',[1],True,[1]) == [1,2]
    assert pv.early_np([0,1,2],1,False,'aoe',[1],True,[1]) == [1,2]
    assert pv.early_np([1,2],2,False,'single',[1],True) == [2]
    # An empty enemy slot can have a red background. Require an HP rail too.
    threat=im.copy()
    threat[21:32,47:140]=0
    threat[43:50,96:149]=(20,20,245)
    assert not pv.enemy_gauges(threat)[0]
    threat[23:30,47:140]=(14,12,203)
    assert pv.enemy_gauges(threat)[0]
    # A guaranteed Brave Chain should not throw away the only NP drain.
    critical=rows+[('石兵八阵',523,151)]
    assert all(y==300 for _,_,y in pv.decide(rows,threat))
    assert [x for _,x,y in pv.decide(critical,threat) if y==113]==[523,246]
    assert all(y==300 for _,_,y in pv.decide(critical,im))
    maze=early+[('石兵八阵',246,151)]
    assert [x for _,x,y in pv.decide(maze,threat,role='single') if y==113]==[246,523]
    assert all(y==300 for _,_,y in pv.decide(maze,im,role='single'))
    for row in [('还剩3名',554,37),('还剩1名',554,37),('还剩6名',55,310),('第6回合',554,37)]:
        assert [y for _, _, y in pv.decide(other+[row],im)] == [113,113,300]
    assert pv.screen(early + [('充能时间', 500, 154)], im) == 'blocked'


def test_local_capture():
    # Simulate the private folder entirely in memory.
    im, rows = sample_hand()
    files = {}

    class Sink(io.BytesIO):
        def __init__(self, path):
            super().__init__()
            self.name = path.name

        def close(self):
            if not self.closed:
                files[self.name] = self.getvalue()
            super().close()

    def open_new(path, mode):
        assert mode == 'xb'
        if path.name in files:
            raise FileExistsError()
        return Sink(path)

    with patch.object(Path, 'mkdir'), patch.object(Path, 'open', open_new):
        names = pv.capture_templates(rows, im, 'local')
        assert set(names) == {'back', 'crit_100'}
        assert not pv.capture_templates(rows, im, 'local')
        assert not pv.capture_templates(rows+[('确定', 501, 249)], im, 'local')
    files['crit_20.png'] = b'not a PNG'
    files['crit_10.png'] = files['crit_100.png']
    with (patch.object(Path, 'is_file', lambda p: p.name in files),
          patch.object(Path, 'is_symlink', return_value=False),
          patch.object(Path, 'stat') as stat,
          patch.object(Path, 'read_bytes', lambda p: files[p.name])):
        stat.return_value.st_size = 512
        refs = pv.load_templates('local')
    assert set(refs) == {'back', 'crit_100'}
    assert pv.screen([('战斗场次', 491, 14)], im, refs) == 'cards'
    assert pv.inspect_cards(rows[:3], im, refs)[-1].critical == 100


def test_immobile_and_partial_hand():
    im,rows=sample_hand()
    rows=[r for r in rows if not r[0].startswith('100')]
    for x in (246,523):
        im[138:153,x-36:x+36]=(80,219,249)
        rows.append(('宝具名称',x,152))
    # Both the icon and a white label are necessary without OCR.
    for x,y in ((523,124),(231,303),(384,303),(537,303)):
        im[y-13:y+14,x-60:x-29]=15
        im[y-10:y+10,x-55:x-45]=(25,195,225)
        im[y-9:y+10,x-22:x+53]=20
        im[y-4:y+4,x-22:x+53]=202
    assert pv.locked_cards(im)=={523,231,384,537}
    assert pv.np_slots(rows,im)==[0]
    assert {x for _,x,_ in pv.decide(rows,im)}=={246,77,691}
    assert not pv.unable(im,246,124)
    assert pv.unable(im,246,124,[('无法行动',246,124)])
    assert not pv.unable(im,246,124,[('无法行动',246,303)])
    assert not pv.unable(im,246,124,[('无法行动',321,124)])
    # Synthetic Action 1/2 strokes. Send only the remaining taps.
    for x,n in ((77,1),(691,2)):
        im[295:318,x-30:x+26]=12
        im[301:311,x-30:x]=240
        if n==1:im[304:307,x+12:x+26]=245
        else:
            im[299:301,x+12:x+26]=245
            im[311:313,x+12:x+26]=245
        assert len(pv.decide(rows,im))==3-n
    assert pv.played_cards(im)=={77:1,691:2}
    im[319:370,644:739]=5
    assert pv.screen(rows,im)=='cards'
    assert pv.inspect_cards(rows,im)[-1].value==0
    assert pv.decide(rows,im)==[('就绪宝具',246,113)]
    assert not pv.decide(rows+[('圣晶石',334,189)],im)
    assert pv.played_cards(im,[('行动一',246,123)]).get(246)==1
    # No visible NP and fewer than three able cards. Fill exactly three
    # normal cards without clicking an unavailable NP or repeating a tap.
    im,rows=sample_hand()
    rows+=[('无法行动',x,303) for x in (77,384,691)]
    result=pv.decide(rows,im)
    assert len(set(result))==3 and {231,537}<={x for _,x,_ in result}


def test_attack():
    im = np.zeros((432, 768, 3), np.uint8)
    im[340:380, 646:715] = (250, 135, 0)
    im[350:370, 668:692] = 255
    rows = [('战斗场次', 491, 16), ('攻击', 681, 359)]
    assert pv.decide(rows, im) == [('攻击', 680, 360)]
    assert not pv.decide(rows[:1], im)
    assert not pv.decide(rows+[('技能使用', 385, 127)], im)
    assert not pv.decide(rows, im//3)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(unittest.FunctionTestCase(f) for f in
                              (test_layout_and_masks, test_card_order,
                               test_local_capture, test_immobile_and_partial_hand, test_attack))


if __name__ == '__main__':
    test_layout_and_masks()
    test_card_order()
    test_local_capture()
    test_immobile_and_partial_hand()
    test_attack()
    print('Portable battle tests passed')
