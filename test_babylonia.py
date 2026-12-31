"""Offline support-row replay for Babylonia. Does not require any local account."""
from contextlib import ExitStack
import json
import unittest
from unittest.mock import patch

import party_ai as p


class ShuffledTeam(unittest.TestCase):
    def test_evade_holds_only_the_verified_guest_for_one_turn(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        rng=np.random.default_rng(13)
        icon=rng.integers(0,256,(12,13,3),dtype=np.uint8)
        ref=im.copy()
        ref[63:75,319:332]=icon
        im[51:60,544:552]=rng.integers(0,256,(9,8,1),dtype=np.uint8)
        im[23:30,349:441]=(40,5,192)
        im[23:30,47:139]=(40,5,192)
        im[1:18,310:328]=(236,126,24)
        im[63:75,319:332]=icon
        cards=[('兽冠',385,113),('就绪宝具',523,113)]
        name='Phantasmoon'
        with patch.multiple(p,preferences={},fixed_party=False,quest_key='1000720-5',
                            borrowed_name=name,borrowed_class='pretender',borrowed_role='single',own=False), \
             patch.object(g,'ocr',create=True),patch.object(g.Path,'is_file',return_value=True), \
             patch.object(g.tactics,'pic',return_value=ref),patch.object(g.time,'monotonic',return_value=4), \
             patch.multiple(g,skill_times={},charged={1,2},guest_badge=lambda a,i:i==2,
                            wave_pair=lambda a:(1,1),frontline_names=lambda a:('孔明','兽','等级112'+name)):
            self.assertEqual(g.evade_target(im),300)
            self.assertEqual(g.hold_evaded_np(im,cards),cards)
            g.note_evade(im,1)
            for cut in [(63,75,319,332),(1,18,310,328),(51,60,544,552)]:
                a=im.copy()
                y,b,x,r=cut
                a[y:b,x:r]=0
                self.assertEqual(g.hold_evaded_np(a,cards),cards)
            for key,value in (('borrowed_name','莉莉丝'),('fixed_party',True),
                              ('quest_key','other'),('preferences',{'mode':'farm'})):
                with patch.object(p,key,value):
                    self.assertEqual(g.hold_evaded_np(im,cards),cards)
            with patch.object(g.time,'monotonic',return_value=10):
                self.assertEqual(g.hold_evaded_np(im,cards),cards)
            a=im.copy()
            a[43:50,96:149]=(40,30,244)
            self.assertEqual(g.hold_evaded_np(a,cards),cards)
            a=im.copy()
            a[1:18,10:28]=(236,126,24)
            self.assertEqual(g.hold_evaded_np(a,cards),cards)
            self.assertEqual(g.hold_evaded_np(im,cards),cards[:1])
            g.note_evade(im,3)
            self.assertEqual(g.hold_evaded_np(im,cards),cards)
            self.assertIsNone(g.evade_candidate(im,g.borrowed_skills.LILITH))

    def test_evade_icon_uses_gold_strokes_on_red_background(self):
        import auto_grind as g
        import numpy as np
        rng=np.random.default_rng(29)
        icon=np.zeros((12,13,3),np.uint8)
        mask=rng.random((12,13))<.18
        icon[mask]=rng.integers((0,96,196),(75,192,245),(mask.sum(),3))
        strip=np.full((19,110,3),(64,35,171),np.uint8)
        strip[3:15,5:18][mask]=icon[mask]+3
        self.assertLess(g.match(strip,icon),.90)
        self.assertTrue(g.gold_evade(strip,icon))
        wrong=strip.copy()
        wrong[3:15,5:18][mask]=(22,220,218)
        self.assertFalse(g.gold_evade(wrong,icon))
        self.assertFalse(g.gold_evade(np.roll(strip,3,axis=0),icon))

    def test_evade_rechecks_ozymandias_and_ibuki_before_np(self):
        import auto_grind as g
        import numpy as np
        im=np.zeros((432,768,3),np.uint8)
        im[51:60,544:548]=255
        single=('就绪宝具',523,113)
        strip=('就绪宝具',246,113)
        control=('石兵八阵',385,113)
        names=['等级90伊吹童子','等级90诸葛孔明','等级120坂田金时']
        with patch.multiple(p,preferences={},fixed_party=False,quest_key='q',own=False,
                            borrowed_name='坂田金时',borrowed_class='berserker',borrowed_role='single',
                            ibuki_single_guest=lambda:True), patch.object(g,'ocr',create=True), \
             patch.object(g.time,'monotonic',return_value=4), \
             patch.multiple(g,skill_times={},charged={0,2},guest_badge=lambda a,i:i==2,
                            wave_pair=lambda a:(3,3),evade_target=lambda a:300,frontline_names=lambda a:names):
            g.note_evade(im,1)
            self.assertEqual(g.hold_evaded_np(im,[single,strip,control]),[control,strip,single])
            self.assertEqual(g.hold_evaded_np(im,[single]),[])
            g.skill_times.clear()
            g.note_evade(im,1)
            names[0]='等级90太空埃列什基伽勒'
            self.assertEqual(g.hold_evaded_np(im,[strip,single]),[strip])
            p.borrowed_name,p.borrowed_class=g.borrowed_skills.OZYMANDIAS
            names[2]='等级90奥斯曼狄斯'
            g.skill_times.clear()
            g.note_evade(im,1)
            self.assertEqual(g.hold_evaded_np(im,[single]),[])
            self.assertEqual(g.hold_evaded_np(im,[single]),[single])

    def test_only_three_shuffles_and_verified_waver_skills(self):
        import auto_grind as g
        for key,(cls,hp) in p.SHUFFLE_DUELS.items():
            row=dict(war=107,waves=1,end=[['怪物',cls,hp]])
            with patch.multiple(p,preferences={},fixed_party=False,mode='single',enemy=cls,
                                quest_key=key,BOSSES={key:row},borrowed_role='single',own=False):
                self.assertTrue(p.shuffled_guest())
                row['end'].append(['第二个敌人',cls,hp])
                self.assertFalse(p.shuffled_guest())
        modal=[('技能使用',376,109),('取消',255,254),('决定',510,254),('充能时间6',550,150)]
        ask=[('确认技能',510,254)]
        for skill in ('军师的指挥','军师的忠言'):
            label='技能换位'+skill
            self.assertEqual(g.skill_dialog(ask,modal+[(skill+' A+ 等级10',300,151)],label,2),ask)
            self.assertEqual(g.skill_dialog(ask,modal+[('怪力 A+ 等级10',300,151)],label,2),
                             [('取消未发起技能',255,254)])

    def test_relocate_the_real_guest_and_waver_before_charging(self):
        import auto_grind as g
        import numpy as np
        key='1000720-4'
        units={key:dict(war=107,waves=1,end=[['怪物','saber',576919]])}
        rng=np.random.default_rng(20)
        ref=rng.integers(0,256,(432,768,3),dtype=np.uint8)
        with patch.multiple(p,preferences={},fixed_party=False,mode='single',enemy='saber',
                            quest_key=key,BOSSES=units,borrowed_name='坂田金时',borrowed_class='berserker',
                            borrowed_role='single',own=False,borrowed_levels=(10,10,10)), \
             patch.object(g,'ocr',create=True) as engine,patch.object(g.Path,'is_file',return_value=True), \
             patch.object(g.tactics,'pic',return_value=ref), \
             patch.multiple(g,front=ref,skill_times={},master_plan=None,pending=None,
                            wave_pair=lambda _:(1,1),tactical_wave=lambda _:3,bright_button=lambda *_:True):
            for guest,waver in ((0,2),(1,0),(2,0),(1,2),(0,1)):
                a=np.zeros_like(ref)
                names=['未知']*3
                names[guest]='等级120坂田金时'
                names[waver]='等级90诸葛孔明'
                left=113+guest*192
                a[235:249,left:left+57]=ref[235:249,497:554]
                x=(92,281,478)[waver]
                a[253:290,x-23:x+23]=ref[253:290,258:304]
                buttons=((45,97,150),(235,288,341),(426,478,532))
                for u,src in zip(buttons[waver],buttons[1]):
                    a[332:364,u-16:u+16]=ref[332:364,src-16:src+16]
                engine.text_rec.return_value=([('狂战士',.99),('等级120坂田金时',.99)],None)
                def step(pct):
                    with patch.object(g,'frontline_names',return_value=names), \
                         patch.object(g,'charge_estimates',return_value={guest:pct}):
                        return g.shuffled_step(a,[1,1,1],[guest] if pct>=100 else [],False)
                g.skill_times.clear()
                g.pending=None
                self.assertEqual(step(0)[0][1],buttons[waver][2])
                self.assertEqual(step(10)[0][1],buttons[waver][1])
                self.assertEqual(step(20),[('技能孔明支援金时',buttons[waver][0],349)])
                self.assertEqual(g.pending[0],guest)
                self.assertEqual(step(50),[('技能助战·动物会话',buttons[guest][1],349)])
                self.assertEqual(step(100),[('技能助战·天性的肉体',buttons[guest][2],349)])
                self.assertEqual(step(100),[('技能助战·怪力',buttons[guest][0],349)])
                self.assertFalse(step(100))
                g.skill_times.clear()
                g.master_plan=None
                with patch.object(p,'borrowed_levels',(10,6,10)):
                    self.assertTrue(step(0))
                    self.assertTrue(step(10))
                    self.assertEqual(step(20),[('展开御主技能',716,185)])
                    self.assertEqual(g.master_plan[:2],(596,guest))
                g.skill_times.clear()
                for changed in (dict(quest_key='1000720-3'),dict(fixed_party=True),dict(own=True),
                                dict(preferences={'mode':'farm'}),dict(BOSSES={}),dict(enemy='rider')):
                    with patch.multiple(p,**changed):
                        self.assertFalse(step(20))
                names[waver]='等级90未知'
                self.assertFalse(step(20))
                a[235:249,left:left+57]=0
                self.assertFalse(step(100))


class SerpentHand(unittest.TestCase):
    def test_substitute_saber_must_not_displace_kama_chain(self):
        import auto_grind as g
        import tactics as t
        owners=dict(zip(t.XS,(1,2,1,2,1)))
        skills=[('誓约胜利之剑',385,113)]
        with patch.object(t,'faces',return_value=owners),patch.object(t,'np_cards',return_value=[231,537]):
            for key in p.SERPENT_DUELS:
                actions,blocked=g.serpent_hand(None,key,skills,set())
                self.assertEqual((actions,blocked),([],{231,537}))
                values=dict.fromkeys(t.XS,1.)
                values.update({231:10.,537:10.})
                _,cards=t.restricted_hand(actions,values,owners,dict.fromkeys(t.XS,0),
                                          dict.fromkeys(t.XS,'R'),{},blocked,{})
                self.assertEqual(set(cards),{77,384,691})
            self.assertEqual(g.serpent_hand(None,'1000712-3',skills,set()),(skills,set()))
            utility=[('石兵八阵',246,113),('就绪宝具',523,113)]
            self.assertEqual(g.serpent_hand(None,'1000712-4',skills+utility,{77}),(utility,{77,231,537}))
            self.assertEqual(g.serpent_hand(None,'1000712-4',utility,{77}),(utility,{77}))


UNITS=[
    ('谜之代行者C.I.E.L','第七圣典：断罪死','moonCancer','single'),
    ('BB','C.C.C.','moonCancer','single'),('BB','C.C.C.','moonCancer','aoe'),
    ('赫拉克勒斯','射杀百头','berserker','single'),
    ('坂田金时','黄金冲击','berserker','single'),
    ('摩根','业已无法抵达的理想乡','berserker','aoe'),
    ('迦摩','持爱却枯，无恋也','assassin','single'),
    ('迦摩','另一宝具','avenger','aoe'),
    ('雾都弃子','解体圣母','assassin','single'),
    ('两仪式','唯识·直死之魔眼','assassin','single'),
    ('山中老人','死告天使','assassin','single'),
    ('光之高扬斯卡娅','灵裳重光','assassin','aoe'),
    ('奥伯龙','于彼方点缀的梦之童话','pretender','aoe'),
    ('阿尔托莉雅·卡斯特','环抱着你的希望之星','caster','support'),
    ('阿尔托莉雅·卡斯特','承继宿愿希望之剑','berserker','single'),
    ('未知杀阶','新宝具','assassin','single'),
    ('中立输出','单体攻击','saber','single'),
    ('逆克制输出','单体攻击二','ruler','single'),
    ('斯卡哈','贯穿死翔之枪','lancer','single'),
    ('斯卡哈','蹴穿死翔之枪','assassin','aoe'),
    ('恩奇都','世人啊，冀以锁系神明','lancer','single'),
    ('其他枪兵','另一支长枪','lancer','single'),
]


def row(i,lv=90,y=130):
    name,np,_,_=UNITS[i]
    return [(f'{lv}/{lv}',80,y),(f'从者{name}宝具{np}等级2',245,y+47)]


class Babylonia(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.multiple(p,preferences={},own=False,borrowed_name='',
                            borrowed_role='',borrowed_class='',tries=0,mode='single',
                            quest_key='1000709-3',enemy='avenger',
                            units=[(p.norm(n),p.norm(t),c,r) for n,t,c,r in UNITS]))
        self.switch=stack.enter_context(patch.object(p,'_can_switch',return_value=True))
        self.portraits=stack.enter_context(patch.object(p,'_portraits',return_value=(1,2)))

    def test_extra_tab_and_bounded_route(self):
        for recommended,x in ((False,380),(True,382)):
            with patch.object(p,'recommended_tab',return_value=recommended):
                self.assertEqual(p.tab_x(None,'moonCancer'),x)
        attempts=[p.choose([('客将从者',222,160)],None) for _ in range(13)]
        self.assertEqual(attempts[0],[('筛选克制职阶',380,77)])
        self.assertEqual(attempts[4],[('筛选狂阶',338,77)])
        self.assertEqual(attempts[8],[('查找术呆',257,77)])
        self.assertEqual(attempts[10],[('筛选克制职阶',55,77)])
        self.assertFalse(attempts[-1])

    def test_avenger_direct_and_fallback(self):
        for key in p.AVENGER_DUELS:
            p.quest_key=key
            self.assertEqual(p.choose(row(0)+row(3,100,250),None),[('高等级助战',335,160)])
            self.assertEqual(p.borrowed_class,'moonCancer')
            self.assertEqual(p.choose(row(3),None)[0][0],'高等级助战')
            self.assertEqual(p.choose(row(3,80),None)[0][0],'筛选克制职阶')
            p.tries=5
            self.assertEqual(p.choose(row(3,80),None)[0][0],'高等级助战')
            for i in (1,5,11,12,17):
                p.tries=10
                self.assertNotEqual(p.choose(row(i),None)[0][0],'高等级助战')
            p.tries=11
            self.assertEqual(p.choose(row(16),None)[0][0],'高等级助战')
            self.assertFalse(p.own)

    @patch.dict(p.BOSSES,{key:{'end':[['目标','beastII',1]]} for key in p.TIAMAT_DUELS})
    def test_tiamat_divine_not_class_counter(self):
        p.enemy='beastII'
        for key in p.TIAMAT_DUELS:
            p.quest_key=key
            p.tries=0
            self.assertEqual(p.choose(row(4,120),None),[('筛选对神性枪兵',177,77)])
            self.assertEqual(p.choose(row(20)+row(18,y=250),None),[('高等级助战',335,280)])
            self.assertEqual(p.borrowed_name,'斯卡哈')
            self.assertEqual(p.choose(row(20),None)[0][0],'高等级助战')
            self.assertEqual(p.borrowed_name,'恩奇都')
            for other in (row(19),row(21),row(13),[('90/90',80,130),('从者斯卡哈',240,177)]):
                p.tries=1
                self.assertEqual(p.choose(other,None)[0][0],'翻页找输出')
            p.tries=4
            self.assertEqual(p.choose(row(19),None),[('筛选狂阶',338,77)])
            self.assertEqual(p.choose(row(4,120),None)[0][0],'高等级助战')
            self.assertFalse(p.own)
            p.tries=9
            self.assertEqual(p.choose(row(13),None)[0][0],'高等级助战')
            self.assertTrue(p.own)
            p.preferences={'support':'single'}
            self.assertEqual(p.choose(row(4),None)[0][0],'高等级助战')
            p.preferences={}
            with patch.dict(p.BOSSES,{key:{'end':[['A','lancer',1]]}}):
                self.assertEqual(p.choose([],None),[('筛选狂阶',338,77)])

    @patch.dict(p.BOSSES,{'1000718-5':{'end':[['甲','lancer',1],['乙','lancer',1],['丙','beastII',2]]},
                          '1000721-4':{'end':[[str(n),'beastII',1] for n in range(11)]}})
    def test_beast_group_checks_full_composition(self):
        p.enemy='beastII'
        p.mode='aoe'
        with patch.object(p,'_ibuki_ready',return_value=True):
            for key in ('1000718-5','1000721-4'):
                p.quest_key=key
                self.assertEqual(p.choose(row(5),None),[('查找术呆',257,77)])
                self.assertEqual(p.choose(row(13),None)[0][0],'高等级助战')
                self.assertTrue(p.own and p.borrowed_role=='ibuki_castoria')
                with patch.dict(p.BOSSES,{key:{'end':[['A','beastII',1]]*2}}):
                    self.assertFalse(p._ibuki_group(key))
            for key in p.TIAMAT_DUELS:
                self.assertFalse(p._ibuki_group(key))
            with patch.dict(p.BOSSES,{'other':p.BOSSES['1000721-4']}):
                self.assertFalse(p._ibuki_group('other'))

    def test_serpent_strict_class_identity_and_alignment(self):
        p.enemy='rider'
        for key in p.SERPENT_DUELS:
            p.quest_key=key
            for i in (6,8,3,10):
                p.tries=0
                self.assertEqual(p.choose(row(i),None)[0][0],'高等级助战',UNITS[i])
                self.assertEqual(p.borrowed_role,'single')
            for i in (4,7,9,11,12,14,15,16):
                p.tries=10
                self.assertNotEqual(p.choose(row(i),None)[0][0],'高等级助战',UNITS[i])
            p.tries=0
            self.assertEqual(p.choose(row(9,120),None),[('筛选克制职阶',298,77)])
            p.tries=10
            wrong=[('100/100',80,130),('从者雾都弃子宝具错误技能',245,177)]
            self.assertNotEqual(p.choose(wrong,None)[0][0],'高等级助战')

    def test_castoria_needs_the_verified_vlad_preset(self):
        for key in ('1000711-2','1000715-5'):
            p.quest_key=key
            for can,refs in ((False,(1,2)),(True,()),(True,(1,)),(True,(1,2))):
                self.switch.return_value=can
                self.portraits.return_value=refs
                p.tries=9
                selected=p.choose(row(13),None)[0][0]=='高等级助战'
                self.assertEqual(selected,can and len(refs)==2)
                if selected:self.assertTrue(p.own and p.borrowed_role=='castoria')

    def test_lost_vlad_preset_blocks_start(self):
        p.tries=9
        self.assertEqual(p.choose(row(13),None)[0][0],'高等级助战')
        self.switch.return_value=False
        with patch.object(p,'saved_party') as fallback:
            self.assertEqual(p.formation(None),[])
        fallback.assert_not_called()

    def test_manual_choice_and_ninth_section_reinforcements(self):
        p.preferences={'support':'aoe'}
        self.assertEqual(p.choose(row(5),None)[0][0],'高等级助战')
        p.preferences={}
        p.quest_key='1000709-2'
        p.mode='aoe'
        with patch.object(p,'_ibuki_ready',return_value=True), \
             patch.dict(p.BOSSES,{p.quest_key:{'end':[['A','avenger',6000000],['B','lancer',37000]]}}):
            self.assertEqual(p.choose(row(5),None),[('查找术呆',257,77)])
            self.assertEqual(p.choose(row(13),None)[0][0],'高等级助战')
            self.assertTrue(p.own and p.borrowed_role=='ibuki_castoria')

    @unittest.skipUnless((p.ROOT/'cn_units.json').is_file(),'optional local Atlas CN export')
    def test_serpent_whitelist_against_local_cn_export(self):
        data=json.loads((p.ROOT/'cn_units.json').read_text('utf-8-sig'))
        for cls,names in p.SERPENT_DPS.items():
            for name in names:
                records=[u for u in data if u['className']==cls and p.norm(u['name'])==name]
                self.assertTrue(records,name)
                for u in records:
                    traits={t['name'] for t in u['traits']}
                    self.assertNotIn('alignmentGood',traits,name)
                    self.assertTrue(traits & {'alignmentEvil','alignmentBalanced','alignmentMadness'},name)
                    self.assertTrue(any('attackEnemyOne' in np['effectFlags'] for np in u['noblePhantasms']),name)


if __name__=='__main__':
    unittest.main()
