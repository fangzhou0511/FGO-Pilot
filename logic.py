import party_ai
from session_state import ATLANTIS_SOLO, ATLANTIS_DUO, MASH_SURVIVAL, FIXED_FORMATIONS, NORDIC_SOLO, SIN_DUO, INDIA_LOCKED
import babylonia_choices
import re
from pathlib import Path
import cv2 as cv
import logging
info=logging.getLogger('grind').info
quest=''
class EndingCredits:
 """Count changing credits as progress, without generating a click."""
 def __init__(self):
  self.started=self.changed=None
  self.lines=set()

 def observe(self,state,rows,im,now):
  if state.get('key')!='1000822-1' or state.get('activity')!='剧情':
   if self.started is not None:self.__init__()
   return False
  if self.started is not None and now-self.started>=480:return False
  if len(rows)<4 or im is None or im.shape[:2]!=(432,768):return False
  if any(re.search('健康游戏|防止沉迷|适度游戏|版号|ISBN',s,re.I) for s,_,_ in rows):return False
  # Both the single-column and two-column staff lists have blank gutters.
  if ((im.min(axis=2)>226).mean()<.75 or (im[:,:78].min(axis=2)>226).mean()<.98
      or (im[:,690:].min(axis=2)>226).mean()<.98):return False
  cells=[(s,y) for s,x,y in rows if 23<y<411 and len(s)>1
         and min(abs(x-c) for c in (265,385,503))<=28]
  lines={s for s,_ in cells}
  if len(lines)<4 or max(y for _,y in cells)-min(y for _,y in cells)<110:return False
  if self.started is None:
   self.started=now
   self.lines=lines
  elif len(lines-self.lines)>=2:
   self.changed=now
   self.lines=lines
  return True

 def moving(self,now):
  return (self.changed is not None and 0<=now-self.changed<45
          and 0<=now-self.started<480)


def direct_prologue(rows,im):
 """The Part 2 prologue opens a quest sheet directly, without a map title."""
 from portable_map import _arrows,_quest
 from portable_vision import _blocked
 if (im is None or im.shape[:2]!=(432,768) or _blocked(rows)
     or not any(s=='关闭' and x<110 and y<54 for s,x,y in rows)
     or not any(s=='菜单' and x>610 and y>344 for s,x,y in rows)
     or any(y<55 and x>450 or s in ('管理室','返回','终端') or s=='关闭' and y>=54
            for s,x,y in rows)):return None
 markers=[(x,y) for x,y in _arrows(im) if 401<x<437 and 64<y<108]
 if len(markers)!=1:return None
 x,y=markers[0]
 pt=_quest(rows,im,x,y)
 if not pt:return None
 sections=[int(m[1]) for s,u,v in rows if abs(u-x)<22 and 34<v-y<66
           and (m:=re.fullmatch(r'第([1-8])节',s))]
 if len(sections)!=1:return None
 base=str(3000000+sections[0])
 q=party_ai.QUESTS.get(base,{})
 if (q.get('war')!=300 or q.get('section')!=sections[0] or q.get('phases')!=[1]
     or not any(459<u<650 and abs(v-y-5)<14 and party_ai.norm(s)==party_ai.norm(q['title'])
                for s,u,v in rows)
     or not any(460<u<640 and 18<v-y<63 and re.search('进行度|消耗|AP',s) for s,u,v in rows)
     or bool(q['story'])!=any(s=='无战斗' and u>653 and abs(v-y)<22 for s,u,v in rows)):
  return None
 return pt,base+'-1'


class Navigation:
 """Require evidence of a page change before sending another story tap."""
 CLOSE=('关闭空任务面板','退出未识别关卡面板','退出自由关卡')
 TRACK=CLOSE+('主线地图','主线任务','进入主线章节','平移所罗门地图')
 def __init__(self):
  self.label=''
  self.count=0
  self.choice_key=None

 def sent(self,action,now,im,key):
  label,x,y=action[:3]
  if label=='剧情分支':self.choice_key=key
  if label=='主线任务':self.choice_key=None
  if label not in self.TRACK:return
  if not self.label:
   self.label,self.count,self.key=label,0,key
   self.pos=(x,y)
   self.image=cv.resize(im,(48,27))
  self.at=now
  self.count+=1

 def observe(self,rows,acts,now,im,key):
  from portable_vision import _blocked
  label,x,y=acts[0][:3] if acts else ('',0,0)
  if label=='剧情分支' and key==self.choice_key:return [],'剧情分支未切换，请核实画面'
  text=''.join(s for s,_,_ in rows)
  top={s for s,u,v in rows if u<115 and v<56}
  panel='关闭' in top and '管理室' not in top
  empty=bool(re.search('没有相关任务|暂无相关任务|没有可执行的任务',text))
  world=('管理室' in top and '关闭' not in text and not empty and
         any(s=='菜单' and u>610 and v>344 for s,u,v in rows))
  # A map marker behind a sheet, or a clipped marker at the right
  # screen edge, is never an acceptable quest target, even on tap one.
  if (label=='平移所罗门地图' and (not world or _blocked(rows) or mission_banner(rows)
                                  or '终局特异点' not in text or '所罗门' not in text)
      or label=='主线地图' and mission_banner(rows)
      or label=='主线任务' and not (panel and not empty and 450<x<570 and 40<y<406)
      or label=='主线地图' and not world
      or label in ('主线任务','主线地图','主线推进','进入主线章节') and _blocked(rows)):
   acts=[]
   label=''
  if not self.label:return acts,''
  if self.label in self.CLOSE+('进入主线章节',):
   arrived=world and not _blocked(rows)
   if self.label=='进入主线章节' and label=='主线任务' and panel:
    direct=direct_prologue(rows,im)
    arrived=bool(direct and direct[1]==party_ai.scene_key and (x,y)==(direct[0][0]+85,direct[0][1]+22))
   # The first visit to a singularity may jump directly into its prologue.
   if (self.label=='进入主线章节' and label=='剧情跳过' and x>580 and y<95
       and '终端' not in text and not panel and not _blocked(rows)
       and any(s in ('跳过','SKIP') and u>580 and v<95 or
               s=='自动' and u>710 and v>360 for s,u,v in rows)):
    arrived=True
  elif self.label=='平移所罗门地图':
   arrived=world and label=='主线地图' and 120<x<700 and 79<y<365
   if (label==self.label and self.count==1 and key==self.key and 2<=now-self.at<45
       and cv.absdiff(self.image,cv.resize(im,(48,27))).mean()>9):
    from solomon_map import follow_pan
    if follow_pan(key,self.pos,acts[0]):return acts,''
  elif self.label=='主线地图':
   # During chapter transitions the camera may still be scrolling on
   # the first tap. Require a stationary, independently detected marker.
   if (world and label==self.label and self.count==1 and key and key==self.key
       and 5<=now-self.at<45 and 120<x<700 and 85<y<365
       and abs(x-self.pos[0])+abs(y-self.pos[1])>75
       and cv.absdiff(self.image,cv.resize(im,(48,27))).mean()>9):
    from portable_map import locate
    marker=locate(rows,im,'map')
    if marker and abs(marker[0]-x)<12 and abs(marker[1]-y)<17:
     prior=getattr(self,'moving_marker',None)
     if (prior and self.at<=prior[2] and 0<=now-prior[2]<=9
         and abs(x-prior[0])<9 and abs(y-prior[1])<13):
      return (acts,'') if now-prior[2]>=1 else ([], '')
     self.moving_marker=(x,y,now)
     return [],''
   arrived=panel and (empty or label in self.CLOSE+('主线任务',))
  else:
   arrived=(not empty and (
       any(s in ('助战选择','队伍确认','选择助战') and v<70 for s,u,v in rows)
       or label in ('剧情前开始','剧情跳过','剧情分支','确认跳过','关闭攻略提示','关闭所罗门羁绊说明','攻击')
       or label in LESSON_LABELS or label.startswith('补体力') or label in ('恢复行动力','恢复AP','前往恢复')
       or any(s=='战斗场次' and v<65 for s,u,v in rows)))
  if arrived:
   info('导航核验 %s 已切换，发送%d次',self.label,self.count)
   self.label=''
   return acts,''
  elapsed=now-self.at
  if elapsed>=45:return [],'导航未确认 '+self.label
  if self.label=='平移所罗门地图':return [],''
  if (label!=self.label or elapsed<7 or self.count>=2 or key!=self.key
      or abs(x-self.pos[0])>16 or abs(y-self.pos[1])>24
      or cv.absdiff(self.image,cv.resize(im,(48,27))).mean()>9):
   return [],''
  return acts,''

def mission_banner(rows):
 # The top-centre toast absorbs taps while the map is still moving.
 return any(s=='御主任务' and 175<x<280 and 18<y<60 for s,x,y in rows) or (
         any(s=='完成' and 455<x<563 and 21<y<65 for s,x,y in rows) and
         any(re.fullmatch(r'\d+/\d+',s) and 235<x<345 and 24<y<65 for s,x,y in rows))

def close_tip(im,label):
 # Require a dark cross on a light tile, independently of the OCR.
 tile=cv.cvtColor(im[6:35,733:762],cv.COLOR_BGR2GRAY)
 if tile.shape!=(29,29):return []
 cross=tile[:21,:21].copy()
 cross[:]=220
 for a,b in ((3,17),(17,3)):cv.line(cross,(a,3),(b,17),20,2,cv.LINE_AA)
 _,score,_,(x,y)=cv.minMaxLoc(cv.matchTemplate(tile,cross,cv.TM_CCOEFF_NORMED))
 if score>.73 and tile[y:y+21,x:x+21].mean()>145:
  return [(label,743+x,16+y)]
 return []

LESSON_LABELS=('关闭魔偶说明','关闭战斗教程')

def lesson_layout(im):
 """A white teaching sheet has a blue rule and a red footer outside its inset."""
 if im is None or im.shape[:2]!=(432,768):return False
 if (im[27:53:3,346:680:5].min(axis=2)>156).mean()<.7:return False
 h,s,v=cv.split(cv.cvtColor(im[60:71,62:324],cv.COLOR_BGR2HSV))
 if ((h>93)&(h<137)&(s>43)&(v<173)).mean()<.08:return False
 h,s,v=cv.split(cv.cvtColor(im[351:390,72:696],cv.COLOR_BGR2HSV))
 if (((h<10)|(h>165))&(s>121)&(v>68)).mean()<.065:return False
 _,s,v=cv.split(cv.cvtColor(im[77:148:2,41:690:2],cv.COLOR_BGR2HSV))
 return bool(((s<57)&(v>173)).mean()>.55)

def bond_layout(im):
 return bool(im is not None and im.shape[:2]==(432,768)
             and (im[25:53,310:650].min(axis=2)>150).mean()>.75
             and (im[225:345,525:660].max(axis=2)<130).mean()>.5)

def costume_layout(im):
 if im is None or im.shape[:2]!=(432,768):return False
 if (im[27:53,330:670].min(axis=2)>155).mean()<.75:return False
 for x in (250,487):
  h,s,v=cv.split(cv.cvtColor(im[107:145,x:x+44],cv.COLOR_BGR2HSV))
  if ((h>10)&(h<35)&(s>130)&(v>170)).mean()<.20:return False
 return True

def battle_lesson(rows,im):
 # None delegates to the other screen readers. An incomplete lesson still
 # owns the screen: the illustrated combat interface must never get a tap.
 headings=[s for s,x,y in rows if s.startswith('关于') and 62<x<310 and 23<y<59]
 if any(s=='占星的旅途' and 70<x<200 and 25<y<60 for s,x,y in rows):
  if im is None or im.shape[:2]!=(432,768):return []
  if any(re.search('购买|支付|消耗|是否|决定|取消|圣晶|召唤|下一页|^确认$',s) for s,x,y in rows):return []
  for tag,left,right,top,bottom in [('玛修',150,440,74,101),('牵绊点数',145,420,102,124),
                                   ('占星的旅途',110,230,130,158),('助战时无效',130,350,175,203)]:
   if not any(tag in s and left<x<right and top<y<bottom for s,x,y in rows):return []
  return close_tip(im,LESSON_LABELS[1]) if bond_layout(im) else []
 if headings==['关于灵衣固定']:
  if not costume_layout(im) or any(re.search('购买|支付|确认|消耗|是否|决定|取消|圣晶|召唤|下一页',s) for s,x,y in rows):return []
  for tag,left,right,top,bottom in [('灵衣将自动',55,246,175,219),('技能图标',290,483,175,219),
                                   ('任务结束',530,710,175,219),('剧情与战斗',245,530,348,390)]:
   if not any(tag in s and left<x<right and top<y<bottom for s,x,y in rows):return []
  return close_tip(im,LESSON_LABELS[1])
 layout=lesson_layout(im)
 if not headings and not layout:return None
 if not headings and any(re.search('特殊HP血槽|终局特异点.*所罗门|特异点开放',s) for s,_,_ in rows):
  return None
 if not layout or len(headings)!=1:return []
 if (im[23:59,40:310].min(axis=2)>155).mean()<.45:return []
 topic=headings[0][2:]
 if not re.fullmatch(r'[一-龥]{0,8}(技能|宝具|指令卡|攻击|战斗)',topic):return []
 if re.search('购买|支付|消耗|确认|确定|决定|取消|是否|领取|兑换|圣晶|令咒|续关|放弃|充值|召唤|删除|替换|下载|下一页|下一步|请选择|复活|引继', ''.join(s for s,_,_ in rows)):return []
 def region(left,top,right,bottom):
  return ''.join(s for s,x,y in rows if left<x<right and top<y<bottom)
 intro=region(75,72,595,151)
 step1=region(448,160,710,242)
 step2=region(448,250,710,335)
 footer=region(210,344,558,397)
 if (topic not in intro or '战斗' not in intro or topic not in step1
     or '点击' not in step1 or '图标' not in step1
     or '点击' not in step2 or '图标' not in step2
     or topic not in footer or '战斗' not in footer):return []
 return close_tip(im,LESSON_LABELS[0 if topic=='魔偶技能' else 1])

def same_lesson(before,after,x,y):
 if not (lesson_layout(after) or (costume_layout(before) and costume_layout(after))
         or (bond_layout(before) and bond_layout(after))) or close_tip(after,'X')!=[('X',x,y)]:return False
 return all(cv.absdiff(before[a:b,36:723],after[a:b,36:723]).mean()<5
            for a,b in ((23,59),(77,148),(163,335),(351,390)))

def loading_page(rows):
 # Loading tips may mention drops, victory rewards, servants or even menus.
 return any((s=='小贴士' and 310<x<460 and 80<y<150)
            or (s.startswith('加载中') and 500<x<680 and y>385)
            for s,x,y in rows)

def enemy_wipe_dialogue(rows):
 # Exclude only a clean story frame. A fourth line may be a revive prompt.
 rows=[(s,x,y) for s,x,y in rows if not (s in ('记录','自动') and x>710 and 320<y<395)]
 return (len(rows)==3 and any(s=='跳过' and 680<x<755 and 8<y<45 for s,x,y in rows)
         and any(s=='玛修' and 20<x<100 and 300<y<330 for s,x,y in rows)
         and any(re.fullmatch('敌人全灭[。.]暂时能确保安全了[。.]?',re.sub(r'\s+','',s))
                 and 90<x<400 and 340<y<395 for s,x,y in rows))


def decide(rows,im,age):
 global quest
 from fruit import fruit
 if loading_page(rows):return []
 lesson=battle_lesson(rows,im)
 if lesson is not None:return lesson
 result=fruit(rows)
 if result is not None:return result
 text='|'.join(s for s,x,y in rows)
 if re.search('圣晶石|圣品石|圣晶右',text) and re.search('消耗|使用|支付|续关|召唤|恢复|复活|购买|兑换',text):return []
 def has(p):return bool(re.search(p,text,re.I))
 def find(p,x1=0,y1=0,x2=768,y2=432):
  return next(((s,x,y) for s,x,y in rows if x1<=x<=x2 and y1<=y<=y2 and re.fullmatch(p,s,re.I)),None)
 def hit(item,label=None):
  if not item:return []
  s,x,y=item
  key=re.sub(r'[^a-zA-Z0-9一-龥]','',label or s)[:20]
  if key:
   path=Path('templates')/(key+'.png')
   if not path.exists():
    crop=im[max(y-13,0):y+14,max(x-38,0):x+39]
    cv.imencode('.png',crop)[1].tofile(str(path))
  return [(label or s,x,y)]
 if find('游玩指引',30,94,88,122):
  if (not find('最新情报',30,138,88,169) or not find('查找攻略',30,184,88,216)
      or has('是否|决定|取消|确认|确定|支付|购买|使用圣晶|续关')):return []
  cross=im[13:36,734:757].min(axis=2)>170
  if (cross.shape==(23,23) and cross.mean()<.42 and cross.diagonal().mean()>.70
      and cross[:,::-1].diagonal().mean()>.70):return [('关闭游玩指引',745,24)]
  return []
 if find('游戏公告',350,10,418,34):
  close=find('[X×✕✖]',735,10,759,33)
  if (not close or not find('公告|维护|更新|故障',135,309,642,345)
      or has('是否|决定|取消|确认|确定|支付|购买|使用圣晶|前往|领取|续关')):return []
  return [('关闭游戏公告',*close[1:])]
 if find('从者资料更新[！!]',337,181,428,216):
  close=find('关闭',225,322,302,356)
  if (not close or not find('确认简介',464,322,544,356) or sum(s=='关闭' for s,_,_ in rows)!=1
      or has('是否|使用|支付|购买|消耗|切换账号|召唤|兑换|取消|确定')):return []
  return [('关闭资料提示',*close[1:])]
 if has('无须通关亚种特异点|之前的断章故事'):
  close=find('关闭',346,319,422,358)
  if (not close or not find('终端',657,0,768,53)
      or not find('.*第2部序章.*2018年12月31日.*',313,223,454,261)
      or not find('无须通关亚种特异点.*',311,262,458,291)
      or not find('即可开始[。.]?',341,292,425,319)
      or sum(s=='关闭' for s,_,_ in rows)!=1
      or any('前往' in s and not (s=='而前往第2部故事的序章' and 191<y<225) for s,_,y in rows)
      or has('是否|使用|购买|消耗|确认|确定|支付|领取|召唤|兑换|取消')):return []
  return [('关闭第二部序章说明',*close[1:])]
 if has('播放影片|是否播放该影片'):
  # Only decline optional trailers that the game explicitly offers to replay.
  skip=find('不收看',221,315,303,361)
  if (skip and find('收看',464,315,546,361)
      and sum(s in ('不收看','收看') for s,_,_ in rows)==2
      and find('播放影片',327,62,439,98)
      and find('.*第[12](?:[.．]5)?部 *预告.*',305,124,459,162)
      and find('.*下载资源大小.*[0-9] *MB.*',300,163,460,197)
      and find('是否播放该影片[？?]',321,198,440,231)
      and find('.*图鉴中重新收看.*',291,241,474,284)
      and not has('圣晶|支付|购买|消耗|充值|兑换|确认|确定|取消|下载确认')):return [('跳过可回放预告',*skip[1:])]
  return []
 cancel=find('取消|关闭|稍后|否|放弃续关|不续关',0,180)
 if has('请选择对象|请选择目标|选择技能对象'):return []
 if find('管理室',0,0,115,56) and mission_banner(rows):return []
 if find('在战斗中将出现拥有特殊HP血槽的敌人[。.]?',166,312,293,352):
  if (not find('Break',223,163,314,210) or not find('削减了HP血槽',445,124,565,159)
      or not find('需要多次削减其血槽才可将其击败[。.]?',319,350,469,383)
      or has('购买|确认|取消|确定|领取|圣晶|令咒|使用|消耗|是否|支付')):return []
  return close_tip(im,'关闭多血条说明')
 solomon=find('.*终局特异点.*所罗门.*关卡.*',420,12,685,54)
 bond=find('.*羁绊等级.*(?:Lv|攻击力).*',420,50,688,189)
 power=find('攻击威力提升[！!]',300,211,478,265)
 together=find('.*羁绊最深.*一起战斗.*',260,368,503,415)
 if solomon or bond or together or (power and has('羁绊等级')):
  if (not (solomon and bond and power and together)
      or has('购买|支付|使用|消耗|确定|前往|确认|取消|是否|召唤|兑换|领取|圣晶|令咒|续关')):return []
  return close_tip(im,'关闭所罗门羁绊说明')
 if any('最终战' in s or 'boss' in s.lower() for s,x,y in rows if 450<x<685 and 70<y<110):
  from solomon_map import finale
  key=finale(rows,im)
  if key is not None:
   if not key:return []
   party_ai.plan(rows,im,(418,74))
   if party_ai.quest_key!=key:return []
   quest=party_ai.QUESTS[key.split('-')[0]]['title']
   return [('主线任务',503,96)]
 if has('规定回合数内|满足通关条件即视为败北|是否现在开始挑战关卡'):
  start=find('开始',458,320,549,357)
  if (not find('.*亚特兰蒂斯.*|.*奥林波斯.*|.*阿瓦隆.*|Lostbelt.*',470,0,746,55)
      or not find('关闭',0,0,110,54)
      or not ((sum(117<x<654 and 106<y<376 for s,x,y in rows)==5
               and find('该关卡的队伍编制',313,143,457,164)
               and find('将在战斗开始前进行[。.]?',307,165,453,187))
              or (sum(117<x<654 and 106<y<376 for s,x,y in rows)==6
                  and find('该关卡如果无法在规定回合数内',313,131,457,152)
                  and find('满足通关条件即视为败北[。.]?',307,154,453,175)
                  and find('此外[，,]队伍编制将在战斗开始前进行[。.]?',307,178,453,200)))
      or not find('是否现在开始挑战关卡[？?]?',309,220,454,244)
      or not find('取消',218,320,318,357) or not start
      or has('消耗|支付|购买|圣晶|令咒|使用|召唤|兑换|确认|确定|复活|续关|引继|领取|充值')
      or sum(s.count('是否') for s,x,y in rows)!=1
      or any(sum(s==word for s,x,y in rows)!=1 for word in ('取消','开始','关闭'))):return []
  return [('剧情前开始',*start[1:])]
 if has('本关卡的战斗内容|对话时的剧情选择|剧情选择而发生变化|此外，队伍编制会在战斗前进行'):
  # This notice precedes support selection. It does not choose a branch.
  body=[s for s,x,y in rows if 117<x<654 and 106<y<376]
  start=find('开始',458,320,549,357)
  short=(len(body)==4 and find('本关卡的战斗内容会随着',313,161,457,188)
         and find('对话时的剧情选择而发生变化[。.]?',307,189,453,216) and not has('是否'))
  extended=(party_ai.quest_key=='3000118-2' and len(body)==6
            and find('本关卡的战斗内容会随着',313,131,457,152)
            and find('对话时的剧情选择而发生变化[。.]?',307,154,453,175)
            and find('此外[，,]队伍编制会在战斗前进行[。.]?',307,178,453,200)
            and find('是否开始关卡[？?]?',309,220,454,244)
            and sum(s.count('是否') for s,x,y in rows)==1)
  if (not any(party_ai.quest_key==r[0] for r in party_ai.RUSSIA_BRANCHES.values())
      or not find('永久冻土帝国.*',506,0,698,35) or not find('关闭',0,0,110,54)
      or not (short or extended)
      or not find('取消',218,320,318,357) or not start
      or has('消耗|支付|购买|圣晶|令咒|使用|召唤|兑换|确认|确定|复活|续关|引继|领取|充值')
      or any(sum(s==word for s,x,y in rows)!=1 for word in ('取消','开始','关闭'))):return []
  return [('剧情前开始',*start[1:])]
 if has('该任务没有战斗|是否开始任务'):
  # A story-only modal sits above the map. Its start button is unrelated
  # to the party confirmation and must never fall through to map routing.
  body=[(s,x,y) for s,x,y in rows if 117<x<654 and 106<y<376]
  start=find('任务开始',458,320,549,357)
  if (len(body)!=4 or not find('关闭',0,0,110,54)
      or not find('该任务没有战斗[。.]?',299,165,461,216)
      or not find('是否开始任务[？?]?',300,275,460,313)
      or not find('取消',218,320,318,357) or not start
      or has('消耗|支付|购买|圣晶|令咒|使用|召唤|兑换|确认|复活|续关|引继|领取')
      or any(sum(s==word for s,x,y in rows)!=1 for word in ('取消','任务开始'))):return []
  return [('剧情前开始',*start[1:])]
 if (find('第[一二三四五六七1-7]特异点|终局特异点',300,28,480,64)
     and find('.+开放[！!]',260,64,506,111)):
  if (not find('攻略特异点可获得',485,298,670,345)
      or has('购买|支付|使用|消耗|确定|前往|确认|取消|是否|召唤|兑换|领取')):return []
  return close_tip(im,'关闭特异点开放说明')
 if has('没有相关任务|暂无相关任务|没有可执行的任务'):
  return hit(find('关闭',0,0,110,54),'关闭空任务面板')
 if has('卡牌图鉴'):
  if (not find('卡牌图鉴「灵基一览」已经更新[。.]?',320,160,450,220)
      or has('是否|支付|购买|圣晶石|取消|确认|确定|消耗|领取|前往|引继|召唤')
      or sum(s=='关闭' for s,x,y in rows)!=1):return []
  close=find('关闭',346,316,422,361)
  return [('关闭图鉴更新提示',*close[1:])] if close else []
 if find('.*关卡开放权了[。.]?',282,136,488,176):
  if (not find('终端',600,0,768,55) or not find('通知',0,0,105,54)
      or not find('.*主线物语.*',268,117,495,150)
      or not find('.*可免费兑换[！!]?',278,176,492,211)
      or not find('只要完成兑换.*就能游玩',277,218,488,246)
      or has('是否|支付|购买|圣晶|取消|确认|确定|决定|消耗|领取|前往|召唤|使用道具')
      or find('.*兑换.*',125,300,655,390) or sum(s=='关闭' for s,x,y in rows)!=1):return []
  return hit(find('关闭',346,316,422,361),'关闭主线物语开放说明')
 if find('免费条件达成',305,60,463,108):
  if (not find('终端',600,0,768,55) or not find('达成免费条件之后[，,]?',280,228,490,261)
      or not find('免费兑换[。.]?',295,268,468,297)
      or has('是否|支付|购买|使用道具|取消|确认|确定|消耗|领取|前往|引继|召唤')
      or find('.*兑换.*',125,300,655,390) or sum(s=='关闭' for s,x,y in rows)!=1):return []
  close=find('关闭',346,316,422,361)
  return [('关闭免费条件说明',*close[1:])] if close else []
 if find('灵衣开放',330,40,438,78):
  owner=find('.+的灵衣[，,]?',270,87,490,140)
  opened=find('.+已经开放[。！!]?',270,122,490,170)
  if (not owner or not opened or not 17<=opened[2]-owner[2]<=42
      or has('是否|支付|购买|圣晶石|取消|确认|确定|决定|消耗|领取|前往|召唤')
      or sum(s=='关闭' for s,x,y in rows)!=1):return []
  return hit(find('关闭',345,340,423,380),'关闭灵衣开放提示')
 if find('章节通关奖励',305,60,463,108):
  # A delivery receipt, never a request to open the gift box or claim items.
  delivered=(find('.+已发送至礼物盒[。！!]?',210,160,556,260)
             or (find('概念礼装.+',296,175,472,211) and find('已发送至礼物盒[。！!]?',310,212,458,242)))
  if (not find('终端',600,0,768,55) or not delivered
      or has('是否|支付|购买|使用道具|取消|确认|确定|消耗|领取|前往|引继|召唤')
      or sum(s=='关闭' for s,x,y in rows)!=1):return []
  close=find('关闭',346,316,422,361)
  return [('关闭章节奖励提示',*close[1:])] if close else []
 if find('幕间物语',315,72,455,132) and find('已开放[！!]?',310,266,458,313):
  if has('是否|支付|购买|使用道具|取消|确认|确定|消耗|战斗开始|领取'):return []
  # A quoted interlude title can contain 前往. A separate button still blocks.
  if any('前往' in s and not (280<x<490 and 132<y<220 and
                              re.fullmatch(r'[「\[][^「」\[\]]+[」\]]',s)) for s,x,y in rows):return []
  if sum(s=='关闭' for s,x,y in rows)!=1:return []
  close=find('关闭',346,316,422,361)
  if close:return [('关闭幕间开放提示',*close[1:])]
  if not find('关闭',175,250,345,385):return []
 if has('强化关卡') and has('已开放'):
  return hit(find('关闭',310,290,451,380),'关闭强化开放提示')
 if find('强化任务',565,0,768,50) and has('任务进行度|AP23'):
  for who in ('阿尔托莉雅','诸葛孔明','斯卡哈','弗拉德三世'):
   for s,x,y in rows:
    if x>410 and 65<y<355 and '强化关卡' in s and who in s and any(420<u<560 and 30<v-y<60 and t=='AP23' for t,u,v in rows):
     info('强化任务 %s',s)
     return [('强化关卡'+who,522,y+20)]
  return []
 if has('攻略提示') and has('敌方编队|最终战'):
  return hit(find('关闭',240,240,530,390),'关闭攻略提示')
 if has('是否开始关卡') and has('战斗前进行编队'):
  return hit(find('开始',380,190),'剧情前开始')
 if enemy_wipe_dialogue(rows):return hit(find('跳过',680,8,755,45),'剧情跳过')
 if has('全灭|战败|战斗失败|挑战未成功|是否.*续关|是否.*继续战斗|确认撤退|确定.*撤退|挑战失败'):
  return []  # Defeat is handed off before navigation or resource spending.
 if has('购买|消耗圣晶石|恢复体力|恢复AP|灵基变还|出售确认|召唤确认|是否使用|替换存档|引继|删除账号|圣晶石复活|使用令咒'):
  return hit(cancel,'取消消耗') if age>=60 else []
 if has('使用技能|发动技能|技能使用确认') and not has('令咒|圣晶石'):
  return hit(find('确定|使用|是',350,190),'确认技能')
 if has('通信失败|连接失败|网络异常|连接超时'):
  return hit(find('重试|重新连接|再试一次'))
 if has('是否.*跳过|跳过.*剧情|跳过.*故事|确定.*跳过'):
  return hit(find('是|确定|跳过|OK',300,150),'确认跳过')
 if has('从者强化|技能强化|强化确认|强化素材|是否进行强化合成|强化对象|素材选择'):return []
 if has('好友列表|好友搜索|好友数|解除好友|好友申请列表'):return []
 if find('终端',600,0,768,55):
  from portable_vision import _blocked
  from portable_map import locate,optional_chapter,terminal_arrows
  if _blocked(rows) or any(s in ('关闭','返回') for s,_,_ in rows):return []
  if len(terminal_arrows(im))>1:return []
  path=Path('templates/terminal_next.png')
  marker=cv.imread(str(path)) if path.is_file() else None
  if marker is not None and marker.shape[0]<=im.shape[0] and marker.shape[1]<=105:
   _,score,_,(_,y)=cv.minMaxLoc(cv.matchTemplate(im[:,610:715],marker,cv.TM_CCOEFF_NORMED))
   if score>.78 and 40<y<350:
    chapter=find('.*(特异点|异闻带|异闻域|序章|终局|Lostbelt|地狱界曼荼罗|序／2018).*',375,y,625,y+75)
    if chapter and not optional_chapter(rows,y+30):
     info('终端主线 %s',chapter[0])
     return [('进入主线章节',535,y+65)]
  # The animated arrow can move several pixels relative to the chapter.
  pt=locate(rows,im,'terminal')
  return [('进入主线章节',*pt)] if pt else []
 if has('确认购买|支付|消耗道具确认|确定要|是否执行|是否消耗|是否使用|是否继续') and not has('是否.*跳过'):
  return hit(find('取消|否',90,180,385,400),'取消未知操作') if age>=60 else []
 found=route(rows,im,age) if im.any() else []
 if found or has('助战选择|队伍确认'):return found
 if has('区服选择') and has('清除缓存') and has('iOS') and not has('确认|是否|安卓'):
  return [('标题进入',375,330)]
 if has('选择助战|选择支援|选择.*支援从者|出击准备|队伍编成|队伍选择|关卡确认'):return []
 if has('获得量子合计|获得的战利') and has('持有量子|显示切换'):
  return hit(find('下.*步.*|下步',550,340) or ('下一步',660,383),'下一步')
 if has('请点击游戏界面|请点击画面|与从者的牵绊|牵绊等级提升|御主经验|御主礼装经验|获得战利品'):
  return hit(find('下一步|确定|关闭',0,250) or ('继续',385,391),'战斗结算')
 if has('战斗结果|战利品|获得经验|羁绊点数|羁绊等级|通关奖励|获得物品|任务完成|战斗胜利|任务结果|获得的物品|获得EXP|经验值获得'):
  return hit(find('下一步|下一个|下一页|确定|关闭|次へ|NEXT|继续',0,220) or ('结算翻页',385,408),'战斗结算')
 if has('好友申请|申请好友|关注对方'):
  return hit(find('不申请|不关注|取消|关闭|否',0,180))
 if has('活动公告|登录奖励|连续登录|累计登录|游戏公告|公告一览'):
  return hit(find('关闭|确定|下一步',0,220))
 # A branch can still have a SKIP button in the top corner.
 keys={party_ai.scene_key,party_ai.quest_key}-{''}
 if any(babylonia_choices.is_branch(rows,k) for k in keys):
  return babylonia_choices.choose(rows,next(iter(keys))) if len(keys)==1 else []
 if find('SKIP|跳过',580,0,768,95):
  return hit(find('SKIP|跳过',580,0,768,95),'剧情跳过')
 if find('自动',710,368,760,390) and find('.{4,}',25,345,660,411) and find('.+',25,300,220,330):
  if im[338:413,28:670,0].mean()>im[338:413,28:670,2].mean()+22 and (im[7:41,674:761].min(axis=2)>235).sum()>180:
   return hit(('跳过',714,25),'剧情跳过')
 if find('自动战斗',450,0) and has('回合|战斗开始'):
  return hit(find('自动战斗',450,0))
 # Miniature cards can occupy the Attack button area during an NP.
 # Require a separate control that disappears during the animation.
 if (find('攻击',625,305,750,398) and has('宝具|暴击星|生命')
     and find('御主|御主技能|战斗菜单|战斗|令咒',607,18,761,220)):
  return [('攻击',680,360)]
 # During attack animations three miniature cards can still be read at the right edge.
 cards={i for i,x in enumerate((77,231,384,537,691)) for s,u,y in rows
        if abs(u-x)<50 and 305<y<380 and re.fullmatch('技击|力击|迅击|Buster|Arts|Quick',s,re.I)}
 if len(cards)>=3 and find('返回',668,380):
  return [('指令卡',x,302) for x in (84,234,384)]
 if has('是否|确认购买|使用道具|确定要|注意事项|支付|消耗道具'):
  return hit(cancel,'关闭未知提示') if age>=60 else []
 node=find('NEXT|主线任务|主线关卡|主线物语|继续主线',0,30,760,400)
 if node and not find('关闭|管理室',0,0,110,55):
  quest=next((s for s,x,y in rows if '第' in s and '节' in s and abs(y-node[2])<70),quest)
  return hit(node,'主线推进')
 if has('关闭') and has('特异点|异闻带|Lostbelt|曼荼罗') and find('关闭',0,0,110,55):
  return hit(find('关闭',0,0,110,55),'退出未识别关卡面板') if age>=12 else []
 if age>=60:
  if find('关闭|返回',0,0,120,55) and not has('战斗菜单|强化|召唤|好友|出售|编成'):
   return hit(find('关闭|返回',0,0,120,55),'超时安全返回')
  if cancel:return hit(cancel,'超时关闭')
  if has('点击.*继续|点击.*屏幕|TOUCHSCREEN|点击.*空白'):
   return [('超时点击空白',385,405)]
 return []

def locked_pair(rows):
 """Handle fixed duos only when both guests and all four locks agree."""
 from portable_vision import _blocked
 if _blocked(rows):return []
 if party_ai.quest_key=='3000007-1':
  pair=(('盾兵',44,128),('魔术师',164,126),('40级',54,322),('90级',173,322))
 elif party_ai.quest_key in ATLANTIS_DUO:
  level='45级' if party_ai.quest_key=='3000506-2' else '75级'
  second=(('+',206,117),('助战',225,117)) if any(s=='+' and abs(x-206)<10 for s,x,y in rows) else (('+助战',220,118),)
  pair=(('+助战',99,118),*second,('暗匿者',164,127),('100级',49,322),(level,174,322))
 else:return []
 def at(label,x,y):
  return sum(s==label and abs(u-x)<24 and abs(v-y)<11 for s,u,v in rows)==1
 if (not all(at(*r) for r in (('返回',65,25),('双人战',384,27),('队伍确认',695,21),
               *pair,
               ('出击成员固定',81,213),('出击成员固定',201,213),
               ('关',531,409),('战斗开始',700,402)))
     or not all(at('只有助战',x,220) and at('可以出击',x,236) for x in (321,449,570,690))
     or any(re.search('攻略提示|支付|圣晶|是否|确定|道具不足|取消|恢复|关闭|使用后',s)
            for s,_,_ in rows)):return []
 return [('开始任务',700,402)]


def locked_mash(rows):
 """The first Russian field battle has one weakened Shielder and no party tabs."""
 from portable_vision import _blocked
 if party_ai.quest_key!=MASH_SURVIVAL or _blocked(rows):return []
 def at(label,x,y):
  return sum(s==label and abs(u-x)<20 and abs(v-y)<10 for s,u,v in rows)==1
 if (not all(at(*r) for r in (('返回',65,25),('单骑出击',384,27),('队伍确认',695,21),
               ('盾兵',44,128),('能力',110,211),('弱化',110,224),
               ('关',531,409),('开始任务',700,402)))
     or not all(at('出击限制',x,213) and at('仅限特定成员',x,228) and at('能够出击',x,243)
                for x in (201,321,449,570,690))
     or any(re.search('确定|取消|恢复|关闭|使用后|攻略提示',s) for s,_,_ in rows)):return []
 return [('开始任务',700,402)]


def launch_formation(rows,im):
 if party_ai.quest_key=='3000607-1':
  required=[('受限',384,27),('队伍确认',695,21),('返回',65,25),('关',531,409),
            ('剑士',164,127),('枪兵',284,128),('出击成员固定',200,213),
            ('出击成员固定',321,213),('战斗开始',700,403)]
  if (all(sum(t==s and abs(u-x)<16 and abs(v-y)<10 for t,u,v in rows)==1 for s,x,y in required)
      and not any(re.search('圣晶|是否|取消|确定|决定|关闭|恢复|条件|限制|攻略提示',t) for t,_,_ in rows)):
   return [('开始任务',700,402)]
  return []
 if party_ai.quest_key=='3000505-3':
  def at(s,x,y):
   return sum(t==s and abs(u-x)<20 and abs(v-y)<11 for t,u,v in rows)==1
  if (all(at(*a) for a in [('仅限先发',384,27),('队伍确认',695,21),('返回',65,25),
          ('关',531,409),('盾兵',44,126),('裁定者',164,128),('战斗开始',700,403)])
      and (at('骑兵',284,126) or at('骑宾',284,126))
      and all(at('出击成员固定',x,213) for x in (200,320))
      and all(at('限定3骑',x,220) and at('出击',x,236) for x in (450,570,690))
      and not any(re.search('圣晶|是否|取消|确定|决定|关闭|恢复|条件|限制|攻略提示',t) for t,_,_ in rows)):
   return [('开始任务',700,402)]
  return []
 if party_ai.quest_key in INDIA_LOCKED:
  def at(s,x,y):
   return any(t==s and abs(u-x)<24 and abs(v-y)<12 for t,u,v in rows)
  if (all(at(*a) for a in [('受限',384,27),('队伍确认',695,21),('返回',65,25),('关',531,409),('盾兵',44,126)])
      and any(at(t,700,403) for t in ('战斗开始','开始任务'))
      and all(at('出击成员固定',x,213) for x in (200,320,450))
      and not any(re.search('圣晶|是否|取消|确定|关闭|恢复|条件|攻略提示',t) for t,_,_ in rows)):
   return [('开始任务',700,402)]
  return []
 if party_ai.quest_key in SIN_DUO:
  from portable_vision import _blocked
  if party_ai.borrowed_name!='莲偶' or _blocked(rows):return []
  def at(label,x,y):
   return sum(s==label and abs(u-x)<24 and abs(v-y)<12 for s,u,v in rows)==1
  if (not all(at(*r) for r in (('返回',65,25),('双人战',384,27),('队伍确认',695,21),
           ('盾兵',44,128),('枪兵',164,126),('关',531,409),('开始任务',700,403)))
      or not all(at('限定2骑',x,220) and at('出击',x,235) for x in (321,449,570,690))
      or any(re.search('是否|恢复|关闭|取消|确定|圣晶|编成条件|编成限制|攻略提示',s) for s,_,_ in rows)):return []
  return [('开始任务',700,403)]
 if party_ai.quest_key in (NORDIC_SOLO,'3000506-1',*ATLANTIS_SOLO):
  from portable_vision import _blocked
  required=[('返回',65,25),('单骑出击',384,27),('队伍确认',696,22),('自动使用',494,400),('关',531,409)]
  if any(re.search('圣晶|购买|支付|编制限制',s) for s,_,_ in rows):return []
  if party_ai.quest_key in ATLANTIS_SOLO:
   level,hp=ATLANTIS_SOLO[party_ai.quest_key]
   required.extend([('+助战',99,118),(level,49,322),(hp,106,338),('战斗开始',700,403)])
  elif party_ai.quest_key==NORDIC_SOLO:
   required.extend([('+助战',99,118),('Unknown',81,183),('开始任务',700,403)])
  else:
   required.extend([('助战',105,118),('暗匿者',44,128),('战斗开始',700,403)])
  for x in (201,321,450,570,690):
   required.extend([('非编成对象',x,213),('仅限助战',x,228),('可出击',x,243)])
  if (_blocked(rows) or any(re.search('攻略提示|是否|关闭|恢复|编成限制|取消|决定|确定',s) for s,_,_ in rows)
      or not all(sum(s==label and abs(u-x)<15 and abs(v-y)<8 for s,u,v in rows)==1
                 for label,x,y in required)):return []
  return [('开始任务',700,403)]
 if party_ai.quest_key in FIXED_FORMATIONS:
  return locked_mash(rows) if party_ai.quest_key==MASH_SURVIVAL else locked_pair(rows)
 if any(s in ('双人战','只有助战','单骑出击') for s,_,_ in rows):return []
 return party_ai.formation(im)


def route(rows,im,age=0):
 global quest
 text='|'.join(s for s,x,y in rows)
 def locate(name):
  if not Path('templates/'+name+'.png').is_file():return None
  t=cv.imread('templates/'+name+'.png')
  _,v,_,(x,y)=cv.minMaxLoc(cv.matchTemplate(im,t,cv.TM_CCOEFF_NORMED))
  if v>.78:return (x+t.shape[1]//2,y+t.shape[0]//2)
 if '从者资料更新' in text or ('幕间物语' in text and '已开放' in text):
  return [('关闭资料提示',x,y) for s,x,y in rows if s=='关闭' and 175<x<360 and y>250][:1]
 if '队伍确认' in text and (locate('start') or any(x>590 and y>370 and s in ('开始任务','开始战斗','战斗开始') for s,x,y in rows)):
  return launch_formation(rows,im)
 if '助战选择' in text:
  if not party_ai.ready_list(rows):return []
  return party_ai.choose(rows,im)
 headers=''.join(s for s,x,y in rows if x>465 and y<58)
 chapter=party_ai._map_id(headers) or re.search('特异点|异闻带|异闻域|Lostbelt',headers,re.I)
 if not chapter and '关闭' in text:
  direct=direct_prologue(rows,im)
  if direct:
   pt,key=direct
   party_ai.plan(rows,im,pt)
   if party_ai.scene_key!=key:return []
   quest=party_ai.QUESTS[key.split('-')[0]]['title']
   info('第二部序章 %s %s',key,quest)
   return [('主线任务',pt[0]+85,pt[1]+22)]
 if chapter and '关闭' in text:
  pt=locate('next')
  # The dimmed map can still have a stronger NEXT match behind the panel.
  if not pt or not (365<pt[0]<475 and pt[1]<380):
   from portable_map import locate as locate_map
   pt=locate_map(rows,im,'quest')
  if pt and 365<pt[0]<475 and pt[1]<380 and any(451<x<710 and abs(y-pt[1])<70 and re.search('AP|进行度|推荐|消耗|主线|MainQuest',s,re.I) for s,x,y in rows):
   quest=next((s for s,x,y in rows if re.search('第.+节',s)),quest)
   party_ai.plan(rows,im,pt)
   info('关卡 %s',quest)
   return [('主线任务',pt[0]+85,pt[1]+22)]
  if '自由关卡' in text and not re.search('第.+节|主线关卡',text):
   return [('退出自由关卡',65,25) for s,x,y in rows if s=='关闭' and x<110 and y<50][:1]
 if ('关闭' not in text and any(s=='管理室' and x<110 and y<52 for s,x,y in rows)
     and any(s=='菜单' and x>610 and y>344 for s,x,y in rows)):
  from portable_map import locate as locate_map
  from portable_vision import _blocked
  if _blocked(rows):return []
  if party_ai._map_id(headers)==108 and '终局特异点' in headers and '所罗门' in headers:
   from solomon_map import pillar_map
   moves=pillar_map(rows,im,age)
   if moves is not None:return moves
  pt=locate('next') or locate('mark')
  if pt and '终局特异点' in headers and '所罗门' in headers:
   # The arrow can hang above a node outside the viewport. Never clamp it.
   if not (120<pt[0]<700 and 32<pt[1]<301):pt=None
  if pt:return [('主线地图',pt[0],min(380,pt[1]+64))]
  # A moving arrow may miss a local template while still having a clear tip.
  spot=party_ai.next_phase_spot(party_ai._map_id(headers)) if age>=2 else ''
  pt=locate_map(rows,im,'map',expected_spot=spot)
  if pt:return [('主线地图',*pt)]
  if chapter and age>=5:
   return [('返回终端重新定位主线',x,y) for s,x,y in rows if s=='管理室' and x<110 and y<52][:1]
 return []










