import subprocess as sp,sys,time,io,os
from settings import SERIAL,adb_path
ADB=adb_path()
def reconnect():
 if ':' in SERIAL:sp.run([ADB,"connect",SERIAL],timeout=8,capture_output=True,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
from PIL import Image
def adb(*args):
 return sp.check_output([ADB,"-s",SERIAL,*map(str,args)],timeout=8,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
def focus():
 return any(b'com.bilibili.fatego/' in l and b'mCurrentFocus=' in l for l in adb('shell','dumpsys','window').splitlines())
if __name__=="__main__":
 name,x,y,t=sys.argv[1:]
 assert focus()
 if int(x):
  adb('shell','input','tap',int(float(x)*2.5),int(float(y)*2.5))
  with open('grind.log','a',encoding='utf8') as f: print(time.ctime(),'教程采集 tap',x,y,name,file=f)
 time.sleep(float(t))
 im=Image.open(io.BytesIO(adb('exec-out','screencap','-p')))
 print(im.size)
 os.makedirs('samples',exist_ok=True)
 im.resize((1280,720)).save('samples/'+name+'.png')
 im.resize((768,432)).save('view.png')


