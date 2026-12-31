"""In-memory map detector tests without any downloaded or captured assets."""
import cv2 as cv
import numpy as np
import unittest
from unittest.mock import patch

from portable_map import locate


def marker(im, x, y):
    points = [(x-19, y), (x, y+4), (x+19, y), (x, y+12)]
    cv.fillPoly(im, [np.array(points)], (4, 203, 249))


def test_map():
    im = np.zeros((432, 768, 3), np.uint8)
    rows = [('管理室', 65, 25), ('菜单', 710, 391), ('第六特异点', 632, 42)]
    assert locate(rows, im, 'map') is None
    marker(im, 384, 112)
    assert locate(rows, im, 'map') == (384, 172)
    for kind in ('terminal', 'quest', 'other'):
        assert locate(rows, im, kind) is None
    assert locate(rows, im//2, 'map') is None
    assert locate(rows+[('关闭', 66, 24)], im, 'map') is None
    marker(im, 636, 148)
    assert locate(rows, im, 'map') is None


def test_map_template_miss():
    from logic import decide
    rows = [('管理室', 65, 25), ('菜单', 710, 391), ('第六特异点', 632, 42)]
    im = np.full((432, 768, 3), 15, np.uint8)
    old = np.random.default_rng(12).integers(0, 255, (28, 36, 3), dtype=np.uint8)
    with patch('logic.Path.is_file', return_value=True), patch('logic.cv.imread', return_value=old):
        assert not decide(rows, im, 0)
        assert decide(rows, im, 6) == [('返回终端重新定位主线', 65, 25)]
        marker(im, 384, 132)
        assert decide(rows, im, 0) == [('主线地图', 384, 192)]
        assert not decide(rows+[('确认', 380, 250)], im, 6)
        assert not decide(rows+[('关闭', 66, 24), ('NEXT', 384, 130)], im, 6)


def test_quest():
    im = np.zeros((432, 768, 3), np.uint8)
    rows = [('关闭', 66, 24), ('第六特异点', 632, 42), ('第10节', 417, 133),
            ('任务进行度', 579, 114), ('AP0', 484, 131)]
    marker(im, 418, 81)
    assert locate(rows, im, 'quest') is None
    im[76:95, 463:665] = (173, 81, 12)
    assert locate(rows, im, 'quest') == (418, 75)
    assert locate(rows+[('自由关卡', 513, 215)], im, 'quest') == (418, 75)
    assert locate(rows+[('自由关卡', 513, 91)], im, 'quest') is None
    assert locate(rows+[('没有相关任务。', 527, 241)], im, 'quest') is None
    assert locate(rows+[('是否开始关卡？', 309, 201)], im, 'quest') is None
    assert locate(rows+[('确定', 520, 251)], im, 'quest') is None
    assert locate(rows, im, 'map') is None


def test_terminal():
    from logic import decide, Navigation
    im = np.zeros((432, 768, 3), np.uint8)
    rows = [('终端', 735, 18), ('第六特异点', 439, 276)]
    marker(im, 660, 276)
    assert locate(rows, im, 'terminal') == (535, 310)
    assert locate(rows[:1]+[('活动', 439, 276)], im, 'terminal') is None
    assert locate(rows+[('购买', 439, 301)], im, 'terminal') is None
    assert locate(rows+[('确认', 439, 301)], im, 'terminal') is None
    assert locate(rows, im[:, :700], 'terminal') is None
    opposite=np.zeros_like(im)
    marker(opposite,460,100)
    new=rows[:1]+[('第七特异点',671,100)]
    assert locate(new,opposite,'terminal')==(535,134)
    assert locate(rows,opposite,'terminal') is None
    assert locate(rows+new,opposite+im,'terminal') is None
    assert locate(new+[('确认',380,264)],opposite,'terminal') is None
    action=[('进入主线章节',535,310)]
    old=np.random.default_rng(8).integers(0,255,(28,36,3),dtype=np.uint8)
    for template in (old,im[245:293,630:690].copy(),None):
        with patch('logic.Path.is_file',return_value=True), patch('logic.cv.imread',return_value=template):
            assert decide(rows,im,1)==action
            assert not decide(rows+new,opposite+im,1)
            for warning in ('确认','是否消耗','圣晶石召唤','取消','关闭'):
                covered=rows+[(warning,380,252)]
                assert not decide(covered,im,1)
                assert Navigation().observe(covered,action,0,im,'')==([],'')


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(unittest.FunctionTestCase(f) for f in
                              (test_map, test_map_template_miss, test_quest, test_terminal))


if __name__ == '__main__':
    test_map()
    test_map_template_miss()
    test_quest()
    test_terminal()
    print('Portable map tests passed')
