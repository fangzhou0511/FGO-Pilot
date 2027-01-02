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
    sea=rows[:2]+[('神代巨神海洋亚特兰蒂斯',617,18),('中央核',385,242)]
    small=im.copy()
    cv.fillPoly(small,[np.array([(370,153),(384,156),(398,153),(384,161)])],(3,155,196))
    assert locate(sea,small,'map')==(384,213)
    assert locate(sea[:-1],small,'map') is None
    assert locate(sea+[('关闭',65,25)],small,'map') is None
    assert locate(sea,small//2,'map') is None
    assert locate(rows,small,'map') is None
    assert locate(rows, im, 'map') is None
    marker(im, 384, 112)
    assert locate(rows, im, 'map') == (384, 172)
    india=rows[:2]+[('由伽',600,16)]
    assert locate(india,im,'map') is None
    assert locate(india+[('乡下街道',384,208)],im,'map') == (384,172)
    assert locate(india+[('下一个',540,101)],im,'map') is None
    for kind in ('terminal', 'quest', 'other'):
        assert locate(rows, im, kind) is None
    assert locate(rows, im//2, 'map') is None
    assert locate(rows+[('关闭', 66, 24)], im, 'map') is None
    marker(im, 636, 148)
    assert locate(rows, im, 'map') is None
    tagged=rows+[('下一个',383,101)]
    assert locate(tagged, im, 'map') == (384,172)
    assert locate(tagged+[('下一个',636,137)], im, 'map') is None
    assert locate(tagged+[('关闭',65,25)], im, 'map') is None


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


def test_tiamat_cover():
    import party_ai as p
    from logic import decide
    rows=[('管理室',65,25),('菜单',710,391),('第七特异点',622,41),('波斯湾',618,355)]
    im=np.zeros((432,768,3),np.uint8)
    cv.ellipse(im,(618,321),(32,13),0,0,360,(0,0,120),-1)
    cv.circle(im,(646,307),14,(255,255,255),-1)
    cv.circle(im,(646,307),11,(0,104,246),-1)
    im[302:313,645:648]=255
    im[218:221,592:598]=(0,197,245)
    quest={'1000718':dict(war=107,spot='观测所',phases=[4,5,6])}
    with patch.multiple(p,preferences={},scene_key='1000718-5',quest_key='',QUESTS=quest,
                        PHASE_SPOTS={'1000718-6':'波斯湾'}),patch('logic.Path.is_file',return_value=False):
        self_action=[('主线地图',618,321)]
        assert decide(rows,im,4)==self_action
        assert not decide(rows,im,1)
        assert not decide(rows,im//2,4)
        for item in [('关闭',66,24),('确认',380,223),('波斯湾',237,222),('是否使用圣晶石',380,180)]:
            assert not decide(rows+[item],im,4)
        for change in (dict(preferences={'mode':'farm'}),dict(scene_key='1000718-6'),
                       dict(scene_key='1000718-4'),dict(scene_key='1000719-1'),dict(PHASE_SPOTS={})):
            with patch.multiple(p,**change):
                assert not decide(rows,im,4)
        for y1,y2 in ((210,245),(317,335),(292,319)):
            a=im.copy()
            a[y1:y2]=0
            assert not decide(rows,a,4)
        with patch.multiple(p,scene_key='1000720-1',PHASE_SPOTS={'1000720-2':'提亚马特'},
                            QUESTS={'1000720':dict(war=107,spot='神塔',phases=[1,2,3])}):
            a=np.roll(im,(-107,-234),axis=(0,1))
            a[111:114,358:364]=(0,121,158)
            assert decide(rows[:-1]+[('提亚马特',384,248)],a,4)==[('主线地图',384,214)]
        marker(im,384,112)
        assert decide(rows,im,4)==[('主线地图',384,172)]


def test_restart_after_win():
    import party_ai as p
    key='1000720-2'
    q=dict(war=107,spot='神塔',phases=[1,2,3],story=[1])
    state=dict(key=key,activity='结算')
    with patch.multiple(p,preferences={},scene_key='',quest_key='',QUESTS={'1000720':q},
                        BOSSES={key:dict(war=107,waves=2)},PHASE_SPOTS={'1000720-3':'提亚马特'}):
        assert p.restored_scene(dict(key='1000720-1',activity='剧情'))=='1000720-1'
        assert p.restored_scene(state)==key
        p.scene_key=p.restored_scene(state)
        assert not p.quest_key
        assert p.next_phase_spot(107)=='提亚马特'
        assert not p.next_phase_spot(108)
        for change in (dict(activity='战败'),dict(activity='助战失效'),dict(activity='战斗'),
                       dict(key=''),dict(key='1000720-1'),dict(key='1000720-4')):
            assert not p.restored_scene(dict(state,**change))
        with patch.dict(p.preferences,mode='farm'):
            assert not p.restored_scene(state)


def test_catalog_notice():
    from logic import decide
    im=np.zeros((432,768,3),np.uint8)
    rows=[('卡牌图鉴「灵基一览」已经更新。',379,187),('关闭',384,339)]
    assert decide(rows,im,0)==[('关闭图鉴更新提示',384,339)]
    for label in ['关闭','确认','前往','是否消耗圣晶石','支付','取消','召唤']:
        assert not decide(rows+[(label,510,339)],im,0)
    assert not decide([rows[0],('关闭',246,339)],im,0)
    assert not decide([('卡牌图鉴',316,16),rows[1]],im,0)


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
            for side in ('亚种特异点Ⅰ','亚种特异点 新宿','亚种断章 传承地底世界'):
                optional=rows[:1]+[(side,439,276)]
                assert not decide(optional,im,1)
                assert locate(optional,im,'terminal') is None
            assert not decide(rows+new,opposite+im,1)
            for warning in ('确认','是否消耗','圣晶石召唤','取消','关闭'):
                covered=rows+[(warning,380,252)]
                assert not decide(covered,im,1)
                assert Navigation().observe(covered,action,0,im,'')==([],'')


def test_direct_prologue():
    import logic
    import party_ai as p
    im=np.zeros((432,768,3),np.uint8)
    im[68:107,370:738]=(176,92,10)
    marker(im,419,82)
    for section in range(1,9):
        story=section in (1,2,3,8)
        title='人类未踏之旅' if section==8 else '序／2018年 12月%s日'%('26' if section<3 else '31')
        key=str(3000000+section)
        index={key:dict(war=300,section=section,phases=[1],story=[1] if story else [],title=title,spot='第二部序章')}
        rows=[('关闭',66,25),('菜单',712,392),(title.replace('／','/').replace(' ',''),527,87),
              ('第%d节'%section,418,134),('任务进行度',579,113)]
        if story:rows.append(('无战斗',703,84))
        with patch.object(p,'QUESTS',index),patch.object(p,'BOSSES',{}),patch('logic.Path.is_file',return_value=False):
            nav=logic.Navigation()
            nav.sent(('进入主线章节',535,117),0,im,'')
            act=logic.decide(rows,im,5)
            assert act==[('主线任务',504,98)] and p.scene_key==key+'-1'
            assert nav.observe(rows,act,4,im,'')==(act,'') and not nav.label
            for i in range(len(rows)):
                assert not logic.direct_prologue(rows[:i]+rows[i+1:],im)
            for item in [('关闭',386,338),('终端',733,26),('购买',511,263),
                         ('第1节',419,132),('确认',372,235),('管理室',66,25)]:
                assert not logic.direct_prologue(rows+[item],im)
            assert not logic.direct_prologue(rows,im//2)
            assert not logic.direct_prologue(rows[:2]+[('其他主线',527,87)]+rows[3:],im)
            if not story:assert not logic.direct_prologue(rows+[('无战斗',701,84)],im)
    with patch.object(p,'QUESTS',{}):
        assert not logic.direct_prologue(rows,im)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(unittest.FunctionTestCase(f) for f in
                              (test_map, test_map_template_miss, test_tiamat_cover, test_restart_after_win, test_catalog_notice,
                               test_quest, test_terminal, test_direct_prologue))


if __name__ == '__main__':
    test_map()
    test_map_template_miss()
    test_tiamat_cover()
    test_restart_after_win()
    test_catalog_notice()
    test_quest()
    test_terminal()
    test_direct_prologue()
    print('Portable map tests passed')
