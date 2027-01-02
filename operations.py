"""Exclusive, bounded jobs. Never navigates from an unknown game screen."""
import logging
import json
import msvcrt
import os
import re
import unicodedata
import sys
import threading
import time
from pathlib import Path

import auto_grind as game
from farm import Farm
from roster import Roster, _screen
from session_state import save
from settings import LOCAL, load

NAMES={'scan':'扫描仓库','train':'从者强化','compose':'编队','mark':'标记关卡'}
SLOTS=(70,190,437,558,678)


def report(action,message,done=False,failed=False):
    game.info('%s %s',NAMES[action],message)
    save(LOCAL/'operation.json',dict(activity=NAMES[action],last=message,reason=message if failed else '',pid=os.getpid(),
                                    updated=time.time(),status='待接手' if failed else '已停止' if done else '运行中'))


def guard():
    if game.stop.is_set() or Path('STOP').exists():
        raise ValueError('已急停')
    if not game.focus():
        raise ValueError('FGO 不在前台')


def observe():
    guard()
    a=game.capture()
    im=game.small(a)
    rows=game.read(a)
    reason=game.danger_reason(rows)
    if reason or not rows:
        raise ValueError(reason or '无法确认页面')
    game.cv.imwrite('preview.jpg',im)
    return rows,im,a


def click(action,im):
    guard()
    if game.stale(im,game.small(game.capture()),*action[1:]) or not game.tap(action):
        raise ValueError('画面变化，已取消点击')
    game.stop.wait(1.3)


def swipe(im,reverse=False):
    guard()
    if game.stale(im,game.small(game.capture()),321,206):
        raise ValueError('列表变化，请重试')
    start,end=(137,283) if reverse else (305,159)
    x=round(320*game.scale)
    guard()
    game.adb('shell','input','swipe',x,round(start*game.scale),x,round(end*game.scale),580)
    game.info('仓库滚动 %d -> %d',start,end)
    game.stop.wait(.9)


def scan(roster):
    old=set()
    seen=set()
    for page in range(60):
        rows,im,a=observe()
        source=next((s for s in ('selection','training','inventory') if _screen(rows,s)),None)
        if not source:
            raise ValueError('请先打开六列从者选择或五列从者强化对象列表')
        # Re-read unrecognised costs with a dedicated cropped pass.
        path=LOCAL/'scan.png'
        try:
            game.cv.imencode('.png',a)[1].tofile(str(path))
            cards=roster.scan_file(path,source)
        finally:
            path.unlink(missing_ok=True)
        if not cards:
            raise ValueError('未识别完整卡片，请检查列表尺寸与过滤条件')
        ids=tuple(c['id'] for c in cards)
        if ids in old:
            return f'列表不再变化，本次识别 {len(seen)} 张，仓库共 {len(roster.entries())} 条'
        old.add(ids)
        seen.update(ids)
        report('scan',f'第 {page+1} 页，已识别 {len(seen)} 张')
        swipe(im)
    return '已到 60 页上限，请核对列表底部'


def select(roster,uid,cfg,source):
    seen=set()
    reverse=False
    for _ in range(75):
        rows,im,_=observe()
        if not _screen(rows,source):
            raise ValueError('列表未识别，不选人')
        acts=roster.select(rows,im,uid,cfg,source)
        if len(acts)==1:
            click(acts[0],im)
            return
        # Compare entire pages, including unknown portraits.
        finger=game.cv.resize(im[120:350,50:720],(24,8))//32
        key=finger.tobytes()
        if key in seen:
            if reverse:break
            reverse=True
            seen.clear()
        seen.add(key)
        swipe(im,reverse)
    raise ValueError('未找到唯一且允许选择的从者，请检查立绘和筛选')


def slot_position(rows,im,n,slot):
    # During editing the yellow indicator is behind a translucent overlay.
    # Never tap a different team. Require the matching header under the overlay.
    numerals=('I','II','III','IV','V','VI','VII','VIII','IX','X','XI','XII','XIII','XIV','XV')
    expected='队伍编队'+numerals[n-1]
    labels=[unicodedata.normalize('NFKC',s).upper().replace(' ','') for s,x,y in rows
            if 300<x<465 and y<26 and s.startswith('队伍编队')]
    bright=game.party_ai.saved_party(im,n)[0][0]=='开始任务'
    if (labels and labels!=[expected]) or (not bright and not (slot and labels==[expected])):
        raise ValueError('未核实队号，请在队伍确认页选择目标队伍')
    title='队伍编制' if slot else '队伍确认'
    if not any(s==title and x>580 and y<52 for s,x,y in rows):
        raise ValueError('未识别队伍页面')
    empty=[(x,y) for s,x,y in rows if s=='选择' and 150<y<210]
    if len(empty)!=5-slot or any(not any(abs(x-u)<23 for x,y in empty) for u in SLOTS[slot:]):
        raise ValueError('需要一支第三位为助战、其余位置为空的队伍，拒绝覆盖')
    if not any(s=='第三' and 280<x<390 and 70<y<110 for s,x,y in rows):
        raise ValueError('请把助战放在第三位')
    if slot<5:
        return next(('编辑空位',x,y) for x,y in empty if abs(x-SLOTS[slot])<23)


def team_for(roster,cfg):
    if cfg['auto_party']:
        path=Path('status.json')
        result=roster.suggest(cfg,json.loads(path.read_text('utf8')) if path.exists() else {})
        team=result['team']
    else:
        index={e['id']:e for e in roster.entries()}
        team=[index.get(uid) for uid in cfg['team']]
    if not team or any(not e or not e['name'] or not roster._allowed(e,cfg) for e in team):
        raise ValueError('没有符合条件的队员，请检查名单和角色资料')
    if all(e['role']=='support' for e in team[:2]) and cfg['support']=='castoria':
        raise ValueError('前排缺少输出，请更换主攻或助战')
    if len({(e['name'],e['class_name']) for e in team})!=len(team):
        raise ValueError('自有从者重复')
    return team


def compose(roster,cfg):
    team=team_for(roster,cfg)
    for i,u in enumerate(team):
        rows,im,_=observe()
        click(slot_position(rows,im,cfg['party'],i),im)
        select(roster,u['id'],cfg,'selection')
        report('compose','已选择 '+u['name'])
    rows,im,_=observe()
    slot_position(rows,im,cfg['party'],len(team))
    fees=[(int(m[1]),int(m[2])) for s,x,y in rows if 524<x<655 and y>380
          and (m:=re.fullmatch(r'(\d+)/(\d+)',s))]
    ok=[('确定编队',x,y) for s,x,y in rows if s=='决定' and x>645 and y>372]
    if len(ok)!=1 or len(fees)!=1 or fees[0][0]>fees[0][1]:
        raise ValueError('编队消耗或确认键不明确，停在预览')
    click(ok[0],im)
    rows,im,_=observe()
    if not any(s=='队伍确认' and x>585 and y<50 for s,x,y in rows):
        raise ValueError('请核对编队保存结果')
    save(LOCAL/'formation.json',dict(party=cfg['party'],ids=[u['id'] for u in team]))
    return '已保存第 %d 队，未开始战斗'%cfg['party']


def train(roster,cfg):
    from training import TrainingSession
    if not cfg['auto_train'] or not cfg['train_ids']:
        raise ValueError('请先设置允许强化的从者')
    jobs=[e for e in roster.training(cfg) if e['action']=='level' and e['id'] in cfg['train_ids']
          and e['target_level']>=e['max_level']]
    if not jobs:
        raise ValueError('没有符合条件的升级目标，检查等级上限、最后十级或灵基再临')
    u=jobs[0]
    session=TrainingSession(u['level'],u['target_level'],u['max_level'])
    if session.phase=='blocked':
        raise ValueError(session.reason)
    select(roster,u['id'],cfg,'training')
    report('train','已选择 '+u['name'])
    for _ in range(10):
        rows,im,_=observe()
        acts=session.step(rows,im)
        if session.phase=='blocked':
            raise ValueError(session.reason)
        if session.phase=='done':
            return '已完成一批强化，请重新扫描等级'
        if len(acts)==1:
            click(acts[0],im)
        else:
            game.stop.wait(1)
    raise ValueError('强化状态未核实，已暂停，请核对游戏')


def run(action):
    LOCAL.mkdir(exist_ok=True)
    with open('grind.lock','a+b') as lock:
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        logging.basicConfig(filename='grind.log',level=logging.INFO,encoding='utf8',
                            format='%(asctime)s %(message)s')
        threading.Thread(target=game.watch,daemon=True).start()
        report(action,'正在核对模拟器')
        try:
            cfg=load()
            game.reconnect()
            game.ocr=game.RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)
            roster=Roster(LOCAL)
            if action=='mark':
                Farm(cfg).mark(observe()[0])
                result='已标记 '+cfg['quest']
            elif action=='scan':
                result=scan(roster)
            elif action=='compose':
                result=compose(roster,cfg)
            elif action=='train':
                result=train(roster,cfg)
            report(action,result,True)
        except Exception as exc:
            game.log.exception('任务终止')
            report(action,str(exc),True,True)


if __name__=='__main__':
    if sys.argv[1] in ('strength_list','ce_preview'):
        from farm import strength_options
        with open('grind.lock','a+b') as lock:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            guard()
            game.ocr=game.RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)
            frame=game.capture()
            rows=game.read(frame)
            guard()
            if sys.argv[1]=='ce_preview':
                import base64
                import party_ai
                strips=[]
                if (party_ai.ready_list(rows) and any('助战选择' in s and y<55 for s,x,y in rows)
                        and not any(s in ('取消','确认','关闭','确定','提示') for s,x,y in rows)):
                    for s,x,y in rows:
                        if x>=135 or not re.search(r'\d{2,3}/\d+',unicodedata.normalize('NFKC',s)):continue
                        strip=party_ai.ce_strip(game.small(frame),y)
                        if strip is not None:
                            strips.append(base64.b64encode(game.cv.imencode('.png',strip)[1]).decode())
                print(json.dumps(strips[:3]))
            else:
                print(json.dumps(strength_options(rows)))
    else:
        run(sys.argv[1])
