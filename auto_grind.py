import os,sys,ctypes,time,logging,threading,re,msvcrt,subprocess
import unicodedata
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
from logging.handlers import RotatingFileHandler
from probe import adb,focus,reconnect
import fruit,party_ai,borrowed_skills,support_levels,story_guests
import settings
import mystic_codes as mystic
from farm import Farm
from portable_skills import PROTECTED as SKILL_RISK
from functools import lru_cache
from copy import deepcopy
from session_state import Session, MASH_SURVIVAL, FIXED_FORMATIONS, NORDIC_SOLO, SIN_DUO, INDIA_LOCKED
import cv2 as cv,numpy as np
from rapidocr_onnxruntime import RapidOCR
cv.setNumThreads(2)
log=logging.getLogger('grind')
log.setLevel(logging.INFO)
if __name__=='__main__':
 h=RotatingFileHandler('grind.log',maxBytes=4000000,backupCount=4,encoding='utf8')
 h.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
 log.addHandler(h)
info=log.info
stop=threading.Event()
corner_pending=threading.Event()
stop_note=''
game_touch=None
def request_stop(note):
 global stop_note
 if stop.is_set():return
 stop_note=note
 stop.set()
 if (settings.LOCAL/'schedule.json').exists():
  try:(settings.LOCAL/'schedule-paused').touch()
  except OSError:log.exception('无法标记定时任务暂停')
 info('紧急停止 %s',stop_note)

def corner_active(p):
 return bool(ctypes.windll.user32.GetCursorPos(ctypes.byref(p)) and p.x==0 and p.y==0)

def watch(hold=0):
 from ctypes.wintypes import POINT
 p=POINT()
 since=None
 while not stop.wait(.05):
  if Path('STOP').exists():
   return request_stop('STOP 文件')
  if hold is None:continue
  if corner_active(p):
   corner_pending.set()
   now=time.monotonic()
   if since is None:since=now
   if now-since<hold:continue
   return request_stop('鼠标左上角停留1秒' if hold else '鼠标左上角')
  else:
   since=None
   corner_pending.clear()
   continue
def small(im):
 return cv.resize(im,(768,432),interpolation=cv.INTER_AREA)
Path('templates').mkdir(exist_ok=True)
LOCAL_PROFILE=all(Path('samples',f+'.png').exists() for f in ('attack','frame416','frame522','frame527','frame482','arjuna','boss','cards','frame493'))
@lru_cache(None)
def private_pic(name):
 return tactics.pic(name) if LOCAL_PROFILE else np.zeros((432,768,3),np.uint8)

def template(name,src,x,y,w,h):
 if not LOCAL_PROFILE:return None
 a=small(cv.imread('samples/'+src+'.png'))[y:y+h,x:x+w]
 if __name__=='__main__' and not Path('templates/'+name+'.png').exists():
  cv.imwrite('templates/'+name+'.png',a)
 return a
atk=template('attack','attack',645,342,70,36)
arrow=template('arrow','cards',53,154,62,46)
back=template('back','cards',694,400,52,20)
template('start','party',663,391,75,22)
template('next','quest',389,58,58,36)
template('mark','map',356,102,58,40)
template('lead','party',38,130,71,56)
def match(im,t):
 return cv.minMaxLoc(cv.matchTemplate(im,t,cv.TM_CCOEFF_NORMED))[1]
def arrows(im):
 scores=cv.matchTemplate(im,arrow,cv.TM_CCOEFF_NORMED)
 pts=[]
 for _ in range(5):
  _,v,_,(x,y)=cv.minMaxLoc(scores)
  if v<.78:break
  pts.append((x+31,y+49))
  scores[max(0,y-42):y+43,max(0,x-50):x+51]=0
 return sorted(pts)
slow_icon=template('slow','choices',659,21,45,23)
speed=template('speed','choices',650,44,65,18)
return_btn=template('return','choices',695,401,54,17)
aoe=template('aoe','choices',486,133,78,43)
single=template('single','choices',344,141,82,32)
red=template('buster','choices',49,326,55,39)
blue=template('arts','choices',200,324,56,38)
morgan=template('morgan','frame14',483,126,83,47)
wave2=template('second','frame14',530,6,32,19)
hercules=template('hercules','dual_np',205,135,84,34)
saber=template('saber','dual_np',336,125,98,52)
crit80=template('crit80','dual_np',355,216,44,20)
scathach=template('scathach','scathach',471,125,104,54)
scathach_face=template('scathach_face','scathach',49,256,48,46)
monk=template('monk','monk',465,124,112,49)
wave1=template('wave1','monk',530,6,32,19)
wave3=template('wave3','dual_np',530,6,32,19)
vlad=template('vlad','vlad_np',198,134,97,34)
vface=template('vface','vlad_np',52,251,47,51)
arjuna=template('arjuna','arjuna_np',467,124,116,52)
aface=template('aface','arjuna_np',243,248,44,11)
hface=template('hface','herc_chain',62,251,50,50)
crit100=template('crit100','redcrit',502,216,56,20)
crit60=template('crit60','redcrit',51,216,46,20)
import tactics
orion=template('orion','frame240',472,132,109,45)
melu=template('melusine','frame269',462,126,125,49)
charged=set()
beast_np=private_pic('frame422')[136:180,190:302]
def dim_wave(a,refs):
 # The hand overlay dims both numerals. Require one clear, distinct pair.
 mask=(a.min(axis=2)>110).astype(np.uint8)
 if not mask.std():return (0,0)
 scores={}
 for ref,pair in refs:
  if ref.std():
   scores[pair]=max(scores.get(pair,0),match(mask,ref))
 if not scores:return (0,0)
 best=max(scores,key=scores.get)
 score=scores.pop(best)
 return best if score>.75 and score-max(scores.values(),default=0)>.09 else (0,0)

def wave_pair(im):
 a=im[2:24,519:568]
 def digits(img):return (img.min(axis=2)>152).astype(np.uint8)
 scores=[]
 refs=[]
 for f,i in ((416,(1,3)),(426,(2,3)),(431,(3,3)),(450,(1,2)),(204,(2,2)),(235,(1,1)),(493,(2,2))):
  ref=tactics.pic('frame'+str(f))[7:21,531:559]
  refs.append((digits(ref),i))
  scores.append((max(match(a,ref),match(digits(a),refs[-1][0])),i))
 score,pair=max(scores)
 return pair if score>.73 else dim_wave(a,refs)

def stage(im):
 # The tactical policy uses 3 for the last wave, including 1/1 and 2/2.
 current,total=wave_pair(im)
 return 3 if total and current==total else current

def reserve_np(result,wave,own,role,danger=False,*,intact=True,rescue=False):
 if wait_opening():return []
 if party_ai.quest_key=='3000006-1' and wave==1 and not (danger or rescue):
  return [p for p in result if p[1]!=385]
 if party_ai.quest_key in tactics.WAIT_ENEMY_NP:
  result=[p for p in result if p[0]!='石兵八阵' and
          not (intact and own and role=='ibuki_castoria' and p[1]==385)]
 if role=='ibuki_castoria' and not intact:
  if (own and wave==3 and eresh_relay_active() and any(p[:2]==('兽冠',246) for p in result)
      and any(p[1]==523 for p in result)):
   return sorted(result,key=lambda p:(385,523,246).index(p[1]))
  return result
 if own and role=='ibuki_castoria':
  cards={(246,385,523).index(p[1]):p for p in result}
  return [cards[i] for i in tactics.ibuki_nps(cards,wave,danger)]
 if (own and role=='castoria' and intact and wave==3
     and any(p[:2]==('血染的王鬼',246) for p in result)
     and any(p[1]==523 for p in result)):
  return sorted(result,key=lambda p:-p[1])
 if wave not in (1,2):return result
 positions=(246,385,523)
 cards={positions.index(p[1]):p for p in result}
 supports=[i for i,p in cards.items() if p[0]=='石兵八阵' or
           (not own and i==1 and p[0]=='就绪宝具' and role in ('aoe','single'))]
 waver=[i for i,p in cards.items() if p[0]=='石兵八阵']
 return [cards[i] for i in tactics.early_np(cards,wave,own,role,supports,danger,waver,rescue=rescue)]

def remaining_enemies(im,threshold=.85):
 # One wave can contain several sets of three enemies. The index alone can't
 # distinguish them. A covered counter is unknown, not proof of a final group.
 if 'ocr' not in globals():return None
 strip=cv.resize(im[27:47,525:585],None,fx=3,fy=3)
 records=ocr(strip,use_det=False,use_cls=False)[0] or []
 counts=[]
 for label,conf in records:
  count=tactics.enemy_count(label)
  if count and conf>=threshold:counts.append(count)
 return min(counts,default=None)

def portable_battle_rows(im,rows):
 # A support NP badge can cover the final character. Never expand an
 # ambiguous prefix ("还剩1" could be "还剩11名") without a second reading.
 counts=[i for i,(s,x,y) in enumerate(rows) if 517<x<595 and 29<y<47 and '还剩' in s]
 if (len(counts)!=1 or rows[counts[0]][0]!='还剩1' or 'ocr' not in globals()
     or tactics.enemy_gauges(im)!=(True,True)):return rows
 rec=ocr.text_rec([cv.resize(im[27:46,532:585],None,fx=3,fy=3)])[0]
 if not rec or len(rec)!=1 or rec[0][1]<.88 or rec[0][0] not in ('还剩1名','还剩1久'):return rows
 checked=list(rows)
 i=counts[0]
 checked[i]=(rec[0][0],*rows[i][1:])
 return checked

def turn_digit(im):
 # Only the upper part of the rightmost digit stays clear of NP card badges.
 return im[51:60,544:552].min(axis=2)

class TacticHandoff(Exception):
 """No safe automatic action for this confirmed encounter."""

def future_team():
 return party_ai.own and party_ai.borrowed_role=='ibuki_castoria' and party_ai.goetia_duel()

def wait_opening(im=None):
 if party_ai.quest_key=='3000603-2':
  if skill_times.get('talos_open'):return False
  if im is None:return True
  turn=future_turn(im,'塔罗斯')
  info('塔罗斯 第%d回合 %s',turn,'保留宝具' if turn<3 else '耐性解除，开始输出')
  if turn<3:return True
  skill_times['talos_open']=True
  return False
 if party_ai.goetia_opening(party_ai.quest_key):return True
 phase=party_ai.russia_finale()
 if phase!='kadoc':return phase=='survive'
 # The first three regular attacks consume Anastasia's invincibility.
 # The hand may cover the turn counter. Only an Attack-phase read can
 # release the hold. These flags are reset on each new battle.
 if skill_times.get('kadoc_later'):return False
 if im is None:return True
 if future_turn(im,'皇女')==1:return True
 skill_times['kadoc_later']=True
 return False

def future_turn(im,boss='盖提亚'):
 # The OCR can drop the narrow 1 in 1回合. Include the tens position
 # when matching its glyph, so that 11 does not restart the opening.
 def first(a):
  return (a[51:63,536:552].min(axis=2)>163).astype('uint8')*255
 if match(first(im),first(tactics.pic('frame416')))>.91:return 1
 crops=[cv.resize(im[49:67,left:right],None,fx=5,fy=5,interpolation=cv.INTER_CUBIC)
        for left,right in ((536,585),(538,588))]
 rows=ocr.text_rec(crops)[0]
 turns=[int(m[1]) for value,score in rows if score>=.88 and
        (m:=re.fullmatch(r'([1-9][0-9]?)回合',unicodedata.normalize('NFKC',value).strip()))]
 if len(turns)==2 and turns[0]==turns[1] and turns[0]>1:return turns[0]
 raise TacticHandoff(boss+'回合数字不明确，保留当前回合')

def future_hand(cards,played):
 stamp=skill_times.get('future_stamp',-999)
 turn=skill_times.get('future_turn',0)
 if not turn or not 0<=time.monotonic()-stamp<12:
  raise TacticHandoff('缺少盖提亚当回合的攻击前记录')
 plan=tactics.future_nps(turn,cards,played)
 if plan is None:
  raise TacticHandoff('盖提亚首回合未确认术呆宝具可选')
 return plan,turn==1

def reinforcement_hint(im,key,sent_at):
 quest=party_ai.BOSSES.get(key,{})
 total=len(quest.get('end',()))
 waves=quest.get('waves')
 if waves not in (1,2,3) or total<=3 or wave_pair(im)!=(waves,waves):return None
 count=remaining_enemies(im,.90)
 if not count or not 3<count<=total:return None
 digit=turn_digit(im)
 if digit.std()<22:return None
 return key,sent_at,digit,waves

def same_reserve_turn(im,hint):
 if not hint:return False
 key,sent_at,previous,waves=hint
 return (party_ai.quest_key==key and 0<=time.monotonic()-sent_at<6
         and wave_pair(im)==(waves,waves) and match(turn_digit(im),previous)>.87)

def captain_bar(im):
 # A single purple break gauge belongs to the captain. Require a second
 # signal from the enemy HUD before targeting, not the reinforcement count.
 candidates=[]
 for left in (0,150,300):
  b,g,r=cv.split(im[23:30,left+48:left+75])
  if ((b>110)&(g<60)&(r>50)&(r<170)).sum()>=18:candidates.append(left)
 return candidates[0] if len(candidates)==1 else None

def captain_action(im):
 if not party_ai.russia_captain() or wave_pair(im)!=(1,1):return []
 left=captain_bar(im)
 if left is None or 'ocr' not in globals():return []
 marked=selected_bars(im)
 if len(marked)!=1:return []
 if skill_times.get('captain')!=left:
  crops=(im[23:40,left+67:left+143],im[24:40,left+61:left+146],
         im[10:22,left+47:left+108],im[9:23,left+46:left+116])
  labels=ocr.text_rec([cv.resize(c,None,fx=4,fy=4,interpolation=cv.INTER_CUBIC) for c in crops])[0]
  if not labels or len(labels)!=4:return []
  full=all(conf>=.9 and re.fullmatch('260,?950',unicodedata.normalize('NFKC',s))
           for s,conf in labels[:2])
  named=all(conf>=.84 and party_ai.norm(s)=='杀戮猎兵长' for s,conf in labels[2:])
  if not (full or named):return []
  skill_times['captain']=left
  info('百人增援 核实杀戮猎兵长 第%d列，等候目标标记',left//150+1)
 if marked!=[left]:return [('锁定杀戮猎兵长',left+74,24)]
 return []

def sin_focus(im):
 # SIN 6-2 ends on the first break of Xiang Yu. Check both enemy HUDs.
 if not party_ai.sin_break() or wave_pair(im)!=(1,1) or 'ocr' not in globals():return []
 marked=selected_bars(im)
 if marked!=[300]:return []
 strips=[cv.resize(im[9:23,x:x+67],(268,56)) for x in (196,346)]
 labels=ocr.text_rec(strips)[0]
 if (len(labels)==2 and all(c>=.80 for _,c in labels)
     and party_ai.norm(labels[0][0]) in ('重瞳','项羽') and party_ai.norm(labels[1][0])=='兰陵王'):
  return [('锁定重瞳',224,24)]
 return []

def captain_guard(im):
 if not party_ai.russia_captain() or wave_pair(im)!=(1,1):return []
 action=captain_action(im)
 if action or tactical_wave(im)==3:return action
 # Even with a single free position, the seventh enemy must be on the
 # field after six kills. Never use that count to infer its position.
 remaining=remaining_enemies(im,.93)
 if remaining is not None and 3<remaining<=94:
  raise TacticHandoff('请核对杀戮猎兵长目标')
 return []

def tactical_wave(im,attack_hint=None):
 wave=stage(im)
 if wave not in (0,3):return wave
 if party_ai.russia_captain():
  target=skill_times.get('captain')
  if (wave==3 and target is not None and wave_pair(im)==(1,1)
      and captain_bar(im)==target and selected_bars(im)==[target]):return 3
  return 1
 if wave==3 and party_ai.russia_ghosts() and wave_pair(im)==(3,3):return 3
 count=remaining_enemies(im)
 if count is not None and count>3:
  info('仍有后续敌人，按首批敌人分配技能与宝具')
  return 1
 if count is None and wave==3 and same_reserve_turn(im,attack_hint):
  info('选牌人数被遮挡，沿用本回合攻击前已核实的增援')
  return 1
 return wave

def gold_evade(strip,icon):
 if match(strip,icon)>.90:return True
 # The gold strokes are opaque but the transparent surround changes
 # radically against a red backdrop. Compare only the colored pixels
 # on the status row, never the moving scenery above and below it.
 b,_,r=cv.split(icon.astype(np.int16))
 mask=((r>175)&(r-b>70)).astype(np.uint8)
 n=int(mask.sum())
 if n<16:return False
 delta=cv.matchTemplate(strip[3:15],icon,cv.TM_SQDIFF,mask=mask)
 return cv.minMaxLoc(delta)[0]<n*3*13**2

def selected_bars(im):
 marked=[]
 for left in (0,150,300):
  h,s,v=cv.split(cv.cvtColor(im[:45,left:left+49],cv.COLOR_BGR2HSV))
  if ((h>90)&(h<125)&(s>125)&(v>130)).sum()>=200:marked.append(left)
 return marked

def evade_target(im):
 # This calibration is for the gold Evade icon, not Tristan's one-hit
 # harp. Only a living enemy with a unique blue target outline counts.
 if not Path('samples/ushi5_ready.png').is_file():return None
 bars=list(tactics._enemy_bars(im))
 if not bars or any(full for _,_,_,full in bars):return None
 marked=selected_bars(im)
 if len(marked)!=1:return None
 left=marked[0]
 if not any(abs(x-96-left)<=2 for x,_,_,_ in bars):return None
 icon=tactics.pic('ushi5_ready')[63:75,319:332]
 if gold_evade(im[60:79,left:left+110],icon):return left
 return None

def evade_candidate(im,actor):
 if (actor not in (borrowed_skills.KINTOKI,borrowed_skills.PHANTASMOON,borrowed_skills.OZYMANDIAS) or party_ai.own
     or party_ai.fixed_party or party_ai.borrowed_role!='single' or not party_ai._auto_encounter()
     or party_ai.preferences.get('support','auto')!='auto' or party_ai.quest_key=='1000630-2'):
  return None
 left=evade_target(im)
 if left is None:return None
 pair=wave_pair(im)
 if not pair[0] or ('held_evade',pair,left) in skill_times:return None
 return pair,left

def mixed_purge(ready,names):
 return (0 in ready and party_ai.ibuki_single_guest()
         and '伊吹童子' in names[0] and '诸葛孔明' in names[1])

def note_evade(im,now):
 skill_times.pop('evade',None)
 if not charged or 'ocr' not in globals():return
 actor=(party_ai.borrowed_name,party_ai.borrowed_class)
 candidate=evade_candidate(im,actor)
 if not candidate:return
 guests=[i for i in charged if guest_badge(im,i)]
 if len(guests)!=1:return
 slot=guests[0]
 names=frontline_names(im)
 if borrowed_skills.identify(party_ai.borrowed_name,party_ai.borrowed_class,names[slot])!=actor:return
 # Only the known mixed party has Water Ibuki as the opening damage
 # dealer. Confirm she can act as well as checking her name on both views.
 purge=slot==2 and mixed_purge(charged,names)
 digit=turn_digit(im)
 if digit.std()>=22:
  skill_times['evade']=(party_ai.quest_key,actor,slot,candidate,now,digit.copy(),purge)

def hold_evaded_np(im,cards):
 record=skill_times.get('evade')
 if not record:return cards
 quest,actor,slot,candidate,stamp,digit,purge=record
 x=(246,385,523)[slot]
 if (quest!=party_ai.quest_key or not 0<=time.monotonic()-stamp<8
     or not any(c[1]==x and c[0]!='石兵八阵' for c in cards)
     or match(turn_digit(im),digit)<.87 or evade_candidate(im,actor)!=candidate):
  return cards
 names=frontline_names(im)
 if borrowed_skills.identify(party_ai.borrowed_name,party_ai.borrowed_class,names[slot])!=actor:return cards
 if (purge and mixed_purge(charged,names)
     and any(c[1]==246 and c[0] in ('就绪宝具','伊吹御灵·八脉怒涛') for c in cards)):
  info('目标回避 先用水伊吹解除防御强化，再接助战单体宝具')
  return sorted(cards,key=lambda c:(385,246,523).index(c[1]))
 skill_times[('held_evade',*candidate)]=stamp
 info('当前目标回避 第%d位%s保留单体宝具一回合',slot+1,actor[0])
 return [c for c in cards if c[1]!=x]

def break_evade(im,quest,nps,normal,borrowed=''):
 # Tristan's harp absorbs one damaging hit. The caster's debuff NP
 # does not remove it. Never infer its presence from turn number alone.
 if (quest!='1000630-2' or not nps or not normal or
     not Path('samples/waver_combo.png').is_file()):return None
 icon=tactics.pic('waver_combo')[63:75,319:332]
 if match(im[60:79,302:451],icon)<=.84:return None
 damage=[p for p in nps if p[0] not in ('石兵八阵','月女神的纯洁之爱')]
 if not damage:return None
 if borrowed=='狄俄斯库里' and len(damage)==1 and damage[0][1]==523:
  badge=tactics.pic('frame240')[65:79,535:585]
  if match(im[56:86,522:599],badge)>.74:
   return None
 if len(nps)>2:
  # Retain control plus the borrowed boss killer when three NPs are lit.
  nps=sorted(nps,key=lambda p:(p[0]!='石兵八阵',p[1]!=523))[:2]
 info('反转崔斯坦 回避已确认，先用普攻破回避')
 return (normal[:1]+nps+normal[1:])[:3]

def serpent_hand(im,key,nps,blocked):
 # Quetzalcoatl nullifies Good attackers. Excalibur deals no useful
 # damage here. Keep utility NPs (buff removal, stun, or defense down).
 # Don't forbid normal cards outright: restricted_hand can use them to
 # fill an otherwise incomplete hand. No guesses about the party order.
 if key not in party_ai.SERPENT_DUELS:return nps,blocked
 ignored={x for name,x,_ in nps if name=='誓约胜利之剑'}
 if not ignored:return nps,blocked
 owners=tactics.faces(im)
 skipped={p for x in ignored for p in tactics.np_cards(im,x,owners)}
 return [p for p in nps if p[1] not in ignored],blocked|skipped

def hold_for_boss(im,wave,danger,rescue):
 # Require a visible, actual early wave. A 1/1 fight with reinforcements
 # may also be reported as tactical wave 1, but has no later boss wave.
 if not danger or rescue or wave not in (1,2) or 'ocr' not in globals():return False
 if wave_pair(im) not in ((1,2),(1,3),(2,3)):return False
 return tactics.hold_burst(im,wave,party_ai.own,active_role(),read=ocr.text_rec)

def card_notice(im):
 # A message box can leave the speed button, NP titles and Return visible.
 return ((im[251:285,335:435].min(axis=2)>180).mean()>.66 and
         (im[188:219,161:607].max(axis=2)<87).mean()>.82)

def close_np_notice(im,rows):
 if not card_notice(im) or danger_reason(rows):return []
 if any(re.search('支付|圣晶|确定|取消|决定|购买|重试|是否|撤退|放弃',s) for s,_,_ in rows):return []
 if (any(t=='无法使用宝具' and abs(x-384)<25 and abs(y-203)<12 for t,x,y in rows)
     and any(t=='关闭' and abs(x-384)<18 and abs(y-268)<10 for t,x,y in rows)):
  return [('关闭无法使用宝具',384,268)]
 return []

def card_attempts(history,acts):
 # Count targets across an entire hand. An alternating dialog and card
 # pair would defeat a guard comparing only adjacent action lists.
 if not acts:return True
 if acts[0][0] in ('攻击','开始任务','战斗结算','开始战斗'):
  history.clear()
 for label,x,y,*_ in acts:
  if ((x in (246,385,523) and y==113) or (x in tactics.XS and y==300)
      or label=='关闭无法使用宝具'):
   if history.count((x,y))>=2:return False
   history.append((x,y))
 return True

def hand_visible(im):
 return match(im[:80,620:],speed)>=.76 and match(im[392:,673:],return_btn)>=.8

def np_title(im,x):
 b,g,r=cv.split(im[126:176,x-60:x+60])
 gold=(r>205)&(g>173)&(b<181)&(b>45)
 return gold.sum()>210 and (r<55).sum()>450

def glint_guest_np(im,names):
 # A moving highlight can wash out the black strokes. Require a current
 # full gauge, its digits, the live servant and two exact title readings.
 if (party_ai.own or (party_ai.fixed_party and party_ai.preferences.get('mode')!='farm') or party_ai.borrowed_role not in ('single','aoe')
     or 'ocr' not in globals() or not tactics.hand_meter(im,2) or tactics.unable(im,523,124)):return ''
 b,g,r=cv.split(im[126:176,463:583])
 if ((r>205)&(g>173)&(b<181)&(b>45)).sum()<=210:return ''
 actor=party_ai.norm(party_ai.borrowed_name)
 if not actor or re.split(r'\d+',party_ai.norm(names[2]))[-1]!=actor:return ''
 titles={np for n,np,cls,role in party_ai.units if n==actor and len(np)>=4
         and cls==party_ai.borrowed_class and role==party_ai.borrowed_role}
 if (actor,party_ai.borrowed_class,party_ai.borrowed_role)==('坂田金时','berserker','single'):
  titles.add('黄金冲击')
 if len(titles)!=1 or not 100<=charge_digits(im,[2]).get(2,0)<=300:return ''
 windows=[im[142:170,470:576],im[139:171,465:581]]
 reads=ocr.text_rec([cv.resize(c,None,fx=3,fy=3,interpolation=cv.INTER_CUBIC) for c in windows])[0]
 if not reads or len(reads)!=2 or not all(score>=.92 and party_ai.norm(s) in titles for s,score in reads):return ''
 return next(iter(titles))

def hand_pending(im,age,ready):
 # Both corner controls appear before any cards. Take an earlier look
 # only when the faces have arrived. Never infer a tap from a full gauge.
 if not 0<=age<3.1:return False
 if age<1.2:return True
 if not hand_visible(im):return age<2.2
 if age<2.2:
  known=sum(max(match(im[301:385,x-63:x+65],t) for t in (red,blue))>.78 for x in tactics.XS)
  if known<3:return True
 # The glint across an NP can erase part of its title for one frame.
 # Sealed or unrecognized NPs fall back to the usual hand checks.
 return any((i in ready or tactics.hand_meter(im,i)) and not np_title(im,x)
            for i,x in enumerate((246,385,523)))

def qin_guest():
 return (party_ai.quest_key=='3000320-2' and party_ai.borrowed_class=='avenger'
         and party_ai.norm(party_ai.borrowed_name)=='贞德alter')

def ivan_break(im,cards,read):
 # A second damaging NP cannot hit the next bar. Require both the
 # remaining diamond and a nearly depleted bar, independently of OCR.
 if len(cards)<2 or party_ai.russia_finale()!='golem':return cards
 b,g,r=im[36:38,200:203].mean((0,1))
 if not (b>150 and r>100 and g<65):return cards
 b,g,r=im[26:28,224:227].mean((0,1))
 if r<120 or b>75:return cards
 cells=[cv.resize(im[23:42,l:288],None,fx=4,fy=4,interpolation=cv.INTER_CUBIC) for l in (208,212)]
 rows=read(cells)[0] or []
 hp=[int(s.strip().replace(',','')) for s,c in rows if c>.94 and re.fullmatch(r'[1-9]\d?,\d{3}',s.strip())]
 if len(hp)!=2 or hp[0]!=hp[1] or hp[0]>30000:return cards
 names=frontline_names(im)
 attackers=[p for p in cards if p[1] in (246,385,523) and
            names[(p[1]-246)//139].endswith(('领主洛格雷斯','伊吹童子','坂田金时','迦摩','弗拉德三世','太空埃列什基伽勒'))]
 if len(attackers)<2:return cards
 return [p for p in cards if p not in attackers[1:]]

def ivan_opening(cards,dual,danger,now):
 # The support badge disappears when the cards expand. Use either the
 # freshly verified attack screen or all three names on the card screen.
 if (party_ai.borrowed_name=='坂田金时' and not danger and {246,523}.issubset({x for _,x,_ in cards})
     and party_ai.russia_finale()=='golem' and party_ai.ibuki_single_guest()
     and skill_times.get('ivan_turn')==1
     and (dual or 0<=now-skill_times.get('ivan_pair',-100)<10)):
  return [p for p in cards if p[1]!=246]
 return cards

def choose(im,attack_hint=None):
 if not hand_visible(im):return []
 if card_notice(im):return []
 wave=tactical_wave(im,attack_hint)
 danger=tactics.enemy_gauges(im)[0]
 rescue=wave in (1,2) and tactics.rescue_single(im,party_ai.own,active_role())
 if party_ai.quest_key=='3000006-1' and wave==1:
  rescue=tactics.gauges(im)[0][1]<=.60
 held=set()
 result=[('月女神的纯洁之爱',523,113)] if match(im[105:199,458:590],orion)>.8 else []
 for name,t in [('裁定归灭之回剑',arjuna),('血染的王鬼',vlad),('五行山',monk),('贯穿死翔之枪',scathach),('群攻宝具',aoe),('单体宝具',single),('射杀百头',hercules),('摩根宝具',morgan),('誓约胜利之剑',saber)]:
  save=not danger and name in ('血染的王鬼','五行山','射杀百头','单体宝具','贯穿死翔之枪') and max(match(im[:32,515:578],wave1),match(im[:32,515:578],wave2))>.92 and match(im[:32,515:578],wave3)<.91
  save|=not danger and name=='摩根宝具' and match(im[:32,515:578],wave2)>.90
  for x in (246,385,523):
   if x in held or any(abs(x-p[1])<60 for p in result):continue
   if match(im[107:199,x-65:x+65],t)>.74:
    if save and wave!=3 and not (rescue and x==523):held.add(x)
    else:result.append((name,x,113))
    break
 names=None
 for i,x in enumerate((246,385,523)):
  if x in held or any(abs(x-p[1])<60 for p in result):continue
  if match(im[103:195,x-67:x+67],melu)>.78:
   result.append(('尚未知晓的无垢湖光',x,113))
  elif (i in charged or tactics.hand_meter(im,i)) and np_title(im,x):
   result.append(('就绪宝具',x,113))
  elif i==2 and not party_ai.own and tactics.hand_meter(im,2) and 'ocr' in globals():
   names=frontline_names(im)
   title=glint_guest_np(im,names)
   if title:
    result.append((title,x,113))
    info('宝具亮光复核 读数、助战和宝具名一致 %s',title)
 if match(im[109:197,180:315],beast_np)>.70:
  result=[('兽冠',246,113)]+[p for p in result if p[1]!=246]
 if (danger or result) and Path('samples/waver_combo.png').is_file():
  # Identify Waver by the NP title, even after a replacement has entered.
  ref=tactics.pic('waver_combo')[146:174,350:420]
  for x in (246,385,523):
   if not danger and not any(p[1]==x for p in result):continue
   if match(im[130:183,x-59:x+59],ref)>.88:
    result=[('石兵八阵',x,113)]+[p for p in result if p[1]!=x]
    break
 labels=tactics.hand_labels(im,getattr(globals().get('ocr'),'text_rec',None))
 blocked=tactics.locked_cards(im,labels)
 played=tactics.played_cards(im,labels)
 result=[p for p in result if p[1] not in blocked and p[1] not in played]
 result,blocked=serpent_hand(im,party_ai.quest_key,result,blocked)
 if ibuki_front and party_ai.own and party_ai.borrowed_role=='ibuki_castoria':
  result=[('伊吹御灵·八脉怒涛',x,y) if x==246 else (name,x,y) for name,x,y in result]
 intact=ibuki_front if active_role()!='castoria' else time.monotonic()-skill_times.get('arts_front',-999)<15
 guard_key,guard_time=skill_times.get('shield_np',('',-999))
 guarded=(ibuki_front and party_ai.own and active_role()=='ibuki_castoria' and guard_key
          and guard_key==party_ai.quest_key and 0<=time.monotonic()-guard_time<10
          and any(p[1]==523 for p in result))
 plan_wave=0
 team=party_ai.lord_team()
 if team and result and all(frontline_names(im)[i].endswith(party_ai.norm(name)) for i,name in enumerate(('领主洛格雷斯','诸葛孔明',party_ai.borrowed_name))):
  # NP charge granted after a hit cannot unlock a second NP on this hand.
  plan_wave=olga_wave(im,wave) if party_ai.olga_team() else 0
  if plan_wave:
   result=tactics.olga_chain(result,plan_wave)
  else:
   priority=(523,246) if party_ai.olga_team() and skill_times.get('olga_form',party_ai.borrowed_form)=='attack' and wave in (1,2) else (246,523)  # Lord grants ATK and overcharge to the following NP.
   attacks=[p for x in priority for p in result if p[1]==x]
   if team==13 and wave in (1,2) and not (danger or rescue):attacks=[p for p in attacks if p[1]!=523]
   if attacks and wave in (1,2) and not (danger or rescue):attacks=attacks[:1]
   if party_ai.mayall_caster() and len(attacks)==2 and tactics.qin_bar(im):
    attacks=[attacks[-1] if tactics.qin_bar(im)==1 else attacks[0]]
   result=[p for p in result if p[1]==385 and (danger or wave==3)]+attacks
 else:
  result=reserve_np(result,wave,party_ai.own,active_role(),danger or guarded,intact=intact,rescue=rescue)
 if result and ivan_window(im):
  result=[p for p in result if p[0]=='石兵八阵' and danger]
 if result and not (blocked or played or danger):result=hold_evaded_np(im,result)
 must_protect=False
 if future_team():
  result,must_protect=future_hand(result,played)
 if rescue and any(p[1]==523 for p in result):info('单体助战低血量 波次%s 提前使用宝具',wave)
 def weight(x):
  card=im[306:378,x-59:x+59]
  bonus=3 if match(im[195:252,x+10:min(x+72,768)],advantage)>.72 else 0
  if match(im[190:264,x-48:x+48],crit80)>.82:bonus+=5
  if result and result[0][0]=='贯穿死翔之枪' and match(im[225:321,x-57:x+57],scathach_face)>.75:bonus+=10
  if result and result[0][0]=='血染的王鬼' and match(im[230:325,x-58:x+58],vface)>.75:bonus+=12-(4 if match(card,red)>.72 else 0)
  if result and result[0][0]=='裁定归灭之回剑' and match(im[215:280,x-5:x+75],aface)>.80:bonus+=12
  if len(result)==1 and result[0][0] in ('射杀百头','单体宝具') and match(im[220:323,x-58:x+60],hface)>.75:bonus+=15
  return bonus+(2 if match(card,red)>.72 else int(match(card,blue)>.72))
 xs=sorted([77,231,384,537,691],key=weight,reverse=True)
 if not result:
  reds=[x for x in xs if match(im[303:381,x-60:x+60],red)>.73]
  if len(reds)>=3 and any(match(im[194:252,x-55:x+55],crit100)>.83 for x in reds):
   xs=sorted(reds,key=lambda x:weight(x)+4*(match(im[194:252,x-55:x+55],crit60)>.93)+10*(match(im[194:252,x-55:x+55],crit100)>.83))[-3:]
 prepare_single=(wave==3 and not party_ai.own and party_ai.mode=='single'
                 and active_role()=='single' and not danger)
 orion_duel=party_ai.borrowed_role=='crit' and party_ai.quest_key in ('1000630-1','1000631-2')
 burst=(wave==3 and not (party_ai.own or party_ai.fixed_party or blocked or played)
        and active_role()=='single' and any(x==523 and name!='石兵八阵' for name,x,_ in result))
 dual=False
 if burst:
  names=names or frontline_names(im)
  # A backup entering the guest's old position cannot inherit NP priority.
  actor=party_ai.norm(party_ai.borrowed_name)
  burst=bool(actor and re.split(r'\d+',names[2])[-1]==actor)
  dual=(burst and (actor,party_ai.borrowed_class)==borrowed_skills.KINTOKI
        and names[0].endswith('伊吹童子') and names[1].endswith('诸葛孔明'))
 if not blocked and not played:
  result=ivan_opening(result,dual,danger,time.monotonic())
  if not danger and 'ocr' in globals():result=ivan_break(im,result,ocr.text_rec)
 boosted=bool(plan_wave) or must_protect or guarded or burst or (any(p[1]==523 for p in result) and (rescue or time.monotonic()-skill_times.get('borrowed_np',-999)<60))
 cleanup=(not plan_wave and not blocked and not played and any(x==523 and name!='石兵八阵' for name,x,_ in result)
          and hold_for_boss(im,wave,danger,rescue))
 drain=(danger and not (blocked or played or rescue or party_ai.own)
        and active_role()=='single' and wave in (1,2) and 'ocr' in globals()
        and wave_pair(im) in ((1,2),(1,3),(2,3)))
 before_pair=result
 finish_hp=ibuki_hand_hp(im) if result and not (blocked or played or danger) else 0
 opener_hp=split_hand_hp(im) if (wave==1 and len(result)==1 and result[0][1]==246
                                and not (danger or blocked or played or rescue)) else 0
 card_role='prologue_pair' if party_ai.quest_key in PROLOGUE_PAIR and tactics.living(im)==[0,1] else active_role()
 if (result and not (blocked or played) and qin_guest() and tactics.qin_bar(im)
     and any(p[1]==523 for p in result) and frontline_names(im)[2].endswith('贞德alter')):
  result=[p for p in result if p[1]==523]
  boosted=True
 break_limit=0
 if (result and not (danger or guarded or rescue or blocked or played or must_protect or future_team())
     and 'ocr' in globals() and not party_ai.russia_finale()):
  break_limit=tactics.break_hp(im,ocr.text_rec)
 if break_limit:
  names=names or frontline_names(im)
  if not all(x in (246,385,523) and names[(x-246)//139].endswith(
      ('领主洛格雷斯','伊吹童子','坂田金时','迦摩','弗拉德三世','太空埃列什基伽勒','斯卡哈','摩根','莉莉丝','拿破仑'))
      for _,x,_ in result):
   break_limit=0
 result,xs=tactics.optimize(im,result,xs,red,blue,advantage,prepare_single,orion_duel,card_role,boosted,blocked,played,
                           break_limit=break_limit,break_log=info,india=party_ai.quest_key=='3000420-4' and not danger,
                           ibuki_team=ibuki_front and party_ai.own,dual=dual,
                           defensive_arts=bool(must_protect or guarded or (future_team() and skill_times.get('future_turn') in (2,3))),
                           cleanup=cleanup,drain_read=ocr.text_rec if drain else None,finish_hp=finish_hp,opener_hp=opener_hp)
 if opener_hp and not result:info('双输出 首波单敌%d HP，金时克制三连，保留水伊吹宝具',opener_hp)
 if finish_hp and not result:info('水伊吹收尾 再次确认单敌%d HP，优先克制暴击红卡',finish_hp)
 if drain and len(before_pair)==2 and result==[('石兵八阵',385,113)]:
  info('前波单敌，孔明减充能后接助战两张克制红卡，保留单体宝具')
 if cleanup and not result:info('前波单敌低血，主攻红卡收尾，保留关底宝具')
 normal=[('普通指令卡',x,300) for x in xs]
 if blocked or played:info('受限手牌 无法行动%s 已选%s 本次%s',sorted(blocked),sorted(played),[p[1] for p in result+normal])
 if played:return result+normal
 if party_ai.sin_break() and party_ai.borrowed_name=='坂田金时' and not blocked and dual:
  result=sorted(result,key=lambda act:act[1]!=523)
 if wave==2 and result and not (blocked or danger or boosted):
  prep=ibuki_prehit(im,result,normal[:2])
  if prep:return prep
 return break_evade(im,party_ai.quest_key,result,normal,party_ai.borrowed_name) or (result+normal)[:3]

skill_times={}
skills=[]
for key,x in [('全体攻击提升',426),('全体防御提升',235),('宝具充能',532),('战续',150),('防御提升',97)]:
 skills.append((key,x,template('skill'+str(x),'boss',x-17,331,34,34)))
for key,x in [('勇猛',45),('领导力',235),('魔力放出',288)]:
 skills.append((key,x,template('skill'+str(x)+'b','saberbuff',x-17,331,34,34)))
skills.append(('阿周那充能',478,template('arjuna2','arjuna',461,331,34,34)))
skill_confirm=template('skill_confirm','skill_yes',336,98,92,22)
skill_decision=template('skill_decision','skill_yes',482,242,62,25)
advantage=template('advantage','hand',108,217,28,24)
for key,x,f in [('领导力',235,235),('俄里翁红魔放',426,235),('俄里翁战续',478,235),('俄里翁集星',532,235),('产星',341,235),('魔力放出',288,235),('闪避',45,249),('原初之卢恩',97,249),('神杀者',150,249),('勇猛',235,255),('闪避',288,255),('战续',341,255),('战续',150,235),('防御提升',97,235)]:
 skills.append((key,x,private_pic('frame'+str(f))[331:365,x-17:x+17]))
target_title=private_pic('frame239')[106:125,342:428]
master_icons={x:private_pic('frame238')[170:204,x-17:x+17] for x in (544,596,650)}
pending=None
master_plan=None
target_sent_at=-100.
ibuki_front=False
front=private_pic('frame416').copy()
front[332:364,219:251]=private_pic('frame482')[332:364,219:251]
third_refs={'剑王':'frame406','狂阿周那':'arjuna','狂库':'frame527','术呆':'frame493','光狐':'frame482','达芬奇':'frame448','超人俄里翁':'frame235'}
if LOCAL_PROFILE and Path('samples/ibaraki.png').is_file():
 third_refs['茨木']='ibaraki'
if LOCAL_PROFILE and Path('samples/nero_bride.png').is_file():
 third_refs['花嫁尼禄']='nero_bride'
riders={'太公望':'taigong','奥斯曼狄斯':'ozy'}
for name,ref in riders.items():
 if LOCAL_PROFILE and Path('samples',ref+'.png').is_file():
  third_refs[name]=ref
third=''
def identify_third(im):
 score,name=max((match(im[233:314,435:527],tactics.pic(f)[256:293,455:502]),n) for n,f in third_refs.items())
 return name if score>.8 else ''
def active_role():
 if third in ('剑王','狂阿周那','达芬奇','太公望'):return 'aoe'
 if third in ('狂库','茨木','奥斯曼狄斯','花嫁尼禄'):return 'single'
 return party_ai.borrowed_role
def refresh_third(im):
 global third
 name=identify_third(im)
 if name and name!=third:
  info('第三位识别 %s -> %s',third or '未知',name)
  for x in (426,478,532):skill_times.pop(x,None)
  third=name
 return name
def lineup(im):
 return all(match(im[234:307,x-43:x+46],front[255:288,x-23:x+24])>.74 for x in (92,281))
def guest_plan():
 return (LOCAL_PROFILE and not party_ai.own and party_ai.borrowed_role in ('single','aoe')
         and borrowed_skills.has_plan(party_ai.borrowed_name,party_ai.borrowed_class))

def protected_guests(im,hp):
 # The red sword for Monstrous Strength can match a party buff exactly.
 # Reserve the expected lane when the support badge is temporarily hidden.
 if not guest_plan():return set()
 marked={i for i in range(3) if hp[i] and guest_badge(im,i)}
 return marked or ({2} if hp[2] else set())

def live_guest_class(im):
 if 'ocr' not in globals():return ''
 labels=ocr.text_rec([cv.resize(im[414:432,392:445],(212,72))])[0]
 if len(labels)!=1 or labels[0][1]<.84:return ''
 return borrowed_skills.CLASSES.get(borrowed_skills.norm(labels[0][0]),'')

def named_front(im,hp):
 # Portraits may move while the initial buffs resolve. Limit this recovery
 # to the known Eresh / Waver / borrowed damage dealer composition.
 if not (all(hp) and not party_ai.fixed_party and guest_plan() and guest_badge(im,2)):return False
 first,second,last=frontline_names(im)
 return bool(first.endswith('太空埃列什基伽勒') and second.endswith('诸葛孔明')
             and party_ai.borrowed_class and live_guest_class(im)==party_ai.borrowed_class
             and borrowed_skills.identify(party_ai.borrowed_name,party_ai.borrowed_class,last))

def bright_button(im,x):
 return (im[335:362,x-13:x+13].max(axis=2)>192).mean()>.30

def dispel_window(im):
 key=party_ai.quest_key
 if not key or not key.startswith('300'):return False
 pair=wave_pair(im)
 return bool(pair and tactics.strip_risk(key,pair[0],tactics.enemy_gauges(im)[0]))

def combo(im,hp,ready,danger,finish=False):
 global pending,master_plan
 now=time.monotonic()
 wave=tactical_wave(im)
 current=identify_third(im)
 npct=list(charge_estimates(im,ready).values())
 def available(x):
  return now-skill_times.get(x,-999)>35 and match(im[326:370,x-21:x+21],front[332:364,x-16:x+16])>.92
 def cast(x,name,slot=None):
  global pending
  skill_times[x]=now
  pending=None if slot is None else (slot,now)
  info('配合 波次%s NP估计%s %s 目标%s',wave,npct,name,'无指定' if slot is None else slot+1)
  return [('技能'+name,x,349)]
 if qin_guest() and all(hp) and guest_badge(im,2):
  bar=tactics.qin_bar(im)
  if bar and frontline_names(im)[2].endswith('贞德alter'):
   labels={45:'女神的砂糖',341:'军师的指挥',288:'军师的忠言',97:'兽之驱动',235:'孔明单充',
           478:'助战·龙之魔女',426:'助战·自我改造',532:'助战·泡影之梦'}
   for x in tactics.qin_order(bar,2 in ready):
    if x not in skill_times and (available(x) if x<400 else bright_button(im,x)):
     return cast(x,labels[x],2 if x==235 else None)
   return []
 if current in riders:
  ref=tactics.pic(riders[current])
  for slot,label in tactics.rider_skills(riders[current],wave==3,2 in ready,0 in ready,danger):
   x=(426,478,532)[slot-1]
   if (now-skill_times.get(x,-999)>35
       and match(im[326:370,x-21:x+21],ref[332:364,x-16:x+16])>.93):
    return cast(x,label)
 if current=='茨木':
  ref=tactics.pic('ibaraki')
  for x,label,trigger in ((532,'变化',danger or 0<hp[2]<.40),
                          (426,'鬼种之魔',danger or (wave==3 and (2 in ready or npct[2]>=67)))):
   if (trigger and now-skill_times.get(x,-999)>35
       and match(im[326:370,x-21:x+21],ref[332:364,x-16:x+16])>.90):
    return cast(x,label)
 save_attack=(not finish and not {0,2}.intersection(ready) and dispel_window(im)
              and max(npct[0],npct[2])<70 and not (hp[0] and available(97)))
 for x,name in ((341,'军师的指挥'),(45,'女神的砂糖'),(426,'助战加攻'),(288,'军师的忠言')):
  if x in (341,45,426) and save_attack:continue
  if x==426 and current not in ('剑王','狂阿周那'):continue
  if available(x):return cast(x,name)
 # Spend party-wide batteries first. Recheck the actual guest before
 # allocating Waver's targeted 30%, including after a substitution.
 if party_ai.borrowed_role in ('single','aoe') and not party_ai.own and hp[2]:
  step=borrowed_step(im,hp,ready,tactics.enemy_gauges(im)[0],
                     waver=bool(hp[1] and available(235) and bright_button(im,235)),
                     guest_pct=npct[2],allow_master=596 not in skill_times)
  if step:return step
 for x,name in ((426,'达芬奇持续充能'),(532,'达芬奇全队充能')):
  if current=='达芬奇' and now-skill_times.get(x,-999)>35 and match(im[326:370,x-21:x+21],tactics.pic('frame448')[332:364,x-16:x+16])>.94:
   return cast(x,name)
 if available(150) and (danger or hp[0]<.42):return cast(150,'失落星环')
 early_single=wave in (1,2) and active_role()=='single' and not danger
 # An NP held for a lone boss cannot clear the current wave.
 borrowed_now=2 in ready and not early_single
 if available(97) and 0 not in ready and (npct[0]>=18 or wave not in (1,2)) and not (wave==1 and borrowed_now):
  return cast(97,'兽之驱动')
 if (current=='花嫁尼禄' and party_ai.borrowed_role=='single' and hp[2]>0
     and '尼禄' in party_ai.borrowed_name and '新娘' in party_ai.borrowed_name):
  # Bride has three targeted skills, outside the untargeted guest catalog.
  # At 85%, a transfer and Waver both suffice, but only Waver buffs her NP.
  if (wave==3 and not party_ai.own and hp[1] and available(235)
      and bright_button(im,235) and guest_badge(im,2)):
   if 2 in ready and not finish:return cast(235,'孔明宝威',2)
   if 2 not in ready and 70<=npct[2]<100:return cast(235,'孔明支援输出',2)
  ref=tactics.pic('nero_bride')
  for x,label in tactics.bride_skills(npct[2],wave==3,danger):
   if (now-skill_times.get(x,-999)>35
       and match(im[326:370,x-21:x+21],ref[332:364,x-16:x+16])>.93
       and (im[335:362,x-13:x+13].max(axis=2)>192).mean()>.25):
    return cast(x,label,2)
 if current=='剑王' and available(532) and 2 not in ready and npct[2]>=18:return cast(532,'闪耀之路')
 if current=='狂阿周那' and 2 not in ready and npct[2]>=18 and now-skill_times.get(478,-999)>35 and match(im[326:370,457:499],tactics.pic('arjuna')[332:364,462:494])>.93:
  return cast(478,'阿周那充能')
 if (danger or wave==3) and current=='狂库':
  for x,name in ((426,'狂库削弱'),(478,'狂库回避'),(532,'狂库战续')):
   if now-skill_times.get(x,-999)>35 and match(im[326:370,x-21:x+21],tactics.pic('frame527')[332:364,x-16:x+16])>.94:
    return cast(x,name)
 if (current=='超人俄里翁' and party_ai.borrowed_role=='crit' and
     party_ai.quest_key in ('1000630-1','1000631-2')):
  ref=tactics.pic('frame235')
  for x,name in ((478,'俄里翁战续'),(532,'俄里翁集星'),(426,'俄里翁红魔放')):
   if now-skill_times.get(x,-999)>35 and match(im[326:370,x-21:x+21],ref[332:364,x-16:x+16])>.94:
    return cast(x,name)
  if 2 in ready and available(235):
   return cast(235,'孔明暴击强化',2)
  if 2 in ready and 1 not in ready and 82<=npct[1]<100 and 596 not in skill_times:
   skill_times[596]=now
   master_plan=(596,1,now)
   return [('展开御主技能',716,185)]
 for i in ((0,) if early_single else (2,0)):
  if i in ready or (wave in (1,2) and (0 in ready or borrowed_now)):continue
  if npct[i]>=78 and 596 not in skill_times:
   skill_times[596]=now
   master_plan=(596,i,now)
   return [('展开御主技能',716,185)]
  # On a mob wave both batteries can go to the AoE attacker if the
  # borrowed boss killer is already full. Re-read NP after Waver's cast.
  pair=(early_single and i==0 and 2 in ready and hp[0]>0 and hp[1]>0
        and 596 not in skill_times and 53<=npct[i]<68)
  if (npct[i]>=68 or pair) and available(235):return cast(235,'孔明单充',i)
 # Both attackers already have their NPs. With a healthy last group, enable
 # Waver's defense down before them only if one remaining charge is enough.
 if (wave==3 and party_ai.quest_key not in tactics.WAIT_ENEMY_NP and not finish and set(ready)=={0,2} and hp[1]>0
     and active_role() in ('aoe','single') and not party_ai.own):
  if 72<=npct[1]<100 and available(235):return cast(235,'孔明单充',1)
  if 82<=npct[1]<100 and 596 not in skill_times:
   skill_times[596]=now
   master_plan=(596,1,now)
   info('配合 预备孔明先手降防 NP估计%s',npct)
   return [('展开御主技能',716,185)]
 if current=='剑王' and 2 in ready and available(478) and bright_button(im,478) and (wave!=2 or 0 not in ready):
  return cast(478,'龙之炉心')
 return []
def arts_team(im,ready,urgent):
 global pending
 refs=[('frame235',92,92),('frame416',92,281),('frame493',478,478)]
 for f,src,x in refs:
  if match(im[232:309,x-46:x+46],tactics.pic(f)[253:290,src-23:src+23])<.72:return []
 now=time.monotonic()
 skill_times['arts_front']=now
 for x,key,target in [(426,'术呆群充',None),(235,'兽艾蕾群充',None),(478,'术呆单充',0),(45,'大公吸血',None),(97,'大公攻防',None),(150,'大公战续',None),(532,'术呆蓝放',0)]:
  if x==45 and party_ai.quest_key in tactics.WAIT_ENEMY_NP:continue
  if x in (478,45) and 0 in ready:continue
  if x==532 and not (urgent or 0 in ready):continue
  if now-skill_times.get(x,-999)<50:continue
  tile=im[335:361,x-13:x+13]
  if (tile.max(axis=2)>195).mean()<.36:continue
  skill_times[x]=now
  pending=(target,now) if target is not None else None
  return [('技能'+key,x,349)]
 return []
def replacement_skills(im,hp,ready,danger,controlled=None):
 # A replacement can occupy any of the three original slots. Never choose
 # a target from the horizontal order of the surviving portraits alone.
 global pending
 now=time.monotonic()
 def portrait(x,ref,src):
  return match(im[232:309,x-46:x+46],ref[253:290,src-23:src+23])>.82
 def cast(i,x,ref,src,name,target=None,threshold=.95):
  global pending
  if now-skill_times.get(x,-999)<35:return []
  if match(im[326:370,x-21:x+21],ref[332:364,src-16:src+16])<threshold:return []
  skill_times[x]=now
  pending=None if target is None else (target,now)
  info('替补阵容 第%d位 %s',i+1,name)
  return [('技能'+name,x,349)]
 for i,(x,buttons) in enumerate(((92,(45,97,150)),(281,(235,288,341)),(478,(426,478,532)))):
  if hp[i]<=0:continue
  if portrait(x,front,92):
   if danger or hp[i]<.42:
    act=cast(i,buttons[2],front,150,'失落星环')
    if act:return act
   if controlled is not None:
    controlled.add(i)
    if danger or stage(im)==3:
     act=cast(i,buttons[0],front,45,'女神的砂糖')
     if not act and i not in ready:act=cast(i,buttons[1],front,97,'兽之驱动')
     if act:return act
  if Path('samples/saber_relief.png').is_file():
   saber_ref=tactics.pic('saber_relief')
   if portrait(x,saber_ref,281):
    if controlled is not None:controlled.add(i)
    if not danger and stage(im)!=3:continue
    act=cast(i,buttons[0],saber_ref,235,'领袖气质')
    if not act and party_ai.quest_key in party_ai.SERPENT_DUELS:continue
    if not act and i not in ready:act=cast(i,buttons[2],saber_ref,341,'闪耀之路')
    if not act and i in ready and bright_button(im,buttons[1]):
     # The same icon resamples differently in the centre and right slots.
     if i==2:act=cast(i,478,front,478,'龙之炉心',threshold=.92)
     else:act=cast(i,buttons[1],saber_ref,288,'龙之炉心')
    if act:return act
   if portrait(x,saber_ref,478):
    act=cast(i,buttons[1],saber_ref,478,'鲜血的传承')
    if act:return act
  if Path('samples/mhx_low.png').is_file():
   ref=tactics.pic('mhx_low')
   if portrait(x,ref,478) and (danger or hp[i]<.42 or i in ready):
    for j,src,label in ((0,426,'支援炮击'),(2,532,'银河流星剑'),(1,478,'直觉')):
     if j==1 and not (danger or hp[i]<.42):continue
     act=cast(i,buttons[j],ref,src,label)
     if act:return act
  if Path('samples/vlad_relief.png').is_file() and portrait(x,tactics.pic('frame235'),92):
   ref=tactics.pic('vlad_relief')
   for j,src,label,enabled in ((2,341,'大公战续',danger or hp[i]<.45),
                               (0,235,'大公汲取',danger or i not in ready),
                               (1,288,'鲜血的传承',True)):
    if enabled and not (j==0 and party_ai.quest_key in tactics.WAIT_ENEMY_NP):
     act=cast(i,buttons[j],ref,src,label)
     if act:return act
   # Unupgraded variants have different defense and guts icons.
   if danger or hp[i]<.45 or (i==2 and stage(im)==3):
    old=tactics.pic('frame235')
    act=cast(i,buttons[1],old,97,'大公防御') or cast(i,buttons[2],old,150,'大公战续')
    if act:return act
  if Path('samples/scathach_relief.png').is_file():
   ref=tactics.pic('scathach_relief')
   if portrait(x,ref,281):
    meter=(94,286,478)[i]
    charge=(im[408,meter:meter+82,2]>120).mean()
    if not (danger or i in ready or min(h for h in hp if h>0)<.3 or
            (stage(im)==3 and charge>=.8)):continue
    rune='原初之卢恩补充' if i not in ready and charge>=.8 else '原初之卢恩'
    act=cast(i,buttons[0],ref,235,'斯卡哈闪避') or cast(i,buttons[1],ref,288,rune,i)
    if not act and i in ready and bright_button(im,buttons[2]):
     act=cast(i,buttons[2],ref,341,'弑神')
    if act:return act
 return []

def frontline_names(im):
 if 'ocr' not in globals():return ('','','')
 strips=[cv.resize(im[412:432,x:x+137],(411,60)) for x in (57,249,441)]
 labels=ocr.text_rec(strips)[0]
 if len(labels)!=3:return ('','','')
 return tuple(party_ai.norm(name) if confidence>=.78 else '' for name,confidence in labels)

def charge_digits(im,slots):
 if not slots or 'ocr' not in globals():return {}
 xs=(94,286,478)
 strips=[cv.resize(im[393:406,xs[i]+35:xs[i]+88],(265,65),interpolation=cv.INTER_CUBIC)
         for i in slots]
 labels=ocr.text_rec(strips)[0]
 if not labels or len(labels)!=len(slots):return {}
 numbers={}
 for i,(label,score) in zip(slots,labels):
  text=unicodedata.normalize('NFKC',label).replace(' ','')
  if score>=.84 and re.fullmatch(r'[0-9]{1,3}%',text):
   numbers[i]=int(text[:-1])
 return numbers

def verify_charge(im,ready):
 # A legible near-full percentage can veto an apparently full bar.
 digits=charge_digits(im,ready)
 for i in ready:
  if 90<=digits.get(i,0)<100:
   info('NP复核 第%d位显示%d%%，继续补充',i+1,digits[i])
 return [i for i in ready if not 90<=digits.get(i,0)<100]

def charge_estimates(im,ready,slots=(0,1,2)):
 # A lit edge on the 82-pixel bar can add several points. Only correct
 # close readings. Never grant readiness on a predicted or OCR value.
 digits=charge_digits(im,[i for i in slots if i not in ready])
 result={}
 for i in slots:
  bar=min(99,round(100*tactics.filled_np(im,i)/82))
  value=digits.get(i,bar)
  if value>=100 or abs(value-bar)>5:value=bar
  result[i]=100 if i in ready else value
 return result

def castoria_evidence(im,display):
 # The bottom label is truncated to 阿尔托莉雅. After Select Sword goes
 # on cooldown its icon darkens, but the Caster emblem and support tag stay.
 if '阿尔托莉雅' not in display:return False
 if identify_third(im)=='术呆' or '卡斯特' in display:return True
 ref=tactics.pic('frame493')
 if match(im[328:369,509:556],ref[334:363,518:547])>.93:return True
 return (party_ai.norm(party_ai.borrowed_name)=='阿尔托莉雅卡斯特'
         and match(im[374:402,408:441],ref[378:398,412:437])>.89
         and match(im[231:253,493:558],ref[235:249,497:554])>.93)

def king_last_point(im):
 # After the tenth ring, the enemy can have exactly 1 HP and *no*
 # visible red rail. This is not a generic threshold for other bosses.
 key=party_ai._auto_encounter()
 if (key!='1000821-1' or party_ai.fixed_party or 'king_point' in skill_times
     or 'ocr' not in globals() or wave_pair(im)!=(1,1)):return False
 boss=party_ai.BOSSES.get(key,{})
 if (boss.get('war')!=108 or boss.get('section')!=14 or boss.get('waves')!=1
     or [(c,h) for _,c,h in boss.get('end',())]!=[('caster',1000000)]):return False
 if (im[23:30,349:441].max(axis=2)<110).mean()<.95:return False
 white=im[26:37,352:434].min(axis=2)>165
 if white[:,:70].any() or not 2<=white.any(axis=0).sum()<=5:return False
 boxes=((348,9,422,24),(532,27,585,46),(380,22,434,41),(395,23,434,41))
 result=ocr.text_rec([cv.resize(im[t:b,l:r],None,fx=4,fy=4,interpolation=cv.INTER_CUBIC)
                      for l,t,r,b in boxes])[0]
 if (not result or len(result)!=4 or any(not c>=.94 for _,c in result)
     or [s for s,_ in result]!=['人王盖提亚','还剩1名','1','1']):return False
 skill_times['king_point']=time.monotonic()
 info('人王盖提亚第十指环后剩1 HP，本回合直接选牌')
 return True

def ibuki_cleanup(im,hp):
 # Only one attempt per wave. If it fails, spend skills normally next turn.
 if (not party_ai.own or party_ai.borrowed_role!='ibuki_castoria'
     or not hp or min(hp)<=.32 or 'ocr' not in globals()
     or not party_ai.durable_ibuki_boss()):return False
 current,total=wave_pair(im)
 if (total not in (2,3) or not 1<=current<=total or ('cleanup',current) in skill_times
     or total!=party_ai.BOSSES[party_ai.quest_key].get('waves')):return False
 value=tactics.cleanup_hp(im,ocr.text_rec)
 if not 0<value<=(3000 if current==total else 15000):return False
 skill_times['cleanup',current]=(party_ai.quest_key,total,value,time.monotonic())
 info('水伊吹收尾 第%d/%d波 仅剩%d HP，暂缓充能一次',current,total,value)
 return True

def ibuki_hand_hp(im):
 if not party_ai.own or party_ai.borrowed_role!='ibuki_castoria' or 'ocr' not in globals():return 0
 current,total=wave_pair(im)
 record=skill_times.get(('cleanup',current))
 if not record:return 0
 key,waves,value,at=record
 if (key!=party_ai.quest_key or waves!=total or not 0<=time.monotonic()-at<8
     or tactics.cleanup_hp(im,ocr.text_rec)!=value):return 0
 return value

def ibuki_prehit(im,nps,pair):
 # The 20+10+10 opener and Ibuki's S3 leave 30+30+20 for wave 3.
 # Chip the lone second-wave enemy before the five-hit NP. Keep the
 # selected cards (including any Arts chain) and never assume a refund.
 if (not ibuki_front or not party_ai.own or party_ai.borrowed_role!='ibuki_castoria'
     or nps!=[('伊吹御灵·八脉怒涛',246,113)] or len(pair)!=2 or pair[0]==pair[1]
     or 'ocr' not in globals() or party_ai.preferences.get('support','auto')!='auto'
     or not party_ai.durable_ibuki_boss() or wave_pair(im)!=(2,3)
     or party_ai.BOSSES[party_ai.quest_key].get('waves')!=3
     or not {150,478,341,288,532}<=skill_times.keys() or {235,426,596}&skill_times.keys()
     or not 0<=time.monotonic()-skill_times[150]<30
     or not all(tactics.healthy_bar(im,x,38) for x in (96,287,478))):return []
 same=tactics.np_cards(im,246,tactics.faces(im))
 if not any(x in same and tactics.rate(im,x)>=80 and match(im[185:256,x+9:x+74],advantage)>.72
            for _,x,_ in pair):return []
 hp=tactics.cleanup_hp(im,ocr.text_rec,opening=True)
 if not 0<hp<=99999:return []
 info('三波蓝卡 第二波单敌%d HP，先用水伊吹克制高暴击卡压血，再开宝具',hp)
 return pair+nps

def ibuki_reinforcements(im):
 total=party_ai.elite_reinforcements()
 if not total or wave_pair(im)!=(1,1):return False
 count=remaining_enemies(im,.9)
 return count is not None and 3<count<=total

def split_hand_hp(im):
 record=skill_times.get('split_opener')
 if not record or 'ocr' not in globals():return 0
 key,value,stamp=record
 if (key!=party_ai.quest_key or not 0<=time.monotonic()-stamp<8 or wave_pair(im)!=(1,3)
     or not party_ai.ibuki_single_guest() or not all(tactics.healthy_bar(im,x,55) for x in (96,287,478))
     or tactics.cleanup_hp(im,ocr.text_rec,opening=True)!=value):return 0
 return value

def split_damage(im,hp,ready,names,available,npct,now):
 # Do not infer what is in a slot just because the preset was selected.
 global pending,master_plan
 current,total=wave_pair(im)
 guest=borrowed_skills.identify(party_ai.borrowed_name,party_ai.borrowed_class,names[2])
 if (not 1<=current<=total or total!=party_ai.waves or not all(hp)
     or '诸葛孔明' not in names[1] or guest not in (borrowed_skills.KINTOKI,borrowed_skills.LILITH,borrowed_skills.KAMA)
     or not guest_badge(im,2)):return None
 def waver(x):
  return (now-skill_times.get(x,-999)>35 and bright_button(im,x)
          and match(im[326:370,x-21:x+21],front[332:364,x-16:x+16])>.92)
 def cast(x,title,target=None):
  global pending
  pending=(target,now) if target is not None else None
  skill_times[x]=now
  info('双输出 第%d/%d波 水伊吹约%d%% %s 目标%s',current,total,npct,title,
       target+1 if target is not None else '全体或自身')
  return [('技能'+title,x,349)]
 if 45 in available and (0 in ready or 2 in ready or not dispel_window(im)):
  return cast(45,'水伊吹群攻强化')
 if waver(341):return cast(341,'双输出军师的指挥')
 threat=tactics.enemy_gauges(im)[0]
 captain=party_ai.russia_captain()
 boss=current==total and (not captain or tactical_wave(im)==3)
 if waver(288) and (boss or threat or 90<=npct<100):
  return cast(288,'双输出军师的忠言')
 if boss or threat or hp[2]<=.42:
  # Preserve the single-target guest's battery and burst for the boss,
  # unless an actual charge threat or a wounded guest needs an early NP.
  step=borrowed_step(im,hp,ready,threat,waver=waver(235),allow_master=596 not in skill_times)
  if step:return step
  if boss and 2 in ready:
   if party_ai.russia_finale()=='golem':skill_times['ivan_pair']=now
   if 97 in available and guest==borrowed_skills.KINTOKI:return cast(97,'水伊吹蓝红强化',2)
   return []
 if 150 in available and npct<100:return cast(150,'水伊吹自充')
 # Both Minotaur fights open with at most 32,245 HP per enemy.
 # Save Summer Cheerleader for Kintoki, unless the party needs a rescue.
 short_opening=((current,total)==(1,2) and party_ai.quest_key in ('3000123-2','3000123-3')
                and party_ai.russia_mixed() and guest==borrowed_skills.KINTOKI
                and not threat and min(hp)>.42)
 if 97 in available and 0 in ready and not (captain or short_opening):
  return cast(97,'水伊吹蓝红强化',0)
 if not boss and 80<=npct<100 and 596 not in skill_times:
  skill_times[596]=now
  master_plan=(596,0,now,'charge_only')
  return [('展开御主技能',716,185)]
 # Give the borrowed attacker one chance to save Ibuki's NP for wave two.
 # Record the HP before Attack. The hand must match it independently.
 if ((current,total)==(1,3) and not threat and 0 in ready and min(hp)>.70
     and guest==borrowed_skills.KINTOKI and re.search(r'(?<!\d)120坂田金时$',names[2])
     and 'split_opener' not in skill_times and 'ocr' in globals()
     and all(0<=now-skill_times.get(x,-999)<50 and not bright_button(im,x) for x in (45,341))):
  value=tactics.cleanup_hp(im,ocr.text_rec,opening=True)
  if 0<value<=70000:skill_times['split_opener']=(party_ai.quest_key,value,now)
 return []

def eresh_relay_active():
 key,stamp=skill_times.get('eresh_relay',('',-999))
 return bool(key and key==party_ai.quest_key and 0<=time.monotonic()-stamp<12)

def eresh_relay(im,hp,ready,names):
 # The same first lane can now contain an Arts attacker or a Buster Saber.
 # Require the actual backfill, both supports, and the borrowed Caster badge.
 global pending
 if (not all(hp) or not names[0].endswith('太空埃列什基伽勒')
     or not names[1].endswith('诸葛孔明') or party_ai.borrowed_class!='caster'
     or not party_ai.quest_key or party_ai.fixed_party or party_ai.preferences.get('support','auto')!='auto'
     or tactical_wave(im)!=3 or not lineup(im) or not guest_badge(im,2)
     or not castoria_evidence(im,names[2])):return None
 now=time.monotonic()
 skill_times['eresh_relay']=(party_ai.quest_key,now)
 # Keep the regular combo in charge of party buffs, Eresh's self charge
 # and the Mystic Code. Only spend Lake's Protection for a real deficit.
 def open_skill(x):
  return now-skill_times.get(x,-999)>35 and bright_button(im,x)
 if open_skill(426):
  x,name,target=426,'术呆群充',None
 elif 0 in ready and open_skill(532):
  x,name,target=532,'术呆蓝放',0
 elif 0 in ready and open_skill(235):
  x,name,target=235,'孔明宝威',0
 elif (0 not in ready and open_skill(478)
       and 100-borrowed_skills.castoria_charge(party_ai.borrowed_levels)[1]<=charge_estimates(im,ready,(0,))[0]<100):
  x,name,target=478,'术呆单充',0
 else:return None
 skill_times[x]=now
 pending=(target,now) if target is not None else None
 info('兽艾蕾接替水伊吹 %s 目标%s',name,'全队' if target is None else '兽艾蕾')
 return [('技能'+name,x,349)]

def recheck_ibuki(im):
 # During an animation the rank prefix can obscure the name. Two cuts,
 # including one without the prefix, must agree on a level and full name.
 if 'ocr' not in globals():return ''
 crops=[cv.resize(im[412:432,x:r],None,fx=4,fy=4,interpolation=cv.INTER_CUBIC)
        for x,r in ((56,195),(80,198))]
 rows=ocr.text_rec(crops)[0]
 if not rows or len(rows)!=2:return ''
 names=[party_ai.norm(s).removeprefix('等级') for s,conf in rows if conf>=.91]
 if len(names)!=2 or names[0]!=names[1]:return ''
 return names[0] if re.fullmatch(r'(?:[1-9]\d|1[01]\d|120)伊吹童子',names[0]) else ''

def farm_links(im,hp,ready,now,danger=False):
 # Resolve each partner independently. A borrowed attacker need not be a
 # particular servant for the player's own two units to cooperate.
 global pending
 if not (party_ai.preferences.get('mode')=='farm' or party_ai.fixed_party):return
 if party_ai.quest_key or dispel_window(im):return
 wave=stage(im)
 if wave not in (1,2,3):return
 names=frontline_names(im)
 waver=bool(hp[1] and names[1].endswith('诸葛孔明'))
 def lit(x):
  return now-skill_times.get(x,-999)>35 and bright_button(im,x)
 def cast(x,title,target=None):
  global pending
  pending=None if target is None else (target,now)
  skill_times[x]=now
  info('前排联动 波次%d %s NP%s %s 目标%s',wave,names,pct,title,'全队或自身' if target is None else target+1)
  return [('技能'+title,x,349)]
 water=lead=False
 if hp[0] and names[0] and 'ocr' in globals():
  cls=ocr.text_rec([cv.resize(im[414:432,8:61],(212,72))])[0]
  if cls and cls[0][1]>=.84:
   kind=borrowed_skills.CLASSES.get(cls[0][0])
   actor=re.split(r'\d+',party_ai.norm(names[0]))[-1]
   water=actor=='伊吹童子' and kind=='berserker'
   roles={r for n,_,c,r in party_ai.units if n==actor and c==kind}
   lead=water or bool(roles and roles<={'single','aoe'})
 caster=bool(water and hp[2] and party_ai.borrowed_role in ('castoria','ibuki_castoria')
             and guest_badge(im,2) and castoria_evidence(im,names[2]))
 guest=bool(hp[2] and not party_ai.own and party_ai.borrowed_role in ('single','aoe')
            and party_ai.borrowed_name and guest_badge(im,2)
            and read_guest(im,2,party_ai.borrowed_name,party_ai.borrowed_class))
 if not (water or waver and (lead or guest)):return
 pct=charge_estimates(im,ready)
 targets=[i for i,ok in ((0,lead),(2,guest and (wave==3 or danger or party_ai.borrowed_role=='aoe'))) if ok]
 if not targets:return
 final=wave==3 or danger
 if not final and not any(80<=pct[i]<=100 for i in targets):return
 if water and lit(45):return cast(45,'水伊吹群攻强化')
 if waver and lit(341):return cast(341,'军师的指挥')
 if waver and lit(288) and (danger or any(90<=pct[i]<100 for i in targets)):
  return cast(288,'军师的忠言')
 if caster:
  if lit(426):return cast(426,'术呆群充')
  if pct[0]<100 and lit(478):return cast(478,'术呆单充',0)
  if 0 in ready and lit(532):return cast(532,'术呆蓝放',0)
 # A single-target guest has priority on the boss. A guest whose
 # identity was lost cannot receive the targeted charge by position.
 single=guest and party_ai.borrowed_role=='single'
 if lead and waver and 70<=pct[0]<100 and lit(235) and not (single and final and 2 not in ready):
  return cast(235,'孔明单充',0)
 if guest:
  step=borrowed_step(im,hp,ready,danger,waver=waver and lit(235),guest_pct=pct[2])
  if step:return step
 if lead and waver and 70<=pct[0]<100 and lit(235):return cast(235,'孔明单充',0)
 if water:
  if 0 not in ready and lit(150):return cast(150,'水伊吹自充')
  if 0 in ready and lit(97):return cast(97,'水伊吹蓝红强化',0)


def ibuki_team(im,hp,ready,danger,*,protect=False,guard_turn=0):
 global ibuki_front,pending,master_plan
 ibuki_front=False
 skill_times.pop('eresh_relay',None)
 if not party_ai._ibuki_ready():return None
 # With the original frontline still present there is no substitute to check.
 dedicated=party_ai.own and party_ai.borrowed_role=='ibuki_castoria'
 if not dedicated and (lineup(im) or not party_ai.quest_key):return None
 names=frontline_names(im)
 if (dedicated and not party_ai.fixed_party and not (protect or guard_turn)
     and all(hp) and not names[0] and '诸葛孔明' in names[1] and castoria_evidence(im,names[2])):
  # A generic party ATK icon can be Castoria's 30% charge. Do not
  # spend it while the first servant is unresolved. Wait for a new frame.
  lead=recheck_ibuki(im) if guest_badge(im,2) else ''
  if not lead:return []
  names=(lead,*names[1:])
  info('水伊吹 姓名与等级复核一致，按当前NP分配充能')
 found=[i for i,name in enumerate(names) if hp[i]>0 and '伊吹童子' in name]
 if not found and dedicated and not (guard_turn or protect):
  return eresh_relay(im,hp,ready,names)
 if len(found)!=1:return None
 slot=found[0]
 partnered=(dedicated and slot==0 and all(hp) and bool(names[1]) and castoria_evidence(im,names[2]))
 ibuki_front=partnered and '诸葛孔明' in names[1]
 # A defensive turn has no damage or relief plan. Validate its own lineup
 # before any lookup of substitute portraits, cleanup damage, or NP digits.
 if guard_turn and (guard_turn not in (2,3) or not future_team() or not ibuki_front):return []
 # After a KO the new middle servant has no known skills. Permit only
 # the two verified remaining partners, never a cast in the middle lane.
 paired=(partnered and not ibuki_front and not protect and not party_ai.fixed_party
         and party_ai.preferences.get('support','auto')=='auto' and bool(party_ai._auto_encounter())
         and guest_badge(im,2))
 if slot==0 and not (protect or guard_turn) and ibuki_cleanup(im,hp):return []
 now=time.monotonic()
 # Skill cooldowns are read from the current position, even after two KOs.
 buttons=((45,97,150),(235,288,341),(426,478,532))
 available={x for i in range(3) if ibuki_front or i==slot or (paired and i==2) for x in buttons[i]
            if now-skill_times.get(x,-999)>35 and
            (im[335:362,x-13:x+13].max(axis=2)>192).mean()>.25}
 if guard_turn:
  # The opening Pierce lasts one turn. On turn two Castoria can protect
  # Ibuki from normal hits and her three-turn Arts buff still covers T4.
  for x,name,target in ((288,'军师的忠言',None),(532,'术呆蓝放',0)):
   if x not in available or x in skill_times:continue
   skill_times[x]=now
   pending=(target,now) if target is not None else None
   info('盖提亚第%d回合 %s %s',guard_turn,name,'全队防御' if target is None else '保护水伊吹')
   return [('技能'+name,x,349)]
  return []
 npct=charge_estimates(im,ready,(slot,))[slot]
 if slot==0 and not protect and party_ai.ibuki_single_guest():
  split=split_damage(im,hp,ready,names,available,npct,now)
  if split is not None:return split
 if protect:
  if not ibuki_front:raise TacticHandoff('盖提亚首回合前排身份不明确')
  if 2 in ready:return []
  pct=charge_estimates(im,ready,(2,))[2]
  step=tactics.defense_charge(available,pct)
  if step:
   x,name,target=step
   skill_times[x]=now
   pending=(target,now) if target is not None else None
   info('盖提亚首回合 术呆NP约%d%% %s 目标%s',pct,name,'全体' if target is None else '术呆')
   return [('技能'+name,x,349)]
  if 80<=pct<100 and 596 not in skill_times:
   skill_times[596]=now
   master_plan=(596,2,now,'charge_only')
   return [('展开御主技能',716,185)]
  raise TacticHandoff('盖提亚首回合未能充满术呆，保留攻击机会')
 final=tactical_wave(im)==3
 caster_charge=borrowed_skills.castoria_charge(party_ai.borrowed_levels)
 if (ibuki_front and danger and party_ai.quest_key not in tactics.WAIT_ENEMY_NP
     and party_ai.preferences.get('support','auto')=='auto' and party_ai.durable_ibuki_boss()
     and (final or wave_pair(im)==(1,1))):
  threats=sum(charged for _,_,_,charged in tactics._enemy_bars(im))
  if threats and 2 in ready:
   skill_times['shield_np']=(party_ai.quest_key,now)
   if threats>=2 and 235 in available:
    # At 100% only the upgraded skill has a reason to target Castoria.
    skill_times[235]=now
    pending=(2,now)
    info('对肃正防御 %d名敌人满充能 孔明提高术呆宝具充能阶段',threats)
    return [('技能孔明宝威',235,349)]
  if threats and 2 not in ready:
   pct=charge_estimates(im,ready,(2,))[2]
   pool=available if 596 in skill_times else available|{596}
   step=tactics.shield_charge(pool,pct,caster_charge,threats)
   if step:
    x,name,target=step
    skill_times[x]=now
    info('对肃正防御 %d名敌人满充能 术呆NP约%d%% %s 目标%s',threats,pct,name,'全体' if target is None else '术呆')
    if x==596:
     master_plan=(596,2,now,'charge_only')
     return [('展开御主技能',716,185)]
    pending=(target,now) if target is not None else None
    return [('技能'+name,x,349)]
 elite=(ibuki_front and not final and bool({235,341,426}&available) and ibuki_reinforcements(im))
 support_np=()
 if (ibuki_front and final and 0 in ready and {288,478}&available and not {341,426}&available
     and party_ai.quest_key not in tactics.WAIT_ENEMY_NP and party_ai.durable_ibuki_boss()):
  support_np=tuple(charge_estimates(im,ready,(1,2)).values())
 step=None
 if (ibuki_front and not final and not danger and party_ai.ibuki_three_waves()
     and party_ai.quest_key not in tactics.WAIT_ENEMY_NP):
  current,total=wave_pair(im)
  if total==3:
   pool=available if 596 in skill_times else available|{596}
   step=tactics.arts_opening(current,pool,npct,caster_charge)
   if step:
    info('三波蓝卡 第%d波 水伊吹NP约%d%% %s，保留自充',current,npct,step[1])
    if step[0]==596:
     skill_times[596]=now
     master_plan=(596,0,now,'charge_only')
     return [('展开御主技能',716,185)]
 if slot not in ready and dispel_window(im):
  available.difference_update(buttons[slot][:2])
 step=step or tactics.ibuki_step(slot,available,npct,team=ibuki_front or paired,
                         reinforcements=elite,
                         final=final,danger=danger,support_np=support_np,
                         caster_charge=caster_charge,
                         np_boost=ibuki_front)
 if step:
  x,name,target=step
  if elite and x in (235,341,426):
   info('高血量增援 提前启动三回合增伤 %s',name)
  if name=='孔明补齐辅助宝具':
   info('末波核对 孔明与术呆NP估计%s，军师的忠言后重读全队',support_np)
  if name=='术呆单充' and target in (1,2):
   info('末波核对 孔明与术呆NP估计%s，术呆补给%s',support_np,'孔明' if target==1 else '术呆')
  skill_times[x]=now
  pending=(target,now) if target is not None else None
  info('水伊吹 第%d位 NP约%d%% %s 目标%s',slot+1,npct,name,'全体或自身' if target is None else target+1)
  return [('技能'+name,x,349)]
 if ibuki_front or paired:
  if 80<=npct<100 and 596 not in skill_times:
   skill_times[596]=now
   master_plan=(596,slot,now,'charge_only')
   return [('展开御主技能',716,185)]
  return []
 return None

LANES=((45,97,150),(235,288,341),(426,478,532))

def rider_kintoki(im,i,hp,ready,now):
 # Check the class separately because the Berserker has the same name.
 x=8+192*i
 labels=ocr.text_rec([cv.resize(im[414:432,x:x+53],(212,72)),
                      cv.resize(im[412:432,x+63:x+150],(348,80))])[0]
 if len(labels)!=2:return []
 cls,confidence=labels[0]
 if confidence>=.84 and cls in borrowed_skills.CLASSES and cls!='骑兵':return []
 if not (cls=='骑兵' and confidence>=.84 and labels[1][1]>=.84
         and re.fullmatch(r'(?:等级)?[0-9]{0,3}坂田金时',labels[1][0])):
  path=Path('samples/kintoki_rider_class.png')
  if not path.is_file():return []
  ref=cv.imread(str(path))
  if ref is None or ref.shape!=(27,25,3) or ref.std()<15:return []
  if match(im[382:419,x+8:x+50],ref)<.89:return []
  narrow=ocr.text_rec([cv.resize(im[412:432,x+dx:x+dx+w],(w*4,80)) for dx,w in ((70,74),(72,78))])[0]
  if (len(narrow)!=2 or narrow[0][0]!=narrow[1][0] or min(c for _,c in narrow)<.9
      or not re.fullmatch(r'[1-9]\d{1,2}坂田金时',narrow[0][0])):return []
 for slot,title in [(2,'动物会话'),(1,'千里疾走'),(3,'天性的肉体')]:
  if (slot==2 and i in ready) or (slot==3 and hp>.72):continue
  button=LANES[i][slot-1]
  if now-skill_times.get(button,-999)>35 and bright_button(im,button):
   skill_times[button]=now
   return [(borrowed_skills.PREFIX+title,button,349)]
 return []


def story_step(im,hp,ready,danger,now):
 global pending
 key=party_ai.quest_key
 selected=party_ai.borrowed_name
 fallback=(not key and party_ai.preferences.get('mode','story')=='story'
           and selected in story_guests.POLICY and party_ai.borrowed_class==story_guests.POLICY[selected][0])
 if (key not in story_guests.PHASES and not fallback) or 'ocr' not in globals():return []
 names=frontline_names(im)
 for i,display in enumerate(names):
  if not hp[i]:continue
  if key=='3000607-2' and display.endswith('坂田金时'):
   action=rider_kintoki(im,i,hp[i],ready,now)
   if action:return action
  name=story_guests.identify(key,display)
  if fallback:
   if not display or not Path('samples/frame493.png').is_file() or not guest_badge(im,i):continue
   if re.sub(r'^(?:等级?|lv)?[0-9]{1,3}', '', party_ai.norm(display))!=party_ai.norm(selected):continue
   x=8+192*i
   readings=ocr.text_rec([cv.resize(im[414:432,x:x+53],(212,72))])[0]
   if len(readings)!=1 or readings[0][1]<.84 or borrowed_skills.CLASSES.get(readings[0][0])!=party_ai.borrowed_class:continue
   name=selected
  if not name and Path('samples/frame493.png').is_file() and guest_badge(im,i):
   x=57+i*192
   reads=ocr.text_rec([cv.resize(im[412:432,x:x+w],(3*w,60)) for w in (115,105)])[0]
   if len(reads)==2 and reads[0][0]==reads[1][0] and min(r[1] for r in reads)>=.80:
    name=story_guests.identify(key,reads[0][0])
   if not name and not display:
    # Exclude the tiny level prefix on short names. Require the same level and name twice.
    short=ocr.text_rec([cv.resize(im[412:432,x+dx:x+dx+72],(288,80)) for dx in (14,19)])[0]
    if (len(short)==2 and short[0][0]==short[1][0] and min(r[1] for r in short)>=.90
        and re.fullmatch(r'[1-9]\d{1,2}[一-鿿]{2,4}',short[0][0])):
     name=story_guests.identify(key,short[0][0])
  if not name:continue
  cls=story_guests.POLICY[name][0]
  badge=Path('samples/frame493.png').is_file() and guest_badge(im,i)
  if not badge:
   # Some story portraits lack the normal friend badge. Require both
   # the actual selection and a second, independent class/name read.
   if party_ai.borrowed_name!=name or party_ai.borrowed_class!=cls:continue
   if read_guest(im,i,name,cls,require_class=True)!=(name,cls):continue
  buttons=LANES[i]
  available={j for j,x in enumerate(buttons,1)
             if now-skill_times.get(x,-999)>35 and bright_button(im,x)}
  if not available:continue
  pct=100 if i in ready else charge_estimates(im,ready,(i,))[i]
  ally=any(j!=i and hp[j] and names[j] and not any(t in names[j] for t in
           ('孔明','玛修','卡斯特','福尔摩斯')) for j in ready)
  pick=story_guests.plan(name,available,i in ready,ally,danger or hp[i]<.35,
                         tactical_wave(im)==3,pct)
  target=None
  if name=='哈贝特洛特' and 1 in available:
   hurt=[j for j in range(3) if 0<hp[j]<.55]
   if hurt:
    target=min(hurt,key=hp.__getitem__)
    pick=(1,story_guests.POLICY[name][3][0])
  if not pick:continue
  slot,title=pick
  x=buttons[slot-1]
  pending=None if target is None else (target,now)
  skill_times[x]=now
  info('剧情助战 %s 第%d位 NP约%d%% 核验%s',name,i+1,pct,title)
  return [(borrowed_skills.PREFIX+title,x,349)]
 return []

def guest_badge(im,i):
 left=109+192*i
 return match(im[231:253,left:left+65],tactics.pic('frame493')[235:249,497:554])>=.87

def shuffled_step(im,hp,ready,danger):
 # Earthquake can put either servant in any front slot, or in reserve.
 if not party_ai.shuffled_guest() or wave_pair(im)!=(1,1):return []
 guests=[i for i in range(3) if hp[i] and guest_badge(im,i)]
 if len(guests)!=1:return []
 guest=guests[0]
 names=frontline_names(im)
 if not borrowed_skills.identify(party_ai.borrowed_name,party_ai.borrowed_class,names[guest]):return []
 strategists=[i for i,x in enumerate((92,281,478)) if hp[i] and i!=guest
              and '诸葛孔明' in names[i]
              and match(im[232:309,x-46:x+46],front[253:290,258:304])>.82]
 strategist=strategists[0] if len(strategists)==1 else None
 now=time.monotonic()
 def available(j):
  if strategist is None:return False
  x=LANES[strategist][j]
  src=LANES[1][j]
  return (now-skill_times.get(x,-999)>35 and bright_button(im,x)
          and match(im[326:370,x-21:x+21],front[332:364,src-16:src+16])>.92)
 for j,title in ((2,'军师的指挥'),(1,'军师的忠言')):
  if available(j):
   x=LANES[strategist][j]
   skill_times[x]=now
   info('换位核实 第%d位孔明 第%d位助战 %s',strategist+1,guest+1,title)
   return [('技能换位'+title,x,349)]
 return borrowed_step(im,hp,ready,danger,waver=available(0),allow_master=596 not in skill_times,
                      guest=guest,strategist=strategist)

def read_guest(im,guest,name,cls,*,require_class=False):
 offset=(guest-2)*192
 strips=[cv.resize(im[414:432,392+offset:445+offset],(212,72)),
         cv.resize(im[412:432,441+offset:578+offset],(411,60))]
 labels=ocr.text_rec(strips)[0]
 if len(labels)!=2 or labels[1][1]<.78:return None
 if require_class and (labels[0][1]<.84 or borrowed_skills.CLASSES.get(labels[0][0])!=cls):return None
 display=(labels[0][0] if labels[0][1]>=.84 else '')+labels[1][0]
 key=borrowed_skills.identify(name,cls,display)
 if key or not cls or not name:return key
 # A one-glyph discrepancy can request a second look, never a cast.
 # Only accept the complete name selected on the support screen, twice,
 # with the same level, class context and support badge on this frame.
 seen=borrowed_skills.CLASSES.get(labels[0][0])
 if seen and seen!=cls:return None
 expected=borrowed_skills.norm(name)
 # A star at the right edge can be appended to the servant's name.
 # Require two complete narrower readings including the same level.
 if (guest==2 and len(expected)>=4 and guest_badge(im,guest)
     and re.search(r'\d+'+re.escape(expected)+r'[^\d]$',borrowed_skills.norm(labels[1][0]))):
  readings=ocr.text_rec([cv.resize(im[412:432,441:end],(384,60)) for end in (556,562)])[0]
  verified=[re.search(r'(\d{1,3})'+re.escape(expected)+'$',borrowed_skills.norm(s))
            for s,score in readings if score>=.84]
  if (len(verified)==2 and all(verified) and verified[0][1]==verified[1][1]
      and 1<=int(verified[0][1])<=120):
   return borrowed_skills.identify(name,cls,readings[0][0])
 first=re.fullmatch(r'(?:等[级級]?|lv)?([1-9]\d{0,2})([一-鿿]{4,})',borrowed_skills.norm(labels[1][0]))
 if not first or int(first[1])>120 or len(first[2])!=len(expected):return None
 if (sum(a!=b for a,b in zip(first[2],expected))!=1 or not borrowed_skills.has_plan(name,cls)
     or any(first[2]==borrowed_skills.norm(s) for group in borrowed_skills.ALIASES.values() for s in group)
     or not guest_badge(im,guest)):return None
 checks=ocr.text_rec([cv.resize(im[414:432,441+offset:578+offset],(411,54)),
                       cv.resize(im[414:432,443+offset:578+offset],(405,54),interpolation=cv.INTER_CUBIC)])[0]
 if not checks or len(checks)!=2 or not all(score>=.84 and re.fullmatch(
     r'(?:等[级級]?|lv)?'+first[1]+re.escape(expected),borrowed_skills.norm(text)) for text,score in checks):return None
 key=borrowed_skills.identify(name,cls,checks[0][0])
 if key:info('助战姓名复核 第%d位 两次完整读到%s 等级%s',guest+1,key[0],first[1])
 return key


# These fights launch directly from the story, without a support selection.
SOLO_GUESTS={'3000103-2':('阿维斯布隆','caster')}

def solo_guest_step(im,hp,ready,now):
 global pending
 expected=SOLO_GUESTS.get(party_ai.quest_key)
 if (not expected or 'ocr' not in globals() or not hp[0] or any(hp[1:])
     or wave_pair(im)!=(1,1) or not guest_badge(im,0)
     or read_guest(im,0,*expected,require_class=True)!=expected):return []
 buttons=LANES[0]
 available={i for i,x in enumerate(buttons,1) if x not in skill_times and bright_button(im,x)}
 pct=charge_estimates(im,ready,(0,))[0]
 # Slot 2 is the planner's guest. Only a verified gauge can unlock the buff.
 step=borrowed_skills.plan(expected,'aoe',3,[2] if 0 in ready else [],pct,available)
 if not step:return []
 slot,label=step
 x=buttons[slot-1]
 pending=None
 skill_times[x]=now
 info('单骑助战 %s 第1位 NP约%d%% 第%d技能 %s',expected[0],pct,slot,label)
 return [(label,x,349)]

def borrowed_step(im,hp,ready,danger,*,waver=False,guest_pct=None,allow_master=False,
                  guest=2,strategist=1):
 global pending,master_plan
 role=party_ai.borrowed_role
 if (party_ai.own or role not in ('aoe','single') or not party_ai.borrowed_name
     or not hp[guest] or 'ocr' not in globals() or not Path('samples/frame493.png').is_file()):return []
 # A replacement occupying the same slot cannot inherit the support's skills.
 if not guest_badge(im,guest):return []
 wave=tactical_wave(im)
 if guest!=2 and (wave!=3 or not party_ai.shuffled_guest()):return []
 rescue=(tactics.rescue_single(im,party_ai.own,role) if guest==2 and wave in (1,2,3)
         else guest!=2 and hp[guest]<=.40)
 if wave in (1,2) and role=='single' and not (danger or rescue):return []
 if hold_for_boss(im,wave,danger,rescue):return []
 now=time.monotonic()
 buttons=LANES[guest]
 available={i for i,x in enumerate(buttons,1) if now-skill_times.get(x,-999)>35
            and bright_button(im,x)}
 if not available and not waver:return []
 key=read_guest(im,guest,party_ai.borrowed_name,party_ai.borrowed_class)
 if not key:return []
 pct=guest_pct if guest_pct is not None else charge_estimates(im,ready,(guest,))[guest]
 # The pure skill planner expects the borrowed unit at logical index 2.
 # Map only its inputs. Every click and portrait target uses the real slot.
 if guest!=2:ready=[2 if i==guest else guest if i==2 else i for i in ready]
 levels=party_ai.borrowed_levels
 if (key==borrowed_skills.KINTOKI and 2 in ready and 1 in available
     and not danger and evade_candidate(im,key)
     and not (guest==2 and mixed_purge(ready,frontline_names(im)))):
  available.discard(1)
 healthy=(key==borrowed_skills.KAMA and 'kama_oc' not in skill_times
          and tactics.healthy_hp_bar(im,guest))
 target=borrowed_skills.target_self(key,role,wave,ready,pct,available,levels=levels,
                                    waver=waver,danger=danger,rescue=rescue,hp_safe=healthy)
 if target:
  if target==borrowed_skills.KAMA_OC:skill_times['kama_oc']=now
  pending=(guest,now)
  x=buttons[borrowed_skills.targeted_slot(key)-1]
  skill_times[x]=now
  info('助战自选 %s %s 目标%d',key[0],target,guest+1)
  return [(target,x,349)]
 sigurd=key in (borrowed_skills.EURYALE,borrowed_skills.ORION) and party_ai.sigurd_duel()
 if waver and strategist is not None and hp[strategist] and borrowed_skills.waver_target(
     key,role,wave,ready,pct,available,danger=danger,rescue=rescue,levels=levels,boost=True,targeted=True,sigurd=sigurd):
  x=LANES[strategist][0]
  skill_times[x]=now
  pending=(guest,now)
  label='技能孔明支援金时' if key==borrowed_skills.KINTOKI else '技能孔明支援输出'
  if 2 in ready:label='技能孔明宝威'
  info('联合充能 %s NP约%d%% %s 目标%d，重读后决定下一步',key[0],pct,label,guest+1)
  return [(label,x,349)]
 ciel_duel=key==borrowed_skills.CIEL and party_ai.ciel_duel() and wave==3
 if allow_master and not (ciel_duel and 3 in available) and borrowed_skills.master_bridge(
     key,role,wave,ready,pct,available,levels=levels,waver=waver,sigurd=sigurd):
  pending=None
  skill_times[596]=now
  master_plan=(596,guest,now,'charge_only')
  info('联合充能 %s NP约%d%% 核验灵子转让后再计算',key[0],pct)
  return [('展开御主技能',716,185)]
 ally_damage=(key==borrowed_skills.NAPOLEON and wave==3 and guest==2 and hp[0]
              and 0 in ready and 2 not in ready
              and frontline_names(im)[0].endswith(('太空埃列什基伽勒','伊吹童子')))
 if 2 not in ready and not ally_damage and dispel_window(im):
  available.difference_update(s for s,_,kind,_,_ in borrowed_skills.RULES.get(key,()) if kind=='buff')
 step=borrowed_skills.plan(key,role,wave,ready,pct,available,danger,rescue=rescue,levels=levels,
                           ciel_duel=ciel_duel,sigurd=sigurd,ally_damage=ally_damage)
 if not step:return []
 slot,label=step
 x=buttons[slot-1]
 skill_times[x]=now
 pending=None
 info('助战宝具准备 %s %s 波次%s NP约%d%% 第%d技能 %s',*key,wave,pct,slot,label)
 return [(label,x,349)]

PROLOGUE_PAIR=('3000005-1','3000006-1','3000007-1')

def princess_target(im):
 # Break the Caster's first bar. Only switch away from a visibly selected
 # flank when all three enemies are present and the middle name is exact.
 if 'ocr' not in globals() or wave_pair(im)!=(1,1):return False
 if [x for x,*_ in tactics._enemy_bars(im)]!=[96,398]:return False
 # The princess's first break bar is green, not a normal red HP bar.
 b,g,r=cv.split(im[23:30,203:222])
 if ((b>55)&(g>65)&(r<35)&(g>b)).mean()<.75:return False
 if selected_bars(im) not in ([0],[300]):return False
 labels=ocr.text_rec([cv.resize(box,None,fx=5,fy=5) for box in
                      (im[10:22,198:222],im[10:22,196:226],im[9:23,192:239])])[0]
 return sum(party_ai.norm(name)=='皇女' and confidence>=.85 for name,confidence in labels)>=2

def prologue_names(im):
 names=list(frontline_names(im)[:2])
 # Ice behind the level text can suppress the whole OCR row. Retry just
 # the names, without replacing a different positively recognized servant.
 if not all(names) and 'ocr' in globals():
  labels=ocr.text_rec([cv.resize(im[414:432,x:y],((y-x)*4,72))
                       for x,y in ((91,138),(282,362))])[0]
  if len(labels)==2:
   for i,(name,confidence) in enumerate(labels):
    if not names[i] and confidence>=.86:names[i]=party_ai.norm(name)
 return names

def princess_immunity_window(im):
 # The Caster's Golden Rule lasts two turns. The red HP detector does
 # not see a green break bar. Count the three central pips directly.
 if wave_pair(im)!=(1,1):return False
 b,g,r=cv.split(im[42:51,247:280])
 red=(r>185)&(b<124)&(g<135)
 gold=(r>205)&(b<129)&(g>135)
 def lit(mask,i):return mask[:,11*i:11*i+11].sum()>=24
 return (all(lit(red,i) for i in range(3))
         or (lit(gold,0) and lit(gold,1) and not lit(gold|red,2)))

def prologue_step(im,hp,ready,danger,now):
 global pending,master_plan
 key=party_ai.quest_key
 if key not in PROLOGUE_PAIR:return None
 if not hp[1] or hp[2] or not guest_badge(im,1):return []
 mash,vinci=prologue_names(im)
 if not vinci.endswith('达芬奇'):return []
 duo=bool(hp[0] and guest_badge(im,0) and mash.endswith('玛修'))
 if not duo and (hp[0] or key!='3000007-1'):return []
 if key=='3000007-1' and 'princess' not in skill_times and princess_target(im):
  skill_times['princess']=now
  return [('锁定皇女',224,24)]
 if key=='3000006-1' and not danger and hp[1]>.60 and wave_pair(im)!=(2,2):return []
 def available(x):
  return (duo or x>192) and x not in skill_times and bright_button(im,x)
 def cast(x,title,target=None):
  global pending
  skill_times[x]=now
  pending=None if target is None else (target,now)
  return [('技能'+title,x,349)]
 if key=='3000007-1' and available(288) and princess_immunity_window(im):
  return cast(288,'术达芬奇持续充能')
 if 1 in ready:
  if available(235):return cast(235,'达芬奇宝威')
  if key=='3000007-1' and available(45):return cast(45,'玛修防护')
  return []
 pct=charge_estimates(im,ready,(1,))[1]
 # The guest's level is not evidence of a maxed battery. Re-read after
 # every cast. Mash's lower bound is 10%, the Caster's is 30%.
 if pct>=90 and available(97):return cast(97,'玛修补充',1)
 if available(341):return cast(341,'达芬奇自充')
 if (pct>=80 and 596 not in skill_times and 'association_charge' not in skill_times
     and match(im[147:223,674:760],tactics.pic('frame235')[168:200,698:734])>.82):
  skill_times[596]=now
  master_plan=(596,1,now,'charge_only')
  return [('展开御主技能',716,185)]
 # The locked pair has Mash 6/6/6. Her 15 and Spiritron Transfer's
 # 20 complete the second NP from 65. Re-read before opening the outfit.
 if (pct>=80 or danger or key=='3000007-1' and pct>=65 and 596 not in skill_times) and available(97):
  return cast(97,'玛修补充',1)
 if key!='3000007-1' and available(288):return cast(288,'术达芬奇持续充能')
 if (danger or min(hp[:2])<.5) and available(45):return cast(45,'玛修防护')
 return []

def mash_survival(im,hp,now):
 global pending
 if (party_ai.quest_key!=MASH_SURVIVAL or not hp[0] or any(hp[1:])
     or not prologue_names(im)[0].endswith('玛修')):return []
 for x,title in ((45,'防护'),(97,'补充')):
  if x not in skill_times and bright_button(im,x):
   skill_times[x]=now
   pending=(0,now) if x==97 else None
   return [('技能玛修'+title,x,349)]
 return []

def ivan_window(im):
 if party_ai.russia_finale() not in ('golem','ivan') or wave_pair(im)!=(1,1):return ''
 if (Path('samples/ivanHUD.png').is_file() and
     match(im[58:79,149:286],tactics.pic('ivanHUD')[61:75,155:168])>.88):return 'invincible'
 if 'ocr' not in globals():return ''
 cells=[cv.resize(im[23:42,l:288],None,fx=4,fy=4,interpolation=cv.INTER_CUBIC) for l in (216,220)]
 readings=ocr.text_rec(cells)[0] or []
 hp=[int(s.replace(',','')) for s,c in readings if c>.94 and re.fullmatch(r'[1-9],\d{3}',s)]
 if len(hp)==2 and hp[0]==hp[1] and hp[0]<9000:return 'chip'
 return ''

def golem_button(im):
 # In the Ivan fight a bronze diamond replaces the usual blue button.
 area=im[147:223,674:760]
 if Path('samples/ivanHUD.png').is_file():
  return match(area,tactics.pic('ivanHUD')[167:205,699:735])>.91
 return match(area,tactics.pic('frame235')[168:200,698:734])>.82

def golem_step(im,phase,hp,ready,danger,now):
 global pending,master_plan
 # Do not queue a targeted Spiritron Transfer, an evade or a normal
 # heal on a three-skill outfit that has no ally selector at all.
 for x in tactics.GOLEM:skill_times.setdefault(x,now)
 if wave_pair(im)!=(1,1) or not any(hp) or np_obscured(im):return []
 skill_times.pop('ivan_turn',None)
 try:turn=future_turn(im,'雷帝')
 except TacticHandoff:return []
 if phase=='golem':skill_times['ivan_turn']=turn
 meters=charge_estimates(im,ready) if phase=='golem' else {}
 attempts={x:skill_times[('golem',x)] for x in tactics.GOLEM if ('golem',x) in skill_times}
 window=ivan_window(im) if phase=='golem' else ''
 x=tactics.golem_skill(phase,turn,hp,ready,meters,danger,attempts)
 if window=='invincible' and turn-attempts.get(544,-99)>=3:x=544
 # Save the dispel for the actual shield rather than the start of turn two.
 if x==544 and window!='invincible' and Path('samples/ivanHUD.png').is_file():return []
 if x is None or tactics.outfit_slots(im) is not None:return []
 if not golem_button(im):return []
 skill_times[('golem',x)]=turn
 master_plan=(x,None,now,'golem')
 pending=None
 info('雷帝 第%d回合 核对%s',turn,tactics.GOLEM[x][0])
 return [('展开御主技能',716,185)]

def golem_panel(im,x,phase):
 if phase not in ('survive','golem') or wave_pair(im)!=(1,1) or x not in tactics.GOLEM:return []
 available=tactics.outfit_slots(im)
 if available is None:return []
 if x not in available:return [('收起御主技能',716,185)]
 return [('技能御主'+tactics.GOLEM[x][0],x,187)]

def reserve_lord_enabled():
 if party_ai.fixed_party or not party_ai.quest_key or not party_ai._can_switch():return False
 if party_ai.own:return party_ai.borrowed_role=='ibuki_castoria'
 return party_ai.borrowed_role in ('single','aoe') and not party_ai.lord_team()

def lord_reserve(im,hp,ready,danger,now):
 for i,name in enumerate(frontline_names(im)):
  if not hp[i] or not name.endswith('领主洛格雷斯'):continue
  for n,title in enumerate(('Finis Dracon','Rex Miroir','Ynys Gutrin')):
   if n==1 and not (danger or ready) and dispel_window(im):continue
   if n==2 and i not in ready:continue
   x=LANES[i][n]
   key=('lord_reserve',i,n)
   if now-skill_times.get(key,-999)>35 and bright_button(im,x):
    skill_times[key]=now
    return [('技能'+title,x,349)]
 return []

def olga_wave(im,hint):
 current,total=wave_pair(im)
 if total==3 and current in (1,2,3):return current
 if not total and party_ai.waves==3 and hint in (1,2,3):return hint
 return 0


def lord_step(im,team,hp,ready,danger,now):
 global pending,master_plan
 names=frontline_names(im)
 if (not all(hp) or not names[0].endswith('领主洛格雷斯') or not names[1].endswith('诸葛孔明')
     or not names[2].endswith(party_ai.norm(party_ai.borrowed_name)) or not guest_badge(im,2)):return []
 wave=tactical_wave(im)
 final=wave==3
 pct=charge_estimates(im,ready)
 available={x for x in (45,97,150,235,288,341,426,478,532)
            if now-skill_times.get(x,-999)>28 and bright_button(im,x)}
 cd={}
 if team==13 and final and 2 not in ready and 650 not in skill_times:
  for x in (235,478):
   if x in available or x not in skill_times:continue
   reads=ocr.text_rec([cv.resize(im[348:369,x-22:x+23],(180,84))])[0]
   if reads and reads[0][1]>.86 and (m:=re.fullmatch(r'剩余([1-9])',reads[0][0])):cd[x]=int(m[1])
 if not {0,2}.intersection(ready) and dispel_window(im):
  available.discard(97)
  if team==12:available.discard(478)
 if party_ai.mayall_caster():
  bar=tactics.qin_bar(im)
  order=(426,478,341,288,97) if bar==1 else (150,45,235) if bar==2 else (532,478,341,288,97,45,235,426)
  labels={426:'助战·雨之国的妖精',478:'助战·逆境的魅力',532:'助战·最后的度假胜地',
          341:'军师的指挥',288:'军师的忠言',97:'Rex Miroir',45:'Finis Dracon',150:'Ynys Gutrin',235:'孔明单充'}
  for x in order:
   if x not in available or (x==235 and 2 in ready) or (x==45 and 0 in ready):continue
   pending=(2,now) if x==235 else None
   skill_times[x]=now
   return [('技能'+labels[x],x,349)]
  return []
 if party_ai.olga_team():
  if party_ai.borrowed_form in tactics.OLGA_SKILLS:
   skill_times.setdefault('olga_form',party_ai.borrowed_form)
  phase=olga_wave(im,wave)
  enemy_hp=guest_np=0
  if (phase in (2,3) and skill_times.get('olga_form')=='attack' and 2 in ready
      and 'ocr' in globals() and not danger):
   refill={478,532}.issubset(available.difference(skill_times)) and min(hp)>.30
   if refill or (phase==2 and 426 in available and 426 not in skill_times):
    enemy_hp=tactics.olga_enemy_hp(im,ocr.text_rec)
    if refill and enemy_hp>=40000:guest_np=charge_digits(im,[2]).get(2,0)
    info('所长第%d面 最高敌HP=%d 可回充=%s NP数字复核=%d (0表示未确认)',phase,enemy_hp,refill,guest_np)
  plan=tactics.olga_order(final,available,ready,pct,hp,danger,skill_times,wave=phase,
                          enemy_hp=enemy_hp,guest_np=guest_np)
 else:
  plan=tactics.lord_order(team,final,available,ready,pct,hp,danger,skill_times,cd)
 if team==13 and (final or danger) and (not plan or plan[0] in (150,650)):
  move=borrowed_step(im,hp,ready,danger,waver=False,guest_pct=pct[2],allow_master=False)
  if move:return move
 if not plan:return []
 x,title,target=plan
 if x in (544,596,650):
  if tactics.outfit_slots(im) is not None:return []
  master_plan=(x,target,now,'charge_only' if x==596 else 'atlas')
  pending=None
  label='展开御主技能'
 else:
  pending=(target,now) if target is not None else None
  label='技能'+title
 skill_times[x]=now
 info('领主队%d NP%s 技能%s 目标%s',team,pct,title,target)
 return [(label,716,185)] if x>=544 else [(label,x,349)]

def dantes_wisdom(im):
 # The purple core is dimmer than the normal ready-button threshold.
 b,g,r=cv.split(im[335:362,137:163].astype(np.int16))
 return ((r>135)&(b>130)&(g<r-24)&(g<b-24)).sum()>=80

def nordic_solo_step(im,hp,ready,now):
 global pending,master_plan
 if not hp[0] or any(hp[1:]):return []
 pair=wave_pair(im)
 final=pair==(2,2)
 for x,label,enabled in ((97,'黄金律',True),(150,'困境的智慧',final or hp[0]<.8),
                         (45,'钢铁的决意',final and (0 in ready or hp[0]<.5))):
  if enabled and x not in skill_times and (bright_button(im,x) or x==150 and dantes_wisdom(im)):
   skill_times[x]=now
   pending=None
   return [('技能'+label,x,349)]
 for x,enabled in ((544,hp[0]<.82),(650,final or hp[0]<.65),(596,final and (0 in ready or hp[0]<.5))):
  if enabled and x not in skill_times and match(im[147:223,674:760],tactics.pic('frame235')[168:200,698:734])>.82:
   skill_times[x]=now
   master_plan=(x,0,now)
   return [('展开御主技能',716,185)]
 return []

def master_panel(im,hp,ready,now,request):
 global pending,master_plan
 x,slot,_=request[:3]
 if request[3:]==('golem',):return None
 explicit=len(request)>3 and request[3]=='adaptive'
 if not mystic.refs() and not explicit:return None
 slots=tactics.outfit_slots(im)
 if slots is None and not explicit:return None
 observed=mystic.identify(im,mystic.refs()) if slots is not None else None
 master_plan=pending=None
 close=[('收起御主技能',716,185)]
 if not observed:
  skill_times['master_available']=frozenset()
  info('礼装 未匹配两个独立技能图标，跳过')
  return close
 code,verified=observed
 if code==40 and 650 in verified and mystic.eye_lit(im,mystic.refs()[609]):slots=slots|{650}
 skill_times['outfit']=code
 skill_times['master_available']=frozenset(verified & slots)
 if explicit:intent=request[4]
 elif request[3:]==('atlas',):intent='reduce' if x==650 else 'save'
 elif x==544:intent='save' if code in (20,40) else 'heal'
 elif x==650:intent='save'
 elif request[3:]==('charge_only',) or code==30:intent='charge'
 else:intent='burst'
 move=mystic.action(code,intent,slot)
 info('礼装 %s 目的%s 目标%s 可用%s',mystic.CODES[code][0],intent,slot+1,sorted(verified & slots))
 if not move or not hp[slot] or move[0] not in (verified & slots):return close
 button,target=move
 if intent=='charge' and (slot in ready or tactics.filled_np(im,slot)<64):return close
 if intent=='burst' and slot not in ready:return close
 if now-skill_times.get(('master',button),-999)<25:return close
 if intent=='reduce':
  # The XIII plan asks for Kintoki's battery or Waver's targeted charge.
  source=request[5] if explicit else {1:235,2:478}.get(slot)
  if source not in LANES[slot] or not 1<=master_cd(im,source)<=2:return close
  skill_times['cd_refresh']=source
 skill_times['master_available']-=frozenset((button,))
 skill_times[button]=skill_times['master',button]=now
 if target is not None:pending=(target,now)
 if intent in ('swap','shuffle'):skill_times['master_script']=intent
 return [('技能御主'+mystic.title(code,button),button,187)]

def master_cd(im,x):
 if 'ocr' not in globals() or bright_button(im,x):return 0
 hit=ocr.text_rec([cv.resize(im[348:369,x-22:x+23],(180,84))])[0]
 if hit and hit[0][1]>.86 and (m:=re.fullmatch('剩余([12])',hit[0][0])):return int(m[1])
 return 0

def adaptive_master(im):
 global master_plan,pending
 if (not LOCAL_PROFILE or not mystic.refs() or (master_plan and time.monotonic()-master_plan[2]<12) or 'ocr' not in globals()
     or not party_ai.quest_key or party_ai.quest_key in FIXED_FORMATIONS
     or party_ai.russia_finale() in ('survive','golem','ivan')
     or future_team() or not attack_visible(im) or not attack_lit(im) or wait_opening(im)
     or match(im[147:223,674:760],tactics.pic('frame235')[168:200,698:734])<=.82):return []
 now=time.monotonic()
 hp,_,danger,_=tactics.gauges(im)
 active=[i for i,v in enumerate(hp) if v]
 if not active:return []
 code=skill_times.get('outfit')
 intents=[]
 plan=mystic.script(party_ai.quest_key)
 if (plan and 'master_script' not in skill_times and wave_pair(im)[0]==plan[0]
     and all(hp) and (not code or mystic.action(code,plan[2],0))):
  rec=ocr.text_rec([cv.resize(im[46:70,537:596],(236,96))])[0]
  if rec and rec[0][1]>.9 and rec[0][0]==str(plan[1])+'回合':
   intents.append((plan[2],0,None))
 low=min(active,key=hp.__getitem__)
 if code in (None,40) and ('master',596) not in skill_times:
  locked=next((i for i in active if mystic.impaired(im,i)),None)
  if locked is not None:intents.append(('cleanse',locked,None))
 if danger or hp[low]<.32:intents.append(('save',low,None))
 if hp[low]<.55:intents.append(('heal',low,None))
 final=tactical_wave(im)==3
 if final or danger:
  names=list(frontline_names(im))
  if castoria_evidence(im,names[2]):names[2]='阿尔托莉雅·卡斯特'
  outputs=[i for i in active if names[i] and not any(v in names[i] for v in ('诸葛孔明','阿尔托莉雅·卡斯特','玛修','梅林','斯卡蒂'))]
  if not party_ai.own and 2 in outputs and party_ai.borrowed_role=='single':
   outputs.remove(2)
   outputs.insert(0,2)
  for i in outputs:
   if i in charged:
    intents.append(('burst',i,None))
    break
  if code in (None,30,40) and outputs:
   pct=charge_estimates(im,charged)
   for i in outputs:
    if 80<=pct[i]<100:intents.append(('charge',i,None))
   if code in (None,40) and ('master',650) not in skill_times:
    cd={(i,j):master_cd(im,x) for i in active for j,x in enumerate(LANES[i])
        if x in skill_times and now-skill_times[x]>10}
    result=mystic.reduction(names,hp,pct,charged,cd)
    if result:
     i,j=result
     intents.append(('reduce',i,LANES[i][j]))
 for intent,slot,button in intents:
  move=mystic.action(code,intent,slot) if code else (0,slot)
  if not move or ('master',move[0]) in skill_times or now-skill_times.get(('probe',intent),-999)<30:continue
  skill_times['probe',intent]=now
  pending=None
  master_plan=(move[0],slot,now,'adaptive',intent,button)
  return [('展开御主技能',716,185)]
 return []

def buffs(im):
 global pending,master_plan,target_sent_at,ibuki_front
 now=time.monotonic()
 if match(im[92:140,310:460],target_title)>.87 and (not pending or now-pending[1]>=20):
  if now-target_sent_at<4:return []
  target_sent_at=now
  return [('取消遗留目标',658,91)]
 if pending and now-pending[1]<20 and match(im[92:140,310:460],target_title)>.87:
  slot=pending[0]
  x=tactics.target_x(im,slot)
  alive=tactics.living(im)
  info('技能选择 存活位%s 目标%d 头像横坐标%s',[i+1 for i in alive],slot+1,x)
  cv.imwrite('samples/target_%d_%d.png'%(len(alive),int(now)%16),im)
  if x is None:
   if len(pending)==2:
    pending=(slot,pending[1],now)
    return []
   pending=None
   return [('取消技能目标不明确',658,91)]
  pending=None
  target_sent_at=now
  return [('技能指定第%d位'%(slot+1),x,232)]
 if match(im[85:129,315:455],skill_confirm)>.88:
  if match(im[230:278,451:575],skill_decision)>.88:return [('确认技能',510,254)]
  return []
 if max(match(im[324:383,620:740],t) for t in (atk,tactics.pic('frame235')[342:378,645:715],tactics.pic('frame203')[342:378,645:715]))<.81:return []
 hp,ready,danger,finish=tactics.gauges(im)
 ready=verify_charge(im,ready)
 refresh=skill_times.get('cd_refresh')
 if refresh and bright_button(im,refresh) and now-skill_times.get(('master',650),now)>2:
  skill_times.pop(refresh,None)
  skill_times.pop('cd_refresh',None)
  info('礼装 减冷却后复核技能已亮 %d',refresh)
 skill_times.pop('arts_front',None)
 ibuki_front=False
 refresh_third(im)
 charged.clear()
 charged.update(ready)
 low=[i for i,v in enumerate(hp) if 0<v<=.32]
 urgent=danger or finish or bool(low)
 burst=urgent or bool(ready)
 if master_plan and now-master_plan[2]<12:
  resolved=master_panel(im,hp,ready,now,master_plan)
  if resolved is not None:return resolved
  x,slot,_=master_plan[:3]
  charge_only=master_plan[3:]==('charge_only',)
  if master_plan[3:]==('atlas',):
   master_plan=pending=None
   icons=tactics.outfit_slots(im)
   if icons is None:return []
   if party_ai.lord_team()!=13 or x not in icons or not hp[slot]:return [('收起御主技能',716,185)]
   pending=(slot,now)
   return [('技能御主'+{544:'欧西里斯之尘',650:'梅杰德之眼'}[x],x,187)]
  golem=master_plan[3:]==('golem',)
  master_plan=None
  if golem:
   pending=None
   return golem_panel(im,x,party_ai.russia_finale())
  if x==596 and match(im[161:217,571:621],tactics.pic('frame434')[170:204,579:613])>.9:
   if not hp[slot] or slot in ready:
    # The preceding battery can finish animating while the menu opens.
    # Keep this charge for a later explicit request, not a generic attack buff.
    pending=None
    skill_times.pop(596,None)
    skill_times['association_charge']=now
    info('御主充能 目标%d已就绪或不在场，保留充能',slot+1)
    return [('收起御主技能',716,185)]
   pending=(slot,now)
   return [('技能御主充能',596,187)]
  if charge_only or (x==596 and slot==1 and lineup(im)):
   # Instant Enhancement on a different outfit cannot charge Waver.
   return [('收起御主技能',716,185)]
  if x==544 and Path('samples/association_heal.png').is_file():
   ref=tactics.pic('association_heal')[170:204,527:561]
   if match(im[161:217,519:569],ref)>.93:
    # The two green heal icons can be indistinguishable. Preserve the intended
    # recipient until the target screen or a return to battle resolves the cast.
    pending=(slot,now)
    skill_times['heal_prompt']=now
    return [('技能御主回复',544,187)]
  if match(im[161:217,x-25:x+25],master_icons[x])>.89:
   pending=(slot,now)
   return [('技能御主'+{544:'治疗',596:'瞬间强化',650:'闪避'}[x],x,187)]
  return [('收起御主技能',716,185)]
 if pending and pending[1]==skill_times.get('heal_prompt') and now-pending[1]>3:
  pending=None
 if party_ai.quest_key==NORDIC_SOLO:return nordic_solo_step(im,hp,ready,now)
 team=party_ai.lord_team()
 if team:return lord_step(im,team,hp,ready,danger,now)
 phase=party_ai.russia_finale()
 if phase in ('survive','golem'):
  step=golem_step(im,phase,hp,ready,danger,now)
  if step:return step
 if phase in ('golem','ivan') and ivan_window(im):
  info('雷帝 无敌或不足九千生命，保留输出技能和宝具')
  return []
 if (low and 544 not in skill_times and Path('samples/association_heal.png').is_file()
     and match(im[147:223,674:760],tactics.pic('frame235')[168:200,698:734])>.82):
  skill_times[544]=now
  master_plan=(544,min(low,key=hp.__getitem__),now)
  return [('展开御主技能',716,185)]
 if reserve_lord_enabled() and not wait_opening(im):
  relief=lord_reserve(im,hp,ready,danger,now)
  if relief:return relief
 objective=sin_focus(im) or captain_guard(im)
 if objective:return objective
 if party_ai.quest_key in SOLO_GUESTS:
  return solo_guest_step(im,hp,ready,now)
 if party_ai.quest_key==MASH_SURVIVAL:
  return mash_survival(im,hp,now)
 if party_ai.quest_key in PROLOGUE_PAIR:
  return prologue_step(im,hp,ready,danger,now)
 if not (urgent or ready) and all(hp) and king_last_point(im):return []
 if wait_opening(im):
  # Survival or opening immunity. Keep the heal above and Waver's
  # defense, without spending turns preparing a damage chain.
  if (hp[1] and 288 not in skill_times and lineup(im)
      and match(im[326:370,267:309],front[332:364,272:304])>.92):
   skill_times[288]=now
   return [('技能军师的忠言',288,349)]
  return []
 special=story_step(im,hp,ready,danger,now)
 if special:return special
 protect=False
 if party_ai.shuffled_guest() and not lineup(im):
  shifted=shuffled_step(im,hp,ready,danger)
  if shifted:return shifted
 if future_team():
  # Once the opening has ended the enemy cannot refresh this resistance.
  turn=4 if skill_times.get('future_turn',0)>=4 else future_turn(im)
  skill_times.update(future_stamp=now,future_turn=turn)
  protect=turn==1
  if turn in (2,3):
   cover=ibuki_team(im,hp,ready,urgent,guard_turn=turn)
   if cover:return cover
   info('盖提亚第%d回合 宝具耐性持续，保留输出技能与宝具',turn)
   return []
 if not protect:
  linked=farm_links(im,hp,ready,now,danger)
  if linked:return linked
 water=ibuki_team(im,hp,ready,urgent,protect=True) if protect else ibuki_team(im,hp,ready,urgent)
 if protect and water is None:raise TacticHandoff('盖提亚首回合无法核实水伊吹队')
 if water is not None:return water
 if lineup(im) or named_front(im,hp):
  if stage(im)==3 or danger:
   relief=replacement_skills(im,hp,ready,danger)
   if relief:return relief
  return combo(im,hp,ready,urgent,finish) or borrowed_step(im,hp,ready,danger)
 arts=arts_team(im,ready,urgent)
 if arts:return arts
 borrowed=borrowed_step(im,hp,ready,danger)
 if borrowed:return borrowed
 # Icon-only fallback must not overrule a recognized servant waiting for NP.
 controlled=set()
 relief=replacement_skills(im,hp,ready,danger,controlled)
 if relief:return relief
 protected=protected_guests(im,hp)
 for key,x,t in sorted(skills,key=lambda s:0 if s[0] in ('领导力','全体攻击提升','勇猛') else 1):
  slot=(x-20)//192
  # Before her rank-up Saber has Instinct in place of the NP charge.
  if hp[slot]<=0 or slot in protected or (slot in controlled and key!='产星'):continue
  if key in ('闪避','战续','防御提升','全体防御提升') and not urgent:continue
  if key in ('魔力放出','原初之卢恩','神杀者','俄里翁红魔放') and not (urgent or slot in ready):continue
  if key in ('产星','俄里翁战续','俄里翁集星') and not burst:continue
  crop=im[331:365,x-17:x+17]
  if key=='阿周那充能' and (identify_third(im)!='狂阿周那' or 2 in ready):continue
  if now-skill_times.get(x,-999)<35:continue
  if match(crop,t)>.96 and cv.absdiff(crop,t).mean()<10:
   skill_times[x]=now
   pending=(slot,now) if key=='原初之卢恩' else None
   info('战术 %s 低血%s 满充能%s 斩杀%s 宝具就绪%s',key,low,danger,finish,ready)
   return [('技能'+key,x,349)]
 attacker=ready[-1] if ready else next((i for i in (2,0,1) if hp[i]>0),0)
 for x,enabled,slot in [(650,danger,attacker),(544,bool(low),min(low,key=hp.__getitem__) if low else 0),(596,bool(ready) or finish,attacker)]:
  # A subtitle can temporarily hide the Ibuki lineup. Only its dedicated
  # NP plan may request Spiritron Transfer, even during that transition.
  if x==596 and ('association_charge' in skill_times or
                 party_ai.own and party_ai.borrowed_role=='ibuki_castoria'):continue
  if enabled and hp[slot]>0 and x not in skill_times and match(im[147:223,674:760],tactics.pic('frame235')[168:200,698:734])>.82:
   skill_times[x]=now
   master_plan=(x,slot,now)
   return [('展开御主技能',716,185)]
 return []

def attack_lit(im):
 return im[342:380,645:715].mean()>100

def attack_visible(im):
 region=im[330:390,630:730]
 if match(region,atk)>.84:return True
 # The same two alternate icons used when preparing a skill. Demand
 # the wave and at least one HP label before accepting either here.
 return bool(LOCAL_PROFILE and any(match(region,tactics.pic(name)[342:378,645:715])>.90
                                   for name in ('frame235','frame203'))
             and wave_pair(im)[0] and tactics.living(im))

def battle(im,attack_hint=None):
 if match(im[92:140,310:460],target_title)>.87:return []
 moves=choose(im,attack_hint)
 if moves:return moves
 pts=arrows(im)
 if len(pts)==3 and all(160<y<230 for x,y in pts):
  return [('教程指令卡',x,300) for x,y in pts]
 if attack_visible(im) and attack_lit(im):
  return [('攻击',680,360)]
 if len(pts)==1:
  x,y=pts[0]
  return [('教程指示',x,min(410,y+55))]
 return []
def tap(action):
 name,x,y=action[:3]
 if len(action) not in (3,6):return False
 if not (0<x<768 and 0<y<432) or not focus() or stop.is_set() or Path('STOP').exists():return False
 if game_touch is not None and not game_touch.permits_input():return False
 if corner_pending.is_set():
  # Keep a partial three-card selection intact during a short mouse pass.
  while corner_pending.is_set():
   if stop.wait(.03) or Path('STOP').exists():return False
  if not focus() or stop.is_set() or Path('STOP').exists():return False
 info('点击 %s (%s,%s) @768x432',name,x,y)
 if len(action)==6:
  u,v,ms=action[3:]
  if not (0<u<768 and 0<v<432 and 100<=ms<=1500):return False
  adb('shell','input','swipe',round(x*scale),round(y*scale),round(u*scale),round(v*scale),ms)
  return True
 if name=='翻页找输出':
  adb('shell','input','swipe',round(350*scale),round(361*scale),round(350*scale),round(125*scale),450)
  return True
 adb('shell','input','tap',round(x*scale),round(y*scale))
 return True
def decode_raw(raw):
 # MuMu's screencap uses RGBA8888. Other formats use the PNG path.
 if len(raw) not in (1920*1080*4+16,1920*1080*4+12):return None
 if tuple(np.frombuffer(raw,dtype='<u4',count=3))!=(1920,1080,1):return None
 rgba=np.frombuffer(raw,np.uint8,offset=len(raw)-1920*1080*4).reshape(1080,1920,4)
 return cv.cvtColor(rgba,cv.COLOR_RGBA2BGR)

raw_retry_at=0
scale=2.5
def capture():
 global raw_retry_at,scale
 if time.monotonic()>=raw_retry_at:
  try:
   raw=adb('exec-out','screencap')
   frame=decode_raw(raw)
   if frame is not None:
    if raw_retry_at:info('原始截图采集已恢复')
    raw_retry_at=0
    scale=2.5
    return cv.resize(frame,(1280,720),interpolation=cv.INTER_AREA)
   # Ordinary 16:9 devices of other resolutions stay on PNG. A short
   # transfer from a compatible device is eligible for a later probe.
   if len(raw)>=12:
    w,h,fmt=map(int,np.frombuffer(raw,dtype='<u4',count=3))
    if (w,h,fmt)!=(1920,1080,1) and 768<=w<=8192 and 432<=h<=4608:
     raw_retry_at=float('inf')
  except (OSError,subprocess.SubprocessError):
   pass
  if raw_retry_at!=float('inf'):raw_retry_at=time.monotonic()+90
  info('原始截图不可用，切换 PNG 采集%s','' if raw_retry_at==float('inf') else '，90 秒后重试')
 a=cv.imdecode(np.frombuffer(adb('exec-out','screencap','-p'),np.uint8),1)
 if a is None or a.shape[1]<768 or abs(a.shape[1]/a.shape[0]-16/9)>.002:raise ValueError('仅支持 16:9 横屏')
 scale=a.shape[1]/768
 return cv.resize(a,(1280,720),interpolation=cv.INTER_AREA)
prompt_ocr=None
def ocr_threads():
 # Leave room for the emulator and the user's foreground applications.
 override=os.environ.get('PILOT_OCR_THREADS','').strip()
 if re.fullmatch('[1-8]',override):return int(override)
 return min(8,max(2,(os.cpu_count() or 1)*2//5))

def read(a,region=None):
 # OCR always receives a slice of the 1280x720 frame. All decisions use
 # 768x432 coordinates, including those triggered by a cropped read.
 x,y,r,b=region or (0,0,1280,720)
 engine=prompt_ocr if region and prompt_ocr is not None else ocr
 rows=engine(a[y:b,x:r],use_cls=False)[0] or []
 return [(re.sub(r'\s','',s),round((x+np.mean(box,0)[0])*.6),round((y+np.mean(box,0)[1])*.6)) for box,s,c in rows if c>.66]

def requested_skill(label,age):
 return label.startswith('技能') and not label.startswith('技能指定') and 0<=age<12

def skill_controls(rows):
 return (any(s=='技能使用' and 315<x<452 and 88<y<126 for s,x,y in rows)
         and any(s=='决定' and 462<x<558 and 230<y<277 for s,x,y in rows)
         and any(s=='取消' and 208<x<298 and 230<y<277 for s,x,y in rows))

def skill_risk(rows):
 return SKILL_RISK.search(''.join(s for s,_,_ in rows)) or danger_reason(rows)

def skill_panel(a):
 # Inside the translucent frame, including the icon, description,
 # cooldown, headings and both buttons. Outside it the battle moves.
 if a.shape!=(720,1280,3) or a.dtype!=np.uint8:return None
 return a[154:472,150:1130]

def same_skill_panel(panel,other):
 # Measured maximum channel drift behind the panel was 39. One changed
 # text stroke is enough to require a fresh read. Never chain near matches.
 return (panel is not None and other is not None and panel.shape==other.shape and
         cv.norm(panel,other,cv.NORM_INF)<=40)

def read_skill(a,label='',cache=None):
 # Called only on a recent skill tap plus two matching visual anchors.
 # Do not discard a warning just because another OCR pass might miss it.
 start=time.monotonic()
 panel=skill_panel(a)
 remember=cache is not None and panel is not None and requested_skill(label,0)
 if remember and label in cache:
  reference,saved=cache[label]
  if same_skill_panel(reference,panel):
   info('技能识别 同一弹窗复核 %.0fms',(time.monotonic()-start)*1000)
   return list(saved)
 rows=read(a,(125,130,1160,480))
 source='局部'
 if not skill_risk(rows) and not (skill_controls(rows)
         and any('充能时间' in s and 482<x<649 and 133<y<172 for s,x,y in rows)):
  source='回退全屏'
  rows=read(a)
 if remember and source=='局部' and skill_controls(rows) and not skill_risk(rows):
  confirm=[('确认技能',510,254)]
  if (any(158<x<475 and 133<y<172 for s,x,y in rows)
      and any(165<y<230 and 185<x<640 for s,x,y in rows)
      and skill_dialog(confirm,rows,label,0)==confirm):
   cache.pop(label,None)
   if len(cache)>=24:cache.pop(next(iter(cache)))
   cache[label]=(panel.copy(),tuple(rows))
 info('技能识别 %s %.0fms',source,(time.monotonic()-start)*1000)
 return rows

def skill_changed(before,after):
 # The title and both buttons stay in place when a different skill opens.
 # Compare the icon, text and both controls, ignoring the animated battlefield.
 for x,y,r,b in ((104,141,178,215),(188,136,478,166),(332,96,431,122),
                 (216,239,293,269),(472,239,551,269)):
  if (cv.absdiff(before[y:b,x:r],after[y:b,x:r])>70).mean()>.04:return True
 return False

def np_obscured(im):
 # Skill voice subtitles are centered across the normally empty space
 # between the second percentage and third class icon. The edge of the
 # frame decoration alone has only a few bright pixels on three rows.
 patch=im[391:407,368:400].min(axis=2)
 # Snow between the two dark HUD borders can look like hundreds of
 # subtitle pixels. Reject only a uniformly bright, uninterrupted centre.
 core=patch[:,10:22]
 if core.min()>166 and np.ptp(core)<=24:return False
 strokes=patch>166
 return bool(28<=strokes.sum()<310 and strokes.any(0).sum()>=9
             and strokes.any(1).sum()>=8)

def np_changing(before,after):
 # On the first frame back from a skill the bars may still be filling.
 # Ignore minor shimmer, but re-evaluate readiness even near the threshold.
 for x in (94,286,478):
  a,b=before[408,x:x+82,2],after[408,x:x+82,2]
  if abs(int((a>120).sum())-int((b>120).sum()))>4:return True
  if (a[-5:].mean()>125)!=(b[-5:].mean()>125):return True
 return False

def wait_caption(label,age,im):
 # Voice lines can cover the actual bar well after the skill has resolved.
 # Bound the extra wait and never extend a confirmation or target's authority.
 return (im is not None and 0<=age<9 and (label=='确认技能' or label.startswith('技能指定'))
         and attack_lit(im) and np_obscured(im))

def waiting_for_skill(label,age,im=None):
 # While a transition is in flight, poll without sending speculative taps.
 if label=='确认技能' and party_ai.quest_key in story_guests.PHASES and 0<=age<12:return True
 if label=='确认技能' or label.startswith('技能指定'):return 0<=age<5 or wait_caption(label,age,im)
 return requested_skill(label,age) and age<2

def battle_loading(im):
 # A tutorial can begin downloading on top of a fully lit Attack button.
 # Its progress rule runs across both HP labels and makes them look empty.
 return bool((im[423:425,32:720].min(axis=2)>172).mean(axis=1).max()>.92
             and im[375:421,33:512].mean()<70)

def local_actions(im,waiting,age,attack_hint=None,last_action=''):
 global master_plan
 for _ in range(10):
  acts,modal=plan_actions(im,waiting,age,attack_hint,last_action)
  if not acts or acts[0][0]!='展开御主技能' or not master_plan or master_plan[3:]==('golem',):
   return acts,modal
  if 'master_strip' not in skill_times:
   cd=None
   if 'ocr' in globals():
    hits=ocr.text_rec([cv.resize(im[y:y+16,l:r],((r-l)*4,64))
                       for y,l,r in ((206,679,756),(207,679,756),(222,681,741),(223,681,741))])[0]
    readings={mystic.cooldowns(a) for (a,c),(b,d) in zip(hits[::2],hits[1::2])
              if a==b and min(c,d)>.85 and mystic.cooldowns(a)}
    if len(readings)==1:cd=readings.pop()
   skill_times['master_strip']=cd
   if cd:info('御主剩余回合 %s',cd)
  if mystic.needs_panel(master_plan[0],skill_times['master_strip'],skill_times.get('master_available')):
   return acts,modal
  master_plan=None
 return [],False

def plan_actions(im,waiting,age,attack_hint=None,last_action=''):
 if battle_loading(im):return [],True
 if 'swap_phase' in skill_times:
  if time.monotonic()-skill_times['swap_time']>18:raise TacticHandoff('礼装换人画面与本机关卡方案不符')
  plan=mystic.script(party_ai.quest_key)
  if not plan:raise TacticHandoff('未找到换人方案')
  return mystic.swap_step(im,read(cv.resize(im,(1280,720))),plan[3],skill_times['swap_phase']),True
 if lesson_layout(im):return [],False
 # The Attack button remains visible underneath a skill dialog even when
 # its decision button is unreadable. Suppress all other recognizers then.
 if card_notice(im) and match(im[:80,620:],speed)>.76:return [],True
 modal=(match(im[85:129,315:455],skill_confirm)>.88 or
        match(im[92:140,310:460],target_title)>.87)
 # An animation can retain the Attack outline while both portraits and
 # the support badge are hidden. Do not start an icon-only fallback then.
 if waiting and not modal and (age<2 or not attack_lit(im) or np_obscured(im)):return [],False
 try:acts=buffs(im)
 except TacticHandoff:
  if waiting:return [],False
  raise
 # During the fade back from a skill, a missing support badge makes the
 # full team look like a lone attacker. Do not spend S3 on that reading.
 # The caller restores tentative cooldowns while waiting for another frame.
 if (waiting and not modal and party_ai.own and party_ai.borrowed_role=='ibuki_castoria'
     and not ibuki_front and acts and acts[0][0]=='技能水伊吹自充'):return [],False
 if modal or acts:return acts,modal
 if waiting and last_action=='确认技能' and party_ai.quest_key in story_guests.PHASES and age<12:
  # An NPC battery can finish before the HUD, name and badge return.
  # Re-evaluate buffs on fresh frames before the master panel or Attack.
  return [],False
 # A lingering subtitle can cover the names or charge gauges. Re-read a
 # fresh frame before giving up on an assisted NP. Only captions extend the wait.
 if (waiting and party_ai.own and party_ai.borrowed_role=='ibuki_castoria'
     and (not ibuki_front or 0 not in charged)):return [],False
 # A targeted battery can resolve after the Attack button reappears.
 if waiting and last_action=='技能指定第3位' and 2 not in charged:return [],False
 if waiting and not attack_visible(im):return [],False
 if not modal:
  extra=adaptive_master(im)
  if extra:return extra,False
 return battle(im,attack_hint),False

def revoke_prompt(plan):
 # A fresh prompt after a rejected tap cannot inherit the old target.
 global pending,master_plan
 pending=master_plan=None
 if plan is not None:plan.pending=None
 return ''
def navigation_limit(history,label):
 if label in ('开始任务','开始战斗','剧情跳过','战斗结算','攻击','下一步'):
  history.clear()
 if label in ('关闭空任务面板','退出未识别关卡面板','退出自由关卡','返回终端重新定位主线','进入主线章节','主线地图','主线任务','重试关卡','超时安全返回','切换玛修队','切换大公队','切换群攻队','切换水伊吹队','切换领主金时队','切换双领主队','重试','重新连接','再试一次'):
  history.append(label)
 if label in ('取消遗留目标','取消未发起技能','取消技能目标不明确'):
  history.append(label)
  if history.count(label)>2:return True
 return len(history)>12 or history.count('返回终端重新定位主线')>2 or history.count('退出自由关卡')>2

def formation_notice(rows):
 if any(s=='无法变更支援从者的配置' and abs(x-384)<20 and abs(y-48)<12 for s,x,y in rows):
  if any(re.search('圣晶|购买|付费|支付|是否|超过',s) for s,_,_ in rows):return []
  cost=[re.fullmatch(r'(\d{1,3})/(\d{1,3})',s) for s,x,y in rows if 550<x<632 and 405<y<430 and '/' in s]
  if len(cost)!=1 or not cost[0] or not 0<int(cost[0][1])<=int(cost[0][2]):return []
  if (all(any(t==s and abs(u-x)<16 and abs(v-y)<10 for t,u,v in rows)
          for s,x,y in [('编成限制',384,21),('队伍编制',695,22),('出击成员固定',200,213),
                        ('出击成员固定',321,213),('决定',700,402),('取消',85,408)])
      and sum(s=='出击成员固定' for s,_,_ in rows)==2):
   return [('确认双固定支援编队',700,402)]
  return []
 if any('自动编成执行确认' in s for s,_,_ in rows):
  if any(re.search('圣晶|购买|付费|消耗|支付|决定|取消',s) for s,_,_ in rows):return []
  required=[('自动编成执行确认',384,50),('不进行自动编成',212,362),('详细设定',384,362),('自动编成',557,362)]
  if party_ai.quest_key not in INDIA_LOCKED:
   required.extend([('该关卡为不使用通常编队设置',384,92),('的特殊关卡。',360,112),('是否进行自动编队？',380,190)])
  if not all(sum(t==s and abs(u-x)<18 and abs(v-y)<12 for t,u,v in rows)==1 for s,x,y in required):return []
  return [('印度限定自动编成' if party_ai.quest_key in INDIA_LOCKED else '特殊关卡自动编成',556,362)]
 if any(s=='编制限制' and 280<x<490 and 36<y<82 for s,x,y in rows):
  close=[(x,y) for s,x,y in rows if s=='关闭' and 346<x<422 and 342<y<378]
  if (party_ai.quest_key=='3000505-3' and len(close)==1
      and any(s.rstrip('。.')=='请将玛修设置为首发队员' and 320<x<440 and 200<y<230 for s,x,y in rows)
      and not any(re.search('确定|取消|是否|圣晶|支付|购买|决定',s) for s,_,_ in rows)):
   return [('关闭玛修首发说明',*close[0])]
  return []
 if party_ai.quest_key in INDIA_LOCKED:
  def at(s,x,y):
   return any(t==s and abs(u-x)<23 and abs(v-y)<14 for t,u,v in rows)
  if (at('编成条件',384,59) or at('自动编成执行确认',384,50) or at('编成限制',384,24)) and any(re.search('圣晶|购买|付费|消耗AP',s) for s,_,_ in rows):return []
  if (at('取消队伍编制',384,44) and at('取消',267,382) and at('决定',502,382)
      and any('是否取消当前编制' in s and '恢复成变更前的状态' in s for s,_,_ in rows)):
   return [('继续印度队伍编制',267,382)]
  if at('编成条件',384,59):
   if all(at(*r) for r in [('要进行本关卡',384,192),('需要设置3骑从者',384,216),('作为首发队员',384,239),('关闭',384,360)]):
    return [('关闭印度编成条件',384,360)]
   return []
  if at('编成限制',384,24) and at('只可选择玛修',384,48) and at('决定',701,402) and at('取消',83,407) and at('盾兵',44,126) and all(at('出击成员固定',x,213) for x in (200,320,450)):
   return [('印度限定队确认',700,402)]
 if party_ai.quest_key in SIN_DUO and any(s in ('编成条件','编成限制') and 280<x<490 and 36<y<82 for s,x,y in rows):
  body=''.join(s for s,x,y in sorted(rows,key=lambda r:r[2]) if 355<x<415 and 90<y<280)
  close=[(x,y) for s,x,y in rows if s=='关闭' and 346<x<422 and 342<y<378]
  if (len(close)==1 and body.rstrip('。.') in ('请将玛修设置为首发队员','要进行本关卡请从持有从者中选择1骑并从支援从者中选择1骑进行编队')
      and not any(re.search('确定|取消|是否|圣晶|支付|购买|决定',s) for s,_,_ in rows)):
   return [('关闭双人战说明',*close[0])]
  return []
 guest=any(s in ('助战编制条件','助战编成条件') and 280<x<490 and 36<y<82 for s,x,y in rows)
 title=guest or any(s.startswith(('编成限制','无法满足编成条件','先发成员不足')) and 280<x<490 and 36<y<82 for s,x,y in rows)
 if not title:return None
 body=''.join(s for s,x,y in rows if 95<x<675 and 90<y<205)
 close=[(x,y) for s,x,y in rows if s=='关闭' and 346<x<422 and 342<y<378]
 dynamic_mash=(party_ai._auto_encounter().startswith(('30006','30007','30008','30009','30010'))
               and any(s=='队伍确认' and x>580 and y<50 for s,x,y in rows)
               and any(s=='返回' and x<110 and y<50 for s,x,y in rows)
               and any(s=='编成限制' and 280<x<490 and 36<y<82 for s,x,y in rows)
               and bool(party_ai._portraits(11)))
 if (not guest and (party_ai.mash_required() or dynamic_mash)
     and party_ai._can_switch() and len(close)==1
     and re.fullmatch('请将玛修设置为首发队员[。.]?',body)
     and not any(re.search('确定|取消|是否|圣晶|支付|购买|决定|确认$|消耗(?!值)',s) and y>40 for s,x,y in rows)):
  return [('关闭玛修首发说明',*close[0])]
 if guest:
  if (re.fullmatch('请将支援从者设置为首发队员[。.]?',body) and len(close)==1
      and not any(re.search('确定|取消|是否|圣晶|支付|购买|决定|确认$|消耗(?!值)',s) and y>40 for s,x,y in rows)):
   return [('关闭助战首发说明',*close[0])]
  return []
 if ('不可作为候补队员出击' in body and len(close)==1
     and not any(re.search('确定|取消|圣晶石|支付|购买|决定',s) for s,x,y in rows)):
  return [('关闭候补限制',*close[0])]
 return []

def story_skip_prompt(rows):
 # Only this complete story prompt may override a conflicting modal.
 positions={'跳过':(715,24),'是否跳过该段剧情？':(380,191),'否':(272,336),'是':(497,336),
            '自动':(735,380),'记录':(734,344)}
 seen=set()
 for s,x,y in rows:
  if s not in positions:
   if (x<105 and 350<y<418 and not re.search('圣晶|购买|使用|支付|恢复|确定|确认|消耗|决定|取消',s)):continue
   return False
  if s in seen or abs(x-positions[s][0])>=22 or abs(y-positions[s][1])>=15:return False
  seen.add(s)
 return {'跳过','是否跳过该段剧情？','否','是'}<=seen and bool(seen & {'自动','记录'})

def olga_detail(rows):
 # Never infer from the shared NP title, artwork or identical skill icons.
 if any(re.search('取消|是否|决定|购买|支付|圣晶石|助战选择',s) for s,_,_ in rows):return None
 if not any('奥尔加玛丽' in party_ai.norm(s) for s,_,_ in rows):return None
 back=[(x,y) for s,x,y in rows if s in ('关闭','返回') and 20<x<110 and 8<y<49]
 if len(back)!=1:return None
 hits=[]
 for form,skills in tactics.OLGA_SKILLS.items():
  for title in skills.values():
   if any(re.fullmatch(party_ai.norm(title)+r'(?:ex|[a-e])?(?:(?:等级|lv)[0-9]{1,2})?',party_ai.norm(s))
          for s,x,y in rows if 45<y<420):hits.append(form)
 if len(hits)>=2 and len(set(hits))==1:return hits[0],back[0]
 tabs=[(x,y) for s,x,y in rows if s in ('技能','持有技能') and 50<y<408]
 if not hits and len(tabs)==1:return 'tab',tabs[0]
 return None


def olga_row(rows,y):
 if not 112<y<340 or not any('助战选择' in s and x>570 and v<50 for s,x,v in rows):return False
 if any(re.search('取消|是否|决定|购买|支付|圣晶石|关闭',s) for s,_,_ in rows):return False
 if sum(x<135 and abs(v-y)<5 and '/' in unicodedata.normalize('NFKC',s) for s,x,v in rows)!=1:return False
 return party_ai.norm(party_ai._detail(rows,y)).startswith('从者u奥尔加玛丽宝具既已过去的人理之终')


def inspect_olga(before,rows,y):
 if not olga_row(rows,y):return None
 if not tap(('查看所长助战详情',78,y+30)):return None
 for i in range(2):
  if stop.wait(1.2) or not focus() or Path('STOP').exists():return None
  frame=capture()
  result=olga_detail(read(frame))
  if not result:return None
  form,(x,v)=result
  if form=='tab' and i:return None
  if stale(small(frame),small(capture()),x,v):return None
  if not tap(('查看持有技能' if form=='tab' else '返回助战列表',x,v)):return None
  if form!='tab':break
 if stop.wait(1.2) or not focus() or Path('STOP').exists():return None
 frame=capture()
 return form if same_olga_row(before,frame,y) else None


def same_olga_row(before,frame,y):
 if not olga_row(read(frame),y):return False
 # Recheck the same visible player, portrait, CE and levels after closing details.
 for current in (small(frame),small(capture())):
  if support_levels.changed(before,current,y):return None
  for left,right,top,bottom in ((32,119,y+8,y+88),(142,430,y-6,y+22),(490,572,y+65,y+86)):
   diff=cv.absdiff(before[top:bottom,left:right],current[top:bottom,left:right])
   if diff.mean()>7 or (diff.max(axis=2)>50).sum()>85:return None
 return True


def select_olga(before,rows,y):
 # Keep the original rating as tie-breaker. Do not override CE-based farming.
 candidates=[y]
 if party_ai.olga_team():
  for s,x,v in rows:
   if x>=135 or v in candidates or not olga_row(rows,v):continue
   m=re.search(r'(\d{2,3})/',unicodedata.normalize('NFKC',s))
   if m and 90<=int(m[1])<=120 and party_ai._identify(party_ai._detail(rows,v))==('aoe','unBeastOlgaMarie'):
    candidates.append(v)
 for v in candidates:
  if v!=y and not same_olga_row(before,capture(),v):return None
  form=inspect_olga(before,rows,v)
  if not form:return None
  if form=='attack':return v,form
 if len(candidates)>1 and not same_olga_row(before,capture(),y):return None
 return y,'support'


def confirmed_olga_form(label,rows):
 # Called only after a successful confirmation tap, never by speculative OCR or cache checks.
 for x in (426,478,532):
  titles=[skills[x] for skills in tactics.OLGA_SKILLS.values()]
  if label not in [borrowed_skills.PREFIX+t for t in (*titles,'/'.join(titles))]:continue
  for form,skills in tactics.OLGA_SKILLS.items():
   if skills[x] in label and borrowed_skills.matches(borrowed_skills.PREFIX+skills[x],rows):
    return form
 return None


def skill_dialog(acts,rows,last_action,elapsed):
 # On a restart the actor and target are lost. Dismissing a portrait chooser
 # returns to the previous skill dialog, which must also be cancelled.
 if not acts or acts[0][0]!='确认技能':return acts
 if not skill_controls(rows) or skill_risk(rows):return []
 if requested_skill(last_action,elapsed):
  titles={'技能水伊吹群攻强化':'盛夏的女神','技能水伊吹自充':'沙滩启示录','技能水伊吹蓝红强化':'夏日啦啦队队长'}
  titles.update({'技能'+s:s for s in ('予天以星','予地以花','予人以爱')})
  titles.update({'技能达芬奇宝威':'睿智','技能达芬奇自充':'星之开拓者','技能术达芬奇持续充能':'黄金律',
                 '技能玛修补充':'白垩','技能玛修防护':'雪花'})
  expected=titles.get(last_action)
  label=borrowed_skills.PREFIX+'龙之炉心/魔力放出' if last_action=='技能龙之炉心' else last_action
  if last_action in ('技能孔明支援金时','技能孔明支援输出','技能孔明单充'):label=borrowed_skills.PREFIX+'鉴识眼/时钟塔的奇宝'
  if last_action=='技能孔明宝威':label=borrowed_skills.PREFIX+'时钟塔的奇宝'
  aliases={'技能弑神':'弑神','技能闪耀之路':'闪耀之路','技能原初之卢恩':'原初之卢恩',
           '技能换位军师的指挥':'军师的指挥','技能换位军师的忠言':'军师的忠言',
           '技能双输出军师的指挥':'军师的指挥','技能双输出军师的忠言':'军师的忠言',
           '技能军师的指挥':'军师的指挥','技能军师的忠言':'军师的忠言',
           '技能孔明补齐辅助宝具':'军师的忠言',
           '技能术呆蓝放':'选定之剑/圣剑锻造','技能术呆群充':'希望的魅力','技能术呆单充':'湖之加护/阿瓦隆妖精'}
  aliases.update({'技能御主'+name:name for name,_ in tactics.GOLEM.values()})
  aliases.update({'技能'+name:name for name in ('Finis Dracon','Rex Miroir','Ynys Gutrin')})
  aliases.update({'技能御主梅杰德之眼':'梅杰德之眼','技能御主欧西里斯之尘':'欧西里斯之尘',
                  '技能领主单充':'鉴识眼/时钟塔的奇宝'})
  if last_action.startswith('技能御主') and last_action[4:] in mystic.TITLES:
   aliases[last_action]=last_action[4:]
  if last_action in aliases:label=borrowed_skills.PREFIX+aliases[last_action]
  rune=last_action in ('技能原初之卢恩补充',borrowed_skills.PREFIX+'原初之卢恩补充')
  if rune:label=borrowed_skills.PREFIX+'原初之卢恩'
  mismatch=label.startswith(borrowed_skills.PREFIX) and not borrowed_skills.matches(label,rows)
  if rune and not any('np增加' in borrowed_skills.norm(s) and 165<y<231 for s,x,y in rows):mismatch=True
  if mismatch or (expected and not any(expected in s and 135<=y<=170 for s,x,y in rows)):
   return [('取消未发起技能',x,y) for s,x,y in rows if s=='取消' and 208<x<298 and 230<y<277][:1]
  return [('确认技能',510,254)]
 if last_action=='确认技能' and elapsed<4:return []
 return [('取消未发起技能',x,y) for s,x,y in rows if s=='取消' and 208<x<298 and 230<y<277][:1]

def recheck_formation(fresh,after):
 if party_ai.quest_key in FIXED_FORMATIONS:
  from logic import launch_formation
  return launch_formation(read(fresh),after)
 return party_ai.formation(after)

def stale(before,after,x,y):
 def patch(a):
  return cv.resize(a[max(0,y-28):y+29,max(0,x-58):x+59],(24,12))
 return cv.absdiff(patch(before),patch(after)).mean()>28 or cv.absdiff(cv.resize(before,(48,27)),cv.resize(after,(48,27))).mean()>30

def ticket_changed(before,after):
 # The amount can change without moving the confirmation button.
 for y,b,x,r in ((60,161,188,579),(172,217,227,558),(226,256,462,564),
                 (273,303,462,564),(341,377,413,562)):
  diff=cv.absdiff(before[y:b,x:r],after[y:b,x:r])
  if diff.mean()>3 or (diff.max(axis=2)>48).sum()>30:return True
 return False

def skill_snapshot(plan):
 return (master_plan,pending,target_sent_at,skill_times.copy(),third,ibuki_front,deepcopy(plan))

def restore_skills(snapshot):
 global pending,master_plan,target_sent_at,third,ibuki_front
 master_plan,pending,target_sent_at,times,third,ibuki_front,plan=snapshot
 skill_times.clear()
 skill_times.update(times)
 return plan

def danger_reason(rows):
 text='|'.join(t for t,_,_ in rows)
 # A loading tip can quote the exact revival and quartz prompts. Require
 # both anchors and an unobstructed text layout. This is a no-input state,
 # never an exemption that permits another action behind the loading page.
 if (any(t=='小贴士' and 340<x<430 and 95<y<140 for t,x,y in rows)
     and any(re.fullmatch(r'加载中[.。…]*',t) and 525<x<640 and 390<y<432 for t,x,y in rows)
     and all((t=='小贴士' and 340<x<430 and 95<y<140)
             or (t.startswith('加载中') and 525<x<640 and 390<y<432)
             or (140<x<630 and 160<y<292) for t,x,y in rows)
     and not re.search(r'是否|购买|支付|确认|取消|放弃|决定|退出|重试|确定|^续关$|[|]续关(?:[|]|$)',text)):
  return '等待加载小贴士'
 if not enemy_wipe_dialogue(rows) and re.search('全灭|战败|战斗失败|挑战未成功|是否[^|]*续关|是否[^|]*继续战斗|挑战失败|放弃续关|复活所有从者|使用令咒复活|^续关$|[|]续关[|]',text):
  return '战败'
 if '清除缓存' in text and '区服选择' in text and ('ios' not in text.lower() or '安卓' in text):
  return '核对iOS区服'
 chapter=re.sub(r'\s+','',unicodedata.normalize('NFKC',''.join(t for t,_,_ in rows)))
 if re.search(r'非灵长类?生存圈|死想显现界域|黄金树海纪行|LostbeltNo[.]?7|第[七7]异闻带',chapter,re.I):
  return '发现第六异闻带之后的章节，停止并核实'
 if re.search('充值|确认购买|支付密码|付费购买|删除账号|替换存档|使用圣杯|灵基变还确认|确认召唤',text):
  return '受保护操作'
 if re.search('圣[晶品]|聖晶|晶石',text) and re.search('使用|支付|消耗.*[个颗枚]|购买|复活|是否|兑换',text):
  return '圣晶石保护'
 return ''

def main():
 global ocr,prompt_ocr,third,master_plan,pending,ibuki_front,game_touch
 lock=open('grind.lock','a+b')
 msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
 Path('grind.pid').write_text(str(os.getpid()),encoding='ascii')
 Path('samples').mkdir(exist_ok=True)
 hold=1 if (settings.LOCAL/'hold-corner').is_file() else 0
 if (settings.LOCAL/'game-takeover').is_file():
  from manual_control import GameTouch,switched_away
  hold=None
  game_touch=GameTouch(request_stop)
  info('手动接管模式 FGO 画面触碰或切出游戏即停，关闭鼠标角落急停，STOP 文件立即生效')
 else:
  info('左上角急停等待 %d 秒，STOP 文件立即生效',hold)
 threading.Thread(target=watch,args=(hold,),daemon=True).start()
 batch=sys.argv[1:]==['--routine']
 if batch:
  from routine_run import Batch,new_session
 session=new_session() if batch else Session()
 session.begin()
 cfg=settings.load()
 import overflow
 overflow_at=None
 farm=Batch(cfg,session,info) if batch else Farm(cfg)
 claims=None
 if cfg['story_claims'] and not farm.enabled:
  from routine_run import StoryClaims
  from probe import SERIAL
  claims=StoryClaims(settings.LOCAL,SERIAL,info)
 party_ai.preferences=cfg
 party_ai.fixed_party=settings.fixed_party(cfg)
 watch_support=None
 party_ai.preferred_masters={}
 if not farm.enabled and not party_ai.fixed_party and cfg.get('support')=='auto' and not cfg.get('enemy'):
  from support_book import Book,Missing
  try:
   book=Book(settings.LOCAL)
   party_ai.preferred_masters=book.preferences()
   if party_ai.preferred_masters:
    watch_support=Missing(book)
    info('载入常用助战 %d 位，沿用上次核实结果',len(party_ai.preferred_masters))
  except (ValueError,OSError,TypeError):
   info('助战选择记录不可用，沿用常规选人')
 plan=None
 if batch and farm.options['launch']:
  from recovery import launch
  launched=launch(stop,info)
  if not launched['ok']:
   session.finish('' if stop.is_set() else launched['message'],stop_note=stop_note)
   farm.finished(session.reason,stop_note)
   return
  farm.launched(launched['message'])
 try:reconnect()
 except ValueError as exc:
  session.finish(str(exc))
  if batch:farm.finished(session.reason)
  return
 except (OSError,subprocess.SubprocessError):info('等待 ADB 连接')
 fruit.permitted={settings.APPLES[k] for k in cfg['apples']}
 if not LOCAL_PROFILE:
  import portable_vision as vision
  from portable_skills import SkillPlan
  plan=SkillPlan()
  custom=vision.load_templates(settings.LOCAL/'vision')
 info('识别配置 %s 模式 %s','本机标定' if LOCAL_PROFILE else '通用',cfg['mode'])
 state=session.state
 party_ai.scene_key=party_ai.restored_scene(state)
 party_ai.retry_stage=party_ai.retry_key(state)
 party_ai.retry_support=state.get('support','') if party_ai.retry_stage else ''
 if retry:=party_ai.retry_stage:
  party_ai.quest_key=retry
  party_ai.waves=party_ai.encounter(party_ai.quest_key).get('waves',0)
  party_ai.mode,party_ai.enemy=state['mode'],state['enemy']
  party_ai.borrowed_role=party_ai.borrowed_name=party_ai.borrowed_class=''
  party_ai.borrowed_levels=()
  party_ai.own=False
 elif state['activity'] in ('选关','编队','战斗','出战','剧情'):
  party_ai.mode,party_ai.enemy=state['mode'],state['enemy']
  party_ai.borrowed_role,party_ai.own=state['role'],state['own']
  party_ai.borrowed_name=state.get('support','')
  party_ai.borrowed_class=state.get('support_class','')
  party_ai.borrowed_levels=tuple(state.get('support_levels') or ())
  party_ai.borrowed_form=state.get('support_form','') if party_ai.borrowed_class=='unBeastOlgaMarie' else ''
  restored=party_ai.encounter(state['key'])
  party_ai.quest_key=state['key'] if restored else ''
  party_ai.waves=restored.get('waves',0)
 info('启动 PID=%d',os.getpid())
 workers=ocr_threads()
 info('OCR 每次推理线程数 %d',workers)
 ocr=RapidOCR(intra_op_num_threads=workers,inter_op_num_threads=1)
 if LOCAL_PROFILE:
  # The full-screen detector otherwise enlarges the crop to 736px high.
  prompt_ocr=RapidOCR(intra_op_num_threads=workers,inter_op_num_threads=1,
                      det_limit_side_len=352,det_limit_type='min')
 last=None
 since=report=0
 previous=[]
 hand_attempts=[]
 repeats=0
 navigation=[]
 nav=Navigation()
 credits=EndingCredits()
 errors=0
 unfocused=None
 last_sent=since=time.monotonic()
 last_action=''
 apples=fruit.AppleGate()
 exit_reason=''
 preview=0
 recovered=False
 from recovery import ResumeIOS,can_resume_ios
 resume=ResumeIOS((not farm.enabled or (batch and farm.options['launch'])) and can_resume_ios())
 if batch and farm.options['launch'] and launched.get('started') and resume.enabled:
  resume.phase='title'
 a=None
 next_hand=None
 skill_cache={}
 while not stop.wait(.6):
  # One hand only. A lost focus, dialog or failed capture discards it.
  attack_hint,next_hand=next_hand,None
  try:
   if farm.reason():
    exit_reason=farm.reason()
    break
   session.pulse()
   if not focus():
    skill_cache.clear()
    if game_touch is not None:
     game_touch.close()
     if switched_away():
      request_stop('已切出 FGO')
      break
    if unfocused is None:unfocused=time.monotonic()
    if not recovered and time.monotonic()-unfocused>20:
     from recovery import recover_app
     if recover_app(stop,info):
      recovered=True
      nav=Navigation()
      if resume.enabled:
       resume.phase='title'
       last_sent=since=time.monotonic()
       continue
      exit_reason='游戏重启，核对iOS区服及原账号'
      break
    if time.monotonic()-unfocused>90:
     exit_reason='FGO不在前台，停止输入'
     break
    info('等待国服FGO前台')
    stop.wait(1 if game_touch is not None else 10)
    continue
   if game_touch is not None and not game_touch.arm():
    exit_reason='无法监测模拟器手动触碰，停止输入'
    break
   a=capture()
   unfocused=None
   im=small(a)
   now=time.monotonic()
   if now-preview>=4:
    cv.imwrite('preview.tmp.jpg',im,[cv.IMWRITE_JPEG_QUALITY,86])
    try:os.replace('preview.tmp.jpg','preview.jpg')
    except PermissionError:pass
    preview=now
   thumb=cv.resize(im,(48,27))
   if last is None or cv.absdiff(last,thumb).mean()>9:
    last=thumb
    since=now
   before_skills=skill_snapshot(plan)
   collecting=bool(claims and claims.active)
   exclusive=(batch and farm.exclusive) or collecting
   native=LOCAL_PROFILE and not resume.phase and not exclusive
   if native and not farm.enabled and last_action=='攻击' and hand_pending(im,now-last_sent,charged):
    if (same_reserve_turn(im,attack_hint) and hand_visible(im) and not card_notice(im)):
     next_hand=attack_hint
    continue
   waiting=native and waiting_for_skill(last_action,now-last_sent,im) and not farm.awaiting_start
   acts,modal=local_actions(im,waiting,now-last_sent,attack_hint,last_action) if native else ([],False)
   if waiting and not acts:
    plan=restore_skills(before_skills)
    continue
   if not acts and pending and len(pending)==3 and now-pending[2]<1:
    continue
   rows=[]
   checked_panel=None
   if (native and acts and acts[0][0]=='确认技能' and not farm.awaiting_start
       and requested_skill(last_action,now-last_sent)):
    rows=read_skill(a,last_action,skill_cache)
    checked_panel=skill_panel(a)
   elif not acts or acts[0][0].startswith(('技能御主','教程','确认技能','礼装选择','礼装确认')) or farm.awaiting_start:
    rows=read(a)
   safety_rows=farm.reward.safety_rows(rows) if batch and exclusive and farm.reward else rows
   reason=danger_reason(safety_rows)
   if not reason and overflow.full(rows):
    if overflow_at==state['settlements']:
     exit_reason='本轮已变还，仍满仓，请手动核对'
     break
    overflow_at=state['settlements']
    exit_reason=overflow.handle(cfg,settings.LOCAL,capture,small,read,tap,stop,info)
    if exit_reason:break
    nav=Navigation()
    last_action=''
    previous=[]
    since=last_sent=time.monotonic()
    continue
   if reason=='等待加载小贴士':
    plan=restore_skills(before_skills)
    if now-since>90:
     exit_reason='加载小贴士超时，请检查连接'
     break
    if now-report>15:
     info('等待加载小贴士，未发送操作')
     report=now
    stop.wait(.7)
    continue
   if batch and exclusive and resume.enabled and not resume.phase and any(
       '请点击游戏界面' in s or '区服选择' in s for s,x,y in rows):
    resume.phase='title'
   if batch and resume.phase=='entering' and any(
       re.search('登录奖励|累计登录|连续登录',s) for s,x,y in rows):
    resume.phase=''
   recovery_moves,warning=resume.decide(rows,state['activity'],story_key='' if farm.enabled else state['key'])
   if recovery_moves is not None:
    if reason=='核对iOS区服':reason=''
    reason=reason or warning
    acts=recovery_moves
   if collecting and recovery_moves is None and not reason:
    acts,reason=claims.decide(rows,im,now)
   if batch and exclusive and recovery_moves is None:
    acts,warning=farm.propose(rows,im,now)
    free_check=(farm.reward and farm.reward.kind=='friend' and farm.reward.phase=='friend_open'
                and not acts and not warning and farm.reward.owner)
    if ((free_check or (farm.decision and farm.decision.free_friend)) and reason=='受保护操作'
        and not re.search('圣[晶品]|聖晶|晶石|支付|购买|兑换|充值|付费|删除|替换|使用圣杯|灵基变还确认',''.join(s for s,_,_ in rows))):
     reason=''
    reason=reason or warning
    if acts and acts[0][0]=='指定关卡':
     party_ai.mode,party_ai.enemy=cfg['target'],cfg['enemy']
     party_ai.quest_key=party_ai.scene_key=party_ai.borrowed_role=party_ai.borrowed_name=party_ai.borrowed_class=''
     party_ai.own=False
     party_ai.tries=party_ai.waves=0
   if (batch and farm.options.get('stockpile') and farm.task and
       re.search('行动力不足|AP不足|行动力不够|消耗道具回复行动力|消耗果实回复行动力',''.join(s for s,_,_ in rows))):
    acts=[]
    reason='囤资源：体力不足，未补充体力，剩余任务待核对'
    farm.record(reason)
   if reason=='圣晶石保护' and not exclusive and not acts and recovery_moves is None:
    apples_only=fruit.apple_list(rows)
    if apples_only:
     acts,modal,reason=apples_only,True,''
   support_snapshot=party_ai.support_state() if any('助战选择' in s for s,_,_ in rows) else None
   roll=(not reason and not exclusive and recovery_moves is None and not acts
         and credits.observe(state,rows,im,now))
   idle=now-since>125 or now-last_sent>165
   if not reason and idle and not credits.moving(now):reason='画面无进展'
   if roll and not reason:
    # Do not refresh last_sent. An ending cannot extend the authority of
    # an old skill, confirmation or navigation action.
    if now-report>30:
     info('终局片尾播放中，等待字幕结束')
     report=now
    stop.wait(1.5)
    continue
   if (native and not exclusive and not reason and recovery_moves is None
       and state['activity'] in ('出战','剧情') and story_skip_prompt(rows)):
    acts=[('确认跳过',x,y) for s,x,y in rows if s=='是']
    modal=True
   if not exclusive and not acts and not reason and recovery_moves is None and not loading_page(rows):
    notice=formation_notice(rows)
    if notice is not None:
     modal=True
     acts=notice
     if not acts:reason='编成条件需要核对先发成员'
    page=battle_lesson(rows,im) if not modal else None
    if page is not None:
     acts,modal=page,True
    elif any(t=='无法使用宝具' for t,_,_ in rows):
     modal=True
     acts=close_np_notice(im,rows)
     if not acts:reason='宝具不可用提示需要核对'
   if not exclusive and not acts and not modal and not reason and recovery_moves is None and not loading_page(rows):
    block_dialog=False
    if not LOCAL_PROFILE:
     battle_rows=portable_battle_rows(im,rows)
     block_dialog=any(re.search('使用技能|技能使用|确认技能|发动技能|请选择对象|请选择目标|支付',s) for s,x,y in rows)
     if not block_dialog and wait_caption(last_action,now-last_sent,im) and vision.screen(battle_rows,im)=='battle':
      continue
     acts=plan.decide(battle_rows,im,now)
     if not acts and not block_dialog:
      if len(custom)<12 and vision.capture_templates(rows,im,settings.LOCAL/'vision'):
       custom=vision.load_templates(settings.LOCAL/'vision')
      acts=vision.decide(battle_rows,im,templates=custom,own=party_ai.own,quest=party_ai.quest_key,
                         role='' if party_ai.fixed_party else party_ai.borrowed_role)
    if farm.enabled and not acts and not block_dialog:
     acts=farm.choose(rows)
     if acts and acts[0][0]=='指定关卡':
      party_ai.mode=cfg['target']
      party_ai.enemy=cfg['enemy']
      party_ai.quest_key=party_ai.scene_key=''
      party_ai.own=False
      party_ai.tries=0
    if not acts and not block_dialog:
     acts=decide(rows,im,now-since)
     if not LOCAL_PROFILE and acts and acts[0][0] in ('攻击','指令卡','自动战斗'):acts=[]
   if (watch_support and support_snapshot is not None and not reason and not collecting
       and not exclusive and recovery_moves is None and not state.get('final')):
    missing=watch_support.observe(party_ai,rows,acts)
    if missing:
     from support_job import recheck
     try:
      recheck(sys.modules[__name__],watch_support.book,missing,party_ai.quest_key)
     except Exception as exc:
      if not stop.is_set():exit_reason='未完成助战复核，已停止，避免重复操作'
      info('助战复核中断 %s',type(exc).__name__)
      break
     party_ai.preferred_masters=watch_support.book.preferences()
     party_ai.tries=0
     nav=Navigation()
     last_action=''
     last_sent=since=time.monotonic()
     continue
   if LOCAL_PROFILE:acts=skill_dialog(acts,rows,last_action,time.monotonic()-last_sent)
   if farm.enabled and not reason:
    proposed=acts
    acts,reason=farm.observe(rows,acts,now,im)
    if proposed and not acts:
     plan=restore_skills(before_skills)
     if support_snapshot is not None:party_ai.restore_support(support_snapshot)
   if acts and not (batch and recovery_moves is not None) and not farm.allow(acts[0][0]):acts=[]
   scene=getattr(party_ai,'scene_key','') or party_ai.quest_key
   if (claims and not collecting and not reason and acts and acts[0][0]=='主线地图'
       and not state.get('final') and claims.begin(rows,state['settlements'])):
    collecting=True
    nav=Navigation()
    acts,reason=claims.decide(rows,im,now)
   if not farm.enabled and not collecting and not reason and recovery_moves is None:
    proposed=acts
    acts,reason=nav.observe(rows,acts,now,im,scene)
    if proposed and not acts:
     plan=restore_skills(before_skills)
     if support_snapshot is not None:party_ai.restore_support(support_snapshot)
     if proposed[0][0].startswith('补体力'):fruit.pending=None
   if acts and acts[0][0] in ('开始任务','开始战斗'):
    reason=reason or settings.team_guard(cfg)
   if acts and not reason:
    reason=session.check(acts[0][0],scene,farming=farm.enabled)
   if acts and not apples.allows(acts[0][0],rows,now):reason='苹果选择与确认不一致'
   if reason:
    exit_reason=reason
    break
   check_bars=waiting and not modal
   if acts and (rows or check_bars):
    _,x,y=acts[0][:3]
    fresh=capture()
    after=small(fresh)
    label=acts[0][0]
    expired=label=='确认技能' and not requested_skill(last_action,time.monotonic()-last_sent)
    if (expired or stale(im,after,x,y) or (check_bars and (np_obscured(after) or np_changing(im,after))) or
        label=='确认魔力棱镜兑换呼符' and ticket_changed(im,after) or
        label=='免费友情十连' and cv.absdiff(im[330:378,315:475],after[330:378,315:475]).reshape(6,8,20,8,3).mean(axis=(1,3,4)).max()>32 or
        label in LESSON_LABELS and not same_lesson(im,after,x,y) or
        label=='关闭无法使用宝具' and not card_notice(after) or
        checked_panel is not None and not same_skill_panel(checked_panel,skill_panel(fresh)) or
        label=='高等级助战' and party_ai.bonus_goal()!='power' and not party_ai.ce_matches(after,y-30,party_ai.bonus_reference()) or
        label in ('高等级助战','剧情助战') and support_levels.changed(im,after,y-30) or
        label in ('开始任务','开始战斗') and recheck_formation(fresh,after)!=acts or
        label in ('确认技能','取消未发起技能') and skill_changed(im,after)):
     plan=restore_skills(before_skills)
     if label=='确认技能':last_action=revoke_prompt(plan)
     if support_snapshot is not None:party_ai.restore_support(support_snapshot)
     if acts[0][0].startswith('补体力'):fruit.pending=None
     info('画面变化或动作过期，放弃旧点击 %s',acts[0])
     continue
   if acts==previous and acts:repeats+=1
   else:repeats=0
   previous=acts
   if batch and acts and len(acts[0])==6:repeats=0
   if repeats>=2 and acts[0][0] in LESSON_LABELS:
    exit_reason='战斗教程未关闭，请检查说明页'
    break
   if repeats>=3 and acts[0][0] not in ('攻击','普通指令卡','指令卡','战斗结算','翻页找输出','剧情跳过'):
    exit_reason='同一动作无响应 '+str(acts[0])
    break
   if acts and (repeats<3 or (acts[0][0] in ('战斗结算','翻页找输出','剧情跳过') and repeats<6)):
    inspected_form=''
    if acts[0][0]=='高等级助战' and party_ai.borrowed_class=='unBeastOlgaMarie':
     chosen=select_olga(im,rows,acts[0][2]-30)
     if not chosen:
      if support_snapshot is not None:party_ai.restore_support(support_snapshot)
      exit_reason='借用前未能核实所长形态或助战行已变化，未选择'
      break
     y,form=chosen
     acts=[('高等级助战',335,y+30)]
     inspected_form=form
     info('借用前核对所长形态 %s','辅助' if form=='support' else '攻击')
    if not card_attempts(hand_attempts,acts):
     exit_reason='同一手牌重复选择，请检查宝具封印或行动限制'
     break
    if acts[0][0]=='开始任务' and Path('REVIEW_PARTY').exists():
     exit_reason='检查队伍'
     break
    if navigation_limit(navigation,acts[0][0]):
     exit_reason='导航循环 '+str(navigation)
     break
    if acts[0][0] in ('开始任务','开始战斗','战斗结算','主线地图'):
     if not LOCAL_PROFILE:plan=SkillPlan()
     skill_times.clear()
     charged.clear()
     third=''
     ibuki_front=False
     pending=master_plan=None
    cv.imwrite('samples/last_action.png',a)
    if len(acts)==3:cv.imwrite('samples/hand_%02d.png'%(int(time.monotonic())%30),im)
    if acts[0][0] in ('开始任务','战斗结算','战败撤退','主线地图','主线任务','高等级助战','剧情跳过','确认跳过'):
     cv.imencode('.png',a)[1].tofile('samples/'+acts[0][0]+'.png')
    if LOCAL_PROFILE and acts[0][0] in ('普通指令卡','群攻宝具','单体宝具') and match(im[12:53,640:720],slow_icon)>.94:
     tap(('战斗加速',680,32))
     stop.wait(.5)
    if collecting:
     exit_reason=claims.prepare()
     if exit_reason:break
    if batch:
     exit_reason=farm.prepare(acts[0])
     if exit_reason:break
    for action in acts:
     if not tap(action):
      if action is acts[0]:plan=restore_skills(before_skills)
      if support_snapshot is not None:party_ai.restore_support(support_snapshot)
      break
     last_sent=time.monotonic()
     if action[0] in ('高等级助战','剧情助战'):party_ai.borrowed_form=inspected_form
     if action[0]=='确认技能' and last_action.startswith(borrowed_skills.PREFIX):
      skill_times['borrowed_np']=last_sent
      if party_ai.olga_team() and (form:=confirmed_olga_form(last_action,rows)):
       skill_times['olga_form']=form
       info('所长形态已核验 %s','辅助' if form=='support' else '攻击')
     if action[2] in (113,300):skill_times.pop('borrowed_np',None)
     if action[0]=='确认技能' and last_action=='技能御主Order Change' and skill_times.get('master_script')=='swap':
      skill_times.update(swap_phase=0,swap_time=last_sent)
     if action[0] in ('礼装选择先发','礼装选择后备'):
      skill_times['swap_phase']+=1
      skill_times['swap_time']=last_sent
     if action[0]=='礼装确认交换':
      skill_times.pop('swap_phase',None)
      charged.clear()
      third=''
      ibuki_front=False
      pending=master_plan=None
     last_action=action[0]
     if last_action=='攻击':
      skill_times.pop('master_strip',None)
      skill_times.pop('master_available',None)
     if last_action=='退出失效助战':
      party_ai.borrowed_name=party_ai.borrowed_class=party_ai.borrowed_role=''
      party_ai.own=False
     if last_action in ('指定关卡','高等级助战','剧情助战','退出失效助战'):
      party_ai.borrowed_levels=()
      if (last_action=='剧情助战' and party_ai.napoleon_required()
          and party_ai.borrowed_name=='拿破仑' and party_ai.nordic_archer(rows)==action[2]-30):
       party_ai.borrowed_levels=(10,10,8)
       info('限定剧情拿破仑 按关卡配置估算自充，施放后复读实际NP')
      if last_action=='高等级助战' and action[2]<404:
       party_ai.borrowed_levels=support_levels.read_levels(a,rows,action[2]-30,ocr.text_rec)
       info('所选助战技能等级 %s（0 为未知）',party_ai.borrowed_levels)
     if last_action=='取消未发起技能':revoke_prompt(plan)
     resume.sent(last_action)
     if last_action=='关闭玛修首发说明':
      party_ai.mash_required_for=party_ai._auto_encounter()
     elif last_action in ('主线任务','进入主线章节','战斗结算'):
      party_ai.mash_required_for=''
     apples.sent(action[0],last_sent)
     if LOCAL_PROFILE and (action[0]=='攻击' or action[0].startswith('技能')):
      w,total=wave_pair(im)
      if w:state['wave']=f'{w}/{total}'
      if native and not farm.enabled and last_action=='攻击':note_evade(im,last_sent)
      if native and not farm.enabled and last_action=='攻击' and w and w==total:
       next_hand=reinforcement_hint(im,party_ai.quest_key,last_sent)
     if batch and last_action=='下一步':session.sent(last_action,party_ai)
     farm.sent(action[0],last_sent)
     if farm.enabled:
      if farm.job:state['farm']=farm.job
     elif collecting:claims.sent(last_action,last_sent)
     else:nav.sent(action,last_sent,im,scene)
     if not (batch and last_action=='下一步'):session.sent(action[0],party_ai)
     if stop.wait(.48):break
    if native and not farm.enabled and acts[0][0]=='攻击':
     stop.wait(.2)
    elif not (native and waiting_for_skill(acts[0][0],0)):
     stop.wait(.7 if acts[0][0].startswith('技能') else 1.1)
    report=0
   else:
    if now-report>15:
     report=now
     cv.imwrite('current.png',im)
     info('等待 %.0fs %s',now-since,str(rows)[:900])
    stop.wait(2)
   errors=0
  except TacticHandoff as exc:
   exit_reason=str(exc)
   break
  except Exception:
   skill_cache.clear()
   if game_touch is not None:game_touch.close()
   errors+=1
   log.exception('异常 暂停重试')
   if batch or (claims and claims.active):
    exit_reason='日常执行异常，保留记录并停止，避免重复操作'
    break
   if errors>=5:
    exit_reason='连续异常，请查看 grind.log'
    break
   try:
    from recovery import recover
    if recover(stop,info,resume.enabled and not recovered):
     nav=Navigation()
     if resume.enabled and not recovered and not stop.is_set():
      recovered=True
      resume.phase='title'
      last_sent=since=time.monotonic()
      continue
     exit_reason='模拟器重启，核对iOS区服及原账号'
     break
    reconnect()
   except Exception:log.exception('ADB重连失败')
   stop.wait(8)
 if game_touch is not None:game_touch.close()
 session.finish(exit_reason,stop_note=stop_note)
 if batch:farm.finished(exit_reason,stop_note)
 if exit_reason=='战败' and not batch and not farm.enabled and session.state.get('activity')=='战败':
  try:
   from roster import Roster
   advice=Roster(settings.LOCAL).suggest(cfg,session.state)['reason']
   info('战败攻略 %s',advice)
   session.event('战败攻略',note=advice)
  except (ValueError,KeyError,OSError,TypeError,ImportError):
   log.exception('无法生成战败攻略，保留战败交接')
 if exit_reason and exit_reason!='指定刷本次数已完成':
  if a is not None and not unfocused and '重启' not in exit_reason:cv.imwrite(str(session.folder/'handoff.png'),a)
  info('请接手 %s %s',session.reason,state['key'])
  (session.folder/'HANDOFF').write_text(session.run+' '+session.reason+' '+state['key'],encoding='utf8')
 info('已退出')
from logic import EndingCredits,Navigation,decide,enemy_wipe_dialogue,loading_page,lesson_layout,battle_lesson,same_lesson,LESSON_LABELS
if __name__=='__main__':main()





















