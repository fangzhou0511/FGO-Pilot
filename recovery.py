import json,re,subprocess as sp,sys,threading
from pathlib import Path
import emulator_profiles as devices
from probe import PROFILE,adb,focus,reconnect,selected
from settings import ROOT,LOCAL


class ResumeIOS:
 """One title-screen round trip at a time. Only actions actually sent advance it."""
 def __init__(self,enabled):
  self.enabled=enabled
  self.phase=''
  self.failures=0

 def sent(self,label):
  if label=='攻击':
   self.failures=0
  if label=='退出失效助战':
   self.failures+=1
   self.phase='title'
  elif label=='查看上次区服':self.phase='list'
  elif label=='确认上次iOS':self.phase='verified'
  elif label=='进入已核对区服':self.phase='entering'

 def decide(self,rows,activity,*,story_key=""):
  """None delegates to normal play. [] waits, including between title screens."""
  def at(pattern,x,y,dx=44,dy=17):
   return [(u,v) for s,u,v in rows if abs(u-x)<=dx and abs(v-y)<=dy and re.fullmatch(pattern,s,re.I)]
  # Part 2 places the subtitle where the original entry prompt was.
  # An entry still requires a full round trip through the last-server list.
  part2=at('异闻带宇宙',440,328,31,13)
  y=366 if part2 else 325
  title=(at('清除缓存',70,348) and at('区服选择',697,348)
         and at('点击屏幕',384,y,42,15) and sum(s=='点击屏幕' for s,_,_ in rows)==1)
  ending=(activity=='剧情' and story_key in ('1000822-1','3000008-1'))
  if (self.enabled and not self.phase and ending and title
      and bool(part2)==(story_key=='3000008-1')):
   self.phase='title'
  if self.phase or any('支援角色不存在' in s for s,_,_ in rows):
   if re.search('引继|更换账号|切换账号|验证码|账号登录|密码|充值|支付|是否|圣晶石|购买|删除|替换存档', ''.join(s for s,_,_ in rows)):
    return [],'恢复时遇到需要核实的提示'
  if any('支援角色不存在' in s for s,_,_ in rows):
   if self.phase=='title':return [],''
   if not self.enabled or activity!='出战' or self.failures>=2:
    return [],'助战失效，请重新选择'
   if (at('该支援角色不存在[。.]?',380,205) and at('退出',384,339)
       and at('加载中[.。…]*',582,414) and not at('取消|确定|决定',384,339,220)):
    return [('退出失效助战',384,339)],''
   return [],'助战失效提示不完整'
  if not self.phase:return None,''
  profile=(ending
           and at('从者资料更新[！!]',384,199) and at('关闭',264,339)
           and at('确认简介',504,339) and sum(s=='关闭' for s,_,_ in rows)==1)
  if self.phase=='entering' and (at('终端',731,20) or at('战斗场次',492,14) or profile):
   self.phase=''
   return None,''
  if at('区服选择',384,80):
   if self.phase=='verified':return [],''
   if (self.phase=='list' and at('iOS',384,176) and at('上次选择',437,160,31,10)
       and at('.*安卓',384,245) and at('.*安卓',384,315)
       and sum('上次选择' in s for s,_,_ in rows)==1):
    return [('确认上次iOS',384,176)],''
   return [],'上次区服未确认为iOS'
  if title:
   if self.phase=='title':return [('查看上次区服',697,348)],''
   if self.phase=='verified':return [('进入已核对区服',384,y)],''
  if self.phase=='title' and at('请点击游戏界面',385,404):
   return [('继续加载标题',385,404)],''
  return [],''

ARK='com.hypergryph.arknights'
FGO='com.bilibili.fatego'

def can_resume_ios():
 # The original opt-in belongs to this installation and instance, not the
 # serial alone (ports can be reused). The login screen still needs OCR.
 return bool((LOCAL/'resume-ios').is_file() and PROFILE['special']
             and PROFILE['index']==0 and PROFILE['serial']==devices.DEFAULT_SERIAL
             and Path(PROFILE['manager'])==devices.SPECIAL/'MuMuManager.exe'
             and selected())

def _halt(stop):
 return stop.is_set() or (ROOT/'STOP').exists() or not selected()

def _wait(stop,seconds):
 for _ in range(seconds):
  if _halt(stop) or stop.wait(1):return True
 return _halt(stop)

def _window():
 lines=adb('shell','dumpsys','window').splitlines()
 line=next((line for line in lines if b'mCurrentFocus=' in line),b'')
 if line.strip()==b'mCurrentFocus=launcher':return 'launcher'
 match=re.search(rb'mCurrentFocus=.*?(?<![\w.])([\w.]+)/',line)
 return match[1].decode('ascii','replace') if match else ''

def _launcher(package):
 return package in ('launcher','com.android.launcher','com.android.launcher3',
                    'com.netease.launcher','com.netease.mumu.launcher','com.mumu.launcher',
                    'com.google.android.apps.nexuslauncher','com.ldmnq.launcher3',
                    'com.bluestacks.launcher','com.microvirt.launcher','com.bignox.launcher')

def _special():
 return PROFILE['special'] and PROFILE['manager'] and PROFILE['index'] is not None

def _enter_game(stop,window):
 if _halt(stop):return False
 if window==ARK and _special():
  adb('shell','am','force-stop',ARK)
 elif not _launcher(window):
  return False
 if _halt(stop):return False
 adb('shell','am','start','-a','android.intent.action.MAIN','-c',
     'android.intent.category.LAUNCHER','-n',FGO+'/.EmptyClass')
 return True

def recover_app(stop,info):
 # A user switching apps while FGO is alive is not a crash.
 if _halt(stop):return False
 window=_window()
 if window==ARK and (LOCAL/'game-takeover').exists():return False
 if not _launcher(window) and not (window==ARK and _special()):return False
 if FGO.encode() in adb('shell','ps','-A'):return False
 if not _enter_game(stop,window):return False
 info('游戏进程已消失，重启后请核对iOS区服及原账号')
 return True

def _boot(stop,info):
 index=PROFILE['index']
 if _halt(stop) or not PROFILE['manager']:return False
 binary=devices.executable(PROFILE['manager'],True)
 if devices.instance(PROFILE)['running'] or _halt(stop):return False
 info('启动 MuMu 实例 %d'%index)
 sp.check_output([binary,'control','-v',str(index),'launch'],timeout=25,
                 creationflags=devices.HIDDEN,stderr=sp.DEVNULL)
 return True

def _open(stop,info,booted):
 # Re-check the manager's reported port and ADB authorization after boot.
 for _ in range(45 if booted else 1):
  if _halt(stop) or (booted and _wait(stop,3)):return False
  try:
   reconnect()
   if adb('shell','getprop','sys.boot_completed').strip()!=b'1':continue
   if booted and _wait(stop,8 if _special() else 2):return False
   window=_window()
   if not window:continue
   if window==FGO:return 'foreground'
   if not _launcher(window) and not (window==ARK and _special()):
    raise ValueError('前台为其他应用，已保留现场，请手动切回模拟器桌面')
   if not booted and FGO.encode() in adb('shell','ps','-A'):
    raise ValueError('FGO 仍在后台，请手动切回，避免打断当前操作')
   if not adb('shell','pm','path',FGO).strip().startswith(b'package:'):
    raise ValueError('所选模拟器未安装国服 FGO')
  except (OSError,sp.SubprocessError):
   if booted:continue
   raise
  if _halt(stop) or _window()!=window:return False
  if not _enter_game(stop,window):return False
  # Never resend start/force-stop during an animation, login or manual switch.
  for _ in range(20):
   if _wait(stop,1):return False
   if focus():return 'started'
  raise TimeoutError('未核实 FGO 前台，请检查游戏启动画面')
 raise TimeoutError('未核实模拟器启动及 ADB 授权')

def recover(stop,info,resume=False):
 if _halt(stop) or not PROFILE['manager']:return False
 if devices.instance(PROFILE)['running'] or _wait(stop,10):return False
 if not _boot(stop,info) or not _open(stop,info,True):return False
 if not resume or not can_resume_ios():
  info('已启动国服 FGO，等待核对 iOS 区服及原账号')
  stop.set()
 return True

def launch(stop=None,info=None):
 """For a caller already holding grind.lock. Never taps through a title screen."""
 if stop is None:stop=threading.Event()
 if info is None:info=lambda *_:None
 try:
  if _halt(stop):raise ValueError('已急停或模拟器选择已变更')
  booted=_boot(stop,info) if PROFILE['manager'] else False
  outcome=_open(stop,info,booted)
  if not outcome or _halt(stop):
   raise ValueError('已停止或前台已变化，请核对所选设备')
  return dict(ok=True,started=outcome=='started',message='已核实国服 FGO 在前台，请确认 iOS 区服和原账号')
 except (ValueError,TimeoutError) as error:
  return dict(ok=False,started=False,message=str(error))
 except (OSError,sp.SubprocessError):
  return dict(ok=False,started=False,message='无法连接所选模拟器，请检查路径、端口及 ADB 授权')

def _main():
 import msvcrt
 if sys.argv[1:]!=['--launch']:
  return dict(ok=False,started=False,message='仅支持 --launch')
 with (ROOT/'grind.lock').open('a+b') as lock:
  lock.seek(0)
  try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
  except OSError:return dict(ok=False,started=False,message='已有任务占用模拟器，请先停止')
  return launch()

if __name__=='__main__':
 result=_main()
 print(json.dumps(result,ensure_ascii=True))
 sys.exit(0 if result['ok'] else 1)
