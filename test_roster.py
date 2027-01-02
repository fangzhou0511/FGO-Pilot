"""Offline regression tests. No game screenshots required or embedded."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

from roster import Roster
from farm import Farm


class DefeatGuide(unittest.TestCase):
    def test_adapt_to_inventory(self):
        with tempfile.TemporaryDirectory() as root:
            roster=Roster(Path(root))
            roster.add('r','坂田金时','single','rider',80,80,12)
            roster.add('v','弗拉德三世','single','berserker',90,90,16)
            roster.add('w','诸葛孔明','support','caster',90,90,16)
            status=dict(key='3000607-2',activity='战败',mode='single',enemy='caster')
            cfg=dict(mode='story',enemy='',target='aoe')
            result=roster.suggest(cfg,status)
            self.assertEqual(result['team'][0]['id'],'r')
            self.assertIn('凯妮斯',result['reason'])
            self.assertIn('未核实',result['reason'])
            roster.profile('r',skills=[1,6,1])
            self.assertIn('补40%',roster.suggest(cfg,status)['reason'])
            other=roster.suggest(dict(cfg,deny=['r']),status)
            self.assertNotIn('骑金时',other['reason'])
            self.assertEqual(other['team'][0]['id'],'v')
            self.assertFalse(roster.suggest(cfg,dict(status,party='剧情固定队'))['team'])
            self.assertNotIn('凯妮斯',roster.suggest(dict(cfg,mode='farm'),status)['reason'])
            generic=roster.suggest(cfg,dict(status,key='3000609-1',quest='第9节 · 1/3'))
            self.assertIn('fgo.wiki',generic['reason'])
            self.assertNotIn('凯妮斯',generic['reason'])


class FarmTransitions(unittest.TestCase):
    def test_strength_picker(self):
        from farm import strength_options, locate
        rows=[('强化任务',690,21)]
        for y,name,ap in [(89,'甲',21),(202,'乙',23),(315,'丙',18)]:
            rows.extend([('强化关卡 '+name,509,y),('任务进行度',579,y+28),(f'AP {ap}',488,y+46)])
        self.assertEqual(strength_options(rows),[('强化关卡甲',21),('强化关卡乙',23),('强化关卡丙',18)])
        self.assertEqual(locate(rows,'强化关卡乙'),(509,214))
        for bad in (rows[1:],rows+[('是否',400,200)],rows+[('强化关卡甲',510,90)],rows+[('AP10',500,132)]):
            self.assertIsNone(locate(bad,'强化关卡甲'))
        self.assertIsNone(locate(rows,'甲'))

    cfg=dict(mode='farm',quest='练习场',runs=2)
    listing=[('练习场',510,101),('AP20',430,145)]
    team=[('队伍确认',690,21),('开始任务',700,403),('总消耗',560,393),('攻略提示',369,403)]
    start=[('开始任务',700,403)]

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.farm=Farm(self.cfg,self.folder)
        self.farm.mark(self.listing)
        self.farm.sent('指定关卡')

    @staticmethod
    def im(number=1):
        import numpy as np
        image=np.zeros((432,768,3),np.uint8)
        x=279+15*(number-1)
        image[26:34,x-4:x+5]=[0,195,216]
        return image

    def begin(self,im=None):
        acts,reason=self.farm.observe(self.team,self.start,0,im)
        self.assertEqual((acts,reason),(self.start,''))
        self.assertTrue(self.farm.allow('开始任务'))
        self.farm.sent('开始任务',1)
        self.assertFalse(self.farm.allow('开始任务'))
        self.assertTrue(self.farm.awaiting_start)

    @unittest.skipUnless(importlib.util.find_spec('numpy'),'synthetic formation requires numpy')
    def test_dropped_tap_retries_once_only_on_same_stable_party(self):
        im=self.im(15)
        self.begin(im)
        f=self.farm
        self.assertEqual(f.observe(self.team,self.start,3,im),([],''))
        self.assertEqual(f.observe(self.team,self.start,4,im),([],''))
        self.assertEqual(f.observe(self.team,self.start,6,im),(self.start,''))
        self.assertTrue(f.allow('开始任务'))
        # A stale frame invalidated the proposed retry. No send means no debit.
        self.assertEqual(f.observe([],[],7,im),([],''))
        self.assertFalse(f.allow('开始任务'))
        self.assertEqual(f.observe(self.team,self.start,8,im),([],''))
        self.assertEqual(f.observe(self.team,self.start,10,im),(self.start,''))
        f.sent('开始任务',10)
        self.assertFalse(f.allow('开始任务'))
        resumed=Farm(self.cfg,self.folder)
        self.assertEqual(resumed.observe(self.team,self.start,100,im),([],''))
        acts,reason=resumed.observe(self.team,self.start,106,im)
        self.assertFalse(acts)
        self.assertIn('重试',reason)
        self.assertEqual(resumed.job['done'],0)

    @unittest.skipUnless(importlib.util.find_spec('numpy'),'synthetic formation requires numpy')
    def test_no_retry_after_transition_or_party_change(self):
        im=self.im()
        self.begin(im)
        for img in (self.im(2),im+self.im(2),None):
            acts,reason=self.farm.observe(self.team,self.start,5,img)
            self.assertFalse(acts)
            self.assertTrue(reason)
        self.assertEqual(self.farm.observe([('加载中',580,410)],[],8),([],''))
        resumed=Farm(self.cfg,self.folder)
        acts,reason=resumed.observe(self.team,self.start,100,im)
        self.assertFalse(acts)
        self.assertTrue(reason)

    def test_unsafe_overlay_wins_over_battle_or_start(self):
        for msg in ('是否付费','购买','消耗1个','使用圣品石','支付','使用令咒','续关','充值','切换账号'):
            overlay=[(msg,384,200)]
            self.assertFalse(self.farm.observe(self.team+overlay,self.start,0)[0])
            self.assertFalse(self.farm.choose(self.listing+overlay))
        self.begin()
        for msg in ('充值','付费','清除缓存','该支援角色不存在。','是否使用圣晶石'):
            acts,reason=self.farm.observe([('战斗场次',490,14),(msg,380,205)],self.start,3)
            self.assertFalse(acts)
            self.assertTrue(reason)
            self.assertTrue(self.farm.awaiting_start)
        self.assertTrue(self.farm.observe([],[],47)[1])

    def test_real_successor_and_legacy_settlement(self):
        self.begin()
        skip=[('剧情跳过',710,24)]
        self.assertEqual(self.farm.observe([('跳过',710,24)],skip,3),(skip,''))
        attack=[('攻击',680,360)]
        self.assertEqual(self.farm.observe([('战斗场次',492,14)],attack,9),(attack,''))
        self.assertEqual(self.farm.job['phase'],'battle')
        # Existing battle jobs need no migration. On the second run the first
        # observed page after restarting is the result, with no battle frame.
        for i in (1,2):
            resumed=Farm(self.cfg,self.folder)
            self.assertFalse(resumed.allow('开始任务'))
            resumed.sent('下一步')
            resumed.sent('下一步')
            self.assertEqual(resumed.job['done'],i)
            if i==1:
                resumed.sent('指定关卡')
                resumed.sent('开始任务')
                resumed=Farm(self.cfg,self.folder)
                self.assertFalse(resumed.allow('下一步'))
                resumed.sent('下一步')
                self.assertEqual(resumed.job['done'],1)
                results=[('获得的战利品',110,32),('显示切换',678,34)]
                advance=[('下一步',665,383)]
                self.assertEqual(resumed.observe(results,advance,51),(advance,''))
                self.assertTrue(resumed.allow('下一步'))
        self.assertTrue(resumed.reason())

    def test_support_reselection_is_bounded(self):
        for i in range(3):
            self.begin()
            if i==0:
                self.farm.sent('退出失效助战')
            else:
                self.farm.observe([('助战选择',680,21)],[],3)
            self.farm=Farm(self.cfg,self.folder)
            self.assertEqual(self.farm.job['done'],0)
            self.assertEqual(self.farm.allow('开始任务'),i<2)
        self.assertIn('助战',self.farm.reason())


class Planning(unittest.TestCase):
    def setUp(self):
        self.r = Roster()
        self.r.add('a', 'A', 'single', 'archer', 70, 80, 12, locked=True)
        self.r.add('b', 'B', 'aoe', 'berserker', 80, 90, 16, locked=False)
        self.r.add('c', 'C', 'support', 'caster', 65, 80, 12)
        self.r.add('d', 'D', 'single', 'lancer', 75, 80, 12)
        self.r.profile('a', card='arts', skills=[6,3,0], np_skills=[1])
        self.r.profile('c', boost='arts', charge=50)

    def test_party(self):
        lineup = self.r.recommend('saber','single',24,slots=2)
        self.assertEqual([item['id'] for item in lineup['team']],['a','c'])
        self.assertEqual(lineup['cost'],24)
        self.assertEqual(self.r.recommend(mode='aoe')['team'][0]['id'],'b')
        self.assertEqual(self.r.recommend('saber', budget=11)['team'],[])
        self.assertEqual(self.r.recommend(policy={'allow':['c']})['team'],[])
        self.assertEqual(self.r.recommend(policy={'allow':['a'],'deny':['a']})['team'],[])
        self.assertEqual([x['id'] for x in self.r.recommend(policy={'locked':False})['team']],['b'])
        self.r.add('a2', 'A', 'single', 'archer', 75, 80, 12)
        self.assertEqual(len(self.r.recommend(policy={'allow':['a','a2']})['team']),1)

    def test_training(self):
        selected = self.r.training({'skill_cap':9,'np_cap':12,'allow':['a']})
        self.assertEqual(selected[0]['action'],'skills')
        self.assertEqual([s['target'] for s in selected[0]['upgrades']],[10,6])
        self.assertEqual(self.r.training({'allow':['b']}),[])
        self.assertEqual(self.r.training({'allow':['b'],'finish':['b'],'level_cap':86})[0]['target_level'],86)
        self.r.add('e', 'E', 'aoe', 'rider', 50, 50, 12)
        advance = self.r.training({'allow':['e']})[0]
        self.assertEqual((advance['action'],advance['goal_level']), ('ascend',70))
        self.assertEqual(self.r.training({'allow':['e'],'deny':['e']}),[])
        with self.assertRaises(ValueError):
            self.r.profile('a',np_skills=[0])

    def test_local_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = Roster(tmp, catalog={'A':dict(class_name='caster',role='support')})
            a.add('item','A','','',60,80,12)
            self.assertEqual(Roster(tmp).entries()[0]['role'],'support')
            with self.assertRaises(ValueError):
                a.add('../bad','A','','',60,80,12)
            self.assertEqual(len(a.entries()),1)


@unittest.skipUnless(importlib.util.find_spec('cv2') and importlib.util.find_spec('numpy'),
                     'OpenCV required for screenshot replay')
class Images(unittest.TestCase):
    def setUp(self):
        import numpy as np
        self.np = np
        self.im = np.zeros((432,768,3),np.uint8)
        self.rng = np.random.default_rng(566)
        self.rows = [('从者选择',690,24),('总消耗值',71,78),
                     ('等级52/60',122,134),('7',137,191),('等级90/90',228,134)]
        self.im[145:184,73:139] = self.rng.integers(0,255,(39,66,3),dtype=np.uint8)
        self.im[145:184,185:251] = self.rng.integers(0,255,(39,66,3),dtype=np.uint8)

    def test_display_art_does_not_replace_recognition(self):
        import cv2 as cv
        with tempfile.TemporaryDirectory() as tmp:
            r = Roster(tmp)
            first = r.scan(self.rows,self.im)[0]
            entry = r.entries()[0]
            self.assertIn('art',entry)
            def read(key):
                return cv.imdecode(self.np.frombuffer((Path(tmp)/entry[key]).read_bytes(), self.np.uint8),1)
            self.np.testing.assert_array_equal(read('portrait'),self.im[145:184,73:139])
            self.assertEqual(read('art').shape,(44,88,3))
            r._save_art(first['id'],self.im.repeat(2,0).repeat(2,1),106,134)
            self.assertEqual(read('art').shape,(88,176,3))
            self.assertEqual(Roster(tmp).scan(self.rows,self.im)[0]['id'],first['id'])
            self.assertEqual(read('art').shape,(88,176,3))

    def test_pagination_and_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Roster(tmp)
            a = r.scan(self.rows,self.im)
            self.assertEqual(len(a),2)
            first = a[0]['id']
            self.assertTrue((Path(tmp)/a[0]['portrait']).is_file())
            r.rename(first,'A','single','archer')
            fresh = Roster(tmp)
            self.assertEqual(fresh.select(self.rows,self.im,first),[('选择从者',106,166)])
            self.assertEqual(fresh.select(self.rows,self.im,first,{'deny':[first]}),[])
            self.assertEqual(fresh.select(self.rows,self.im,first,{'locked':False}),[])
            self.assertEqual(fresh.select(self.rows+[('卸除',106,210)],self.im,first),[])
            shifted = self.im.copy()
            shifted[145:184,185:251] = self.im[145:184,73:139]
            self.assertEqual(fresh.select(self.rows,shifted,first),[])
            moved = self.im.copy()
            moved[:,73:139], moved[:,185:251] = self.im[:,185:251], self.im[:,73:139]
            shuffled = self.rows[:2] + [('等级90/90',122,134),('等级52/60',228,134)]
            self.assertEqual(fresh.select(shuffled,moved,first),[('选择从者',218,166)])
            fresh.scan(shuffled,moved)
            self.assertEqual(len(fresh.entries()),2)
            self.assertEqual(len(fresh.pages),2)
            self.assertEqual(fresh.select(self.rows+[('是否',321,218)],self.im,first),[])
            self.assertEqual(fresh.select(self.rows,self.im,first,source='inventory'),[])

    def test_training_layout(self):
        r = Roster()
        target = r.scan(self.rows,self.im)[0]['id']
        r.rename(target,'A','single','archer')
        training = self.np.zeros_like(self.im)
        training[141:180,173:239] = self.im[145:184,73:139]
        rows = [('从者强化',692,21),('请选择想要强化的从者',183,27),
                ('等圾52/60',223,130),('编队',207,217)]
        self.assertEqual(r.select(rows,training,target,source='training'),[('选择从者',206,162)])
        self.assertEqual(r.select(rows[1:],training,target,source='training'),[])
        self.assertEqual(r.select(rows+[('卸除',206,209)],training,target,source='training'),[])
        self.assertEqual(r.select(rows,training,target,{'level_cap':52},'training'),[])
        self.assertEqual(r.select(rows,training,target,source='selection'),[])
        self.assertEqual(len(r.entries()),2)


if __name__ == '__main__':
    unittest.main()

class BondPlanTests(unittest.TestCase):
    def test_budget_priority_and_credit(self):
        import bond,settings,json
        from session_state import save
        roster=Roster()
        for i,cost in enumerate([16,16,12,7,4,4,4,4]):
            roster.add(str(i),'成员'+str(min(i,6)),'aoe','saber',30,50,cost)
        cfg=settings.validate(dict(mode='farm',quest='练习',runs=3,auto_party=False,
            team=['0','1'],deny=['5'],bond_rate=600,bond_budget=48,
            bond_goals={str(i):dict(left=i*300,base=0,priority=3 if i==2 else 1)
                        for i in range(2,8)}))
        plan=bond.plan(roster,cfg,{})
        self.assertEqual(plan['team'],['0','1','3','4','6'])
        self.assertEqual(plan['runs'],2)
        self.assertEqual(plan['cost'],47)
        cfg['bond_budget']=60
        plan=bond.plan(roster,cfg,{})
        self.assertEqual(plan['team'],['0','1','2','3','4'])
        cfg['team']=plan['team']
        with tempfile.TemporaryDirectory() as path:
            root=Path(path)
            save(root/'formation.json',dict(party=1,ids=cfg['team']))
            totals=root/'bond_totals.json'
            bond.credit(root,cfg,2)
            self.assertFalse(totals.exists())
            farm=Farm(cfg,root)
            farm.job=dict(done=0,phase='battle',bond_party=1)
            farm.sent('下一步')
            farm.sent('下一步')
            points=json.loads(totals.read_text('utf8'))
            self.assertEqual(points,{'2':600,'3':600,'4':600})
            self.assertNotIn('2',bond.plan(roster,cfg,points)['team'])
            cfg['bond_goals']['2']['base']=600
            self.assertIn('2',bond.plan(roster,cfg,points)['team'])
        for bad in [dict(bond_rate=0),dict(bond_goals={'x':{}}),dict(bond_budget=True)]:
            with self.assertRaises(ValueError):settings.validate(bad)
