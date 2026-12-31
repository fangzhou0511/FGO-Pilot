import json,re,subprocess as sp
from pathlib import Path
from probe import adb,focus,reconnect
from settings import SERIAL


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

 def decide(self,rows,activity):
  """None delegates to normal play. [] waits, including between title screens."""
  def at(pattern,x,y,dx=44,dy=17):
   return [(u,v) for s,u,v in rows if abs(u-x)<=dx and abs(v-y)<=dy and re.fullmatch(pattern,s,re.I)]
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
  if self.phase=='entering' and (at('终端',731,20) or at('战斗场次',492,14)):
   self.phase=''
   return None,''
  if at('区服选择',384,80):
   if self.phase=='verified':return [],''
   if (self.phase=='list' and at('iOS',384,176) and at('上次选择',437,160,31,10)
       and at('.*安卓',384,245) and at('.*安卓',384,315)
       and sum('上次选择' in s for s,_,_ in rows)==1):
    return [('确认上次iOS',384,176)],''
   return [],'上次区服未确认为iOS'
  if at('清除缓存',70,348) and at('区服选择',697,348) and at('点击屏幕',384,325):
   if self.phase=='title':return [('查看上次区服',697,348)],''
   if self.phase=='verified':return [('进入已核对区服',384,325)],''
  if self.phase=='title' and at('请点击游戏界面',385,404):
   return [('继续加载标题',385,404)],''
  return [],''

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
def recover(stop,info,resume=False):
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
   if stop.is_set() or Path('STOP').exists():return
   adb('shell','am','start','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER','-n','com.bilibili.fatego/.EmptyClass')
   if resume:return True
   info('已启动国服FGO，等待助手核对iOS服务器')
   Path('HANDOFF').write_text('恢复后核对iOS服务器及原账号',encoding='utf8')
   stop.set()
   return True
  except sp.SubprocessError:continue
 raise TimeoutError('重启模拟器未完成')
