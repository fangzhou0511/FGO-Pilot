"""Local control plane. No arbitrary file serving or execution of user commands."""
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import settings
import routine
from session_state import save
from event_guides import Guides
from support_book import Book, stop_stamp
from farm import Farm
from roster import Roster

ROOT = settings.ROOT
LOCAL = settings.LOCAL
STATIC = {'index.html':'text/html', 'app.js':'text/javascript', 'style.css':'text/css', 'crest.svg':'image/svg+xml',
          'companions.webp':'image/webp', 'avalon.webp':'image/webp'}
TOKEN = secrets.token_urlsafe(32)
LOCK = threading.Lock()
worker = None


def read(path):
    try:
        return json.loads(path.read_text('utf-8-sig'))
    except (OSError, ValueError):
        return {}


def tail(path, number=60):
    try:
        with path.open('rb') as f:
            f.seek(max(0, f.seek(0, 2)-64000))
            return f.read().decode('utf8','replace').splitlines()[-number:]
    except OSError:
        return []


def busy():
    if worker is not None and worker.poll() is None:
        return True
    if sys.platform == 'win32':
        import msvcrt
        with (ROOT/'grind.lock').open('a+b') as f:
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                return True
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    return False


def snapshot():
    status = read(ROOT/'status.json')
    op = read(LOCAL/'operation.json')
    if op.get('updated', 0)>status.get('updated', 0):
        status=dict(op,operation=True)
    batch=read(LOCAL/'routine_run'/'status.json')
    if batch.get('updated',0)>status.get('updated',0):
        status=dict(batch,routine=True)
    status['running'] = busy()
    if not status['running'] and status.get('status')=='运行中':
        status.update(status='已停止', reason='进程已退出，请检查日志')
    events = []
    for line in tail((LOCAL/'routine_run' if status.get('routine') else ROOT)/'events.jsonl'):
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    cfg = settings.load()
    # A newly marked quest is a future job. Never graft it onto the previous run.
    farm_job, farm_reason={},''
    if cfg['mode']=='farm':
        try:
            farm=Farm(cfg,LOCAL)
            farm_reason=farm.reason()
            if farm.ready():farm_job=farm.job
        except (ValueError,OSError,TypeError,KeyError,AttributeError):
            farm_reason='标记记录异常，请重新标记关卡'
    schedule=read(LOCAL/'schedule.json')
    paused=(LOCAL/'schedule-paused').exists() or (ROOT/'STOP').exists() or (ROOT/'HANDOFF').exists()
    device_key=''
    if schedule or (LOCAL/'routine_today.json').exists() or (LOCAL/'schedule_days.json').exists():
        from emulator_profiles import current
        try:device_key=routine.device_key(current())
        except (OSError,ValueError):pass
    if device_key and (not schedule.get('device') or routine.device_key(schedule['device'])!=device_key):
        # The re-arm confirmation concerns the currently selected device.
        if schedule.get('enabled'):paused=True
        schedule['last']=read(LOCAL/'schedule_days.json').get(device_key,'')
    live_run=batch.get('run') if status.get('routine') and status['running'] and batch.get('status')=='运行中' else ''
    try:
        directory=dict(Book(LOCAL).public(),stopStamp=stop_stamp(ROOT))
    except (OSError,ValueError,ImportError):
        directory=None
    try:
        preview_at=(ROOT/'preview.jpg').stat().st_mtime
    except OSError:
        preview_at=None
    return dict(status=status, bondTotals=read(LOCAL/'bond_totals.json'), config=cfg, directory=directory,previewAt=preview_at,
                farmJob=farm_job,farmReason=farm_reason,ui=read(LOCAL/'ui.json'),
                routine=routine.profile(LOCAL),report=read(LOCAL/'routine_report.json'),
                today=routine.today(LOCAL,device_key,live_run),schedule=routine.schedule_view(schedule,paused),
                roster=Roster(LOCAL).entries(), token=TOKEN,
                logs=tail(ROOT/'grind.log'), events=events, preview=preview_at is not None)


def _start(args):
    global worker
    with (ROOT/'errors.txt').open('ab') as err:
        worker=subprocess.Popen([sys.executable,*args],cwd=ROOT,stderr=err,stdout=err,
                                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))


def _retain_schedule_days():
    """Keep reservations across disable/re-enable or switching a plan to another device."""
    old=read(LOCAL/'schedule.json')
    path=LOCAL/'schedule_days.json'
    today=routine.day()
    reserved={key:d for key,d in read(path).items() if d==today}
    if old.get('last')==today and old.get('device'):
        reserved[routine.device_key(old['device'])]=today
        save(path,reserved)
    return reserved


def scheduled_tick(now=None):
    with LOCK:
        path=LOCAL/'schedule.json'
        schedule=read(path)
        if (not routine.due(schedule,now) or busy() or (ROOT/'STOP').exists()
                or (LOCAL/'schedule-paused').exists() or (ROOT/'HANDOFF').exists()):
            return
        from emulator_profiles import current
        # The daily batch supplies its own quest, mode and run count.
        def daily_settings(cfg):
            return {k:v for k,v in cfg.items() if k not in ('mode','quest','runs','story_claims')}
        if schedule['device']!=current() or daily_settings(schedule['settings'])!=daily_settings(settings.load()):
            raise ValueError('设备或资源配置已变更，请重新启用定时任务')
        report=read(LOCAL/'routine_run'/'status.json')
        if report.get('updated',0)>schedule['armed'] and report.get('status')!='已完成':
            raise ValueError('上次任务未正常结束，请核实后重新启用')
        # Reserve this date before creating the process, including on crashes.
        schedule['last']=routine.day(now)
        save(path,schedule)
        routine.dispatch(schedule['config'],LOCAL,device=schedule['device'])
        if not (ROOT/'STOP').exists():_start(['auto_grind.py','--routine'])


def scheduler():
    while True:
        time.sleep(30)
        try:scheduled_tick()
        except Exception as exc:
            LOCAL.mkdir(exist_ok=True)
            (LOCAL/'schedule-paused').touch()
            with (ROOT/'grind.log').open('a',encoding='utf8') as f:
                print('定时任务暂停',str(exc) if isinstance(exc,ValueError) else type(exc).__name__,file=f)


_ce_cache={}


def plan_library(body):
    """Page-scoped drafts, separate from the active plan, farm marker and schedule."""
    scope=body.get('scope')
    if scope not in ('task','routine'):
        raise ValueError('请选择关卡或日常方案')
    path=LOCAL/('plans_'+scope+'.json')
    catalog=json.loads(path.read_text('utf8')) if path.exists() else dict(revision='',plans=[])
    if body['action']=='plan_list':
        return dict(**catalog,message='已读取本机方案')
    if body.get('revision')!=catalog['revision']:
        raise ValueError('方案已在其他窗口更新，请重新打开我的方案')
    name=body.get('name')
    if not isinstance(name,str) or not 1<=len(name.strip())<=32 or not name.isprintable():
        raise ValueError('请输入 1 至 32 个字符的方案名称')
    name=name.strip()
    plans=[p for p in catalog['plans'] if p['name']!=name]
    if body['action']=='plan_put':
        plan=body.get('plan')
        if scope=='task':
            keys=settings.PAGES['task']
            if not isinstance(plan,dict) or set(plan)!=keys:
                raise ValueError('关卡方案只能包含本页选项')
            cfg=settings.validate(plan)
            if cfg['mode']=='farm' and not cfg['quest']:
                raise ValueError('请填写指定关卡名称')
            plan={k:cfg[k] for k in keys}
        else:
            plan=routine.validate(plan)
            check=routine.plan(plan,LOCAL)
            if not check['ok']:raise ValueError(check['reason'] or '无法生成日常计划')
        plans.insert(0,dict(name=name,plan=plan))
        if len(plans)>40:raise ValueError('本页已有 40 个方案，请先删除不再使用的方案')
    elif len(plans)==len(catalog['plans']):
        raise ValueError('此方案不存在，请刷新')
    LOCAL.mkdir(exist_ok=True)
    updated=dict(revision=secrets.token_hex(12),plans=plans)
    save(path,updated)
    return dict(**updated,message='本机方案已更新')


def command(body):
    global worker
    if not isinstance(body,dict):
        raise ValueError('无效请求')
    action=body.get('action')
    if action=='stop':
        (ROOT/'STOP').write_text('console', encoding='ascii')
        if (LOCAL/'schedule.json').exists():(LOCAL/'schedule-paused').touch()
        return dict(message='已发送急停，请等待进程退出')
    with LOCK:
        roster=Roster(LOCAL)
        if action in ('plan_list','plan_put','plan_remove'):
            return plan_library(body)
        if action=='ui_pref':
            key,value=body.get('key'),body.get('value')
            if not ((key=='simple' and type(value) is bool) or (key=='roster' and value in ('grid','list'))):
                raise ValueError('无效的界面偏好')
            LOCAL.mkdir(exist_ok=True)
            path=LOCAL/'ui.json'
            save(path,{**read(path),key:value})
            return dict(message='显示偏好已保存')
        if action=='device_check':
            import emulator_profiles
            return dict(check=emulator_profiles.check_foreground(),message='已核对当前设备')
        if action=='bond_plan':
            import bond
            cfg=settings.validate(body['config'])
            return dict(bondPlan=bond.plan(roster,cfg,read(LOCAL/'bond_totals.json')),message='羁绊计划已生成')
        if action=='catalog':
            from routine_planner import catalog
            data=catalog()
            data.pop('quests',None)
            return dict(catalog=data,guides=list(Guides(LOCAL).read().values()),message='已读取资料')
        if action=='discover':
            import emulator_profiles
            result=emulator_profiles.discover(body.get('adb',''),body.get('manager',''))
            return dict(devices=result,message='设备列表已更新')
        if action=='guide_preview':
            return dict(preview=Guides(LOCAL).preview(body['guide']),message='已校验格式及开放时间')
        if action=='guide_update':
            return dict(preview=Guides(LOCAL).update(body['guide']),message='已更新本机攻略，请重新预览关卡')
        if action in ('preview','routine_save'):
            cfg=routine.validate(body['routine'])
            result=routine.plan(cfg,LOCAL)
            if action=='routine_save':
                if not result['ok']:raise ValueError(result['reason'])
                LOCAL.mkdir(exist_ok=True)
                save(LOCAL/'routine.json',cfg)
            return dict(plan=result,message='已保存为默认日常，定时任务保持不变' if action=='routine_save' else '已生成计划')
        if action=='schedule_off':
            _retain_schedule_days()
            (LOCAL/'schedule.json').unlink(missing_ok=True)
            return dict(message='已关闭定时任务，当前任务不变')
        if action in ('save','save_page'):
            cfg=(settings.page_update(body['page'],body['changes'],body['base'])
                 if action=='save_page' else settings.validate(body['config']))
            if action=='save' or body['page']=='team' or body['changes'].get('auto_train'):
                known={u['id']:u for u in roster.entries()}
                for uid in cfg['team']+cfg['train_ids']:
                    if uid not in known or not roster._allowed(known[uid],cfg):
                        raise ValueError('队伍或强化名单与可用从者不一致')
            settings.write(cfg)
            if action=='save_page':
                return dict(message='本页已保存',saved={k:cfg[k] for k in body['changes']})
            return dict(message='已保存，新设置将在下次任务生效')
        cfg=settings.load()
        if action=='recommend':
            result=roster.suggest(cfg,read(ROOT/'status.json'))
            return dict(message=result['reason'],team=result['team'])
        if busy():
            raise ValueError('当前有任务占用模拟器，请先停止')
        if action=='ce_save':
            import base64
            goal=body.get('goal')
            token=body.get('token')
            if goal not in settings.BONUSES or not isinstance(token,str) or token not in _ce_cache:
                raise ValueError('请重新读取礼装')
            LOCAL.mkdir(exist_ok=True)
            path=LOCAL/f'ce-{goal}.png'
            tmp=path.with_suffix('.tmp')
            tmp.write_bytes(base64.b64decode(_ce_cache[token],validate=True))
            tmp.replace(path)
            _ce_cache.clear()
            return dict(message='已在本机登记礼装，请保存周回偏好。')
        if action in ('strength_list','ce_preview'):
            try:
                proc=subprocess.run([sys.executable,'operations.py',action],cwd=ROOT,
                                    capture_output=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
                options=json.loads(proc.stdout.splitlines()[-1]) if proc.returncode==0 and proc.stdout else []
            except (ValueError,subprocess.TimeoutExpired):
                options=[]
            if action=='ce_preview':
                _ce_cache.clear()
                if not options:raise ValueError('请检查急停和前台，完整显示助战列表再读取。')
                _ce_cache.update({secrets.token_hex(16):item for item in options})
                return dict(strips=_ce_cache.copy(),message='请对照游戏确认礼装效果和满破状态。')
            if not options:
                raise ValueError('请核对急停状态、设备和 FGO 前台，打开强化任务列表并完整显示目标行后重读。')
            return dict(options=options,message='请选择从者并核对剩余战斗次数。')
        if action=='follow_apply':
            stamp=stop_stamp(ROOT)
            if (ROOT/'HANDOFF').exists() or body.get('stopStamp')!=stamp:
                raise ValueError('暂停状态已变化或有待接手的任务，请先核实画面')
            book=Book(LOCAL)
            if book.device!=body.get('device') or book.ids!=body.get('baseline'):
                raise ValueError('设备或之前保存的选择已变化，请刷新后再试')
            book.configure(body.get('selected'))
            pending=book.pending()
            if not pending:
                return dict(message='已保存名单，没有需要新增关注的候选')
            _start(['support_job.py',book.device,stamp])
            return dict(message=f'已保存，正在核对 {len(pending)} 位候选')
        if action in ('device','device_reset','schedule'):
            import emulator_profiles
            if action=='schedule':
                schedule=routine.schedule_config(body['routine'],body['hour'])
                schedule.update(device=emulator_profiles.current(),settings=cfg,armed=time.time())
                LOCAL.mkdir(exist_ok=True)
                schedule['last']=_retain_schedule_days().get(routine.device_key(schedule['device']),'')
                save(LOCAL/'schedule.json',schedule)
                (LOCAL/'schedule-paused').unlink(missing_ok=True)
                (ROOT/'STOP').unlink(missing_ok=True)
                return dict(message='已更新定时，'+routine.schedule_view(schedule,(ROOT/'HANDOFF').exists())['next']+'。请保持控制台运行')
            profile=(emulator_profiles.select(body['device']) if action=='device' else emulator_profiles.reset())
            if (LOCAL/'schedule.json').exists():(LOCAL/'schedule-paused').touch()
            return dict(device=profile,message='当前设备 '+profile['serial']+'，请核对区服和账号')
        if action=='launch':
            (ROOT/'STOP').unlink(missing_ok=True)
            p=subprocess.run([sys.executable,'recovery.py','--launch'],cwd=ROOT,timeout=210,
                             capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            result=json.loads(p.stdout)
            if p.returncode or not result['ok']:raise ValueError(result['message'])
            return dict(message=result['message'])
        if action in ('start','routine_start') and cfg['overflow']=='auto':
            from overflow import load_refs
            if not load_refs(LOCAL,cfg['burn_count']):
                raise ValueError('请先按 README 保存种火及本批确认区样图，或改用暂停预设')
        if action=='routine_start':
            import emulator_profiles
            routine.dispatch(body['routine'],LOCAL,device=emulator_profiles.current())
            (ROOT/'STOP').unlink(missing_ok=True)
            _start(['auto_grind.py','--routine'])
            return dict(message='本轮已启动，请查看运行总览')
        if action=='rename':
            item={k:body[k] for k in ('id','name','class_name','role')}
            if any(not isinstance(v,str) or len(v)>80 for v in item.values()):
                raise ValueError('无效从者资料')
            roster.rename(**item,cost=body.get('cost'))
            return dict(message='已校正本地从者记录')
        if action not in ('start','scan','mark','train','compose'):
            raise ValueError('未知操作')
        if action=='start' and Farm(cfg).reason():
            raise ValueError(Farm(cfg).reason())
        if action=='train' and not cfg['auto_train']:
            raise ValueError('请先启用强化并保存名单')
        LOCAL.mkdir(exist_ok=True)
        (ROOT/'STOP').unlink(missing_ok=True)
        args=['auto_grind.py'] if action=='start' else ['operations.py',action]
        _start(args)
        return dict(message='任务已提交，请在概览查看进度和日志')


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, status=200, mime='application/json'):
        if isinstance(data,dict):
            data=json.dumps(data,ensure_ascii=False).encode('utf8')
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        host=self.headers.get('Host','')
        port=self.server.server_port
        return (host in (f'127.0.0.1:{port}',f'localhost:{port}')
                and self.headers.get('Origin', 'http://'+host)=='http://'+host
                and self.headers.get('Sec-Fetch-Site') in (None,'none','same-origin'))

    def do_GET(self):
        if not self.local():
            return self.reply({},403)
        path=urlsplit(self.path).path
        name='index.html' if path=='/' else path[1:]
        try:
            if path=='/api/state':
                return self.reply(snapshot())
            if name in STATIC:
                return self.reply((ROOT/'web'/name).read_bytes(),200,STATIC[name])
            if path=='/preview.jpg':
                return self.reply((ROOT/'preview.jpg').read_bytes(),200,'image/jpeg')
            if re.fullmatch(r'/portraits/[a-zA-Z0-9_-]{1,64}\.png',path):
                return self.reply((LOCAL/name).read_bytes(),200,'image/png')
        except OSError:
            pass
        except ValueError:
            return self.reply(dict(message='本地配置异常'),409)
        self.reply({},404)

    def do_POST(self):
        if self.path!='/api/command' or not self.local() or not secrets.compare_digest(
                self.headers.get('X-Pilot-Token','').encode(),TOKEN.encode()):
            self.close_connection=True
            self.reply({},403)
            # Closing a socket with unread data can reset the connection on
            # Windows before the client receives the 403. Discard only a
            # bounded, declared body, without parsing it or dispatching it.
            try:
                remaining=int(self.headers.get('Content-Length','0'))
                deadline=time.monotonic()+.2
                while 0<remaining<=65536:
                    timeout=deadline-time.monotonic()
                    if timeout<=0:break
                    self.connection.settimeout(timeout)
                    chunk=self.rfile.read1(remaining)
                    if not chunk:break
                    remaining-=len(chunk)
            except (OSError,ValueError):
                pass
            return
        try:
            length=int(self.headers['Content-Length'])
            if not 0<length<=65536 or self.headers.get_content_type()!='application/json':
                raise ValueError('请求格式错误')
            result=command(json.loads(self.rfile.read(length)))
            self.reply(dict(ok=True,**result))
        except (KeyError,TypeError,ValueError,OSError,RecursionError,subprocess.SubprocessError) as exc:
            self.reply(dict(ok=False,message=str(exc) if isinstance(exc,ValueError) else '操作失败，请检查输入和本地文件'),400)


if __name__=='__main__':
    os.chdir(ROOT)
    port=int(os.environ.get('PILOT_PORT',18765))
    with ThreadingHTTPServer(('127.0.0.1',port),Handler) as server:
        print(f'http://127.0.0.1:{server.server_port}/',flush=True)
        threading.Thread(target=scheduler,daemon=True).start()
        server.serve_forever()
