"""Offline replay of the routine / Farm boundary. No device or account data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
import json
import unittest

import numpy as np

import routine
import routine_planner
import settings
from routine_rewards import Decision, FREE, TICKET
from routine_run import Batch, DONE, new_session
from session_state import save


IM=np.zeros((432,768,3),np.uint8)
HOME=[('终端',727,22),('通知',694,75),('迦勒底之门',525,216),('菜单',712,392)]
BACK=('关闭',57,25)
GATE=[BACK,('迦勒底之门',665,20),('宝物库之门',519,119)]
PARTY=[('队伍确认',656,19),('战斗开始',692,389)]
BATTLE=[('战斗场次',488,18)]
RESULT=[('获得量子合计',539,212),('持有量子',614,327),('下一步',674,391)]
FRIEND=[BACK,('召唤',675,24),('友情点召唤',462,119),('每天首次召唤免费',325,255),
        ('免费10次召唤',378,337)]


def missions(n):
    # Generate independent pixels and OCR rows for a 768 × 432 task panel.
    image=IM.copy()
    image[76:96,360:412]=(248,164,72)
    rows=[BACK,('御主任务',665,21),('日常',386,86),('周常',466,86),('特殊',546,86),
          ('限定',626,86),('已完成任务',420,129)]
    if n is None:return rows+[('暂无任务',480,186)],image
    for k in range(1,4):
        y=215+93*(k-1)
        count=min(n,k)
        rows.extend([(f'通关{k}次关卡',440,y-27),('目标进行度',402,y),(f'{count}/{k}',380,y+16)])
        image[y+5:y+15,365:365+int(212*count/k)]=(64,218,83)
        if n>=k:rows.extend([('已自动领取',696,y-7),('已完成',547,y+16)])
    return rows,image


def task_list(task,ap=None):
    title='迦勒底之门' if task['kind']=='daily' else task['chapter']
    return [BACK,(title,610,21),(task['quest'],507,114),('AP '+str(ap or task['ap']),431,152)]


class BatchTests(unittest.TestCase):
    def test_stockpile(self):
        raw=dict(stockpile=True,tickets=True,kind='event',store_limit=2,store_reserve=100)
        cfg=routine.schedule_config(raw,6)['config']
        self.assertTrue(cfg['stockpile'] and cfg['launch'])
        self.assertEqual((cfg['kind'],cfg['store_limit'],cfg['store_reserve']),('none',0,0))
        self.assertEqual(routine.steps(dict(config=cfg,tasks=[])),
                         ['login','friend','weekly','daily','store_ap'])
        self.assertEqual(routine.plan(raw)['tasks'],[])
        with self.assertRaises(ValueError):routine.validate(dict(stockpile='true'))
        batch=self.start(stockpile=True)
        self.assertEqual(batch.cfg['apples'],[])
        for action in ('补体力黄金果实','确认苹果青铜果实','恢复行动力','前往恢复','恢复AP'):
            self.assertTrue(batch.reason(action))
        self.assertFalse(batch.reason('存蓝苹果2颗'))
        batch.todo=[self.qp(3),'check_weekly','daily','store_ap']
        batch.next()
        cost=batch.task['ap']
        self.decide(HOME+[(f'行动力{cost}/128',146,405)])
        self.assertEqual(batch.job['runs'],1)
        self.decide(HOME+[('行动力0/128',146,405)])
        self.assertEqual(batch.active,'check_weekly')
        self.assertEqual(batch.todo,['daily','store_ap'])

    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        # Exercise the public fallback catalog even on an installed workstation.
        catalog=patch.object(routine_planner,'DATA',self.folder/'absent.json')
        catalog.start()
        self.addCleanup(catalog.stop)
        self.now=0
        self.party=SimpleNamespace(mode='aoe',enemy='caster',own=False,borrowed_role='')

    def start(self,tasks=(),limit=3,support='auto',**flags):
        cfg=routine.validate(dict(kind='resource' if tasks else 'none',limit=limit,**flags))
        save(self.folder/'batch.json',dict(config=cfg,tasks=list(tasks),day=routine.day()))
        self.session=new_session(self.folder)
        self.session.begin()
        self.b=Batch(settings.validate(dict(support=support)),self.session,Mock(),self.folder)
        return self.b

    def qp(self,runs=1,difficulty='初级'):
        plan=routine_planner.plan(dict(kind='resource',resource='QP',difficulty=difficulty,runs=runs))
        self.assertTrue(plan['ok'],plan.get('reason'))
        return plan['tasks'][0]

    def decide(self,rows):
        self.assertTrue(self.b.exclusive)
        self.now+=2
        rows,image=rows if isinstance(rows,tuple) else (rows,IM)
        return self.b.propose(rows,image,self.now)

    def send(self,rows,action):
        # Follow auto_grind's ordering: settlement belongs to the old quest.
        label=action[0]
        rows,image=rows if isinstance(rows,tuple) else (rows,IM)
        self.assertEqual(self.b.observe(rows,[action],self.now,image),([action],''))
        self.assertTrue(self.b.allow(label),label)
        self.assertFalse(self.session.check(label,'',farming=True))
        self.assertEqual(self.b.prepare(action),'')
        if label=='下一步':self.session.sent(label,self.party)
        self.b.sent(label,self.now)
        if label!='下一步':self.session.sent(label,self.party)

    def step(self,rows,label):
        actions,warning=self.decide(rows)
        self.assertEqual(warning,'')
        self.assertEqual([a[0] for a in actions],[label])
        self.send(rows,actions[0])

    def enter(self,close_on_load=False):
        b=self.b
        self.assertEqual(b.job['phase'],'list')
        self.assertFalse(b.allow('攻击'))
        self.step(task_list(b.task),'指定关卡')
        self.assertFalse(b.exclusive)
        self.assertEqual(b.job['phase'],'selected')
        for label in ('主线地图','主线任务','强化关卡','下一步'):
            self.assertFalse(b.allow(label))
        self.now+=2
        self.send(PARTY,('开始任务',692,389))
        self.assertTrue(b.awaiting_start)
        self.assertFalse(b.allow('下一步'))
        if close_on_load:
            b.task['closes']='2020-01-02 00:00'
            self.assertFalse(b.reason())
            # A just-sent battle may load, but even a stable retry is unsafe.
            with patch.object(b,'_retry',True):
                self.assertFalse(b.allow('开始任务'))
        self.now+=4
        self.send(BATTLE,('攻击',682,353))
        self.assertEqual(b.job['phase'],'battle')
        self.assertFalse(b.allow('开始任务'))

    def finish(self):
        previous=self.b.left
        self.now+=5
        self.send(RESULT,('下一步',674,391))
        self.assertEqual(self.b.left,previous-1)
        self.assertFalse(self.b.allow('下一步'))
        self.assertEqual(self.session.state['settlements'],self.b.report['done'])

    def test_order_and_login_not_a_farm(self):
        q=self.qp()
        b=self.start([q],launch=True,login=True,weekly=True,daily=True,friend=True,tickets=True)
        self.assertEqual([b.active,*b.todo],['login','friend',q,'weekly','daily','tickets'])
        self.assertFalse(b.allow('主线任务'))
        self.assertFalse(b.allow('指定关卡'))
        self.step([('累计登录100天',370,91),('关闭',381,343)],'关闭登录奖励')
        self.assertEqual(self.decide(HOME),([], ''))
        self.assertEqual(b.active,'home')
        self.assertEqual(self.decide(HOME),([], ''))
        self.assertEqual(b.active,'friend')
        self.assertEqual(self.decide([('友情点召唤',661,26),('今日已免费召唤',382,228)]),([], ''))
        self.assertEqual(self.decide(HOME),([], ''))
        self.assertEqual(b.task,q)
        self.assertEqual(b.left,3)

    def test_daily_followup_two_qp_runs_and_recheck(self):
        b=self.start(limit=3,daily=True)
        self.step(missions(1),'查看日常任务')
        self.assertEqual(self.decide(missions(1)),([],''))
        self.assertEqual(b.active,'home')
        self.assertEqual(self.decide(HOME),([],''))
        self.assertEqual(b.job['runs'],2)
        self.assertEqual((b.task['resource'],b.task['difficulty']),('QP','初级'))
        self.step(HOME,'前往副本入口')
        self.step(GATE,'前往资源分类')
        self.enter()
        self.finish()
        self.assertEqual(b.job['phase'],'list')
        self.assertEqual(b.job['done'],1)
        self.step([('继续挑战',368,162),('取消',244,292)],'退出连战')
        self.step([('好友申请',382,115),('不申请',245,323)],'不申请')
        self.enter()
        self.finish()
        self.assertEqual(b.active,'home')
        self.assertEqual(self.decide(HOME),([],''))
        self.assertEqual(b.active,'check_daily')
        self.step(missions(3),'查看日常任务')
        self.assertEqual(self.decide(missions(3)),([],DONE))
        self.assertEqual((b.reason(),b.left),(DONE,1))
        report=json.loads((self.folder/'routine_report.json').read_text('utf8'))
        self.assertEqual(report['done'],2)
        self.assertTrue(any('3/3' in line for line in report['lines']['daily']))
        self.assertNotIn('farm',self.session.state)

    def test_missed_counter_does_not_extend_budget(self):
        b=self.start(limit=1,daily=True)
        self.step(missions(0),'查看日常任务')
        self.decide(missions(0))
        self.decide(HOME)
        self.assertEqual(b.job['runs'],1)
        self.enter()
        self.finish()
        self.decide(HOME)
        self.step(missions(1),'查看日常任务')
        self.assertEqual(self.decide(missions(1)),([],DONE))
        self.assertEqual((b.left,b.todo),(0,[]))
        self.assertTrue(any('停止追加' in line for line in b.notes))

    def test_blank_daily_panel_does_not_trigger_farming(self):
        b=self.start(limit=12,daily=True)
        empty=missions(None)
        self.step(empty,'查看日常任务')
        self.assertEqual(self.decide(empty),([],DONE))
        self.assertIsNone(b.task)
        self.assertEqual((b.left,b.report['done']),(12,0))
        self.assertFalse(b.path.exists())
        self.assertEqual(routine.today(self.folder,'')['items'][-1]['status'],'待核实')

    def test_all_done_blocks_replanning_from_an_earlier_page(self):
        # The recognizer retains all pages for reporting. Obsolete partial
        # counters must not override a verified completion on the final page.
        for kind,line in (('daily','通关3次关卡 1/3'),('weekly','完成任意关卡5次 2/5')):
            with self.subTest(kind=kind):
                b=self.start(limit=12,**{kind:True})
                final=Decision(status='done',reason='已全部完成',all_done=True,**{kind:[line]})
                with patch.object(b.reward,'decide',return_value=final), \
                        patch('routine_run.follow_up',return_value=([],'')) as plan:
                    self.assertEqual(self.decide([]),([],DONE))
                plan.assert_not_called()
                self.assertEqual(b.left,12)
                self.assertFalse(b.todo)
                self.assertFalse(b.path.exists())

    def test_verified_panel_total_skips_planner(self):
        for kind,label in (('daily','日常'),('weekly','周常')):
            with self.subTest(kind=kind):
                b=self.start(**{kind:True})
                rows,image=missions(3)
                if kind=='daily':
                    rows.append(('4/4',620,129))
                else:
                    image[76:96,360:412]=0
                    image[76:96,440:492]=(248,164,72)
                    rows=[(s.replace('通关','击败').replace('次关卡','个敌人'),x,y) for s,x,y in rows]
                    rows.append(('7/7',538,129))
                self.step((rows,image),'查看'+label+'任务')
                with patch('routine_run.follow_up',return_value=([],'')) as plan:
                    self.assertEqual(self.decide((rows,image)),([],DONE))
                self.assertEqual(routine.today(self.folder,'')['items'][-1]['status'],'已完成')
                plan.assert_not_called()
                self.assertFalse(b.path.exists())

    def test_inconsistent_progress_bars_stop_before_planning(self):
        b=self.start(daily=True)
        self.step(missions(0),'查看日常任务')
        rows,image=missions(0)
        # OCR reads 0/n but all bars are full, so no task may be scheduled.
        for y in (215,308,401):
            image[y+5:y+15,365:577]=(64,218,83)
        with patch('routine_run.follow_up',return_value=([],'')) as plan:
            actions,reason=self.decide((rows,image))
        self.assertEqual(actions,[])
        self.assertTrue(reason)
        plan.assert_not_called()
        self.assertFalse(b.path.exists())

    def test_lingering_result_is_not_a_second_settlement(self):
        first={**self.qp(),'target':'single','support':'single','enemy':'archer'}
        second=self.qp(difficulty='中级')
        b=self.start([first,second],limit=2)
        self.assertEqual((b.cfg['target'],b.cfg['support']),('single','single'))
        self.enter()
        self.finish()
        self.assertEqual(b.active,'home')
        self.step(RESULT,'离开战利品页')
        self.assertEqual(self.decide(HOME),([],''))
        self.assertEqual(b.job['phase'],'list')
        self.assertEqual((b.cfg['target'],b.cfg['support']),('aoe',second.get('support','auto')))
        self.assertEqual((b.job['done'],b.left,b.report['done']),(0,1,1))
        self.enter()
        self.finish()
        self.assertEqual((b.reason(),b.left,b.report['done']),(DONE,0,2))
        audit=(self.session.folder/'events.jsonl').read_text('utf8').splitlines()
        settlement=[event for event in map(json.loads,audit) if event['event']=='战斗结算']
        self.assertEqual([event['quest'] for event in settlement],[first['quest'],second['quest']])

    def test_skip_rotation_and_exhausted_second_task(self):
        q=self.qp()
        b=self.start([{**q,'available_today':False},q,self.qp(4)],limit=1)
        self.assertIn('常规轮换',b.notes[0])
        self.enter()
        self.finish()
        self.assertEqual(self.decide(HOME),([],DONE))
        self.assertTrue(any('次数上限' in n for n in b.notes))
        self.assertEqual(b.report['done'],1)
        entry,=routine.today(self.folder,'')['items']
        self.assertEqual((entry['status'],entry['detail']),('已跳过','本轮战斗次数已用完'))
        self.assertFalse(b.allow('指定关卡'))

    def test_gate_popup_and_wrong_ap_do_not_start_a_farm(self):
        b=self.start([self.qp()])
        self.step(HOME,'前往副本入口')
        for rows in (task_list(b.task,11),task_list(b.task)+[('提示',392,183)],
                     task_list(b.task)+[('没有相关任务。',501,211)]):
            actions,reason=self.decide(rows)
            self.assertEqual(actions,[])
            self.assertTrue(reason)
        self.assertEqual(b.job['phase'],'list')
        self.assertEqual(b.left,3)
        with patch('routine_run.day',return_value='next day'):
            self.assertIn('跨日',b.reason())
            self.assertFalse(b.allow('指定关卡'))

    def test_friend_reservation_survives_interrupted_dispatch(self):
        b=self.start(friend=True)
        self.assertEqual(self.decide(FRIEND),([],''))
        actions,reason=self.decide(FRIEND)
        self.assertEqual(reason,'')
        self.assertEqual(actions[0][0],FREE[0])
        self.assertTrue(b.decision.free_friend)
        self.assertFalse(b.allow(TICKET))
        self.assertTrue(b.prepare((FREE[0],1,1)))
        self.assertFalse(b.reward.lock.exists())
        self.assertEqual(b.prepare(actions[0]),'')
        self.assertTrue(b.reward.lock.exists())
        # Simulate interruption before input. A new run cannot assume it failed.
        self.start(friend=True)
        actions,reason=self.decide(FRIEND)
        self.assertEqual(actions,[])
        self.assertIn('待核实',reason)

    def test_ticket_receipt_and_gift_box_isolation(self):
        b=self.start(tickets=True)
        self.step([BACK,('达·芬奇工房',664,24),('魔力棱镜交换',611,296)],'进入魔力棱镜兑换')
        self.step([BACK,('达·芬奇工房',663,22),('呼符',492,112),('剩余',556,152),
                   ('5次',587,178),('20',717,178)],'选择呼符')
        dialog=[('交换确认',386,88),('呼符×5',366,146),('消耗魔力棱镜:100',390,192),
                ('取消',231,337),('决定',543,336)]
        self.assertEqual(self.decide(dialog),([],''))
        reward=b.reward
        self.step(dialog,TICKET)
        self.assertTrue(reward.lock.exists())
        self.assertFalse(reward.receipt.exists())
        self.assertEqual(self.decide([('兑换完成',383,91),('呼符×5',380,221),('关闭',383,320)]),([],DONE))
        self.assertTrue(reward.receipt.exists())
        self.assertEqual(routine.today(self.folder,'')['items'][-1]['status'],'已完成')
        self.assertEqual(b.report['done'],0)
        self.start(login=True)
        actions,reason=self.decide([('礼物盒',700,19),('累计登录100天',355,115),('领取',474,313)])
        self.assertFalse(actions)
        self.assertTrue(reason)

    def test_event_closure_finishes_only_current_fight(self):
        event=dict(kind='event',id='event/01',chapter='模拟活动',entry='模拟活动',
                   quest='练习场',ap=20,enemy='archer',target='single',support='single',runs=2,
                   opens='2020-01-01 00:00',closes='2099-12-31 23:59')
        progress=self.folder/'progress.json'
        manual=self.folder/'farm.json'
        for path in (progress,manual):save(path,{'sentinel':'preserve'})
        b=self.start([event],support='castoria')
        self.assertEqual((b.cfg['target'],b.cfg['support']),('single','castoria'))
        self.enter(close_on_load=True)
        self.assertFalse(b.reason())
        self.finish()
        self.assertIn('开放时间',b.reason())
        self.assertFalse(b.allow('指定关卡'))
        self.assertEqual(b.job['done'],1)
        self.assertEqual(b.path,self.folder/'routine_run'/'farm.json')
        for path in (progress,manual):
            self.assertEqual(json.loads(path.read_text('utf8')),{'sentinel':'preserve'})


if __name__=='__main__':
    unittest.main()
