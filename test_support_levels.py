"""Offline level-reader tests using synthetic tiles and a stub text recognizer."""
import unittest
from unittest.mock import Mock

import cv2 as cv
import numpy as np

from support_levels import changed, read_levels


ZERO = (0, 0, 0)
FIRST = [('等级90／90', 78, 136), ('持有技能', 524, 194)]
SECOND = [('100/100', 84, 256), ('技能', 524, 314)]


def panel():
    image = np.zeros((432,768,3), np.uint8)
    for y,values in [(217,(165,181,195)), (337,(212,230,245))]:
        for x,shade in zip((506,533,560),values):
            image[y-5:y+5,x-4:x+4] = shade
    return image


def text_result(*values):
    return [(str(i), .99) for i in values], .001


class SupportLevelsTest(unittest.TestCase):
    def test_veto_replaced_name_or_each_skill_independently(self):
        a=panel()
        b=a.copy()
        cv.putText(b,'A',(191,191),cv.FONT_HERSHEY_SIMPLEX,.55,(230,230,230),2)
        self.assertTrue(changed(a,b,136))
        self.assertFalse(changed(a,b,256))
        for x in (506,533,560):
            old=a.copy()
            new=a.copy()
            cv.putText(old,'10',(x-8,221),cv.FONT_HERSHEY_SIMPLEX,.34,(255,255,255),1)
            cv.putText(new,'6',(x-4,221),cv.FONT_HERSHEY_SIMPLEX,.34,(255,255,255),1)
            self.assertTrue(changed(old,new,136))
            self.assertFalse(changed(old,new,256))

    def test_veto_ignores_brightness_glints_and_unrelated_areas(self):
        a=panel()
        self.assertFalse(changed(a,a.copy(),136))
        b=cv.add(a,np.full_like(a,32))
        b[148:226,18:145]=255
        b[155:172,150:476]=155
        b[126:160,578:720]=210
        b[206:209,511:514]=240
        b[218:220,528:531]=255
        b[301:357,173:580]=160
        self.assertFalse(changed(a,b,136))
        self.assertTrue(changed(a,b,256))

    def test_veto_bottom_row_does_not_reuse_previous_digits(self):
        a=panel()
        b=a.copy()
        b[410:430,487:570]=220
        self.assertFalse(changed(a,b,374))
        cv.putText(b,'B',(191,428),cv.FONT_HERSHEY_SIMPLEX,.5,(232,232,232),2)
        self.assertTrue(changed(a,b,374))
        for malformed in (None, a[:100], a[:,:,0], a.astype(float)):
            self.assertFalse(changed(malformed,b,374))
        for invalid_y in (None, '136', 0, 404, float('nan')):
            self.assertFalse(changed(a,b,invalid_y))

    def test_two_samples_of_selected_row_only(self):
        for size in ((768,432),(1280,720)):
            im=cv.resize(panel(),size,interpolation=cv.INTER_NEAREST)
            for y,target,shades in [(136,(10,9,6),(165,181,195)), (256,(1,8,10),(212,230,245))]:
                rec=Mock(return_value=text_result(*target))
                actual=read_levels(im,SECOND+FIRST,y,rec)
                self.assertEqual(actual,target)
                self.assertEqual(rec.call_count,2)
                for call,shape in zip(rec.call_args_list,[(66,88,3),(77,99,3)]):
                    tiles,=call.args
                    self.assertEqual(len(tiles),3)
                    self.assertEqual([tile.shape for tile in tiles],[shape]*3)
                    self.assertEqual(tuple(int(tile[shape[0]//2,shape[1]//2,0]) for tile in tiles),shades)

    def test_skill_heading_typo_needs_two_local_reads_on_the_same_row(self):
        rows=[FIRST[0],('特有技能',523,193)]
        im=panel()
        for first,second,confidence,expected in (
                ('持有技能','持有技能',.98,(10,8,6)),
                ('特有技能','持有技能',.98,ZERO),('持有技能','持有技能',.90,ZERO),
                ('持有技能','宝具等级',.99,ZERO)):
            titles=([(first,.99),(second,confidence)],.1)
            rec=Mock(side_effect=[titles,text_result(10,8,6),text_result(10,8,6)])
            self.assertEqual(read_levels(im,rows,136,rec),expected)
            self.assertEqual([t.shape for t in rec.call_args_list[0].args[0]],[(72,220,3)]*2)
        rec=Mock(return_value=text_result('持有技能','持有技能'))
        self.assertEqual(read_levels(im,rows+FIRST[1:],136,rec),ZERO)
        self.assertEqual(read_levels(im,rows[1:]+SECOND,136,rec),ZERO)
        rec.assert_not_called()

    def test_weak_but_matching_digit_requires_a_second_confident_read(self):
        im=panel()
        strong=text_result(10,8,6)
        for reading,score,third,expected,calls in (
                ('8',.906,('8',.99),8,3),('8',.91,('7',.99),0,3),
                ('8',.90,('8',.93),0,3),('8',.56,('8',.99),0,2),
                ('7',.91,('8',.99),0,2),('7',.98,('8',.99),0,2)):
            weak=([('10',.99),(reading,score),('6',.99)],.1)
            verify=([('2',.98),third,('9',.99)],.1)
            for pair in ((weak,strong),(strong,weak)):
                rec=Mock(side_effect=[*pair,verify])
                self.assertEqual(read_levels(im,FIRST,136,rec),(10,expected,6))
                self.assertEqual(rec.call_count,calls)
        rec=Mock(side_effect=[strong,([('10',.99),('8',.91),('6',.99)],.1),ValueError()])
        self.assertEqual(read_levels(im,FIRST,136,rec),(10,0,6))

    def test_narrow_crops_require_two_independent_strong_single_digits(self):
        first=([('6',.97),('10',.99),('6',.85)],.1)
        second=([('6',.89),('10',.99),('6',.65)],.1)
        for last,result in ((text_result('6','9','6'),(6,10,6)),
                            (text_result('9','9','6'),(0,10,6)),
                            (([('6',.95),('9',.99),('6',.89)],.1),(6,10,0))):
            rec=Mock(side_effect=[first,second,text_result(6,9,6),last])
            self.assertEqual(read_levels(panel(),FIRST,136,rec),result)
            self.assertEqual(rec.call_count,4)
        weak=([('10',.81),('6',.99),('6',.86)],.1)
        rec=Mock(side_effect=[weak,text_result(10,6,9),text_result(10,6,9),text_result(10,6,9)])
        self.assertEqual(read_levels(panel(),FIRST,136,rec),(0,6,0))
        self.assertEqual(rec.call_count,2)

    def test_unrecognized_digits_do_not_assume_max(self):
        im=panel()
        rec=Mock(side_effect=[text_result('１０','8','3'),text_result('10','9','3')])
        self.assertEqual(read_levels(im,FIRST,136,rec),(10,0,3))
        for invalid in (0,11,-1,'1O','O','10/10','Lv10','01','1 0','',None):
            rec=Mock(return_value=text_result(invalid,4,9))
            self.assertEqual(read_levels(im,FIRST,136,rec),(0,4,9))
        for score in (.8,1.1,None,float('nan'),True):
            rec=Mock(return_value=([('10',score),('6',.98),('10',.95)],0.0))
            self.assertEqual(read_levels(im,FIRST,136,rec),(0,6,10))

    def test_offscreen_adjacent_and_missing_anchors(self):
        rec=Mock(return_value=text_result(10,10,10))
        im=panel()
        cases=[([],136),(FIRST[1:],136),(FIRST[:1],136),(SECOND,136),
               (FIRST[:1]+SECOND,136),(FIRST[1:]+SECOND,136),(FIRST,256),
               (FIRST+FIRST[1:],136),(FIRST+FIRST[:1],136),
               (FIRST[:1]+[('宝具等级',524,194)],136),
               (FIRST[:1]+[('技能',384,194)],136),
               (FIRST[:1]+[('持有技能',524,204)],136),
               ([('等级90/90',78,350),('技能',524,408)],350),
               (FIRST,0),(FIRST,float('nan')),(None,136),([('技能',None,194)],136)]
        for rows,y in cases:
            with self.subTest(rows=rows,y=y):
                self.assertEqual(read_levels(im,rows,y,rec),ZERO)
        rec.assert_not_called()

    def test_blank_cells_fail_individually(self):
        im=panel()
        rec=Mock(return_value=text_result(1,10,3))
        im[199:236,520:546]=0
        self.assertEqual(read_levels(im,FIRST,136,rec),(1,0,3))
        self.assertEqual(read_levels(np.zeros_like(im),FIRST,136,rec),ZERO)
        self.assertEqual(read_levels(np.full_like(im,255),FIRST,136,rec),ZERO)

    def test_unsupported_images_and_failed_recognition(self):
        im=panel()
        rec=Mock(return_value=text_result(9,9,9))
        for bad in (None,im[...,0],im[:,:,:2],im[:100],im.astype(np.float32),im[::2,::2]):
            self.assertEqual(read_levels(bad,FIRST,136,rec),ZERO)
        rec.assert_not_called()
        self.assertEqual(read_levels(im,FIRST,136,None),ZERO)
        self.assertEqual(read_levels(im,FIRST,136,Mock(side_effect=RuntimeError())),ZERO)
        for bad in (None,[],(None,1),text_result(10,10),text_result(10,10,10,10)):
            rec=Mock(side_effect=[text_result(10,10,10),bad])
            self.assertEqual(read_levels(im,FIRST,136,rec),ZERO)


if __name__=='__main__':
    unittest.main()
