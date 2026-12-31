"""Solomon routing uses synthetic public metadata and no game screenshots."""
import copy
import io
import json
import unittest
from unittest.mock import patch

import build_spots as spots
import party_ai as p


def pillar(i=0):
    return dict(id=1000830+i, warId=108, type='event', chapterSubId=30+i,
                spotName='Ⅱ之座', name='情报室佛劳洛斯 最终战', phases=[1],
                flags=['raid','raidLastDay'], afterClear='close',
                releaseConditions=[dict(type='questClear',targetId=1000803+2*i),
                                   dict(type='raidDead',targetId=80038)])


class SolomonTests(unittest.TestCase):
    def test_only_final_pillars_enter_the_story_index(self):
        rows=[pillar(i) for i in range(7)]
        main=dict(pillar(),type='main',id=1000804,name='情报室，终结',chapterSubId=3)
        for changed in (dict(id=1000837),dict(type='free'),dict(warId=107),
                        dict(flags=['raid']),dict(afterClear='repeatLast'),
                        dict(phases=[1,2]),dict(releaseConditions=[])):
            with self.subTest(changed=changed):
                self.assertFalse(spots.in_story(108,dict(pillar(),**changed)))
        self.assertFalse(spots.in_story(107,pillar()))
        war=dict(id=108,longName='所罗门',lastQuestId=1000822,
                 spots=[dict(quests=[main,*rows,dict(pillar(),id=1000837)])])
        with patch.object(spots,'urlopen',return_value=io.StringIO(json.dumps(war))):
            _,_,index=spots.download(108)
        self.assertEqual(set(index),{str(r['id']) for r in [*rows,main]})
        self.assertEqual(index['1000836']['requires'],[1000815])

    def test_fill_only_missing_pillars_and_fail_before_save(self):
        source={str(k):dict(war=108,phases=[1]) for k in range(1000830,1000837)}
        data=dict(quests={'1000801':dict(war=108),'1000830':dict(war=108,custom=True),
                          '3001009':dict(war=308)},wars={'108':{},'308':{}})
        with patch.object(spots,'download') as download,patch.object(spots,'save') as save:
            download.return_value=('108',{},dict(list(source.items())[:5]))
            before=copy.deepcopy(data)
            with self.assertRaises(ValueError):
                spots.add_missing_pillars(data)
            self.assertEqual(data,before)
            save.assert_not_called()
            download.return_value=('108',{},source)
            spots.add_missing_pillars(data)
            spots.add_missing_pillars(data)
            self.assertTrue(set(source)<=data['quests'].keys())
            self.assertEqual(download.call_count,2)
            save.assert_called_once()
            for key,val in before['quests'].items():
                self.assertEqual(data['quests'][key],val)
            self.assertEqual(data['wars'],before['wars'])

    def test_pillar_support_route_needs_known_single_target(self):
        bosses={'1000831-1':dict(waves=1,end=[['target','caster',700000]])}
        with patch.multiple(p,BOSSES=bosses,preferences={},mode='single',enemy='caster',
                            quest_key='1000831-1',fixed_party=False,tries=0), \
             patch.object(p,'tab_x',side_effect=lambda im,cls:cls),patch.object(p,'_can_switch',return_value=False):
            self.assertEqual(p.choose([],None)[0][1],'rider')
            p.tries=4
            self.assertEqual(p.choose([],None)[0][1],'berserker')
            for changes in (dict(preferences={'support':'aoe'}),dict(preferences={'mode':'farm'}),
                            dict(quest_key='1000837-1'),dict(enemy='lancer'),dict(mode='aoe'),
                            dict(BOSSES={}),dict(fixed_party=True)):
                with patch.multiple(p,**changes,tries=0):
                    self.assertNotEqual(p.choose([],None)[0][1],'rider')

    def test_finale_single_rider_precedes_berserker_and_ignores_aoe(self):
        bosses={'1000831-1':dict(waves=1,end=[['target','caster',700000]])}
        units=[('奥斯曼狄斯','光辉之大复合神殿','rider','single'),
               ('坂田金时','黄金冲击','berserker','single'),('摩根','业已无法抵达的理想乡','berserker','aoe')]
        def row(i,y,lv):
            n,t,_,_=units[i]
            return [(f'{lv}/{lv}',80,y),(f'从者{n}宝具{t}等级2',245,y+47)]
        with patch.multiple(p,BOSSES=bosses,preferences={},mode='single',enemy='caster',own=False,
                            quest_key='1000831-1',fixed_party=False,tries=0,units=units,borrowed_name='',
                            borrowed_class='',borrowed_role=''),patch.object(p,'_can_switch',return_value=False):
            self.assertEqual(p.choose(row(1,130,120)+row(0,251,90),None)[0][0],'高等级助战')
            self.assertEqual(p.borrowed_name,'奥斯曼狄斯')
            p.tries=5
            self.assertEqual(p.choose(row(1,130,120),None)[0][0],'高等级助战')
            self.assertEqual(p.borrowed_name,'坂田金时')
            p.tries=9
            self.assertEqual(p.choose(row(2,130,120),None)[0][0],'翻页找输出')
