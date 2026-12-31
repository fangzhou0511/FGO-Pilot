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
from farm import Farm
from roster import Roster

ROOT = settings.ROOT
LOCAL = settings.LOCAL
STATIC = {'index.html':'text/html', 'app.js':'text/javascript', 'style.css':'text/css', 'orbit.svg':'image/svg+xml'}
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
        status.update(op)
    status['running'] = busy()
    if not status['running'] and status.get('status')=='运行中':
        status.update(status='已停止', reason='进程已退出，请检查日志')
    events = []
    for line in tail(ROOT/'events.jsonl'):
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    cfg = settings.load()
    if cfg['mode']=='farm':
        status['farm'] = read(LOCAL/'farm.json')
    else:
        status.pop('farm', None)
    return dict(status=status, config=cfg, roster=Roster(LOCAL).entries(), token=TOKEN,
                logs=tail(ROOT/'grind.log'), events=events, preview=(ROOT/'preview.jpg').is_file())


def command(body):
    global worker
    if not isinstance(body,dict):
        raise ValueError('无效请求')
    action=body.get('action')
    if action=='stop':
        (ROOT/'STOP').write_text('console', encoding='ascii')
        return dict(message='已发送急停，请等待进程退出')
    with LOCK:
        roster=Roster(LOCAL)
        if action=='save':
            cfg=settings.validate(body['config'])
            known={u['id']:u for u in roster.entries()}
            for uid in cfg['team']+cfg['train_ids']:
                if uid not in known or not roster._allowed(known[uid],cfg):
                    raise ValueError('队伍或强化名单与可用从者不一致')
            settings.write(cfg)
            return dict(message='已保存，新设置将在下次任务生效')
        cfg=settings.load()
        if action=='recommend':
            result=roster.suggest(cfg,read(ROOT/'status.json'))
            return dict(message=result['reason'],team=result['team'])
        if busy():
            raise ValueError('当前有任务占用模拟器，请先停止')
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
        with (ROOT/'errors.txt').open('ab') as err:
            worker=subprocess.Popen([sys.executable,*args],cwd=ROOT,stderr=err,stdout=err,
                                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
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
        self.send_header('Content-Security-Policy',"default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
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
        except (KeyError,TypeError,ValueError,OSError) as exc:
            self.reply(dict(ok=False,message=str(exc) if isinstance(exc,ValueError) else '操作失败，请检查输入和本地文件'),400)


if __name__=='__main__':
    os.chdir(ROOT)
    port=int(os.environ.get('PILOT_PORT',18765))
    with ThreadingHTTPServer(('127.0.0.1',port),Handler) as server:
        print(f'http://127.0.0.1:{server.server_port}/',flush=True)
        server.serve_forever()
