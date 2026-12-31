"""Public synthetic fixtures for non-targeted skills. No game files needed."""
import unittest

import numpy as np
import cv2 as cv

from portable_skills import SkillPlan


class DamagePolicy(unittest.TestCase):
    def test_enemy_np_wait_applies_only_to_three_phases(self):
        import auto_grind as g
        from unittest.mock import patch
        cards=[('石兵八阵',385,113),('兽冠',246,113),('就绪宝具',523,113)]
        with patch.object(g.party_ai,'quest_key','1000709-2'),patch.object(g,'ibuki_front',True):
            for key in ('1000709-2','1000709-3','1000711-2'):
                g.party_ai.quest_key=key
                self.assertEqual(g.reserve_np(cards,3,False,'single',True),cards[1:])
                self.assertEqual(g.reserve_np(cards,1,False,'single',True),cards[1:2])
                generic=[('就绪宝具',385,113)]+cards[1:]
                self.assertEqual(g.reserve_np(generic,3,True,'ibuki_castoria',True),cards[:0:-1])
                self.assertEqual(g.reserve_np(generic,3,False,'single',True),generic)
                self.assertEqual(g.reserve_np(cards,3,True,'ibuki_castoria',intact=False),cards[1:])
                self.assertEqual(g.reserve_np(generic,3,True,'ibuki_castoria',intact=False),generic)
            g.party_ai.quest_key='1000712-4'
            self.assertEqual(g.reserve_np(cards,3,False,'single',True),cards)

    def test_assassin_wave_prefers_borrowed_damage_over_helper_chain(self):
        from tactics import XS, select, weighted, card_roles
        owners=dict(zip(XS,[1,2,1,1,3]))
        colors=dict(zip(XS,'GGRBB'))
        crits=dict(zip(XS,[20,20,30,10,10]))
        values=dict(zip(XS,[.8*1.2*1.9,.8*1.2,1.5*1.3*1.9,1.1*1.9,1.1*1.9]))
        self.assertEqual(set(select(values,owners,crits,colors)),{384,77,537})
        roles=card_roles(None,owners,'single',[('助战',721,252)])
        self.assertEqual(roles[691],'attacker')
        roles.update({x:'helper' for x in XS if owners[x]==1})
        best=select(weighted(values,roles),owners,crits,colors,roles=roles)
        # Without confirmed colors keep the prior lead, including the damage card.
        self.assertEqual(select(weighted(values,roles),owners,crits,colors,roles=roles,
                                bonuses=False),(384,537,691))
        # With all three colors visible, Mighty grants the same Buster
        # effect plus a crit bonus. Keep the borrowed attacker last.
        self.assertEqual(best,(77,384,691))
        # No absolute priority if the attacker is resisted.
        values[691]=.5
        self.assertNotIn(691,select(weighted(values,roles),owners,crits,colors,roles=roles))

    def test_borrowed_buffer_and_ambiguous_badges(self):
        from tactics import XS,card_roles
        owners=dict(zip(XS,[1,1,1,2,3]))
        rows=[('助战',103,252)]
        roles=card_roles(None,owners,'ibuki_castoria',rows)
        self.assertEqual([x for x in XS if roles[x]=='helper'],[77,231,384])
        self.assertFalse(any(card_roles(None,owners,'aoe',rows+[('助战',730,251)]).values()))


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
    def test_ibuki_avoids_generic_master_buff(self):
        import auto_grind as g
        from unittest.mock import patch
        im=np.zeros((432,768,3),np.uint8)
        with patch.multiple(g,skill_times={},pending=None,master_plan=None,
                            ibuki_front=False,charged=set(),skills=[],
                            match=lambda a,b:float(a.shape[0] in (59,76)),
                            ibuki_team=lambda *a:None,refresh_third=lambda _:None,
                            verify_charge=lambda im,r:r,arts_team=lambda *a:[],
                            lineup=lambda _:False,replacement_skills=lambda *a:[]), \
             patch.object(g.tactics,'pic',return_value=im), \
             patch.object(g.tactics,'gauges',return_value=([1,1,1],[0],False,False)), \
             patch.multiple(g.party_ai,own=True,borrowed_role='ibuki_castoria'):
            self.assertEqual(g.buffs(im),[])
            self.assertNotIn(596,g.skill_times)
            g.party_ai.borrowed_role='single'
            self.assertEqual(g.buffs(im),[('展开御主技能',716,185)])

    def test_pair_charges_when_borrowed_single_is_ready(self):
        import auto_grind as g
        from unittest.mock import patch
        im=np.zeros((432,768,3),np.uint8)
        im[408,94:148,2]=255  # roughly 66%
        times=dict.fromkeys((45,97,150,288,341),g.time.monotonic())
        with patch.multiple(g,skill_times=times,pending=None,master_plan=None,
                            identify_third=lambda _:'',tactical_wave=lambda _:2,
                            active_role=lambda:'single',match=lambda a,b:1.0):
            def turn(ready):
                return g.combo(im,[1]*3,ready,False)
            self.assertEqual(turn([]),[])
            times[596]=g.time.monotonic()
            self.assertEqual(turn([2]),[])
            del times[596]
            self.assertEqual(turn([0,2]),[])
            im[408,133:148,2]=0
            self.assertEqual(turn([2]),[])
            im[408,133:148,2]=255
            self.assertEqual(turn([2]),[('技能孔明单充',235,349)])
            self.assertEqual(g.pending[0],0)
            im[408,148:173,2]=255
            self.assertEqual(turn([2]),[('展开御主技能',716,185)])
            self.assertEqual(g.master_plan[:2],(596,0))

    def test_recheck_nearly_full_np(self):
        import auto_grind as g
        from unittest.mock import patch
        im=np.zeros((432,768,3),np.uint8)
        with patch.object(g,'ocr',create=True) as engine:
            engine.text_rec.return_value=([('９８％',.91),('100%',.95),('92%',.92)],None)
            self.assertEqual(g.verify_charge(im,[0,1,2]),[1])
            engine.text_rec.return_value=([('98%',.64),('10.0%',.99)],None)
            self.assertEqual(g.verify_charge(im,[2,0]),[2,0])
            self.assertEqual(g.verify_charge(im,[0]),[0])
            self.assertEqual(g.verify_charge(im,[]),[])

    def test_ocr_attack_requires_right_side_controls(self):
        import logic
        im=np.zeros((432,768,3),np.uint8)
        # The thumbnail strip after the eighth turn had a Buster card,
        # three gauges and a wave number but no active master controls.
        rows=[('攻击',688,363),('暴击星',608,421),('宝具',80,412),('战斗场次',494,14)]
        self.assertEqual(logic.decide(rows,im,0),[])
        self.assertEqual(logic.decide(rows+[('战斗',565,120)],im,0),[])
        for label in ('御主','御主技能','战斗菜单','战斗'):
            with self.subTest(label=label):
                self.assertEqual(logic.decide(rows+[(label,712,144)],im,0),[('攻击',680,360)])

    def test_alternate_attack_icons_need_living_allies_and_wave(self):
        import auto_grind as g
        from unittest.mock import patch
        im=np.zeros((432,768,3),np.uint8)
        ref=np.full_like(im,255)
        def signal(a,b):
            return .76 if b is g.atk else .97
        with patch.multiple(g,LOCAL_PROFILE=True,wave_pair=lambda _: (1,1),match=signal), \
             patch.multiple(g.tactics,pic=lambda _:ref,living=lambda _:[1,2]):
            self.assertTrue(g.attack_visible(im))
            with patch.object(g,'wave_pair',return_value=(0,0)):self.assertFalse(g.attack_visible(im))
            with patch.object(g.tactics,'living',return_value=[]):self.assertFalse(g.attack_visible(im))
            with patch.object(g,'LOCAL_PROFILE',False):self.assertFalse(g.attack_visible(im))
            with patch.object(g,'match',return_value=.84):self.assertFalse(g.attack_visible(im))

    def test_hand_waits_for_cards_and_np_title_without_repeating_attack(self):
        import auto_grind as g
        from unittest.mock import patch
        a=np.zeros((432,768,3),np.uint8)
        with patch.object(g,'match',return_value=.96),patch.object(g.tactics,'hand_meter',return_value=False):
            self.assertTrue(g.hand_pending(a,.65,set()))
            self.assertFalse(g.hand_pending(a,1.4,set()))
            self.assertTrue(g.hand_pending(a,1.4,{0}))
            a[132:142,199:218]=(112,200,240)
            self.assertTrue(g.hand_pending(a,2.4,{0}))
            self.assertFalse(g.hand_pending(a,3.2,{0}))
            a[132:142,199:228]=(112,200,240)
            self.assertFalse(g.hand_pending(a,1.5,{0}))
            self.assertTrue(g.hand_pending(a,1.5,{0,2}))
            with patch.object(g.tactics,'hand_meter',side_effect=lambda im,i:i==1):
                self.assertTrue(g.hand_pending(a,1.5,set()))
        with patch.object(g,'match',return_value=.1):
            self.assertTrue(g.hand_pending(a,1.5,set()))
            self.assertFalse(g.hand_pending(a,2.4,set()))
        with patch.object(g,'match',side_effect=lambda im,ref:.95 if im.shape[0]!=84 else .1):
            self.assertTrue(g.hand_pending(a,1.55,set()))

    def test_dim_skill_animation_cannot_open_master_menu(self):
        import auto_grind as g
        from unittest.mock import patch
        im=np.zeros((432,768,3),np.uint8)
        button=im[342:380,645:715]
        request=[('展开御主技能',716,185)]
        with patch.object(g,'match',return_value=0.) as match, \
             patch.object(g,'buffs',return_value=request) as buffs:
            for brightness in (87,100):
                button[:]=brightness
                self.assertEqual(g.local_actions(im,True,3.8,last_action='确认技能'),([],False))
                buffs.assert_not_called()
            for brightness in (114,141):
                button[:]=brightness
                self.assertEqual(g.local_actions(im,True,3.8,last_action='确认技能'),(request,False))
            # An actual target picker is expected to darken the command area.
            button[:]=87
            match.side_effect=lambda region,ref:float(region.shape[:2]==(48,150))
            choose=[('技能指定第3位',573,232)]
            buffs.return_value=choose
            self.assertEqual(g.local_actions(im,True,1.2,last_action='确认技能'),(choose,True))

    def test_short_wait_after_battery(self):
        import auto_grind as g
        from unittest.mock import patch
        im=np.zeros((432,768,3),np.uint8)
        im[342:380,645:715]=141
        attack=[('攻击',680,360)]
        with patch.multiple(g.party_ai,own=True,borrowed_role='ibuki_castoria'), \
                patch.multiple(g,ibuki_front=True,charged={2},buffs=lambda _:[],
                               battle=lambda *a:attack,match=lambda a,b:float(a.shape[0]==60)):
            self.assertEqual(g.local_actions(im,True,3),([],False))
            self.assertEqual(g.local_actions(im,False,5),(attack,False))
            g.charged.add(0)
            self.assertEqual(g.local_actions(im,True,3),(attack,False))
            g.ibuki_front=False
            self.assertEqual(g.local_actions(im,True,3),([],False))
            # The Attack button can light up before the support badge.
            battery=[('技能水伊吹自充',150,349)]
            with patch.object(g,'buffs',return_value=battery):
                self.assertEqual(g.local_actions(im,True,2.56,last_action='技能指定第1位'),([],False))
                self.assertEqual(g.local_actions(im,False,5.1),(battery,False))
                with patch.object(g,'ibuki_front',True):
                    self.assertEqual(g.local_actions(im,True,3),(battery,False))
                with patch.object(g.party_ai,'borrowed_role','single'):
                    self.assertEqual(g.local_actions(im,True,3),(battery,False))
            g.party_ai.borrowed_role='single'
            self.assertEqual(g.local_actions(im,True,3),(attack,False))

    def test_check_charge_before_attacking_with_third_slot(self):
        import auto_grind as g
        from unittest.mock import patch
        im=np.zeros((432,768,3),np.uint8)
        im[342:380,645:715]=141
        attack=[('攻击',680,360)]
        with patch.multiple(g.party_ai,own=False,borrowed_role='single'), \
                patch.multiple(g,charged={0},buffs=lambda _:[],battle=lambda *a:attack,
                               match=lambda a,b:float(a.shape[0]==60)):
            def run(age):
                label='技能指定第3位'
                return g.local_actions(im,g.waiting_for_skill(label,age),age,last_action=label)
            self.assertEqual(run(3.5),([],False))
            self.assertEqual(run(5.1),(attack,False))
            g.charged.add(2)
            self.assertEqual(run(3.5),(attack,False))

    def test_dim_hand_requires_distinct_wave(self):
        import auto_grind as g
        ref=np.random.default_rng(12).integers(0,2,(14,28),dtype=np.uint8)
        a=np.zeros((22,49,3),dtype=np.uint8)
        a[5:19,12:40]=ref[:,:,None]*125
        refs=[(ref,(1,3)),(1-ref,(3,3))]
        self.assertEqual(g.dim_wave(a,refs),(1,3))
        self.assertEqual(g.dim_wave(a,refs+[(ref,(1,3))]),(1,3))
        self.assertEqual(g.dim_wave(a,refs+[(ref,(1,2))]),(0,0))
        self.assertEqual(g.dim_wave(a*0,refs),(0,0))
        self.assertEqual(g.dim_wave(a,[(ref*0,(1,3))]),(0,0))

    def test_reinforcement_counter_includes_exactly_one_hundred(self):
        import auto_grind as g
        from unittest.mock import patch
        im=np.zeros((432,768,3),np.uint8)
        with patch.object(g,'ocr',create=True) as reader,patch.object(g,'wave_pair',return_value=(1,1)):
            for text in ('还剩100名','还剩 １００ 久','还剩100'):
                reader.return_value=([(text,.99)],None)
                self.assertTrue(g.tactics.pending_reinforcements(text))
                self.assertEqual(g.remaining_enemies(im),100)
                self.assertEqual(g.tactical_wave(im),1)
            for text in ('还剩101名','还剩1000名','还剩10O名','还剩00名','100名'):
                reader.return_value=([(text,.99)],None)
                self.assertFalse(g.tactics.pending_reinforcements(text))
                self.assertIsNone(g.remaining_enemies(im))
            reader.return_value=([('还剩100名',.52)],None)
            self.assertIsNone(g.remaining_enemies(im))

    def test_attack_hint_for_obscured_reinforcements(self):
        import auto_grind as g
        from unittest.mock import patch
        im=np.zeros((432,768,3),np.uint8)
        im[51:60,549:551]=255
        im[53:55,546:549]=255
        key='1000701-3'
        quests={key:{'waves':1,'end':[None]*9},
                '1000702-1':{'waves':3,'end':[None]*3},
                'ordinary':{'waves':1,'end':[None]*3},
                'multiple':{'waves':2,'end':[None]*9}}
        def counter(text,score=.97):
            return ([[text,score]],None)
        with patch.multiple(g.party_ai,quest_key=key,BOSSES=quests), \
                patch.object(g,'ocr',create=True) as reader, \
                patch.object(g,'wave_pair',return_value=(1,1)) as pair, \
                patch.object(g.time,'monotonic',return_value=23) as clock:
            for other in ('','1000702-1','ordinary','multiple'):
                self.assertIsNone(g.reinforcement_hint(im,other,20))
            reader.assert_not_called()
            for text,score in [('还剩6名',.82),('还剩3名',.98),('还剩10名',.99),('还剩抗',.99)]:
                reader.return_value=counter(text,score)
                self.assertIsNone(g.reinforcement_hint(im,key,20))
            reader.return_value=counter('还剩９名')
            hint=g.reinforcement_hint(im,key,20)
            self.assertIsNotNone(hint)
            reader.return_value=counter('还剩抗')
            self.assertEqual(g.tactical_wave(im,hint),1)
            self.assertEqual(g.tactical_wave(im),3)
            cards=[('水伊吹',246,113),('石兵八阵',385,113),('术呆',523,113)]
            self.assertEqual(g.reserve_np(cards,g.tactical_wave(im,hint),True,'ibuki_castoria'),cards[:1])
            for count in (3,2,1):
                reader.return_value=counter('还剩%d名'%count)
                self.assertEqual(g.tactical_wave(im,hint),3)
            reader.return_value=counter('还剩统')
            self.assertEqual(g.tactical_wave(np.flip(im,axis=1).copy(),hint),3)
            clock.return_value=26
            self.assertEqual(g.tactical_wave(im,hint),3)
            clock.return_value=23
            g.party_ai.quest_key='ordinary'
            self.assertEqual(g.tactical_wave(im,hint),3)
            g.party_ai.quest_key=key
            for index in (1,2,3):
                pair.return_value=(index,3)
                self.assertEqual(g.tactical_wave(im,hint),index)

    def test_last_wave_hints_for_multi_wave_reserves(self):
        import auto_grind as g
        from unittest.mock import patch
        im=np.zeros((432,768,3),np.uint8)
        im[51:60,549:551]=255
        key='multi'
        q=dict(waves=2,end=[None]*20)
        with patch.multiple(g.party_ai,quest_key=key,BOSSES={key:q}), \
             patch.object(g,'ocr',create=True) as reader, \
             patch.object(g,'wave_pair') as pair,patch.object(g.time,'monotonic',return_value=23):
            for n in (2,3):
                q['waves']=n
                reader.return_value=([('还剩11名',.996)],None)
                pair.return_value=(1,n)
                self.assertIsNone(g.reinforcement_hint(im,key,20))
                pair.return_value=(n,n)
                hint=g.reinforcement_hint(im,key,20)
                self.assertIsNotNone(hint)
                reader.return_value=([('还剩11名',.84)],None)
                self.assertEqual(g.tactical_wave(im,hint),1)
                self.assertEqual(g.tactical_wave(im),3)
                reader.return_value=([('还剩3名',.98)],None)
                self.assertEqual(g.tactical_wave(im,hint),3)
                reader.return_value=([('还剩11名',.84)],None)
                pair.return_value=(1,1)
                self.assertEqual(g.tactical_wave(im,hint),3)
                pair.return_value=(n,n)
                with patch.object(g,'turn_digit',return_value=np.zeros((9,8),np.uint8)):
                    self.assertEqual(g.tactical_wave(im,hint),3)

    def test_castoria_evidence_survives_skill_cooldown(self):
        import auto_grind as g
        from unittest.mock import patch
        ref=np.random.default_rng(194).integers(0,256,(432,768,3),dtype=np.uint8)
        im=ref.copy()
        im[328:369,509:556]=0
        label='90阿尔托莉雅'
        with patch.object(g,'identify_third',return_value=''), \
                patch.object(g.tactics,'pic',return_value=ref), \
                patch.object(g.party_ai,'borrowed_name','阿尔托莉雅·卡斯特'):
            self.assertTrue(g.castoria_evidence(im,label))
            self.assertFalse(g.castoria_evidence(im,'诸葛孔明'))
            for y,x in ((378,412),(235,497)):
                damaged=im.copy()
                damaged[y:y+20,x:x+60]=0
                self.assertFalse(g.castoria_evidence(damaged,label))
            g.party_ai.borrowed_name='阿尔托莉雅·潘德拉贡'
            self.assertFalse(g.castoria_evidence(im,label))

    def test_bride_targets_and_charge(self):
        from tactics import bride_skills
        import auto_grind as g
        from unittest.mock import patch
        self.assertEqual(bride_skills(95,False),())
        self.assertEqual(bride_skills(100,True),((478,'予地以花'),(532,'予人以爱')))
        self.assertEqual(bride_skills(53,False,True)[-1],(426,'予天以星'))
        rows=[('技能使用',376,109),('取消',255,255),('决定',512,255)]
        acts=[('确认技能',510,254)]
        im=np.full((432,768,3),255,np.uint8)
        im[408,:,:]=0
        with patch.multiple(g,skill_times={},pending=None,master_plan=None,
                            identify_third=lambda _:'花嫁尼禄',tactical_wave=lambda _:3,
                            match=lambda a,b:1.0), patch.object(g.tactics,'pic',return_value=im), \
                patch.multiple(g.party_ai,borrowed_role='single',borrowed_name='尼禄【新娘】'):
            g.skill_times.update(dict.fromkeys((45,97,150,288,341),g.time.monotonic()))
            for x,label in bride_skills(50,True):
                action=g.combo(im,[1]*3,[],False)
                self.assertEqual(action,[('技能'+label,x,349)])
                self.assertEqual(g.pending[0],2)
                self.assertEqual(g.skill_dialog(acts,rows+[(label+' EX',355,151)],action[0][0],2),acts)
                self.assertEqual(g.skill_dialog(acts,rows,action[0][0],2),[('取消未发起技能',255,255)])
            g.skill_times.pop(478)
            g.party_ai.borrowed_name='尼禄'
            self.assertEqual(g.combo(im,[1]*3,[],False),[])

    def test_ibuki_opening_and_reserves(self):
        import auto_grind as g
        import tactics as t
        from unittest.mock import patch
        im=np.zeros((432,768,3),np.uint8)
        im[333:364,:550]=225
        im[408,94:143,2]=255
        names=('伊吹童子','诸葛孔明','阿尔托莉雅')
        with patch.multiple(g,skill_times={},pending=None,master_plan=None,ibuki_front=False,
                            frontline_names=lambda _:names,identify_third=lambda _:'术呆',
                            tactical_wave=lambda _:1), patch.multiple(
                g.party_ai,own=True,borrowed_role='ibuki_castoria',_ibuki_ready=lambda:True):
            def step(ready):
                return g.ibuki_team(im,[1,1,1],ready,False)
            self.assertEqual(step([])[0][1],45)
            self.assertEqual(step([])[0][1],150)
            for x in (97,532):
                self.assertEqual(step([0])[0][1],x)
                self.assertEqual(g.pending[0],0)
            self.assertEqual(step([0]),[])
            self.assertTrue(g.ibuki_front)
            names=('伊吹童子','诸葛孔明','未知')
            self.assertIsNone(step([]))
            self.assertFalse(g.ibuki_front)
        self.assertIsNone(t.ibuki_step(0,{150},100,team=True))
        self.assertEqual(t.ibuki_step(0,{150},60,team=True)[0],150)
        self.assertEqual(t.ibuki_step(2,{478},100),(478,'水伊吹蓝红强化',2))
        self.assertEqual(t.ibuki_step(1,{288},100),(288,'水伊吹蓝红强化',1))
        self.assertEqual(t.ibuki_step(0,{235,288,426,478},80,team=True)[0],478)

    def test_ibuki_np_order_and_skill_title(self):
        import auto_grind as g
        cards=[('水伊吹',246,113),('石兵八阵',385,113),('术呆',523,113)]
        def order(wave,danger=False):
            return g.reserve_np(cards,wave,True,'ibuki_castoria',danger)
        self.assertEqual(order(1),cards[:1])
        self.assertEqual(order(2),cards[:1])
        self.assertEqual(order(3),cards[1:]+cards[:1])
        self.assertEqual(order(1,True),order(3))
        self.assertEqual(g.reserve_np(cards,1,True,'castoria'),[])
        rows=[('技能使用',376,109),('取消',255,255),('决定',512,255)]
        acts=[('确认技能',510,254)]
        def prompt(title):
            return g.skill_dialog(acts,rows+[(title,375,150)],'技能水伊吹自充',2)
        self.assertEqual(prompt('沙滩启示录 A+'),acts)
        self.assertEqual(prompt('盛夏的女神'),[('取消未发起技能',255,255)])

    def test_single_attacker_near_np_and_guaranteed_chain(self):
        import tactics as t
        values=dict(zip(t.XS,(2.7,1.1,1.4,1.1,1.2)))
        colors=dict(zip(t.XS,'RGBBG'))
        crits=dict(zip(t.XS,(80,20,40,10,50)))
        owners=dict(zip(t.XS,(0,1,0,1,0)))
        best=(77,691,384)
        def plan(borrowed):
            return t.finish_charge(best,values,owners,crits,colors,borrowed)
        self.assertEqual(plan([231,537]),(384,77,537))
        for ambiguous in ([],[231],[231,384],[384]):
            self.assertEqual(plan(ambiguous),best)
        crits.update(dict.fromkeys(best,100))
        self.assertEqual(plan([231,537]),best)

    def test_orion_needs_a_hit_after_buffing(self):
        from tactics import orion_chain
        nps=[('石兵八阵',385,113),('兽冠',246,113),('月女神的纯洁之爱',523,113)]
        colors={384:'B',691:'R'}
        crits={384:80,691:90}
        values={384:1.8,691:2.85}
        def plan(cards,threat=True,choices=nps):
            return orion_chain(choices,cards,colors,crits,values,threat)
        self.assertEqual(plan([384,691]),([nps[0],nps[2]],[691]))
        self.assertEqual(plan([384,691],False),([nps[2]],[384,691]))
        self.assertEqual(plan([384,691],choices=nps[1:]),([nps[2]],[384,691]))
        self.assertFalse(plan([384]))
        self.assertFalse(plan([384,691],choices=nps[:2]))
        crits[691]=20
        self.assertFalse(plan([384,691]))

    def test_orion_charge_and_waver_targets(self):
        import auto_grind as g
        from unittest.mock import patch
        im=np.zeros((432,768,3),np.uint8)
        im[408,286:355,2]=200
        im[408,478:560,2]=200
        times=dict.fromkeys((341,45,288,150,97,426,478,532),g.time.monotonic())
        with patch.multiple(g,master_plan=None,pending=None,skill_times=times,
                            identify_third=lambda _: '超人俄里翁',tactical_wave=lambda _:3,
                            match=lambda *_:1.),patch.multiple(
                                g.party_ai,borrowed_role='crit',quest_key='1000630-1',
                                own=False),patch.object(g.tactics,'pic',return_value=im):
            self.assertEqual(g.combo(im,[1]*3,[0,2],True),[('技能孔明暴击强化',235,349)])
            self.assertEqual(g.pending[0],2)
            self.assertEqual(g.combo(im,[1]*3,[0,2],True),[('展开御主技能',716,185)])
            self.assertEqual(g.master_plan[:2],(596,1))
            self.assertFalse(g.combo(im,[1]*3,[0,1,2],True))

    def test_tristan_confirmed_evade_only(self):
        import auto_grind as g
        from unittest.mock import patch
        from pathlib import Path
        im=np.zeros((432,768,3),np.uint8)
        nps=[('石兵八阵',385,113),('兽冠',246,113),('单体宝具',523,113)]
        hand=[('普通指令卡',x,300) for x in (77,384,691)]
        key='1000630-2'
        with patch.object(Path,'is_file',return_value=True),patch.object(
                g.tactics,'pic',return_value=im),patch.object(g,'match',return_value=.95) as match:
            self.assertIsNone(g.break_evade(im,'1000630-1',nps,hand))
            self.assertIsNone(g.break_evade(im,key,nps[:1],hand))
            self.assertEqual(g.break_evade(im,key,nps,hand),[hand[0],nps[0],nps[2]])
            self.assertEqual(g.break_evade(im,key,nps[2:],hand),[hand[0],nps[2],hand[1]])
            self.assertIsNone(g.break_evade(im,key,nps[2:],hand,'狄俄斯库里'))
            match.return_value=.70
            self.assertIsNone(g.break_evade(im,key,nps,hand))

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
