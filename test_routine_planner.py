"""Offline tests. No device, account, generated data or external service required."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import routine_planner as p


def farm(resource, **kw):
    return p.plan(dict(kind='resource', resource=resource, **kw))


def week(lines, **kw):
    return p.plan(dict(kind='weekly', weekly=lines, **kw))


class PlannerTest(unittest.TestCase):
    def only(self, result):
        self.assertTrue(result['ok'], result['reason'])
        self.assertEqual(len(result['tasks']), 1)
        return result['tasks'][0]

    def blocked(self, result):
        self.assertFalse(result['ok'], result)
        self.assertTrue(result['reason'])
        self.assertEqual(result['tasks'], [])

    def test_builtins_without_cache(self):
        with patch.object(p, 'DATA', Path('__no_cache__') / 'no.json'):
            self.assertTrue(p.catalog()['limited'])
            self.assertEqual(self.only(farm('丸子'))['category'], '种火集结')
            self.assertEqual(self.only(farm('龙牙'))['spot'], '翼龙之岛')
            self.assertTrue(p.plan(dict(kind='servant', servant='水伊吹', level=1, target_level=80))['ok'])
            self.blocked(p.plan(dict(kind='servant', servant='无此从者', level=1, target_level=50)))

    def test_catalog_complete_and_json_ready(self):
        c=p.catalog()
        json.dumps(c)
        daily=[q for q in c['quests'] if q['kind']=='daily']
        self.assertEqual(len(daily),75)
        self.assertEqual(len(c['quests']),len({q['id'] for q in c['quests']}))
        for q in c['quests']:
            self.assertIn(q['quest'],q['aliases'])
            self.assertTrue(q['ap']>0 and q['chapter'] and q['entry'] and q['icon'])
            self.assertTrue(q['spot'] if q['kind']=='free' else q['difficulty'] in c['difficulties'])
        for name in c['resources']:
            with self.subTest(name=name):
                self.only(farm(name, runs=2))
        # Catalog callers must not be able to change the trusted route data.
        daily[0]['aliases'].clear()
        self.assertTrue(p.catalog()['quests'][0]['aliases'])

    def test_treasure_vault_all_difficulties(self):
        for i,level in enumerate(p.LEVELS):
            t=self.only(farm('qp',difficulty=level,runs=3))
            self.assertEqual((t['id'],t['runs'],t['ap']), (str(94061636+i),3,[10,20,30,40,40][i]))
            self.assertIn('打开宝物库之门 '+level, t['aliases'])
            self.assertTrue(t['available_today'])

    def test_embers_weekday_order_and_class(self):
        monday=self.only(farm('丸子种火',weekday=1))
        self.assertIn('搜集种火<暗·枪篇> 极级',monday['aliases'])
        self.assertIn('搜集种火<杀·枪篇> 极级',monday['aliases'])
        thursday=self.only(farm('种火',class_name='枪',weekday=4))
        self.assertIn('搜集种火<枪·暗篇> 极级',thursday['aliases'])
        self.assertFalse(self.only(farm('狗粮',class_name='剑',weekday=3))['available_today'])
        self.assertEqual(self.only(farm('种火',class_name='狂战士',weekday=3))['icon'],'术·弓')

    def test_class_gem_selectors(self):
        t=self.only(farm('技能石',class_name='狂阶',runs=5,weekday=3))
        self.assertEqual((t['category'],t['id'],t['runs']),('修炼场','94066103',5))
        for name,level in [('狂之辉石','初级'),('狂魔石','上级'),('狂阶秘石','极级')]:
            t=self.only(farm(name,weekday=3))
            self.assertEqual((t['difficulty'],t['enemy']),(level,'berserker'))
        self.assertEqual(self.only(farm('杀秘石'))['enemy'],'assassin')
        self.blocked(farm('秘石'))
        self.blocked(farm('狂秘石',class_name='术'))
        self.blocked(farm('技能石',class_name='狂',amount=9))

    def test_free_quests_with_war_limit(self):
        t=self.only(farm('英雄证'))
        self.assertEqual((t['kind'],t['id'],t['spot'],t['quest']),('free','93000301','海盗船','私掠船团'))
        early=self.only(farm('英雄之证',max_war=101))
        self.assertLessEqual(early['war'],101)
        self.assertEqual(self.only(farm('凶骨'))['spot'],'未确认坐标Ｘ－Ｃ')
        self.blocked(farm('鬼灯',max_war=107))

    def test_stock_and_quantity(self):
        self.assertEqual(self.only(farm('种火',amount=10,inventory={'睿智的猛火':3}))['runs'],1)
        self.assertEqual(self.only(farm('种火',amount=10,inventory={'EXP':1000}))['runs'],2)
        done=farm('QP',amount=100,inventory={'钱':100})
        self.assertTrue(done['ok'])
        self.assertEqual(done['tasks'],[])
        self.assertEqual(done['needs'][0]['missing'],0)
        self.blocked(farm('QP',amount=100,inventory={'钱':80,'qp':30}))
        self.blocked(farm('QP',amount=100,inventory={'未知名称':1}))

    def test_all_invalid_targets_fail_closed(self):
        for result in [p.plan(None),p.plan({}),farm('圣晶石'),farm('QP',runs=True),farm('QP',runs=0),
                       farm('QP',difficulty='中极'), farm('QP',amount=10**12),farm('QP',weekday=9),
                       farm('QP',runs=1000),farm('不认识',amount=3,inventory={'不认识':9})]:
            self.blocked(result)

    def test_ibuki_skill_requirements(self):
        req=dict(kind='servant',servant='水伊吹',level=90,skills=[6,6,6],target_skills=[6,6,10])
        missing=p.plan(req)
        self.blocked(missing)
        self.assertIn('传承结晶',missing['reason'])
        ok=p.plan(dict(req,inventory={'传承结晶':1,'贝壳':4,'狂秘石':12,'QP':47000000}))
        self.assertTrue(ok['ok'],ok['reason'])
        self.assertEqual(ok['servant']['id'],'704300')
        self.assertEqual({n['resource']:n['missing'] for n in ok['needs']},
                         {'传承结晶':0,'狂之秘石':0,'追忆的贝壳':20,'鬼炎鬼灯':10,'封魔之灯':9,'QP':0})
        self.assertEqual(len(ok['tasks']),3)

    def test_roster_and_current_ascension(self):
        roster=[dict(class_name='berserker',name='水伊吹',level=80,max_level=90)]
        req=dict(kind='servant',servant='泳装伊吹',target_level=90)
        t=self.only(p.plan(req,roster))
        self.assertEqual(t['resource'],'种火')
        self.blocked(p.plan(req,roster*2))
        self.blocked(p.plan(dict(req,level=80,ascension=1)))
        self.blocked(p.plan(dict(req,level=80,target_level=100)))
        self.blocked(p.plan(dict(req,level=80,skills=[6,6,7],target_skills=[6,6,6])))
        self.blocked(p.plan(dict(req,level=80,class_name='saber')))

    def test_double_duty_does_not_repeat_route(self):
        r=p.plan(dict(kind='servant',servant='水伊吹',level=1,target_level=90,
                      skills=[1,1,1],target_skills=[6,6,6]))
        self.assertTrue(r['ok'],r['reason'])
        self.assertEqual(len(r['tasks']),len({q['id'] for q in r['tasks']}))
        self.assertTrue(any('兼顾' in q['reason'] for q in r['tasks']))
        self.assertEqual(next(n['total'] for n in r['needs'] if n['resource']=='种火'),12148500)

    def test_weekly_grouped_and_condition(self):
        text='击败3骑〔恶〕属性的从者(战斗中被召唤的敌人除外)\n１／３'
        m=p.parse_weekly(text)[0]
        self.assertEqual(m['filters'],[[304],[1000]])
        self.assertEqual(m['remaining'],2)
        q=self.only(week(text,max_war=100))
        self.assertEqual((q['id'],q['runs']),('93000006',2))

    def test_weekly_class_alternatives_and_english(self):
        m=p.parse_weekly(['击败15名「剑士」「弓兵」「枪兵」职阶的敌人 0/15',
                          ('击败6个Saber职阶敌人 1/6',20,80),
                          '击败15个持有『地』之力的敌人(战斗中被召唤的敌人除外)0/15'])
        self.assertEqual([n['filters'] for n in m],[[[100,101,102]],[[100]],[[201]]])
        self.assertEqual(m[1]['remaining'],5)

    def test_weekly_combine_goals_and_limit(self):
        r=week(['击败7名「死灵」敌人 0/7','击败7名「魔性」敌人 0/7','完成任意关卡1次 0/1'],max_war=100)
        q=self.only(r)
        self.assertEqual((q['id'],q['runs']),('93000003',1))
        self.assertIn('1、2、3',q['reason'])
        self.blocked(week('击败15个「降临者」职阶的敌人0/15',max_war=100))

    def test_weekly_loot_and_handled_lines(self):
        t=self.only(week('通过战利品获得15个「辉石」「魔石」「秘石」中的任意一种 0/15',weekday=1))
        self.assertEqual(t['category'],'修炼场')
        self.assertTrue(t['available_today'])
        t=self.only(week('通过战利品获得15个「睿智的业火」 6/15'))
        self.assertEqual((t['category'],t['runs']),('种火集结',1))
        r=week(['完成本周全部任务 1/6','击败5名敌人 5/5','完成30次友情点召唤 0/30'])
        self.assertTrue(r['ok'])
        self.assertEqual(r['tasks'],[])
        self.assertTrue(r['warnings'])

    def test_cn_weekly_spelling_and_avoiding_redundant_clears(self):
        m=p.parse_weekly(['击败『Saber』『Rider』职阶中任意一种从者3骑(战斗中被召唤的敌人除外) 0/3',
                          '击败20个敌人(从者以及部分boss除外) 0/20'])
        self.assertEqual(m[0]['filters'],[[100,103],[1000]])
        self.assertTrue(m[1]['exclude_servants'])
        r=week(['完成任意关卡3次 0/3 未完成','获得战利品「睿智的业火」任意一种15个 0/15',
                '获得战利品「睿智的业火」任意一种30个 0/30'])
        t=self.only(r)
        self.assertEqual((t['category'],t['runs']),('种火集结',4))
        self.blocked(week('获得战利品『骑』『术』『杀』的「睿智的猛火」任意一种20个 0/20'))
        self.blocked(week('在活动中重新累计获得战利品「英雄之证」50个 0/50'))

    def test_unknown_weekly_objective_does_not_farm(self):
        for line in ['击败3骑从者 5/3','击败15名敌人 0/5','编入1名从者完成任意关卡3次 0/3',
                     '击败15名「未收录」敌人 0/15','击败15名持有未识别特性的敌人 0/15',
                     '通关3次未知关卡 0/3','通关3次活动关卡 0/3','战利品获得15个辉石 0/15',
                     '击败15名敌人 0/15 1/15','完成本周所有任务 1/6','']:
            with self.subTest(line=line):
                self.blocked(week(line))


if __name__=='__main__':
    unittest.main()
