"""Offline page-by-page routes and local CN event guide validation.

All rows are synthetic. No screenshot, generated index, user profile or device
is needed. Dates are fixed so that end-of-event checks are deterministic.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from event_guides import CN, Guides, validate, window
from routine_routes import Route, _match


CLOSE = ('关闭',65,25)
HOME = [('终端',733,19),('通知',96,81),('菜单',714,390)]
GATE = ('迦勒底之门',523,212)
DAILY = dict(kind='daily',entry='迦勒底之门',chapter='每日任务',category='宝物库之门',
             category_aliases=['打开宝物库之门'],difficulty='初级',quest='打开宝物库之门 初级',
             aliases=['每日替换 打开宝物库之门 初级'],ap=10)
LIST = [CLOSE,('宝物库之门',656,21),('打开宝物库之门 初级',524,114),('AP10',467,158)]
DAILY_HEADER = [CLOSE,('每日任务',699,21)]
EMBER = dict(DAILY,category='种火集结',category_aliases=['搜集种火'],difficulty='极级',
             quest='每日替换 搜集种火<骑·剑篇> 极级',aliases=[],ap=40,recommend_level=60)
PROMOTION = DAILY_HEADER + [('新！',400,112),('【限定开放】每日替换搜集种火<剑·骑篇>',513,117),
                            ('极级',632,119),('等级60',689,119),('AP20',486,162)]
FREE = dict(kind='free',entry='主线记录',entry_aliases=['主要记录 1','主线物语记录'],
            chapter='俄刻阿诺斯',chapter_aliases=['第三特异点'],spot='海盗船',
            quest='私掠船团',ap=12)
PLACE = [('第三特异点',625,43),('管理室',65,25),('海盗船',332,203)]
PANEL = [CLOSE,('第三特异点',625,43),('海盗船',210,294),('私掠船团',503,113),('AP12',462,157)]
STAGE = dict(id='port',spot='东岸',quest='码头探索 超级',ap=40,enemy='lancer',
             target='aoe',support='castoria',strategy='末波群攻',requires='已开放地图',
             drops=['齿轮','书页'],opens='2026-08-02 10:00',closes='2026-08-10 14:00')
GUIDE = dict(id='harbor-01',name='海港之旅',server='CN',version=1,
             start='2026-08-01 10:00',end='2026-08-14 14:00',
             sources=['https://example.org/guide'],stages=[STAGE])
REQUEST = dict(event='harbor-01',stage='port',runs=3,version=1)
OPENS = datetime(2026,8,2,10,tzinfo=CN)
CLOSES = datetime(2026,8,10,14,tzinfo=CN)


class RouteTests(unittest.TestCase):
    def step(self,route,rows,name,point=None):
        action,reason=route.decide(rows)
        self.assertFalse(reason,reason)
        self.assertIsNotNone(action,rows)
        self.assertEqual(action[0],name)
        if point is not None:self.assertEqual(action[1:],point)
        route.sent(name)
        return action

    def test_daily_terminal_category_split_difficulty_and_alias(self):
        r=Route(DAILY)
        self.step(r,HOME+[GATE],'前往副本入口',(523,212))
        self.step(r,[CLOSE,('迦勒底之门',680,24),('打开宝物库之门',540,191)],
                  '前往资源分类',(540,191))
        self.step(r,LIST,'指定关卡',(524,125))
        self.step(r,LIST[:2]+[('打开宝物库之门',480,114),('初级',602,115),LIST[-1]],
                  '指定关卡',(480,125))
        self.step(r,LIST[:2]+[('每日替换打开宝物库之门初级',524,114),('消耗AP10',459,152)],
                  '指定关卡',(524,125))

    def test_daily_ap_locality_exact_amount_and_difficulty(self):
        for ap in ('AP 10','AP10','ap10','消耗AP10'):
            with self.subTest(ap=ap):
                self.step(Route(DAILY),LIST[:-1]+[(ap,468,158)],'指定关卡')
        for extra in ([],[('AP5',469,158)],[('AP101',469,158)],[('AP10',469,230)],
                      [('AP10',280,157)],[('AP10',471,87)],[('AP10',470,158),('AP10',483,160)]):
            with self.subTest(extra=extra):
                self.assertIsNone(Route(DAILY).decide(LIST[:-1]+extra)[0])
        self.assertIsNone(Route(dict(DAILY,difficulty='极级')).decide(LIST)[0])
        self.assertIsNone(Route(DAILY).decide(LIST[1:])[0])

    def test_split_campaign_exact_titles_and_difficulty(self):
        # A badge and a recommendation share the baseline with two OCR boxes.
        self.assertEqual(_match(PROMOTION,EMBER),[(513,128)])
        self.step(Route(EMBER),list(reversed(PROMOTION)),'指定关卡',(513,128))
        split=DAILY_HEADER+[('[限时] 每日替换',420,118),('搜集种火<骑剑篇>',528,117),
                            ('极 级',636,118),('等级60倾向',704,119),('消耗 AP 20',477,162)]
        self.step(Route(EMBER),split,'指定关卡',(528,128))
        complete=DAILY_HEADER+[('【轮换】每日替换搜集种火<骑剑篇>极级',548,130),
                               ('等级60',691,133),('AP20',473,174)]
        self.step(Route(EMBER),complete,'指定关卡',(548,141))
        full_price=PROMOTION[:-2]+[('AP40',487,161)]
        self.step(Route(EMBER),full_price,'指定关卡',(513,128))
        duplicate=PROMOTION+[(s,x,y+111) for s,x,y in complete[2:]]
        action,reason=Route(EMBER).decide(duplicate)
        self.assertIsNone(action)
        self.assertIn('多个',reason)

    def test_campaign_discount_is_not_transferable(self):
        for index,replacement in (
                (1,('种火集结',688,22)),
                (3,('每日替换搜集种火<骑剑篇>',513,117)),
                (3,('【限时】每日替换搜集种火<弓术篇>',513,117)),
                (3,('【限时】每日替换搜集种火<剑骑篇>超级',513,117)),
                (4,('超级',632,119)),(4,('极级',632,147)),
                (5,('等级6',689,119)),(5,('等级60',689,230)),
                (6,('AP10',483,164)),(6,('AP20',483,271))):
            rows=PROMOTION.copy()
            rows[index]=replacement
            with self.subTest(row=replacement):
                self.assertEqual(_match(rows,EMBER),[])
        for other in [('等级5',691,121),('超级',655,117),('未开放',572,140),('AP20',488,164)]:
            self.assertEqual(_match(PROMOTION+[other],EMBER),[])

    def test_denies_locked_or_main_story_in_same_row(self):
        for status in ('尚未解锁','未开放','通关后开放','主线任务','Main Quest','无法挑战','已结束'):
            with self.subTest(status=status):
                self.assertIsNone(Route(DAILY).decide(LIST+[(status,630,118)])[0])
        self.step(Route(DAILY),LIST+[('尚未解锁',610,253)],'指定关卡')

    def test_unique_quest_and_duplicate_stop(self):
        duplicated=LIST+[(DAILY['quest'],521,243),('AP10',467,293)]
        action,reason=Route(DAILY).decide(duplicated)
        self.assertIsNone(action)
        self.assertTrue(reason)

    def test_overlay_blocks_home_map_and_quest(self):
        for message in ('确定','关闭','决定','是','否','确认','提示','是否继续','取消',
                        '暂无相关任务','没有相关任务。','支付','使用圣晶石','兑换','加载中','战败'):
            for task,rows in ((DAILY,HOME+[GATE]),(FREE,PLACE),(DAILY,LIST)):
                with self.subTest(prompt=message,page=rows[0]):
                    self.assertIsNone(Route(task).decide(rows+[(message,385,271)])[0])

    def test_expanded_menu_and_clipped_menu_never_delegate_to_underlying_page(self):
        # The right side may still show the title and AP beneath the menu.
        menu=[('终端',81,384),('编队',181,385),('强化',284,385),('召唤',384,385),
              ('商店',484,385),('好友',589,385),('个人空间',682,386)]
        for bottom in (menu,menu[:1],menu[1:2],menu[2:3]):
            for task,rows in ((DAILY,HOME+[GATE]),(FREE,PLACE),(DAILY,LIST),(FREE,PANEL)):
                with self.subTest(menu=bottom,page=rows[0]):
                    self.assertIsNone(Route(task).decide(rows+bottom)[0])
        self.step(Route(DAILY),HOME+[GATE],'前往副本入口')

    def test_free_route_requires_correct_chapter_and_location(self):
        r=Route(FREE)
        self.step(r,HOME+[('主要记录1',482,313)],'前往副本入口')
        self.step(r,[CLOSE,('主要记录1',670,20),('第三特异点',521,175)],'前往章节')
        action,_=r.decide(PLACE)
        self.assertEqual(action,('前往地点',332,203))
        self.assertNotEqual(r.at,'地点')
        missing=PANEL[:2]+PANEL[3:]
        self.assertIsNone(r.decide(missing)[0])
        self.assertIsNone(r.decide(missing+[('其他港口',210,296)])[0])
        self.step(r,PLACE,'前往地点',(332,203))
        self.step(r,missing,'指定关卡',(503,124))
        self.assertIsNone(r.decide([CLOSE,('第七特异点',640,32)]+PANEL[2:])[0])
        self.step(Route(FREE),PANEL,'指定关卡')

    def test_fuyuki_coordinate_is_not_a_confirmation_dialog(self):
        t=dict(FREE,chapter='冬木',chapter_aliases=['特异点F'],spot='未确认坐标Ｘ－Ｃ',quest='大桥',ap=4)
        rows=[('特异点F',580,28),('未确认坐标X-C',295,171)]
        r=Route(t)
        self.assertIsNone(r.decide(rows+[('确认',399,225)])[0])
        self.step(r,rows,'前往地点')
        self.step(r,[CLOSE,rows[0],('未确认坐标Ｘ－Ｃ',203,295),('大桥',482,102),('AP4',458,152)],
                  '指定关卡')

    def test_conflicting_selected_spot_beats_background_and_previous_tap(self):
        # Two different spots can legitimately share a title and AP cost.
        wrong=PANEL[:2]+[('别的地点',210,294)]+PANEL[3:]
        ghost=('海盗船',294,173)
        for tapped in (False,True):
            r=Route(FREE)
            if tapped:self.step(r,PLACE,'前往地点')
            for rows in (wrong,wrong+[ghost]):
                with self.subTest(tapped=tapped,ghost=ghost in rows):
                    self.assertIsNone(r.decide(rows)[0])
            self.step(r,PANEL+[('别的地点',294,173)],'指定关卡')

    def test_scroll_requires_dispatch_and_stops_when_stuck(self):
        r=Route(DAILY)
        row=HOME+[('其他章节',480,166)]
        first,_=r.decide(row)
        self.assertEqual(first[0],'查找关卡')
        self.assertEqual(len(first),6)
        self.assertEqual(r.decide(row)[0],first)
        r.sent(first[0])
        action,reason=r.decide(row)
        self.assertIsNone(action)
        self.assertTrue(reason)
        r=Route(DAILY)
        for i in range(7):
            self.step(r,HOME+[('其他章节'+str(i),480,166)],'查找关卡')
        action,reason=r.decide(HOME+[('新条目',480,166)])
        self.assertIsNone(action)
        self.assertTrue(reason)
        self.step(r,HOME+[GATE],'前往副本入口')
        self.assertEqual(r.page,0)
        self.assertFalse(r.seen)

    def test_daily_reopens_in_middle_and_reverses_at_either_edge(self):
        middle=DAILY_HEADER+[('每日替换狂之修炼场 中级',551,130),('AP20',489,176)]
        edge=DAILY_HEADER+[('每日替换弓之修炼场 初级',551,130),('AP10',489,176)]
        for task,goal,first_y in ((DAILY,DAILY_HEADER+LIST[2:],330),(EMBER,PROMOTION,119)):
            with self.subTest(task=task['quest']):
                r=Route(task)
                first=self.step(r,middle,'查找关卡')
                self.assertEqual(first[2],first_y)
                self.step(r,edge+[('剩余12日',639,78)],'查找关卡')
                repeated=list(reversed(edge))+[('剩余11日',639,78)]
                reverse,warning=r.decide(repeated)
                self.assertFalse(warning)
                self.assertEqual(reverse[2:5:2],(first[4],first[2]))
                self.assertEqual(r.decide(repeated)[0],reverse)
                self.assertEqual(r.page,2)
                self.assertIsNone(r.decide(repeated+[('取消',269,242)])[0])
                self.step(r,repeated,'查找关卡')
                self.assertEqual(self.step(r,middle,'查找关卡'),reverse)
                self.step(r,goal,'指定关卡')
                self.assertEqual(r.page,0)
                self.assertFalse(r.seen)
                self.assertEqual(self.step(r,middle,'查找关卡'),first)

    def test_daily_reversal_is_bounded_even_when_ocr_changes(self):
        r=Route(DAILY)
        def page(i):
            return DAILY_HEADER+[(f'其他关卡{i}',549,121),('AP20',488,171)]
        a=self.step(r,page(0),'查找关卡')
        b=self.step(r,page(0),'查找关卡')
        self.assertNotEqual(a,b)
        action,warning=r.decide(page(0))
        self.assertIsNone(action)
        self.assertTrue(warning)
        r=Route(DAILY)
        directions=[]
        for i in range(79):
            action,reason=r.decide(page(i))
            if reason:break
            directions.append(action[2])
            r.sent(action[0])
        self.assertIsNone(action)
        self.assertTrue(reason)
        self.assertLessEqual(len(directions),78)
        self.assertEqual(sum(a!=b for a,b in zip(directions,directions[1:])),1)

    def test_qp_initial_direction_uses_visible_levels_only_once(self):
        higher=DAILY_HEADER+[('打开宝物库之门上级',520,133),('AP30',491,177)]
        lower=DAILY_HEADER+[('打开宝物库之门初级',520,133),('AP10',491,177)]
        middle=dict(DAILY,difficulty='中级',quest='打开宝物库之门中级',aliases=[],ap=20)
        r=Route(middle)
        self.assertEqual(self.step(r,higher,'查找关卡')[2],119)
        self.assertEqual(self.step(r,lower,'查找关卡')[2],119)
        self.assertEqual(self.step(Route(middle),lower,'查找关卡')[2],330)


class GuideTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)/'isolated'
        self.guides=Guides(self.folder)

    def test_preview_read_only_upgrade_and_stale_version(self):
        view=self.guides.preview(GUIDE,OPENS)
        self.assertEqual(view['previous'],0)
        self.assertEqual(view['windows'],{'port':'开放中'})
        self.assertFalse(self.folder.exists())
        self.guides.update(GUIDE)
        updated=dict(GUIDE,version=2,stages=[dict(STAGE,ap=35)])
        self.assertEqual(self.guides.preview(updated,OPENS)['previous'],1)
        self.assertEqual(self.guides.task(REQUEST,OPENS)['ap'],40)
        self.guides.update(updated)
        reloaded=Guides(self.folder)
        for version in (1,2):
            with self.assertRaises(ValueError):reloaded.update(dict(GUIDE,version=version))
        with self.assertRaises(ValueError):reloaded.task(REQUEST,OPENS)
        self.assertEqual(reloaded.task(dict(REQUEST,version=2),OPENS)['ap'],35)
        self.assertEqual(reloaded.read(),{GUIDE['id']:updated})

    def test_schema_rejects_invalid_fields_without_writing(self):
        for key,value in (('id','a'),('id','bad path'),('id','X1'),('version',True),('version',0),
                          ('version',1000000),('server','JP'),('name','支付入口'),('start','本周'),
                          ('end','2026-08-01 10:00'),('end','2027-01-01 10:00'),('stages',[]),
                          ('sources',[]),('sources',['http://example.org/']),
                          ('sources',['https://u:p@example.org/']),('sources',['https://example.org/']*9),
                          ('command','运行'),('tap',[200,300])):
            with self.subTest(key=key,value=value):
                with self.assertRaises(ValueError):self.guides.update(dict(GUIDE,**{key:value}))
        with self.assertRaises(ValueError):validate({k:v for k,v in GUIDE.items() if k!='name'})
        self.assertFalse(self.folder.exists())

    def test_stage_rejects_non_data_keys_and_out_of_window(self):
        for key,value in (('id','bad/id'),('quest','确认交易'),('spot','圣晶石兑换'),('ap',0),
                          ('ap',True),('ap',100),('ap',1.5),('drops',[]),('drops',['材料']*16),
                          ('strategy',''),('strategy','不允许\n换行'),('requires','a'*201),
                          ('opens','2026-07-01 12:00'),('closes','2026-09-01 14:00'),
                          ('opens',STAGE['closes']),('target','mixed'),('support','manual'),
                          ('enemy','SABER'),('x',340),('steps',[])):
            with self.subTest(key=key,value=value):
                stage=dict(STAGE,**{key:value})
                with self.assertRaises(ValueError):self.guides.update(dict(GUIDE,stages=[stage]))
        with self.assertRaises(ValueError):validate(dict(GUIDE,stages=[{'id':'port'}]))
        self.assertFalse(self.folder.exists())

    def test_stage_identity_and_distinct_places(self):
        for duplicate in (dict(STAGE,quest='另一个任务'),dict(STAGE,id='unique')):
            with self.assertRaises(ValueError):validate(dict(GUIDE,stages=[STAGE,duplicate]))
        distinct=dict(STAGE,id='south',spot='南岸')
        self.guides.update(dict(GUIDE,stages=[STAGE,distinct]))
        self.assertEqual(self.guides.task(dict(REQUEST,stage='south'),OPENS)['spot'],'南岸')
        for bad in (dict(stage='gone'),dict(event='gone'),dict(runs=0),dict(runs=True),dict(runs=1000)):
            with self.assertRaises(ValueError):self.guides.task(dict(REQUEST,**bad),OPENS)

    def test_explicit_window_start_inclusive_end_exclusive(self):
        self.guides.update(GUIDE)
        for when,state in ((OPENS-timedelta(microseconds=1),'尚未开放'),(OPENS,'开放中'),
                           (CLOSES-timedelta(microseconds=1),'开放中'),(CLOSES,'已结束')):
            with self.subTest(now=when):
                self.assertEqual(window(GUIDE,STAGE,when.astimezone(timezone.utc)),state)
                if state=='开放中':
                    task=self.guides.task(REQUEST,when)
                    self.assertEqual(task['runs'],3)
                    self.assertEqual(task['support'],'castoria')
                else:
                    with self.assertRaises(ValueError):self.guides.task(REQUEST,when)

    def test_inherited_window_and_defaults(self):
        stage={k:v for k,v in STAGE.items() if k not in ('support','spot','requires','opens','closes')}
        self.guides.update(dict(GUIDE,stages=[stage]))
        task=self.guides.task(REQUEST,OPENS)
        self.assertEqual((task['opens'],task['closes']),(GUIDE['start'],GUIDE['end']))
        self.assertEqual((task['support'],task['spot'],task['requires']),('auto','',''))

    def test_valid_limits_and_rejected_replacement_keeps_previous_guide(self):
        stages=[dict(STAGE,id='s'+str(i),quest='码头探索'+str(i),ap=99) for i in range(50)]
        latest=dict(GUIDE,version=999999,stages=stages)
        self.guides.update(GUIDE)
        with self.assertRaises(ValueError):
            self.guides.update(dict(latest,stages=stages+[dict(STAGE,id='extra')]))
        self.assertEqual(self.guides.read(),{GUIDE['id']:GUIDE})
        self.guides.update(latest)
        request=dict(REQUEST,stage='s49',version=999999,runs=999)
        task=self.guides.task(request,OPENS)
        self.assertEqual((task['quest'],task['runs'],task['ap']),('码头探索49',999,99))

    def test_store_capacity_does_not_prevent_existing_guide_update(self):
        for i in range(60):
            self.guides.update(dict(GUIDE,id='guide-'+str(i)))
        with self.assertRaises(ValueError):self.guides.update(GUIDE)
        self.guides.update(dict(GUIDE,id='guide-0',version=2))
        stored=self.guides.read()
        self.assertEqual(len(stored),60)
        self.assertEqual(stored['guide-0']['version'],2)
        self.assertNotIn(GUIDE['id'],stored)

    def test_route_uses_flat_task_and_rechecks_expiry_before_click(self):
        self.guides.update(GUIDE)
        task=self.guides.task(REQUEST,OPENS)
        r=Route(task)
        frames=[(HOME+[('海港之旅',512,209)],'前往副本入口'),
                ([('海港之旅',626,22),('东岸',425,212)],'前往地点'),
                ([CLOSE,('海港之旅',626,22),('东岸',210,294),('码头探索超级',508,144),('AP40',465,188)],
                 '指定关卡')]
        # Patch the wall clock only. Exercise the real window() on the same
        # flattened task shape used by both Batch.reason and Route.decide.
        with patch('event_guides.datetime',wraps=datetime) as clock:
            clock.now.return_value=OPENS
            for rows,label in frames:
                action,reason=r.decide(rows)
                self.assertFalse(reason)
                self.assertEqual(action[0],label)
                r.sent(label)
            clock.now.return_value=CLOSES
            for rows,_ in frames:
                action,reason=r.decide(rows)
                self.assertIsNone(action)
                self.assertTrue(reason)


if __name__=='__main__':
    unittest.main()
