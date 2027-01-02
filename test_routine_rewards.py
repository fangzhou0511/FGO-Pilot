"""Offline CN reward workflow regression. No device, account or local images."""
from datetime import datetime, timedelta
from pathlib import Path
import tempfile
import unittest

import numpy as np

from routine_rewards import CN, Rewards, periods, mission_rows, FREE, TICKET


IM = np.zeros((432,768,3),np.uint8)
HOME = [('终端',734,19),('完成',308,352),('剩余',309,364),('菜单',712,392)]
MENU = [(s,x,385) for s,x in zip(('终端','编队','强化','召唤','商店','好友','个人空间'),
                                (81,181,284,384,484,588,682))]
BACK = ('关闭',65,24)
SHOP = [BACK,('达·芬奇工房',663,22),('魔力棱镜交换',611,296),('灵基变还',623,206)]
ITEMS = [BACK,('达·芬奇工房',663,22),('呼符',492,112),('剩余',556,152),('5次',587,178),('20',717,178)]
FRIEND = [BACK,('召唤',675,24),('友情点召唤',462,119),('每天首次召唤免费',325,255),
          ('免费10次召唤',378,337)]
CONFIRM = [('召唤确认',384,96),('是否进行免费友情点召唤10次?',375,163),
           ('取消',237,316),('决定',515,316)]
TABS = [BACK,('御主任务',694,19),('日常',386,86),('周常',466,86),('特殊',546,86),
        ('限定',626,86),('已完成任务',420,129),('圣晶片交换',710,75)]
DAILY = [('通关1次关卡',1,1,'已自动领取'),('通关2次关卡',1,2,''),('通关3次关卡',1,3,'')]
WEEKLY = [('完成任意关卡5次',2,5,''),('击败6个Saber职阶敌人',1,6,''),('完成30次友情点召唤',0,30,'')]


def panel(kind,cards,header=None,active=False):
    rows=list(TABS)
    image=IM.copy()
    x={'daily':386,'weekly':466,'special':546,'limited':626}[kind]
    image[76:96,x-27:x+27]=(244,165,83)
    if header:rows.append((header,538,130))
    if active:
        rows.append(('统一领取',710,128))
        image[120:136,676:744]=(126,194,1)
    for i,(title,value,total,state) in enumerate(cards):
        y=215+93*i
        rows.extend([(title,454,y-27),('目标进行度',401,y),(f'{value}/{total}',384,y+16)])
        if state:
            rows.extend([('已完成',547,y+16),(state,533,y-56) if state=='可领取'
                            else (state,696,y-7)])
        image[y+5:y+15,365:365+int(212*value/total)]=(46,209,96)
    return rows,image


def dialog(n=5,cost=100):
    return [('交换确认',386,88),('呼符×'+str(n),366,146),('消耗魔力棱镜:'+str(cost),390,192),
            ('取消',231,337),('决定',543,336)]


class RewardTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.time=0
        self.wall=datetime(2026,6,9,11,tzinfo=CN)

    def start(self,kind):
        return Rewards(kind,self.root,clock=lambda:self.wall)

    def decide(self,r,rows):
        self.time+=2
        return r.decide(rows,IM,self.time)

    def tap(self,r,rows,name):
        d=self.decide(r,rows)
        if name in (*FREE,TICKET):
            self.assertEqual(d.status,'wait',d)
            d=self.decide(r,rows)
        self.assertEqual(d.status,'action',d)
        self.assertEqual(d.action[0],name)
        self.assertEqual(d.free_friend,name in FREE)
        self.assertFalse(r.prepare(d))
        r.sent(d,self.time)
        return d

    def test_terminal_and_menu(self):
        for kind,entry in [('tickets','前往商店'),('friend','前往召唤')]:
            r=self.start(kind)
            self.tap(r,HOME,'打开菜单')
            self.tap(r,MENU,entry)
        r=self.start('weekly')
        self.assertEqual(self.tap(r,HOME,'打开御主任务').action[1:],(318,401))
        for kind in ('daily','weekly','login','home','friend','tickets'):
            self.assertEqual(self.decide(self.start(kind),HOME+[('确定',381,284)]).status,'blocked')

    def test_return_from_map_list_and_chain(self):
        r=self.start('home')
        self.tap(r,[('是否继续挑战',374,210),('不继续',270,309)],'退出连战')
        self.tap(r,[BACK,('第七特异点',648,24)],'返回上级页面')
        self.tap(r,[('管理室',65,26),('第七特异点',653,24),('菜单',710,399)],'打开菜单')
        self.tap(r,MENU,'前往终端')
        self.assertEqual(self.decide(r,HOME).status,'done')

    def test_terminal_advertisement_and_daily_close_only(self):
        r=self.start('home')
        for title in ('每日任务','迦勒底之门'):
            rows=[BACK,(title,693,21),('菜单',712,392),('打开宝物库之门',515,180)]
            self.assertFalse(self.decide(r,rows+[('是否继续',382,201)]).action)
            close=self.tap(r,rows,'返回上级页面')
            self.assertEqual(close.action[1:],BACK[1:])
        terminal=HOME+[('圣晶石召唤',524,105),('推荐召唤',514,126)]
        d=self.decide(r,terminal)
        self.assertEqual(d.status,'done')
        self.assertIsNone(d.action)

    def test_scroll_past_seasonal_stock_has_a_hard_limit(self):
        r=self.start('tickets')
        self.tap(r,SHOP,'进入魔力棱镜兑换')
        rows=[BACK,SHOP[1],('【新年限定】【限时使用道具】测试道具',550,112),
              ('交换时间还剩',485,145),('剩余',557,145),('【新年限定】呼符',528,258)]
        self.assertFalse(self.decide(r,rows+[('使用道具',381,182)]).action)
        self.assertFalse(self.decide(r,rows+[('确定',564,331)]).action)
        for i in range(20):
            self.tap(r,rows+[(f'其他商品{i}',525,304)],'翻阅兑换商品')
        self.assertEqual(self.decide(r,rows).status,'blocked')
        self.tap(r,ITEMS,'选择呼符')

    def test_free_banner_price(self):
        rows=[('友情点召唤',392,239),('免费召唤10次',391,318),('消耗友情点',375,360),
              ('剧情召唤',284,412),('友情点召唤',409,412),('福袋召唤',518,419)]
        im=IM.copy()
        im[353:366,443:451]=(0,230,250)
        im[355:364,445:449]=0
        r=self.start('friend')
        self.assertFalse(r.decide(rows,im,1).action)
        self.assertEqual(r.decide(rows,im,3).action,(FREE[0],391,318))
        for i,word in enumerate(['圣晶石','2000','再次召唤','福袋召唤','呼符']):
            self.assertEqual(r.decide(rows+[(word,444,347)],im,5+i).status,'blocked')
        im[353:366,430:436]=(0,230,250)
        self.assertEqual(r.decide(rows,im,13).status,'blocked')
        self.assertEqual(r.decide(rows,IM,15).status,'blocked')

    def test_friend_free_only(self):
        r=self.start('friend')
        other=[BACK,('召唤',642,21),('召唤详情',70,364),('推荐召唤',420,164)]
        self.assertEqual(len(self.tap(r,other,'切换召唤卡池').action),6)
        self.tap(r,FRIEND,FREE[0])
        self.tap(r,CONFIRM,FREE[1])
        self.assertFalse(self.decide(r,CONFIRM).action)
        self.assertEqual(self.decide(r,[('召唤结果',661,26)]).status,'done')
        self.assertEqual(self.decide(self.start('friend'),FRIEND).status,'done')
        self.wall+=timedelta(days=1)
        self.tap(self.start('friend'),FRIEND,FREE[0])

    def test_friend_refuses_payment_and_orphan(self):
        r=self.start('friend')
        for rows in [FRIEND[:-1],FRIEND[:-1]+[('100次召唤',400,338)],CONFIRM,
                     FRIEND[:-1]+[('10次召唤',415,328),('2000',377,350)]]:
            self.assertEqual(self.decide(r,rows).status,'blocked')
        for word in ('圣晶石','购买','有偿','呼符','推荐召唤','第2次','付费','使用2000友情点','非免费'):
            self.assertEqual(self.decide(r,FRIEND+[(word,374,341)]).status,'blocked',word)
        self.tap(r,FRIEND,FREE[0])
        for word in ('圣晶石','呼符','再次','额外','购买','消耗2000友情点','非免费'):
            self.assertEqual(self.decide(r,CONFIRM+[(word,382,229)]).status,'blocked',word)
        self.assertEqual(self.decide(self.start('friend'),FRIEND).status,'blocked')

    def open_tickets(self):
        r=self.start('tickets')
        self.tap(r,SHOP,'进入魔力棱镜兑换')
        self.tap(r,ITEMS,'选择呼符')
        return r

    def test_ticket_bulk_and_month_rollover(self):
        r=self.open_tickets()
        self.tap(r,dialog(1,20)+[('最大',542,242)],'选择最大兑换数量')
        self.tap(r,dialog(),TICKET)
        self.assertFalse(self.decide(r,dialog()).action)
        result=self.decide(r,[('兑换完成',383,91),('呼符×5',380,221),('关闭',383,320)])
        self.assertEqual(result.status,'done')
        self.assertEqual(self.decide(self.start('tickets'),SHOP).status,'done')
        self.wall=self.wall.replace(month=7)
        self.tap(self.start('tickets'),SHOP,'进入魔力棱镜兑换')

    def test_standard_ticket_catalog_slider_and_receipt(self):
        from auto_grind import danger_reason,ticket_changed
        r=self.start('tickets')
        description='兑换1张可进行1次圣晶石召唤的呼符'
        base=[BACK,SHOP[1],('菜单',712,392)]
        partial=base+[('呼符',462,366),(description,538,396),('剩余',556,175),('剩余',556,295)]
        listing=base+[('呼符',462,161),(description,538,191),('剩余',556,211),
                      ('30日',515,229),('5次',596,229),('20',711,229)]
        selector=base+[('呼符',308,75),(description,384,105),('5次',443,143),('20',557,144),
                       ('最小',167,175),('最大',602,175),('5',602,196),('+',546,198),
                       ('需要魔力棱镜',255,242),('交换呼符',239,287),('兑换后追加至所持道具中',384,320),
                       ('取消',281,359),('交换',488,358),('5全职阶的经验',548,310)]
        one=selector+[('20个',534,242),('1个',541,288)]
        five=selector+[('100个',529,242),('5个',539,289)]
        receipt=base+[('成功获得',385,141),('『呼符x5』。',381,161),('追加至所持道具中',384,211),
                      ('所持2个→7个',384,241),('关闭',384,337)]
        self.assertIsNone(self.decide(r,listing).action)
        self.assertEqual(danger_reason(r.safety_rows(listing)),'圣晶石保护')
        self.tap(r,SHOP,'进入魔力棱镜兑换')
        self.assertFalse(danger_reason(r.safety_rows(listing)))
        self.assertEqual(danger_reason(r.safety_rows(listing+[('使用圣晶石',531,241)])),'圣晶石保护')
        self.tap(r,partial,'翻阅兑换商品')
        im=IM.copy()
        im[208:237,620:649]=(82,229,95)
        self.assertFalse(self.decide(r,listing).action)
        for extra in ('圣晶石','使用圣晶石','是否交换','新年限定','支付','取消'):
            self.assertFalse(self.page(r,listing+[(extra,514,180)],im).action,extra)
        self.page(r,listing,im,'选择呼符')
        im[123:152,465:494]=(82,229,95)
        self.assertEqual(len(self.page(r,one,im,'选择最大兑换数量').action),6)
        self.assertFalse(self.page(r,five,im).action)
        before=im.copy()
        im[194:198,253:513]=(230,171,42)
        self.assertTrue(ticket_changed(before,im))
        self.assertFalse(ticket_changed(im,im.copy()))
        for extra in ('圣晶石','稀有魔力棱镜','120个','确认召唤','购买','新年限定','兑换其他道具'):
            self.assertFalse(self.page(r,five+[(extra,531,241)],im).action,extra)
        self.assertFalse(self.page(r,selector+[('99个',527,242),('5个',539,289)],im).action)
        self.assertFalse(self.page(r,five,IM).action)
        self.assertEqual(self.page(r,five,im).status,'wait')
        self.page(r,five,im,TICKET)
        self.assertFalse(self.decide(r,receipt+ [('所持2个→6个',383,240)]).all_done)
        self.assertFalse(r.receipt.exists())
        self.assertEqual(self.decide(r,receipt).status,'done')
        home=self.start('home')
        self.tap(home,receipt,'关闭呼符兑换结果')
        self.assertFalse(danger_reason(home.safety_rows(listing)))
        self.tap(home,listing,'返回上级页面')
        self.assertEqual(self.decide(self.start('tickets'),listing).status,'done')

    def test_ticket_confirmation_requires_provenance_and_totals(self):
        r=self.start('tickets')
        for rows in (dialog(),ITEMS,SHOP+[('是否',383,204)]):
            self.assertEqual(self.decide(r,rows).status,'blocked')
        self.tap(r,SHOP,'进入魔力棱镜兑换')
        for rows in (ITEMS[:-1],ITEMS+[('期间限定',511,125)],ITEMS[:-1]+[('20',715,302)],
                     ITEMS[:-2]+[('6次',586,177),ITEMS[-1]],ITEMS+[('稀有魔力棱镜',422,124)]):
            self.assertEqual(self.decide(r,rows).status,'blocked')
        self.tap(r,ITEMS,'选择呼符')
        for rows in (dialog(5,90),dialog(10,200),dialog(2,100),dialog()+[('单价21',354,239)],
                     dialog()[2:],dialog()+[('数量2',345,218)],dialog()+[('圣晶石',411,223)],
                     dialog()+[('稀有魔力棱镜',398,220)]):
            self.assertEqual(self.decide(r,rows).status,'blocked',rows)

    def test_exclusive_preparation_and_crash(self):
        first=self.open_tickets()
        second=self.open_tickets()
        for r in (first,second):
            self.assertEqual(self.decide(r,dialog()).status,'wait')
            self.assertEqual(self.decide(r,dialog()).status,'action')
        self.assertFalse(first.prepare(first.proposal))
        self.assertTrue(first.prepare(first.proposal))
        self.assertTrue(second.prepare(second.proposal))
        self.assertEqual(self.decide(self.start('tickets'),SHOP).status,'blocked')
        self.assertEqual(self.decide(first,dialog()).status,'blocked')

    def test_suspicious_second_read_and_receipt(self):
        r=self.open_tickets()
        self.assertEqual(self.decide(r,dialog()).status,'wait')
        altered=IM.copy()
        altered[312:358,474:604]=255
        self.assertEqual(r.decide(dialog(),altered,self.time+1).status,'wait')
        self.assertEqual(self.decide(r,dialog()).status,'wait')
        self.assertEqual(self.decide(r,dialog()+[('芙芙×3',400,203)]).status,'blocked')
        self.assertEqual(self.decide(r,dialog()+[('魔力棱镜×120',381,223)]).status,'blocked')
        self.assertFalse(list(self.root.iterdir()))
        receipt=[('交换完成',381,111),('呼符×5',386,183),('关闭',387,311)]
        self.assertEqual(self.decide(self.start('home'),receipt).status,'blocked')
        self.tap(r,dialog(),TICKET)
        self.assertEqual(self.decide(r,receipt).status,'done')
        self.tap(self.start('home'),receipt,'关闭呼符兑换结果')

    def test_partial_month_and_mismatched_offer(self):
        r=self.start('tickets')
        self.tap(r,SHOP,'进入魔力棱镜兑换')
        self.tap(r,ITEMS[:-2]+[('剩余3次',563,176),ITEMS[-1]],'选择呼符')
        self.assertEqual(self.decide(r,dialog()).status,'blocked')
        self.tap(r,dialog(3,60),TICKET)
        self.assertEqual(self.decide(self.start('tickets'),SHOP).status,'blocked')

    def page(self,r,rows,im,action=None):
        self.time+=2
        d=r.decide(rows,im,self.time)
        if action:
            self.assertEqual(d.status,'action',d)
            self.assertEqual(d.action[0],action)
            self.assertFalse(r.prepare(d))
            r.sent(d,self.time)
        return d

    def test_mission_combined_and_mail_exclusion(self):
        r=self.start('missions')
        self.page(r,*panel('weekly',WEEKLY),'查看日常任务')
        self.page(r,*panel('daily',DAILY),'查看周常任务')
        d=self.page(r,*panel('weekly',WEEKLY),'翻阅御主任务')
        self.assertIn('通关3次关卡 1/3',d.daily)
        self.assertIn('击败6个Saber职阶敌人 1/6',d.weekly)
        mail=[('礼物盒',700,19),('累计登录100天',355,115),('领取',474,313)]
        self.assertEqual(self.decide(self.start('login'),mail).status,'blocked')

    def test_missions_no_mail_or_toast(self):
        self.assertTrue(any('1/3' in x for x in mission_rows(*panel('daily',DAILY))))
        self.assertFalse(mission_rows(*panel('special',WEEKLY)))
        r=self.start('weekly')
        for rows in ([('礼物盒',710,19),('御主任务',222,37),('全部领取',670,135)],
                     [BACK,('御主任务',222,39),('已完成',334,39)]):
            self.assertEqual(self.decide(r,rows).status,'blocked')
        self.page(r,*panel('daily',DAILY),'查看周常任务')
        d=self.page(r,*panel('weekly',WEEKLY),'翻阅御主任务')
        self.assertEqual(len(d.action),6)
        self.assertIn('完成任意关卡5次 2/5',d.weekly)
        self.assertEqual(self.page(r,*panel('weekly',WEEKLY)).status,'done')

    def test_special_tab_never_collected_even_when_tap_is_lost(self):
        for kind in ('special','limited'):
            r=self.start('weekly')
            frame=panel(kind,[('击败3个敌人',3,3,'可领取')],'5/7',True)
            d=self.page(r,*frame,'查看周常任务')
            self.assertEqual(d.action[1:],(466,86))
            for _ in range(3):
                stale=self.page(r,*frame)
                self.assertFalse(stale.action)
                self.assertFalse(stale.weekly)
            self.assertEqual(stale.status,'blocked')
        rows,im=panel('special',WEEKLY)
        im[77:96,440:491]=(244,165,83)
        self.assertFalse(self.page(self.start('weekly'),rows,im).action)
        self.assertFalse(self.page(self.start('weekly'),rows,IM).action)

    def test_daily_auto_earned_requires_complete_cards_and_blue_tab(self):
        cards=[(f'通关{n}次关卡',n,n,'已自动领取') for n in (1,2,3)]
        rows,im=panel('daily',cards,'4/4')
        rows=[('313' if s=='3/3' else s,x,y) for s,x,y in rows]
        r=self.start('daily')
        self.page(r,*panel('special',WEEKLY),'查看日常任务')
        d=self.page(r,rows,im)
        self.assertEqual(d.status,'done')
        self.assertTrue(d.all_done)
        self.assertIn('通关3次关卡 3/3 已自动领取',d.daily)
        self.assertFalse(self.page(r,*panel('daily',DAILY,'4/4')).all_done)

    def test_new_year_daily_title_does_not_replace_counter_or_progress(self):
        bonus='【2027年新年限定报酬2倍】'
        rows,im=panel('daily',[('通关1次关卡',0,1,'')],'0/3')
        rows.append((bonus,445,180))
        self.assertEqual(mission_rows(rows,im),['通关1次关卡 0/1'])
        self.assertFalse(mission_rows(rows[:-1]+[('【限特定关卡】',445,180)],im))
        self.assertFalse(mission_rows([i for i in rows if i[0]!='0/1'],im))
        self.assertFalse(mission_rows(rows,im,'weekly'))
        ready=[(bonus[1:]+f'通关{n}次关卡',n,n,'已自动领取') for n in (1,2,3)]
        r=self.start('daily')
        self.page(r,rows,im,'查看日常任务')
        self.assertFalse(self.page(r,*panel('daily',ready[:2],'3/3')).all_done)
        self.assertFalse(self.page(r,*panel('daily',ready,'2/3')).all_done)
        self.assertTrue(self.page(r,*panel('daily',ready,'3/3')).all_done)

    def test_unreliable_partial_progress_never_supplied_to_planner(self):
        rows,im=panel('weekly',[('完成任意关卡10次',4,10,'')],'2/7')
        self.assertEqual(mission_rows(rows,im),['完成任意关卡10次 4/10'])
        for wrong in ('410','4/20','0/10','8/10','11/10',''):
            with self.subTest(ratio=wrong):
                changed=[(wrong if s=='4/10' else s,x,y) for s,x,y in rows]
                self.assertEqual(mission_rows(changed,im),[])
        self.assertFalse(mission_rows(rows+[('4/10',395,231)],im))

    def test_unified_claim_and_receipt_only_after_a_valid_request(self):
        cards=[('完成本周所有的御主任务',6,6,'可领取'),('击败30个敌人',30,30,'可领取')]
        rows,im=panel('weekly',cards,'5/7',True)
        rows=[('0/30' if s=='30/30' else s,x,y) for s,x,y in rows]
        r=self.start('weekly')
        self.page(r,*panel('special',cards,'10/412',True),'查看周常任务')
        control=im.copy()
        control[120:136,676:744]=0
        self.assertFalse(self.page(r,rows,control).action)
        claim=self.page(r,rows,im,'领取御主任务')
        self.assertEqual(claim.action[1:],(710,128))
        self.assertIn('击败30个敌人 30/30 可领取',claim.weekly)
        self.assertFalse(self.page(r,rows,im).action)
        confirm=[('领取确认',384,31),('报酬「圣晶片×3」',221,76),('全部报酬？',419,327),
                 ('每次最多可以领取99个。',462,344),('领取',502,374)]
        plate=IM.copy()
        plate[365:384,457:547]=227
        self.assertFalse(self.page(self.start('weekly'),confirm,plate).action)
        self.assertFalse(self.page(r,confirm+[('消耗圣晶石',352,168)],plate).action)
        self.assertFalse(self.page(r,confirm,IM).action)
        self.page(r,confirm,plate,'确认领取御主任务')
        self.assertFalse(self.page(r,confirm,plate).action)
        result=[('领取结果',384,67),('圣晶片×3',383,112),('统一领取。',382,295),('闭',392,337)]
        self.assertFalse(self.page(r,result,IM).action)
        plate[328:347,342:443]=225
        self.page(r,result,plate,'关闭任务奖励')
        received=[(name,a,b,'已获取') for name,a,b,_ in cards]
        after,disabled=panel('weekly',received,'7/7')
        after.append(('统一领取',710,128))
        d=self.page(r,after,disabled)
        self.assertTrue(d.all_done)
        self.assertEqual(d.status,'done')
        self.assertFalse(any('可领取' in s for s in d.weekly))
        self.assertFalse(self.page(r,*panel('weekly',received,'717')).all_done)

    def test_login(self):
        r=self.start('login')
        self.tap(r,[('累计登录50天',383,114),('已发送到邮箱',377,228),('关闭',387,331)],'关闭登录奖励')
        d=self.decide(r,HOME)
        self.assertEqual(d.status,'done')
        self.assertIn('里程碑',d.reason)

    def test_cycle_and_unsent_actions(self):
        r=self.start('tickets')
        d=self.decide(r,SHOP)
        self.assertFalse(r.phase)
        self.wall=self.wall.replace(month=7)
        self.assertTrue(r.prepare(d))
        self.assertFalse(list(self.root.iterdir()))
        p=periods(datetime(2026,6,1,2,tzinfo=CN))
        self.assertEqual(p['friend'],'2026-05-31')
        self.assertEqual(p['weekly'],'2026-06-01')
        self.assertEqual(p['tickets'],'2026-06')


if __name__=='__main__':
    unittest.main()
