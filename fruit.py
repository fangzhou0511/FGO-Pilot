import re,time
pending=None
NAMES=('赤铜果实','青铜果实','白银果实','黄金果实')
permitted=set(NAMES)
UNSAFE=re.compile('圣晶|圣品|聖晶|聖品|晶石|支付|购买|兑换|续关|复活|召唤|充值')
def gold_dialog(rows):
 """Recognize only one gold apple and verify the AP arithmetic."""
 text='|'.join(s for s,_,_ in rows)
 if UNSAFE.search(text) or text.count('黄金果实')!=1 or any(n in text for n in NAMES[:-1]):return False
 if any(s.startswith('消耗') and s not in ('消耗道具回复行动力','消耗1个黄金果实') for s,_,_ in rows):return False
 def line(y):
  return ''.join(s for x,s in sorted((u,t) for t,u,v in rows if 212<u<556 and abs(y-v)<8))
 if line(32)!='行动力回复' or line(131)!='消耗1个黄金果实' or line(177)!='是否执行？':return False
 if line(338)!='取消决定' or text.count('决定')!=1 or text.count('取消')!=1:return False
 before=re.fullmatch(r'当前行动力[：:](\d+)/(\d+)',line(221))
 after=re.fullmatch(r'回复后行动力[：:](\d+)/(\d+)',line(244))
 if not before or not after:return False
 ap,cap=map(int,before.groups())
 return (0<=ap<cap and tuple(map(int,after.groups()))==(ap+cap,cap)
         and line(154)==f'回复行动力100%（+{cap}）')

class AppleGate:
 """Only a successful, recent ADB selection can authorize one matching confirmation."""
 def __init__(self):
  self.selected=None
 def sent(self,label,now):
  if label.startswith('补体力') and label[3:] in NAMES:
   self.selected=(label[3:],now)
  else:
   self.selected=None
 def allows(self,label,rows,now):
  if not label.startswith('确认苹果'):return True
  if not self.selected:return False
  name,at=self.selected
  text=''.join(s for s,_,_ in rows)
  return (name in permitted and 0<=now-at<45 and label=='确认苹果'+name and not UNSAFE.search(text)
          and ((name+'的消耗数：1个' in text and '是否执行消耗'+name+'来回复行动力' in text)
               or (name=='黄金果实' and gold_dialog(rows)))
          and not any(n!=name and n in text for n in NAMES))
def fruit(rows):
 global pending
 text='|'.join(s for s,x,y in rows)
 if '消耗1个黄金果实' in text:
  pending=None
  if not gold_dialog(rows):return []
  return [('确认苹果黄金果实',x,y) for s,x,y in rows if s=='决定' and abs(x-504)<24 and abs(y-338)<8]
 if '消耗果实回复行动力' in text:
  if UNSAFE.search(text):return []
  for name in NAMES:
   if name+'的消耗数：1个' in text and '是否执行消耗'+name+'来回复行动力' in text and '回复后行动力' in text:
    pending=None
    return [('确认苹果'+name,x,y) for s,x,y in rows if s=='决定' and 435<x<580 and 320<y<370][:1]
  return []
 if '交换' in text and '青铜树苗' in text:return []
 if ('行动力回复' in text and '消耗道具回复行动力' in text and '是否执行' not in text and '当前行动力' not in text) or re.search('行动力不足|AP不足|行动力不够',text):
  pending=('choose',time.monotonic())
 if not pending or time.monotonic()-pending[1]>45:
  pending=None
  return None
 if pending[0]=='choose':
  choices=[]
  for name,amount in [('赤铜果实',10),('青铜果实',40),('白银果实',64),('黄金果实',127)]:
   if name not in permitted:continue
   for s,x,y in rows:
    if name==s and 240<x<410 and 75<y<290 and any(abs(v-y)<16 and u>455 and re.search(r'^[1-9]\d*个?持有',a) for a,u,v in rows):
     choices.append((amount,name,x,y))
  if choices:
   deficit=re.search(r'还差(\d+)',text)
   need=int(deficit[1]) if deficit else 1
   amount,name,x,y=min(choices,key=lambda k:(k[0]<need,abs(k[0]-need)))
   pending=(name,time.monotonic())
   return [('补体力'+name,x,y)]
  if not re.search('圣晶|支付|购买',text):
   return [(s,x,y) for s,x,y in rows if s in ('恢复行动力','恢复AP','前往恢复') and y>180][:1]
  return []
 return []

def apple_list(rows):
 """Only the anchored, unscrolled item picker can propose an apple tap."""
 def one(pattern,x,y,dx=32):
  return sum(abs(u-x)<dx and abs(v-y)<10 and re.fullmatch(pattern,s) is not None
             for s,u,v in rows)==1
 if any(re.search('确认|是否|决定|取消|使用|支付|购买|复活|召唤|续关|充值|消耗数|回复后|兑换(?!青铜树苗)',s)
        for s,_,_ in rows):return []
 if (not one('行动力回复',384,32) or not one('消耗道具回复行动力',384,49)
     or not one('关闭',384,371) or not one('圣晶石',300,88)
     or sum(bool(re.search('圣[晶品]|聖晶|晶石',s)) for s,_,_ in rows)!=1):return []
 for name,y,rate in [('圣晶石',88,100),('黄金果实',177,100),('白银果实',266,50)]:
  # The dim silver inventory can look like a circled digit. This
  # anchors the row only. A circled count never passes selection below.
  count=r'(?:\d+|①)个持有' if name=='白银果实' else r'\d+个持有'
  if (not one(name,305,y) or not one(count,545,y)
      or not one(fr'消耗1个[，,]回复行动力{rate}%[（(]\+\d+[）)]',384,y+36)):return []
 for name,y in [('白银果实',266),('黄金果实',177)]:
  if name in permitted and one(r'[1-9]\d*个持有',545,y):return [('补体力'+name,309,y)]
 return []
