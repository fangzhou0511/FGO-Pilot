"""Offline regression tests. No game screenshots required or embedded."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

from roster import Roster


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
