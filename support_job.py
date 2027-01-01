"""Run a single support setup, or a bounded recheck inside an active story run."""
import logging
import os
import re
import sys
import time
from pathlib import Path

from session_state import save
from support_book import Book, stop_stamp
from support_directory import OFFERS
from support_follow import Search, Uncertain, require


def execute(game,book,guard_touch,*,missing=None,key='',report=None,stamp='clear'):
    import probe
    from support_book import device_key

    def guard():
        require(not game.stop.is_set() and stop_stamp('.')==stamp and not Path('HANDOFF').exists(),'关注任务已停止')
        require(probe.selected() and device_key(probe.PROFILE)==book.device,'模拟器已切换')
        require(guard_touch and guard_touch.permits_input(),'触屏监测中断，已停止')
        require(probe.focus(),'已切出 FGO，已停止')

    def send(action):
        guard()
        if action=='clear':
            # Only issued from a verified search keyboard containing a public ID.
            probe.adb('shell','input','keyevent','123',*(['67']*12))
        elif isinstance(action,str):
            require(action in book.ids and action in OFFERS and re.fullmatch('[0-9]{12}',action),
                    '未选择此公开编号')
            probe.adb('shell','input','text',action)
        else:
            require(action in {(66,25),(710,389),(585,364),(183,76),(343,186),(738,409),
                               (571,186),(704,313),(384,338)},'不允许的好友页操作')
            x,y=action
            probe.adb('shell','input','tap',round(x*game.scale),round(y*game.scale))

    def audit(desc,action):
        msg=desc+(' (%d,%d)'%action if isinstance(action,tuple) else '')
        game.info('助战设置 %s',msg)
        if report:
            report(msg)

    return Search(game.capture,game.read,send,guard,audit).apply(book,missing,key)


def recheck(game,book,missing,key):
    from manual_control import GameTouch
    guard=game.game_touch or GameTouch(game.request_stop)
    try:
        require(guard.arm(),'无法监测手动接管')
        game.info('已查完助战列表，复核 %d 位缺席的常用御主',len(missing))
        execute(game,book,guard,missing=missing,key=key)
    finally:
        if guard is not game.game_touch:
            guard.close()


def run(device,stamp):
    import msvcrt
    import auto_grind as game
    from manual_control import GameTouch
    import probe
    from settings import LOCAL
    from logging.handlers import RotatingFileHandler

    def report(message,state='运行中'):
        save(LOCAL/'operation.json',dict(activity='助战关注',last=message,updated=time.time(),
             status=state,pid=os.getpid(),reason=message if state=='待接手' else ''))

    lock=open('grind.lock','a+b')
    msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    log=RotatingFileHandler('grind.log',maxBytes=4000000,backupCount=4,encoding='utf8')
    log.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
    game.log.addHandler(log)
    touch=GameTouch(game.request_stop)
    try:
        book=Book(LOCAL,probe.PROFILE)
        require(book.device==device and book.data.get('configured'),'模拟器或名单已变化')
        require(stop_stamp('.')==stamp and not Path('HANDOFF').exists(),'有暂停或接管请求')
        report('核对当前游戏与所选名单')
        probe.reconnect()
        require(probe.focus() and touch.arm(),'请打开国服 FGO 并核实游戏触屏监测')
        game.ocr=game.RapidOCR(intra_op_num_threads=game.ocr_threads(),inter_op_num_threads=1)
        remaining=execute(game,book,touch,report=report,stamp=stamp)
        msg=f'已无关注名额，还有 {remaining} 位未处理' if remaining else '已核对所选助战'
        report(msg,'已停止')
        game.info('助战设置 %s',msg)
    except Exception as exc:
        message=str(exc) if isinstance(exc,(Uncertain,ValueError)) else '无法完成助战核对，请检查模拟器画面'
        if game.stop.is_set() or stop_stamp('.')!=stamp:
            message=game.stop_note or '助战设置已停止'
        report(message,'待接手')
        game.info('助战设置 %s',message)
    finally:
        touch.close()
        lock.close()


if __name__=='__main__':
    run(sys.argv[1],sys.argv[2])
