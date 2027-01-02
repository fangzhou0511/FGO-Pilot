"""Cross-module checks with isolated profiles, an in-memory HTTP handler and synthetic OCR."""
from contextlib import ExitStack
from datetime import datetime, timedelta
from email.message import Message
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import emulator_profiles as devices
import event_guides
import routine
import routine_planner as planner
import routine_rewards
from routine_routes import Route
from routine_run import Batch, StoryClaims, new_session
import server
from session_state import save
import settings
from test_routine_rewards import IM, panel
from test_routes import GUIDE, REQUEST, STAGE, OPENS, CLOSES


QP = dict(kind='resource', resource='QP', difficulty='初级', runs=5, limit=2)
NOW = datetime(2026, 8, 3, 4, tzinfo=event_guides.CN)
MAP = [('管理室',65,22),('菜单',712,392),('完成',310,351),('剩余',310,365)]


class Isolated(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.local = self.root/'local'
        self.local.mkdir()
        self.schedule = self.local/'schedule.json'
        self.paused = self.local/'schedule-paused'
        self.batch = self.local/'batch.json'
        self.stop = self.root/'STOP'
        self.adb = self.root/'adb.exe'
        self.adb.touch()
        self.device = dict(serial='emulator-5560', adb=str(self.adb), manager='',
                           index=None, special=False, source='default')
        stack.enter_context(patch.multiple(server, ROOT=self.root, LOCAL=self.local, worker=None))
        stack.enter_context(patch.multiple(settings, ROOT=self.root, LOCAL=self.local,
                                           CONFIG=self.local/'settings.json'))
        stack.enter_context(patch.object(planner, 'DATA', self.local/'absent.json'))
        stack.enter_context(patch.dict('os.environ', PILOT_SERIAL='', PILOT_ADB=''))
        stack.enter_context(patch.multiple(devices, PROFILE=self.local/'emulator.json', ROOTS=()))
        self.current = stack.enter_context(patch.object(devices, 'current', return_value=self.device))
        self.online = stack.enter_context(patch.object(devices, 'connected',
                                                        return_value={'emulator-5562': {}}))
        stack.enter_context(patch.object(devices, '_publisher'))
        stack.enter_context(patch.object(devices, 'instances', side_effect=AssertionError('device access')))
        self.start = stack.enter_context(patch.object(server, '_start'))
        self.run = stack.enter_context(patch.object(server.subprocess, 'run',
                                                    side_effect=AssertionError('external process')))
        stack.enter_context(patch.object(server.subprocess, 'Popen',
                                         side_effect=AssertionError('external process')))
        # Keep login, mission and route clocks deterministic on both sides of midnight.
        for module in (routine, routine_rewards, event_guides):
            clock = stack.enter_context(patch.object(module, 'datetime', wraps=datetime))
            clock.now.return_value = NOW

    def post(self, action, *, status=200, **data):
        payload = json.dumps(dict(action=action, **data)).encode()
        handler = object.__new__(server.Handler)
        handler.path = '/api/command'
        handler.server = SimpleNamespace(server_port=4321)
        handler.headers = Message()
        handler.headers['Host'] = '127.0.0.1:4321'
        handler.headers['Content-Type'] = 'application/json'
        handler.headers['Content-Length'] = str(len(payload))
        handler.headers['X-Pilot-Token'] = server.TOKEN
        handler.rfile = BytesIO(payload)
        handler.reply = Mock()
        handler.do_POST()
        handler.reply.assert_called_once()
        body, *codes = handler.reply.call_args.args
        self.assertEqual(codes[0] if codes else 200, status, body)
        self.assertEqual(body['ok'], status == 200)
        self.assertTrue(body['message'])
        return body

    def arm(self, **kwargs):
        self.post('schedule', routine=dict(daily=True, **kwargs), hour=4)


class RoutineAPI(Isolated):
    def test_single_run_keeps_both_default_and_daily_schedule(self):
        self.post('routine_save',routine={'stockpile':True})
        self.arm(login=True)
        saved=server.read(self.schedule)
        self.post('routine_start',routine=QP)
        self.assertEqual(server.read(self.batch)['config'],routine.validate(QP))
        self.assertEqual(server.snapshot()['routine'],routine.validate(dict(stockpile=True)))
        self.assertEqual(server.read(self.schedule),saved)
        self.assertEqual(server.snapshot()['today']['items'],[])

    def test_preview_matches_run_order_and_available_budget(self):
        cfg=dict(QP,launch=True,login=True,friend=True,daily=True,weekly=True,tickets=True,store_ap=True)
        plan=self.post('preview',routine=cfg)['plan']
        self.assertEqual(plan['order'],['launch','login','friend','farm','weekly','daily','tickets','store_ap'])
        self.assertEqual((plan['extraRuns'],plan['remainingRuns']),(2,0))
        self.assertTrue(any('无法再追加' in warning for warning in plan['warnings']))
        with patch.object(planner,'plan',return_value=dict(ok=True,warnings=[],tasks=[
                dict(runs=8,available_today=False),dict(runs=1)])):
            plan=self.post('preview',routine=cfg)['plan']
        self.assertEqual((plan['extraRuns'],plan['remainingRuns']),(1,1))
        self.assertFalse(any('无法再追加' in warning for warning in plan['warnings']))

    def test_save_page_merges_only_its_fields(self):
        old=settings.load()
        settings.write(dict(old,party=7))
        self.post('save_page',page='safe',changes={'apples':['silver']},base={'apples':[]})
        self.assertEqual(settings.load(),dict(old,party=7,apples=['silver']))
        self.post('save_page',status=400,page='task',changes={'apples':[]},base={'apples':['silver']})
        self.post('save_page',status=400,page='team',changes={'party':5},base={'party':1})
        self.post('save_page',status=400,page='team',changes={'party':5},base={})
        self.post('save_page',status=400,page='task',changes={'mode':'farm'},base={'mode':'story'})
        self.assertEqual(settings.load(),dict(old,party=7,apples=['silver']))
        self.assertEqual(set().union(*settings.PAGES.values()),set(settings.DEFAULT))
        self.assertEqual(sum(map(len,settings.PAGES.values())),len(settings.DEFAULT))

    def test_preview_save_and_start_are_separate_snapshots(self):
        cfg = dict(QP, daily=True, weekly=True, login=True)
        plan = self.post('preview', routine=cfg)['plan']
        self.assertTrue(plan['ok'])
        self.assertEqual(plan['steps'], ['login','weekly','daily'])
        self.assertEqual(plan['tasks'][0]['runs'], 5)
        self.assertTrue(any('最多 2 次' in s for s in plan['warnings']))
        self.assertFalse(server.snapshot()['routine'])
        self.assertFalse(self.batch.exists())
        self.post('routine_save', routine=cfg)
        self.assertEqual(server.snapshot()['routine'], routine.validate(cfg))
        self.assertFalse(self.batch.exists())
        self.start.assert_not_called()
        self.post('routine_start', routine=cfg)
        self.start.assert_called_once_with(['auto_grind.py','--routine'])
        frozen = server.read(self.batch)
        self.assertEqual(frozen['tasks'], plan['tasks'])
        self.assertEqual(routine.steps(frozen), ['login', *plan['tasks'], 'weekly', 'daily'])
        self.post('routine_save', routine=dict(daily=True, limit=99))
        self.assertEqual(server.read(self.batch), frozen)
        self.assertEqual(frozen['config']['limit'], 2)

    def test_schema_rejections_do_not_replace_any_state(self):
        self.arm()
        self.post('routine_save', routine=QP)
        saved = (server.read(self.schedule), routine.profile(self.local))
        for invalid in (None, [], {}, {'launch': True}, {'kind': 'shell'}, {'tasks': []},
                        {'daily': 1}, {'weekly': 'true'}, {'tickets': None}, {'friend': []},
                        {'runs': True}, {'runs': 0}, {'limit': 1000}, {'level': 121},
                        {'target_level': 0}, {'version': -1}, {'amount': 10**12+1},
                        {'ascension': 5}, {'max_war': 99}, {'resource': 'a'*81}, {'stage': 10},
                        {'skills': [1,1]}, {'target_skills': [1,1,False]}, {'skills': [1,1,11]},
                        {'inventory': {'骨': -1}}, {'inventory': {'QP': True}}, {'inventory': []},
                        {'inventory': {str(n): 1 for n in range(301)}}):
            cfg = dict(login=True, **invalid) if invalid and 'launch' not in invalid else invalid
            for op in ('preview', 'routine_save', 'routine_start', 'schedule'):
                with self.subTest(op=op, value=repr(invalid)[:90]):
                    self.post(op, routine=cfg, hour=6, status=400)
        self.assertEqual((server.read(self.schedule), routine.profile(self.local)), saved)
        self.assertFalse(self.batch.exists())
        self.start.assert_not_called()

    def test_bad_inputs_get_http_errors_without_side_effects(self):
        for action in ('preview', 'routine_start', 'routine_save', 'guide_update', 'guide_preview',
                       'schedule', 'device', 'unknown', None):
            with self.subTest(action=action):
                self.post(action, status=400)
        self.post('save', config={'story_claims': 'false'}, status=400)
        self.post('save', config={'story_claims': True, 'apples': ['quartz']}, status=400)
        self.assertFalse(settings.CONFIG.exists())
        self.post('save', config={'story_claims': True})
        self.assertTrue(server.snapshot()['config']['story_claims'])
        self.assertFalse(self.batch.exists())
        self.start.assert_not_called()

    def test_failed_plan_is_viewable_but_never_dispatched(self):
        bad = dict(QP, resource='未知虚构掉落物')
        preview = self.post('preview', routine=bad)['plan']
        self.assertFalse(preview['ok'])
        self.assertTrue(preview['reason'])
        self.post('routine_save', routine=bad, status=400)
        self.post('routine_start', routine=bad, status=400)
        self.assertFalse(self.batch.exists())
        self.assertFalse(routine.profile(self.local))
        self.start.assert_not_called()

    def test_catalog_event_preview_update_expiry_and_version(self):
        result = self.post('catalog')
        self.assertTrue(result['catalog']['limited'])
        self.assertIn('QP', result['catalog']['resources'])
        self.assertNotIn('quests', result['catalog'])
        self.assertEqual(result['guides'], [])
        parsed = self.post('guide_preview', guide=GUIDE)['preview']
        self.assertEqual(parsed['windows'], {'port':'开放中'})
        self.assertFalse(self.post('catalog')['guides'])
        for guide in (None, dict(GUIDE, server='JP'), dict(GUIDE, version=True),
                      dict(GUIDE, stages=[dict(STAGE, tap=[10,10])]),
                      dict(GUIDE, sources=['file:///local']), dict(GUIDE, name='圣晶石召唤')):
            for op in ('guide_preview','guide_update'):
                with self.subTest(op=op, guide=guide):
                    self.post(op, guide=guide, status=400)
        self.post('guide_update', guide=GUIDE)
        self.post('guide_update', guide=GUIDE, status=400)
        self.assertEqual(self.post('catalog')['guides'], [GUIDE])
        cfg = dict(REQUEST, kind='event')
        task = self.post('preview', routine=cfg)['plan']['tasks'][0]
        self.assertEqual((task['quest'],task['runs'],task['ap']), (STAGE['quest'],3,40))
        for change in ({'version': 2}, {'stage': 'another'}, {'event': 'missing'}):
            self.post('routine_start', routine={**cfg, **change}, status=400)
        self.post('guide_update', guide=dict(GUIDE, version=2))
        self.post('routine_start', routine=cfg, status=400)
        cfg['version'] = 2
        event_guides.datetime.now.return_value = CLOSES
        self.post('routine_start', routine=cfg, status=400)
        self.start.assert_not_called()
        event_guides.datetime.now.return_value = OPENS
        self.post('routine_start', routine=cfg)
        self.assertEqual(server.read(self.batch)['tasks'], [dict(task, version=2)])

    def test_discovery_device_change_and_reset_suspend_schedule(self):
        self.arm()
        self.post('discover', adb=[], status=400)
        self.post('discover', manager=7, status=400)
        self.online.assert_not_called()
        result = self.post('discover')['devices']
        self.assertEqual(result['current'], self.device)
        choice, = result['devices']
        self.assertEqual(choice['serial'], 'emulator-5562')
        for invalid in (None, dict(choice, serial='192.0.2.1:5555'),
                        dict(choice, serial='emulator-5564'), dict(choice, command='run')):
            self.post('device', device=invalid, status=400)
        self.assertFalse(self.paused.exists())
        self.assertFalse(devices.PROFILE.exists())
        self.assertEqual(self.post('device', device=choice)['device']['serial'], choice['serial'])
        self.assertTrue(devices.PROFILE.exists())
        self.assertTrue(server.snapshot()['schedule']['paused'])
        self.arm()
        self.assertFalse(self.paused.exists())
        self.assertEqual(self.post('device_reset')['device'], self.device)
        self.assertFalse(devices.PROFILE.exists())
        self.assertTrue(self.paused.exists())

    def test_busy_blocks_device_switch_schedule_and_launch(self):
        self.arm()
        old = server.read(self.schedule)
        server.worker = SimpleNamespace(poll=lambda: None)
        for action in ('device','device_reset','launch','routine_start','schedule'):
            response = self.post(action, device=self.device, routine={'daily':True}, hour=9, status=400)
            self.assertIn('占用', response['message'])
        self.assertTrue(self.post('preview', routine=QP)['plan']['ok'])
        server.scheduled_tick(NOW)
        self.assertEqual(server.read(self.schedule), old)
        self.assertFalse(self.batch.exists())
        self.start.assert_not_called()
        self.run.assert_not_called()
        self.post('stop')
        self.assertTrue(self.stop.exists())

    def test_launch_only_uses_fixed_recovery_command_and_reports_failure(self):
        self.run.side_effect = None
        for code, ok in ((1,True), (0,False), (0,True)):
            self.run.return_value = SimpleNamespace(returncode=code,
                stdout=json.dumps(dict(ok=ok, message='模拟启动')).encode())
            self.post('launch', status=200 if ok and not code else 400)
            self.assertEqual(self.run.call_args.args[0], [server.sys.executable,'recovery.py','--launch'])
            self.assertEqual(self.run.call_args.kwargs['cwd'], self.root)
            self.assertFalse(self.run.call_args.kwargs.get('shell'))
        self.start.assert_not_called()


class Schedule(Isolated):
    def test_rearm_and_toggle_keep_todays_reservation_per_device(self):
        self.arm()
        self.assertEqual(server.snapshot()['schedule']['next'],'今天空闲时补跑')
        server.scheduled_tick(NOW)
        self.arm(weekly=True)
        server.scheduled_tick(NOW)
        self.assertEqual(server.snapshot()['schedule']['next'],'明天 04:00')
        self.post('schedule_off')
        self.assertEqual(server.snapshot()['schedule']['next'],'未启用')
        self.assertTrue(server.snapshot()['schedule']['ranToday'])
        self.arm()
        server.scheduled_tick(NOW)
        self.start.assert_called_once()
        with patch.object(devices,'current',return_value=dict(self.device,serial='emulator-5570')):
            self.assertTrue(server.snapshot()['schedule']['paused'])
            self.assertFalse(server.snapshot()['schedule']['ranToday'])
            self.arm()
            self.assertFalse(server.snapshot()['schedule']['ranToday'])
            server.scheduled_tick(NOW)
        self.arm()
        server.scheduled_tick(NOW)
        self.assertEqual(self.start.call_count,2)
        self.assertTrue(server.snapshot()['schedule']['ranToday'])
        routine.datetime.now.return_value=NOW+timedelta(days=1)
        self.assertFalse(server.snapshot()['schedule']['ranToday'])
        server.scheduled_tick(NOW+timedelta(days=1))
        self.assertEqual(self.start.call_count,3)

    def test_schedule_next_label_uses_local_date_and_game_day(self):
        self.post('schedule',routine={'login':True},hour=6)
        self.assertEqual(server.snapshot()['schedule']['next'],'今天 06:00')
        server.scheduled_tick(NOW+timedelta(hours=2))
        self.assertEqual(server.snapshot()['schedule']['next'],'明天 06:00')
        routine.datetime.now.return_value=NOW+timedelta(days=1,seconds=-1)
        self.assertTrue(server.snapshot()['schedule']['ranToday'])
        self.assertEqual(server.snapshot()['schedule']['next'],'今天 06:00')
        self.paused.touch()
        self.assertEqual(server.snapshot()['schedule']['next'],'已暂停')
        self.assertEqual(self.start.call_count,1)

    def test_schedule_only_repeats_opted_in_steps(self):
        for hour in (3,24,4.0,'4',True,None):
            self.post('schedule', routine={'login':True}, hour=hour, status=400)
        self.post('schedule', routine=QP, hour=6, status=400)
        self.assertFalse(self.schedule.exists())
        self.post('routine_save', routine=QP)
        self.arm(**QP, login=True, launch=True)
        saved = server.read(self.schedule)
        self.assertEqual(saved['config'],
                         routine.validate(dict(daily=True,login=True,launch=True,limit=2)))
        self.assertEqual(saved['settings'], settings.validate({}))
        self.assertEqual(saved['device'], self.device)
        settings.write(dict(mode='farm',quest='test',runs=10))
        server.scheduled_tick(NOW)
        self.assertEqual(server.read(self.batch)['tasks'], [])
        self.assertEqual(routine.profile(self.local), routine.validate(QP))
        self.post('schedule_off')
        self.assertFalse(self.schedule.exists())
        self.assertTrue(self.batch.exists())
        self.assertFalse(self.stop.exists())
        server.scheduled_tick(NOW+timedelta(days=1))
        self.start.assert_called_once()

    def test_rollover_and_reservation_before_launch(self):
        self.arm()
        before = NOW-timedelta(seconds=1)
        self.assertEqual(routine.day(before), '2026-08-02')
        self.assertEqual(routine.day(NOW), '2026-08-03')
        server.scheduled_tick(before)
        self.assertFalse(self.batch.exists())
        self.start.assert_not_called()
        self.start.side_effect = OSError('synthetic launch failure')
        with self.assertRaises(OSError):
            server.scheduled_tick(NOW)
        self.assertEqual(server.read(self.schedule)['last'], routine.day(NOW))
        self.start.side_effect = None
        server.scheduled_tick(NOW+timedelta(hours=18))
        self.start.assert_called_once()
        tomorrow = NOW+timedelta(days=1)
        routine.datetime.now.return_value = tomorrow
        server.scheduled_tick(tomorrow)
        self.assertEqual(self.start.call_count, 2)
        self.assertEqual(server.read(self.batch)['day'], routine.day(tomorrow))

    def test_stop_pause_and_manual_handoff_block_the_scheduler(self):
        self.arm()
        for marker in (self.stop, self.paused, self.root/'HANDOFF'):
            with self.subTest(marker=marker.name):
                marker.touch()
                server.scheduled_tick(NOW)
                self.start.assert_not_called()
                self.assertEqual(server.read(self.schedule)['last'], '')
                paused = server.snapshot()['schedule']['paused']
                marker.unlink()
                self.assertTrue(paused)
        self.post('stop')
        self.assertTrue(self.stop.exists())
        self.assertTrue(self.paused.exists())
        self.stop.unlink()
        server.scheduled_tick(NOW)
        self.start.assert_not_called()
        self.arm()
        self.assertFalse(self.paused.exists())
        server.scheduled_tick(NOW)
        self.start.assert_called_once()

    def test_stop_arriving_during_dispatch_prevents_process_creation(self):
        self.arm()
        with patch.object(routine, 'dispatch', side_effect=lambda *a, **kw: self.stop.touch()):
            server.scheduled_tick(NOW)
        self.start.assert_not_called()
        self.assertTrue(self.stop.is_file())

    def test_guard_against_device_or_settings_drift_and_recent_failed_run(self):
        self.arm()
        with patch.object(devices,'current',return_value=dict(self.device,serial='emulator-5570')):
            with self.assertRaisesRegex(ValueError, '设备'):
                server.scheduled_tick(NOW)
        settings.write(dict(apples=['gold']))
        with self.assertRaisesRegex(ValueError, '配置'):
            server.scheduled_tick(NOW)
        settings.write({})
        folder = self.local/'routine_run'
        folder.mkdir()
        updated = server.read(self.schedule)['armed']+1
        save(folder/'status.json', dict(updated=updated,status='已停止'))
        with self.assertRaisesRegex(ValueError, '上次任务'):
            server.scheduled_tick(NOW)
        self.start.assert_not_called()
        self.assertFalse(self.batch.exists())
        self.assertEqual(server.read(self.schedule)['last'], '')
        save(folder/'status.json', dict(updated=updated,status='已完成'))
        server.scheduled_tick(NOW)
        self.start.assert_called_once()

    def test_scheduler_turns_validation_error_into_a_persistent_pause(self):
        self.arm()
        settings.write(dict(apples=['copper']))
        # Exit at the second clock tick without leaving a thread behind.
        with patch.object(server.time, 'sleep', side_effect=[None,StopIteration]):
            with self.assertRaises(StopIteration):
                server.scheduler()
        self.assertTrue(self.paused.exists())
        self.assertIn('暂停', (self.root/'grind.log').read_text('utf8'))
        settings.write({})
        server.scheduled_tick(NOW)
        self.start.assert_not_called()


class BatchBoundaries(Isolated):
    def test_malformed_history_does_not_hide_controls_or_create_completions(self):
        for old in ('invalid',{'entry':None},{'entry':{'kind':'friend','status':'已完成'}}):
            save(self.local/'routine_today.json',dict(day=routine.day(),devices={self.device['serial']:old}))
            self.assertEqual(server.snapshot()['today']['items'],[])

    def test_today_consolidates_runs_without_guessing_results_or_crossing_devices(self):
        b=self.new_batch(dict(login=True,launch=True))
        server.worker=SimpleNamespace(poll=lambda: None)
        entry,=server.snapshot()['today']['items']
        self.assertEqual((entry['kind'],entry['status']),('launch','进行中'))
        b.launched('启动成功')
        server.worker=None
        launch,login=server.snapshot()['today']['items']
        self.assertEqual((launch['status'],login['status']),('已完成','待核实'))
        b.finished('模拟失败')
        self.assertEqual(server.snapshot()['today']['items'][-1]['status'],'失败')
        self.new_batch(dict(friend=True)).finished('','手动接管')
        self.assertEqual(server.snapshot()['today']['items'][-1]['status'],'已停止')
        self.new_batch(dict(login=True)).finished('','临时停止')
        items=server.snapshot()['today']['items']
        self.assertEqual([i['kind'] for i in items],['launch','friend','login'])
        self.assertEqual(items[-1]['detail'],'临时停止')
        with patch.object(devices,'current',return_value=dict(self.device,serial='emulator-5570')):
            self.assertFalse(server.snapshot()['today']['items'])
        self.assertEqual(server.snapshot()['today']['items'],items)
        routine.datetime.now.return_value=NOW+timedelta(days=1)
        b.finished('过期结果')
        self.assertFalse(server.snapshot()['today']['items'])

    def new_batch(self, cfg):
        self.post('routine_start', routine=cfg)
        session = new_session(self.local)
        session.begin()
        return Batch(settings.load(),session,Mock(),self.local)

    def test_batch_caps_runs_and_snapshot_prefers_the_active_batch(self):
        save(self.root/'status.json',dict(updated=1,quest='旧主线'))
        batch = self.new_batch(QP)
        self.assertEqual(batch.job['runs'], 2)
        self.assertEqual(batch.task['runs'], 5)
        batch.session.pulse(force=True)
        server.worker = SimpleNamespace(poll=lambda: None)
        state = server.snapshot()
        self.assertTrue(state['status']['routine'])
        self.assertEqual(state['status']['farm']['runs'],2)
        self.assertEqual(state['report']['limit'],2)
        self.assertTrue(state['events'])
        self.assertNotEqual(state['status']['quest'],'旧主线')
        for n in (1,2):
            batch.job['phase']='battle'
            self.assertTrue(batch.allow('下一步'))
            batch.sent('下一步')
            self.assertEqual(server.snapshot()['report']['done'], n)
        self.assertEqual(batch.left, 0)
        entry,=server.snapshot()['today']['items']
        self.assertEqual((entry['kind'],entry['status'],entry['detail']),('farm','已完成','结算 2/2 次'))
        self.assertFalse(batch.allow('指定关卡'))
        self.assertFalse(batch.allow('开始战斗'))

    def test_rollover_blocks_fresh_taps_even_after_selecting_a_quest(self):
        batch = self.new_batch(QP)
        self.assertTrue(batch.allow('指定关卡'))
        routine.datetime.now.return_value = NOW+timedelta(days=1)
        self.assertTrue(batch.reason())
        self.assertFalse(batch.allow('指定关卡'))
        batch.job['phase'] = 'selected'
        self.assertFalse(batch.allow('开始战斗'))
        self.assertIn('跨日',batch.prepare(('开始战斗',694,386)))

    def test_sent_battle_can_settle_after_rollover_but_never_retry(self):
        batch = self.new_batch(QP)
        batch.sent('指定关卡',0)
        rows = [('队伍确认',652,19),('战斗开始',694,386)]
        action = ('开始任务',694,386)
        im = IM.copy()
        im[26:34,275:284] = (5,188,250)
        self.assertEqual(batch.observe(rows,[action],1,im),([action],''))
        batch.sent(action[0],1)
        self.assertEqual(batch.observe(rows,[action],3,im),([],''))
        self.assertEqual(batch.observe(rows,[action],7,im),([action],''))
        self.assertTrue(batch.allow(action[0]))
        routine.datetime.now.return_value = NOW+timedelta(days=1)
        self.assertFalse(batch.allow(action[0]))
        self.assertIn('跨日',batch.prepare(action))
        self.assertFalse(batch.reason())
        batch.observe([('战斗场次',492,18)],[],9,IM)
        self.assertEqual(batch.job['phase'],'battle')
        self.assertTrue(batch.allow('下一步'))
        batch.sent('下一步')
        self.assertEqual(batch.report['done'],1)
        self.assertFalse(batch.allow('指定关卡'))

    def test_incomplete_or_unreadable_progress_never_invents_work(self):
        for kind, rows in [('weekly', []),('weekly',['击败30个敌人']),
                           ('weekly',['完成任意关卡5次 1/5 2/7']),
                           ('daily',['通关1次关卡 0/1','通关2次关卡 1/2']),
                           ('daily',['通关指定关卡 0/3'])]:
            with self.subTest(kind=kind, rows=rows), patch.object(planner,'plan') as plan:
                jobs, note = routine.follow_up(kind,rows,12)
                self.assertEqual(jobs, [])
                self.assertTrue(note)
                plan.assert_not_called()
        for kind, rows in [('weekly',['完成任意关卡5次 2/5']),('daily',['通关3次关卡 0/3'])]:
            with self.subTest(kind=kind):
                jobs, _ = routine.follow_up(kind,rows,3)
                self.assertEqual(jobs[-1], 'check_'+kind)
                self.assertEqual(sum(j['runs'] for j in jobs[:-1]),3)
                self.assertFalse(routine.follow_up(kind,rows,0)[0])
                self.assertFalse(routine.follow_up(kind,rows,3,recheck=True)[0])

    def test_weekly_without_counters_cannot_create_a_route(self):
        batch = self.new_batch({'weekly':True})
        with patch.object(planner,'plan') as plan:
            batch._reward_done(routine_rewards.Decision('done',weekly=['完成任意关卡5次']))
            plan.assert_not_called()
        self.assertFalse(batch.task)
        self.assertFalse(batch.todo)
        self.assertFalse(batch.allow('指定关卡'))
        self.assertEqual(batch.report['done'],0)
        self.assertTrue(any('进度' in s for s in batch.notes))


class Story(Isolated):
    def setUp(self):
        super().setUp()
        self.claims = StoryClaims(self.local,'unit-a',Mock())
        self.seconds = 0

    def step(self, screen, label=None):
        self.seconds += 3
        actions, warning = self.claims.decide(*screen,self.seconds)
        self.assertFalse(warning,warning)
        self.assertEqual([a[0] for a in actions], [label] if label else [])
        if actions:
            self.assertFalse(self.claims.prepare())
            self.claims.sent(label,self.seconds)

    def test_map_must_be_unobstructed_and_still_current(self):
        for rows in (MAP[:-1], MAP[1:], MAP+[('关闭',62,29)], MAP+[('确认支付',489,311)]):
            self.assertFalse(self.claims.begin(rows,0))
        self.assertTrue(self.claims.begin(MAP,0))
        actions, warning = self.claims.decide(MAP+[('是否继续',374,193)],IM,1)
        self.assertFalse(actions)
        self.assertTrue(warning)

    def test_claim_only_then_remember_completed_tabs_across_restarts(self):
        d = panel('daily', [(f'通关{n}次关卡',n,n,'已自动领取') for n in (1,2,3)],'4/4')
        w = panel('weekly',[('击败30个敌人',30,30,'可领取')],'6/7',True)
        done = panel('weekly',[('击败30个敌人',30,30,'已领取')],'7/7')
        with patch.object(planner,'plan', side_effect=AssertionError('story must not farm')):
            self.assertTrue(self.claims.begin(MAP,1))
            self.step((MAP,IM),'主线查看御主任务')
            self.step(d,'查看日常任务')
            self.step(d)
            self.step(d,'查看周常任务')
            self.step(w,'领取御主任务')
            self.step(done)
            self.step(done,'关闭御主任务')
        self.assertFalse(self.claims.active)
        self.assertFalse(self.claims.begin(MAP,500))
        again = StoryClaims(self.local,'unit-a',Mock())
        self.assertFalse(again.begin(MAP,500))
        self.assertEqual(StoryClaims(self.local,'unit-b',Mock()).due(500), ['daily','weekly'])
        routine_rewards.datetime.now.return_value = NOW+timedelta(days=1)
        self.assertEqual(again.due(500), ['daily'])
        routine_rewards.datetime.now.return_value = NOW+timedelta(days=7)
        self.assertEqual(again.due(500), ['daily','weekly'])
        self.assertFalse(self.batch.exists())
        self.start.assert_not_called()

    def test_empty_completed_filter(self):
        self.assertTrue(self.claims.begin(MAP,5))
        self.step((MAP,IM),'主线查看御主任务')
        d=panel('daily',[],'3/3')
        d[0].extend([('可领取',707,128),('未找到对应目标',544,298)])
        self.step(d,'查看日常任务')
        self.step(d)
        self.assertNotIn('daily',self.claims.due(8))

    def test_empty_claim_filter(self):
        self.assertTrue(self.claims.begin(MAP,4))
        self.step((MAP,IM),'主线查看御主任务')
        d=panel('daily',[],'2/3')
        d[0].extend([('可领取',707,128),('未找到对应目标',544,298)])
        self.step(d,'查看日常任务')
        self.step(d)
        self.assertNotIn('daily',self.claims.data)
        self.assertNotIn('daily',self.claims.due(4))
        self.assertIn('daily',self.claims.due(5))

    def test_incomplete_tab_waits_three_wins_and_forbids_nonclaim_actions(self):
        self.assertTrue(self.claims.begin(MAP,4))
        self.step((MAP,IM),'主线查看御主任务')
        self.assertFalse(self.claims.decide(MAP,IM,4)[0])
        d = panel('daily',[(f'通关{n}次关卡',0,n,'') for n in (1,2,3)],'0/4')
        w = panel('weekly',[('击败30个敌人',30,30,'已领取')],'7/7')
        self.step(d,'查看日常任务')
        self.step(d)
        self.step(d,'查看周常任务')
        self.step(w)
        self.step(w,'关闭御主任务')
        self.assertFalse(self.claims.begin(MAP,6))
        self.assertTrue(self.claims.begin(MAP,7))
        self.assertEqual(self.claims.queue, ['daily'])
        self.assertFalse(self.batch.exists())


class PromoRoutes(Isolated):
    def setUp(self):
        super().setUp()
        self.task = next(t for t in planner.catalog()['quests']
                         if t['quest']=='每日替换 剑之修炼场 极级')
        self.title = '【纪念活动】'+self.task['quest']
        self.heading = [('关闭',66,20),('每日任务',651,23)]

    def route(self, *, title=None, level='等级80', ap='AP20', split=False, extra=()):
        name = title or self.title
        names = [(name,504,115)] if not split else [(name[:-2],504,115),(name[-2:],614,116)]
        rows = self.heading+names+[(ap,444,157),(level,696,110),*extra]
        action, _ = Route(self.task).decide(rows)
        return action

    def test_half_ap_requires_matching_offer_level_title_and_verified_page(self):
        self.assertEqual(self.route(), ('指定关卡',504,126))
        self.assertEqual(self.route(ap='AP40'), ('指定关卡',504,126))
        for changes in (dict(ap='AP19'),dict(ap='AP21'),dict(level=''),dict(level='等级800'),
                        dict(title=self.task['quest']),dict(title=self.title.replace('剑','枪')),
                        dict(extra=[('AP20',455,145)]),dict(extra=[('尚未解锁',590,137)]),
                        dict(extra=[('确认',378,269)]),dict(extra=[('圣晶石召唤',573,104)])):
            with self.subTest(changes=changes):
                self.assertNotEqual((self.route(**changes) or ('',))[0], '指定关卡')
        self.heading = [('关闭',66,20),('剑之修炼场',651,23)]
        self.assertNotEqual((self.route() or ('',))[0], '指定关卡')

    def test_ocr_can_split_the_promotion_title_from_difficulty(self):
        self.assertEqual(self.route(split=True), ('指定关卡',504,126))
        other = self.title.replace('极级','初级')
        self.assertNotEqual((self.route(title=other,split=True) or ('',))[0], '指定关卡')

    def test_terminal_advertisement_only_allows_navigation_below_the_banner(self):
        rows = [('终端',723,17),('圣晶石召唤',556,110),('迦勒底之门',508,208)]
        self.assertEqual(Route(self.task).decide(rows)[0],('前往副本入口',508,208))
        for changed in (rows[:-1],rows+[('支付',502,190)],rows[:-1]+[('迦勒底之门',508,108)]):
            self.assertIsNone(Route(self.task).decide(changed)[0])


if __name__ == '__main__':
    unittest.main()
