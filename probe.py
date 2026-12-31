import subprocess as sp,sys,time,io,os,re
import emulator_profiles as devices
from settings import ROOT

# A worker owns a snapshot for its lifetime. Never follow a console switch.
try:PROFILE=devices.current()
except (OSError,ValueError):
 PROFILE=dict(adb='',serial='',manager='',index=None,special=False,source='invalid')
ADB,SERIAL=PROFILE['adb'],PROFILE['serial']
_bound=False
_transport=None

def selected():
 try:return devices.current()==PROFILE
 except (OSError,ValueError):return False

def reconnect():
 global _transport,_bound
 _bound=False
 if not selected():
  raise ValueError('模拟器选择已变更，请重新启动任务')
 if PROFILE['manager'] and not devices.instance(PROFILE)['running']:
  raise OSError('选中的 MuMu 实例未启动')
 binary=devices.executable(ADB)
 # Plain ADB selections must already be online. Do not connect to a new
 # listener on a port previously owned by an unrelated emulator.
 if ':' in SERIAL and (PROFILE['manager'] or PROFILE['source']!='saved'):
  sp.run([binary,'connect',SERIAL],timeout=8,capture_output=True,creationflags=devices.HIDDEN)
 online=devices.connected(binary)
 if SERIAL not in online:
  raise OSError('所选 ADB 设备未连接或没有授权')
 if _transport is not None and _transport!=online[SERIAL] and not PROFILE['manager']:
  raise ValueError('ADB 连接已更换，请重新核实设备')
 _transport=online[SERIAL]
 _bound=True

def adb(*args):
 if not _bound:reconnect()
 if args[:2] in (('shell','am'),('shell','input')):
  if not selected() or (ROOT/'STOP').exists():
   raise ValueError('已急停或设备选择已变化')
  if args[1]=='am' and PROFILE['manager'] and not devices.instance(PROFILE)['running']:
   raise ValueError('MuMu 实例已退出')
 selector=['-t',_transport] if _transport is not None else ['-s',SERIAL]
 return sp.check_output([ADB,*selector,*map(str,args)],timeout=8,creationflags=devices.HIDDEN)

def focus():
 return any(re.search(rb'mCurrentFocus=.*?(?<![\w.])com\.bilibili\.fatego/',l)
            for l in adb('shell','dumpsys','window').splitlines())
if __name__=="__main__":
 from PIL import Image
 name,x,y,t=sys.argv[1:]
 if not re.fullmatch(r'[\w-]{1,72}',name) or not focus():
  raise ValueError('请核对采集名称及 FGO 前台状态')
 if int(x):
  adb('shell','input','tap',int(float(x)*2.5),int(float(y)*2.5))
  with open('grind.log','a',encoding='utf8') as f: print(time.ctime(),'教程采集 tap',x,y,name,file=f)
 time.sleep(float(t))
 im=Image.open(io.BytesIO(adb('exec-out','screencap','-p')))
 print(im.size)
 os.makedirs('samples',exist_ok=True)
 im.resize((1280,720)).save('samples/'+name+'.png')
 im.resize((768,432)).save('view.png')


