import unittest
from pathlib import Path
from routine import validate, schedule_config, steps
from store_ap import StoreAP


class Storage(unittest.TestCase):
    def test_options(self):
        cfg=schedule_config(dict(store_ap=True,store_limit=0,store_reserve=99,daily=True),6)['config']
        self.assertEqual((cfg['store_limit'],cfg['store_reserve']),(0,0))
        self.assertEqual(steps(dict(config=cfg,tasks=[])),['daily','store_ap'])
        for n in (-1,False,4,1.5):
            with self.assertRaises(ValueError):validate(dict(store_ap=True,store_limit=n))

    def start(self,ap=127,limit=0,reserve=0):
        self.s=StoreAP(dict(store_limit=limit,store_reserve=reserve),Path('.'))
        self.base=[('管理室',66,25),('菜单',712,392),(f'行动力{ap}/133',146,405)]
        self.listing=[('行动力回复',384,32),('消耗道具回复行动力',385,49),
                      ('圣晶石',300,88),('关闭',384,370),('兑换青铜树苗',532,363)]
        self.ap=ap
        d=self.s.decide(self.base,None,0)
        if ap<40+reserve:
            self.assertEqual(d.status,'done')
            self.assertEqual(d.outcome,'已跳过')
            return
        self.send(d,0)
        self.send(self.s.decide(self.base+self.listing,None,2),2)

    def send(self,d,t):
        self.assertEqual(d.status,'action')
        self.assertFalse(self.s.prepare(d))
        self.s.sent(d,t)

    def offer(self,n,stock=20):
        return self.base+[('青铜树苗',252,228),('青铜果实',326,59),('青铜果实',252,292),
            ('交换',488,356),('取消',281,357),('1AP40',538,124),('+',546,182),
            (f'{n}个/所持{stock:,}个',540,228),(f'{40*n}行动力/所持{self.ap}行动力',516,254)]

    def test_exhaust(self):
        self.start(39)
        self.start()
        for n in (1,2,3):
            d=self.s.decide(self.offer(n,1300),None,n*2+2)
            self.assertEqual(d.action[1],546 if n<3 else 488)
            self.send(d,n*2+2)
            self.assertFalse(self.s.decide(self.offer(n),None,n*2+3).action)
        result=self.s.decide(self.base[:2]+[('行动力7/133',146,405)],None,11)
        self.assertEqual((result.status,result.outcome),('done','已完成'))

    def test_limits(self):
        for limit,reserve,stock in [(1,0,3),(3,80,3),(0,0,1)]:
            self.start(127,limit,reserve)
            self.assertEqual(self.s.decide(self.offer(1,stock),None,4).action[1],488)
        self.start()
        self.assertEqual(self.s.decide(self.offer(1,0),None,4).action[1],281)
        self.assertFalse(self.s.decide(self.offer(1)+[('圣晶石',300,88)],None,4).action)
        self.assertFalse(self.s.decide(self.offer(1)[:-1],None,4).action)
