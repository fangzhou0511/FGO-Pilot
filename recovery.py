import json,subprocess as sp
from pathlib import Path
from probe import adb,focus,reconnect
from settings import SERIAL
manager=r"C:\Program Files\YXArkNights-12.0\shell\MuMuManager.exe"
def manage(*args):
 return sp.check_output([manager,*args],timeout=25,creationflags=sp.CREATE_NO_WINDOW)
def running():
 data=json.loads(manage('info','-v','0'))
 return data.get('0',data)['is_process_started']
def recover_app(stop,info):
 # Do not take focus away from an unrelated app, login or payment page.
 lines=adb('shell','dumpsys','window').splitlines()
 window=next((line for line in lines if b'mCurrentFocus=' in line),b'')
 if not any(s in window.lower() for s in (b'launcher',b'com.hypergryph.arknights/')):return False
 if b'com.bilibili.fatego' in adb('shell','ps','-A'):return False
 if stop.is_set() or Path('STOP').exists():return False
 if b'com.hypergryph.arknights/' in window:
  adb('shell','am','force-stop','com.hypergryph.arknights')
 if stop.is_set() or Path('STOP').exists():return False
 adb('shell','am','start','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER','-n','com.bilibili.fatego/.EmptyClass')
 info('游戏进程已消失，重启后请核对iOS区服')
 return True
def recover(stop,info):
 if SERIAL!='127.0.0.1:16384' or not Path(manager).is_file():return False
 if running() or stop.wait(10) or running():return
 info('0号实例已退出，恢复MuMu')
 manage('control','-v','0','launch')
 for _ in range(50):
  if stop.wait(4):return
  try:
   reconnect()
   if adb('shell','getprop','sys.boot_completed').strip()!=b'1':continue
   if stop.wait(8):return
   adb('shell','am','force-stop','com.hypergryph.arknights')
   if stop.is_set():return
   adb('shell','am','start','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER','-n','com.bilibili.fatego/.EmptyClass')
   info('已启动国服FGO，等待助手核对iOS服务器')
   Path('HANDOFF').write_text('恢复后核对iOS服务器及原账号',encoding='utf8')
   stop.set()
   return True
  except sp.SubprocessError:continue
 raise TimeoutError('重启模拟器未完成')
