from itertools import permutations,combinations
import cv2 as cv
import numpy as np
from functools import lru_cache
from pathlib import Path
import re
import unicodedata

SAMPLES=Path(__file__).resolve().parent/'samples'

XS=(77,231,384,537,691)

def enemy_count(text):
 # The NP animation sometimes covers the last character of the enemy counter.
 # The captain encounter starts with a hundred enemies on the roster.
 label=unicodedata.normalize('NFKC',text).replace(' ','')
 m=re.fullmatch(r'还剩(100|[1-9]\d?)(?:名|久)?',label)
 return int(m[1]) if m else None

def pending_reinforcements(text):
 return (enemy_count(text) or 0)>3

# These story phases can end once the enemy has fired. Draining it
# repeatedly can prolong the fight, even when the enemy gauge is full.
# https://fgo.wiki/w/巴比伦尼亚#第9节 and #第11节
WAIT_ENEMY_NP = frozenset(('1000709-2', '1000709-3', '1000711-2'))


def healthy_hp_bar(a,slot):
 # A permanent max-HP cost needs positive evidence of a healthy blue bar.
 if slot not in (0,1,2) or a.shape[:2]!=(432,768):return False
 x=(94,286,478)[slot]
 b,g,r=cv.split(a[386:389,x:x+51].astype(np.int16))
 blue=((b>110)&(b>r+60)&(b>g+12)).sum(axis=0)>=2
 return bool(blue[:3].all() and blue.sum()>=49)

def rescue_single(a,own,role):
 # Both views show the same blue HP bar. The hand dims it, and moves
 # the support tag from the portrait to the NP above the third slot.
 if own or role!='single' or a.shape[:2]!=(432,768):return False
 b,g,r=cv.split(a[386:389,478:557].astype(np.int16))
 blue=((b>110)&(b>r+60)&(b>g+12)).sum(axis=0)>=2
 if not blue[:3].any() or blue.sum()>33 or blue[36:].any():return False
 if (a[387,517:554].max(axis=1)<85).mean()<.85:return False
 for tag in (a[233:250,500:559],a[65:79,534:585]):
  b,g,r=cv.split(tag.astype(np.int16))
  red=(r>145)&(r>g+40)&(r>b+40)
  if ((b>175)&(g>175)&(r>175)).mean()>.46 and .10<red.mean()<.40:
   if all(part.sum()>10 for part in np.array_split(red,3,axis=1)):return True
 return False


def early_np(slots,wave,own,role,supports=(),danger=False,waver=(),*,rescue=False):
 # Zero-based frontline slots. With Vlad first, Castoria is third.
 if own and role=='ibuki_castoria':
  return ibuki_nps(slots,wave,danger)
 available=set(slots)-set(supports)
 if rescue and not own and role=='single' and 2 in available:
  control=[i for i in waver if danger and i in slots and i!=2][:1]
  return control+[2]
 if danger:
  # Stop a charged enemy before saving damage for a later wave.
  # Only spend a control NP if its title is positively identified.
  control=[i for i in waver if i in slots][:1]
  if own:order=(1,0)
  elif role=='single':order=(0,2,1)
  else:order=(2,0,1) if wave==1 else (0,2,1)
  return control+[i for i in order if i in available and i not in control][:1]
 if own:return [1] if 1 in available else []
 if role=='single':available.discard(2)
 order=(2,0,1) if wave==1 else (0,2,1)
 return [i for i in order if i in available][:1]

def ibuki_nps(slots,wave,danger):
 # Waver debuffs the enemy, Castoria supplies protection and attack,
 # and Ibuki receives overcharge. Keep support NPs for the last wave.
 order=(1,2,0) if danger or wave==3 else (0,)
 return [i for i in order if i in slots]

def defense_charge(available,pct):
 # Castoria must survive Goetia's opening NP. Waver's upgraded first
 # skill also increases overcharge, for two extra hits of protection.
 if pct>=100:return None
 for step in ((235,'孔明单充',2),(426,'术呆群充',None),(478,'术呆单充',2),
              (341,'军师的指挥',None),(288,'军师的忠言',None)):
  if step[0] in available:return step
 return None

def shield_charge(available,pct,caster_charge,threats):
 # Compare only plans which can finish Castoria NOW. One charged enemy
 # usually needs one hit of protection. Against several, prefer Waver's
 # upgraded overcharge on Castoria. Re-plan after every confirmed skill.
 if not threats or not 0<=pct<100:return None
 options=[(30,235,'孔明单充',2),(10,341,'军师的指挥',None),
          (caster_charge[0],426,'术呆群充',None),(10,288,'军师的忠言',None),
          (caster_charge[1],478,'术呆单充',2),(20,596,'御主充能',2)]
 choices=[p for p in options if p[1] in available]
 best=None
 for n in range(1,len(choices)+1):
  for group in combinations(choices,n):
   excess=pct+sum(p[0] for p in group)-100
   if excess<0:continue
   ids={p[1] for p in group}
   rank=((235 in ids)!=(threats>=2),596 in ids,478 in ids,excess,n)
   if best is None or rank<best[0]:best=(rank,group[0][1:])
 return best and best[1]

def future_nps(turn,cards,played):
 if turn==1:
  if 523 in played:return []
  protect=[p for p in cards if p[1]==523]
  return protect if protect and len(played)<3 else None
 return [] if turn in (2,3) else cards

def support_charge(choices,missing):
 # At most five verified skills. Compare all affordable subsets, then
 # issue just one cast. The next frame can invalidate the rest of a plan.
 best=None
 for count in range(1,len(choices)+1):
  for group in combinations(choices,count):
   excess=sum(p[0] for p in group)-missing
   if excess<0:continue
   rank=(excess,any(p[1]==235 for p in group),count)
   if best is None or rank<best[0]:
    best=(rank,group)
 if best:return max(best[1],key=lambda p:p[0])[1:]
 return None

def arts_opening(wave,available,pct,caster_charge):
 # A verified three-wave route. At 60 NP, use 20+10+10 to start
 # the NP gain buff before hitting the first group and retain Ibuki S3.
 if caster_charge!=(30,20) or 45 in available or not {150,235,426}<=available:return None
 if wave==1 and 60<=pct<70 and {341,288,478}<=available:
  return 478,'术呆单充',0
 # A 50-59 refund can use 20+30 rather than spending 40+30.
 # Only try the Association uniform if the two 10s have already gone.
 if wave==2 and 50<=pct<60 and 596 in available and not {288,341,478}&available:
  return 596,'御主充能',0
 return None

def ibuki_step(slot,available,np_percent,*,team=False,final=False,danger=False,
               caster_charge=(30,20),np_boost=False,support_np=(),reinforcements=False):
 # Only one action at a time. Re-evaluate the real gauge and cooldowns
 # before each subsequent action. Reserve the targeted damage buff for last.
 a,b,c=((45,97,150),(235,288,341),(426,478,532))[slot]
 if a in available:return a,'水伊吹群攻强化',None
 small=[(10,341,'军师的指挥',None),(10,288,'军师的忠言',None),
        (caster_charge[1],478,'术呆单充',0),(caster_charge[0],426,'术呆群充',None)]
 missing=100-np_percent
 if team and slot==0 and reinforcements and not final:
  # Spend the three-turn damage buffs on the first full group. With 60
  # starting NP, Waver's 10 + 30 can keep Ibuki's battery for the next NP.
  if 341 in available:return 341,'军师的指挥',None
  if 235 in available:
   if missing>0:return 235,'孔明单充',0
   if np_boost:return 235,'孔明宝威',0
  if 426 in available:return 426,'术呆群充',None
 # The two party attack buffs and Waver's first skill also charge Ibuki.
 # Count only available buttons. Recompute from the HUD after every cast,
 # so a failed or weaker group charge can still fall back to her battery.
 assisted=team and slot==0 and final and np_boost
 topups=((341,10),(426,caster_charge[0]),(235,30))
 covered=assisted and missing<=sum(n for x,n in topups if x in available)
 if c in available and missing>0 and not covered:
  # A verified small top-up can save S3 for an additional wave.
  if team and slot==0 and not (final or danger) and missing<=30:
   top_up=support_charge([p for p in small if p[1] in available],missing)
   if top_up:return top_up
  return c,'水伊吹自充',None
 if b in available:return b,'水伊吹蓝红强化',slot
 if not team or slot!=0:return None
 if 532 in available:return 532,'术呆蓝放',0
 if final or danger:
  if 341 in available:return 341,'军师的指挥',None
  if 426 in available:return 426,'术呆群充',None
  # At a tough boss the other two gauges matter even if Ibuki is full.
  # Tactician's Advice charges the whole field, including Waver himself.
  if final and np_percent==100 and len(support_np)==2:
   group=10 if 288 in available else 0
   if group and any(90<=n<100 for n in support_np):
    return 288,'孔明补齐辅助宝具',None
   if 478 in available:
    # Keep Waver's targeted NP damage boost on Ibuki. Lake's Protection
    # can instead finish a support gauge, including Castoria's own.
    for target in ((2,1) if danger else (1,2)):
     need=100-support_np[target-1]
     if 0<need<=caster_charge[1]+group:
      if need>caster_charge[1]:return 288,'孔明补齐辅助宝具',None
      return 478,'术呆单充',target
  if assisted and 235 in available and 0<missing<=30:return 235,'孔明单充',0
  if final and np_boost and 235 in available and np_percent>=100:
   return 235,'孔明宝威',0
 if np_percent>=100:return None
 # Select an efficient battery, including underlevelled supports whose
 # actual charge may fall short. The next frame decides if more is needed.
 pool=small+[(30,235,'孔明单充',0)]
 choices=[p for p in pool if p[1] in available]
 if choices:
  if not (final or danger):
   step=support_charge(choices,missing)
   if step:return step
  return min(choices,key=lambda p:(p[0]<missing,abs(p[0]-missing)))[1:]
 return None

def bride_skills(np_percent,last,danger=False):
 # Reserve a targeted battery when a full gauge can be spent this turn.
 if not (last or danger):return ()
 steps=[(478,'予地以花'),(532,'予人以爱')]
 if np_percent<100:steps.append((426,'予天以星'))
 return tuple(steps)

def rider_skills(actor,last,charged,ally_ready,urgent=False):
 # Untargeted skills only. Ozymandias improves Imperial Privilege's
 # success rate with Protection of the Sun God on the same turn.
 if actor=='ozy':
  if not (last or urgent):return ()
  return ((3,'太阳神的加护'),(2,'皇帝特权'),(1,'热砂的神王'))
 if actor=='taigong':
  return tuple((slot,label) for slot,label,enabled in (
      (3,'思想键纹',not charged and (last or not ally_ready)),
      (1,'原始兵法',charged or ally_ready or urgent),
      (2,'封神执行',last and (charged or urgent))) if enabled)
 return ()

def sim(a,b):
 return cv.minMaxLoc(cv.matchTemplate(a,b,cv.TM_CCOEFF_NORMED))[1]
@lru_cache(None)
def pic(f):
 image=cv.imdecode(np.fromfile(SAMPLES/(f+'.png'),dtype=np.uint8),cv.IMREAD_COLOR)
 if image is None:raise ValueError('Invalid template '+f)
 return cv.resize(image,(768,432),interpolation=cv.INTER_AREA)
def gray(a):
 return cv.cvtColor(a,cv.COLOR_BGR2GRAY)
def glyph(a):
 # Suppress the moving background behind the outlined digits.
 g=gray(a).astype(np.float32)
 return g-cv.GaussianBlur(g,(7,7),1.5)

# Position-specific samples account for the fractional scaling of each column.
# A dash is blank, X is 100%.
crit_examples={
 'frame153':'--1--','frame163':'1--1-','frame168':'-41-1','frame173':'47---',
 'frame189':'2-X57','frame240':'4--X6','frame246':'43X7-','frame252':'11655',
 'frame261':'113-2','frame269':'2--42','frame270':'5-1-3','frame302':'2-428',
 'frame422':'2-321','redcrit':'6-1X-','arjuna_np':'-3-34','arts_crit':'XXXXX',
 'vlad_np':'--99-','herc_chain':'-41-1','dual_np':'--81-','scathach':'----1',
 'orion_critical':'3-8-9'}
def crit_templates():
 for f,labels in crit_examples.items():
  if not (SAMPLES/(f+'.png')).is_file():continue
  y=230 if f=='frame246' else 226
  for x,c in zip(XS,labels):
   if c=='-':continue
   n=100 if c=='X' else int(c)*10
   w=45 if n==100 else 30
   yield n,glyph(pic(f)[y-11:y+12,x-w:x+11])[2:-2,2:-2]
@lru_cache(1)
def _rates():
 return tuple(crit_templates())
def rate(a,x):
 g=glyph(a[207:246,x-49:x+24])
 # A two-digit "10" must never match the first two digits of "100".
 s,n=max(((sim(g[:,0 if n==100 else 15:59],t),n) for n,t in _rates()),default=(0.,0))
 return n if s>.66 else 0

# The red NP seal floats several pixels with the NP card. A single red
# diagonal (or a solid red Buster background) must not count as a cross.
def _seal_masks():
 yy,xx=np.mgrid[-10:11,-10:11]
 return tuple(mask.astype(np.float32)/np.float32(mask.sum()) for mask in (
     abs(yy-xx)<=1,abs(yy+xx)<=1,
     (abs(abs(yy)-abs(xx))>3)&(abs(xx)<9)&(abs(yy)<9)))

_SEAL_MASKS=_seal_masks()

def sealed_np(a,x):
 if x not in (246,385,523):return False
 b,g,r=cv.split(a[107:143,x-55:x-28].astype(np.int16))
 red=(r>148)&(g<110)&(r-b>92)&(r-g>78)
 if red.sum()<80:return False
 band=a[114:138,x-23:x+58]
 letters=(np.ptp(band,axis=2)<85)&(band.min(axis=2)>140)
 if letters.sum()<200 or letters.any(axis=0).sum()<43:return False
 def cross(pixels):
  mask=pixels.astype(np.float32)
  left,right,fill=(cv.matchTemplate(mask,k,cv.TM_CCORR) for k in _SEAL_MASKS)
  return np.minimum(left,right),fill
 both,fill=cross(red)
 if ((both>.6)&(both-fill>.47)).any():return True
 # A passing gold glint can wash the red cross orange. Require both
 # original diagonals and a stronger complete cross at the same offset.
 if both.max()<=.28:return False
 warm,background=cross((r>148)&(r-b>92)&(r-g>78))
 return bool(((both>.28)&(warm>.72)&(warm-background>.49)).any())

def unable(a,x,y,rows=()):
 # A yellow broken card beside a dark neutral text band. Check both
 # regions so a gold NP title or a bright warning alone cannot hide a card.
 if any(abs(x-u)<44 and abs(y-v)<15 and re.search('无法行动|不能行动|宝具封印',s)
        for s,u,v in rows):return True
 if y==124 and sealed_np(a,x):return True
 b,g,r=cv.split(a[y-13:y+14,x-60:x-29].astype(np.int16))
 yellow=(r>148)&(g>133)&(b<135)&(r-b>65)&(g-b>60)&(abs(r-g)<66)
 if not 100<=yellow.sum()<=350 or ((r<92)&(g<92)&(b<92)).sum()<225:return False
 band=a[y-9:y+10,x-22:x+53]
 neutral=np.ptp(band,axis=2)<48
 text=(band.min(axis=2)>134)&neutral
 return bool(neutral.sum()>1100 and text.sum()>225 and text.any(axis=0).sum()>43
             and (band.max(axis=2)<90).sum()>100)


def hand_labels(a,read):
 # Sleep has a purple icon rather than a broken yellow card. Read only
 # plausible label bands, including already numbered actions.
 if not callable(read):return []
 crops=[]
 points=[]
 for y,xs in ((124,(246,385,523)),(303,XS)):
  for x in xs:
   c=a[y-13:y+14,x-25:x+59]
   if (c.min(2)>135).sum()<190 or (c.max(2)<95).sum()<390:continue
   if (np.ptp(c,axis=2)<50).sum()<720:continue
   crops.append(cv.resize(c,(252,81)))
   points.append((x,y))
 if not crops:return []
 labels=read(crops)[0]
 if len(labels)!=len(points):return []
 return [(s,x,y) for (s,conf),(x,y) in zip(labels,points)
         if conf>=.90 and s in ('无法行动','不能行动','宝具封印','行动一','行动二')]


def locked_cards(a,rows=()):
 return {x for y,xs in ((124,(246,385,523)),(303,XS)) for x in xs if unable(a,x,y,rows)}


def played_cards(a,rows=()):
 # Require the bright 行动 lettering and one/two strokes inside the dark
 # round badge. Ignore isolated numbers and non-card text elsewhere.
 positions={}
 for y,xs in ((127,(246,385,523)),(306,XS)):
  for x in xs:
   for s,u,v in rows:
    if abs(u-x)<32 and abs(v-y)<13 and s in ('行动一','行动二'):
     positions[x]=1 if s=='行动一' else 2
   zoom=cv.resize(a[y-24:y+24,x-64:x+64],(64,24),interpolation=cv.INTER_AREA)
   for crop in (a[y-11:y+12,x-30:x+26],zoom[1:24,2:58]):
    b,g,r=cv.split(crop)
    white=(r>=219)&(g>=189)&(b>=155)
    if not 245<=white[2:22,:38].sum()<=355 or (r[6:17,42:]<180).sum()<95:continue
    top,mid,bottom=[white[i:i+6,42:].sum(axis=1).max() for i in (2,8,15)]
    if mid>=12 and max(top,bottom)<=2:positions[x]=1
    if min(top,bottom)>=12 and mid<=2:positions[x]=2
 return positions


def restricted_hand(nps,values,owners,crits,colors,roles,blocked,played):
 # A normal card from a stunned servant can fill an otherwise empty
 # action but cannot attack. A disabled NP must never be tapped.
 need=max(0,3-max(len(played),max(played.values(),default=0) if played else 0))
 nps=[p for p in nps if p[1] not in blocked and p[1] not in played][:need]
 free=[x for x in XS if x not in played and x not in blocked]
 left=need-len(nps)
 if left==3 and len(free)>=3:
  return nps,select(values,owners,crits,colors,free,roles=roles,bonuses=False)
 best=sorted(sorted(free,key=values.get,reverse=True)[:left],key=values.get)
 spare=[x for x in XS if x in blocked and x not in played]
 return nps,(best+spare)[:left]


def faces(a):
 ids=list(XS)
 for i,j in combinations(range(5),2):
  x,y=XS[i],XS[j]
  if sim(a[235:321,y-45:y+44],a[262:292,x-26:x+23])>.81:
   ids[j]=ids[i]
 return dict(zip(XS,ids))
def card_roles(im,owners,role='',rows=(),*,local=False):
 # Badge and NP portraits follow the actual cards, even after a KO.
 if local and role=='prologue_pair' and len(set(owners.values()))==2:
  # Both guests have support badges. Check the light fringe and dark
  # hair on every card of both portrait groups, outside the badge.
  tone={x:np.median(im[257:293,x-29:x+4,2]) for x in XS}
  light={owners[x] for x in XS if tone[x]>199}
  dark={owners[x] for x in XS if tone[x]<120}
  if (len(light)==len(dark)==1 and light!=dark and
      all(v<120 or v>199 for v in tone.values())):
   return {x:'helper' if owners[x] in light else 'attacker' for x in XS}
 helpers=set()
 borrowed=set()
 for s,u,v in rows:
  if '助战' in s and 239<=v<=265:
   borrowed.update(owners[x] for x in XS if x+5<=u<=x+66)
  if ('石兵八阵' in s or '环抱着你的希望之星' in s) and 124<v<187:
   for pos in (246,385,523):
    if abs(u-pos)<53:helpers.update(owners[x] for x in np_cards(im,pos,owners))
 if local:
  if (SAMPLES/'waver_combo.png').is_file():
   face=pic('waver_combo')[262:292,51:100]
   helpers.update(owners[x] for x in XS if sim(im[237:306,x-45:x+44],face)>.88)
  if (SAMPLES/'frame240.png').is_file():
   badge=pic('frame240')[245:260,89:137]
   borrowed.update(owners[x] for x in XS if sim(im[237:266,x+4:x+70],badge)>.73)
 if len(borrowed)!=1:borrowed.clear()
 if role in ('castoria','ibuki_castoria','support'):helpers.update(borrowed)
 attackers=borrowed-helpers if role in ('single','aoe','crit') else set()
 return {x:'helper' if o in helpers else 'attacker' if o in attackers else ''
         for x,o in owners.items()}

def weighted(values,roles):
 # Heuristic attack and buff estimates. Unknown servants keep neutral weights.
 return {x:v*{'attacker':1.18,'helper':.73}.get(roles.get(x),1) for x,v in values.items()}

def dual_np_values(im,values,owners,roles):
 # Caller has verified Ibuki, Waver and an attacking guest. No guess if
 # the three portraits overlap or the only known group is the guest's.
 baseline=weighted(values,roles)
 groups=set(owners.values())
 if len(groups)!=2 or 'attacker' in roles.values():return baseline
 helpers={owners[x] for x in XS if roles[x]=='helper'}
 if not helpers:
  # Public build without portrait templates. The blue hair and Waver's
  # dark fringe + orange coat must agree within both complete groups.
  light=set()
  for x in XS:
   h,s,v=cv.split(cv.cvtColor(im[249:303,x-31:x+31],cv.COLOR_BGR2HSV))
   dark=((h>=69)&(h<=114)&(s<130)&(v<100)).mean()
   gold=((h>9)&(h<27)&(s>100)&(v>150)).mean()
   blue=((h>83)&(h<122)&(s>90)&(v>130)).mean()
   if dark>.34 and gold>.09:helpers.add(owners[x])
   elif blue>.18 and dark<.06 and gold<.05:light.add(owners[x])
   else:return baseline
  if len(light)!=1 or light&helpers:return baseline
 if len(helpers)!=1:return baseline
 # Prefer a verified second damage dealer over a close support hit.
 # A 100% Arts crit from Waver (2*.73) can still beat an unstarred Arts.
 return {x:v*(.73 if owners[x] in helpers else 1.35) for x,v in values.items()}

def card_color(a, x):
    # The colored cross/circle on each card survives differences in portraits.
    h, s, v = cv.split(cv.cvtColor(a[314:370, x-47:x+48], cv.COLOR_BGR2HSV))
    visible = (s > 160) & (v > 117)
    masks = [(h < 8) | (h > 170), (h >= 92) & (h <= 125), (h >= 34) & (h <= 83)]
    scores = [int((visible & m).sum()) for m in masks]
    best = max(scores)
    return 'RBG'[scores.index(best)] if best > 620 else ''

def first_card_power(seq,values,crits,colors):
 # Values already include class affinity, role and the displayed crit rate.
 # Apply first-card damage outside the position factor, then replace the
 # original crit multiplier instead of adding it a second time.
 mighty=len({colors[x] for x in seq})==3
 buster=mighty or colors[seq[0]]=='R'
 quick=mighty or colors[seq[0]]=='G'
 base={'R':1.5,'B':1.,'G':.8}
 total=0.
 for i,x in enumerate(seq):
  scale=1+.2*i+(.5/base[colors[x]] if buster else 0.)
  if quick:scale*=(100+min(100,crits[x]+20))/(100+crits[x])
  total+=values[x]*scale
 return total

def select(values,owners,crits,colors,allowed=XS,*,roles=None,bonuses=True):
 roles=roles or {}
 bonuses=bonuses and all(colors[x] in ('R','B','G') for x in allowed)
 def score(seq):
  chain=len({owners[x] for x in seq})==1
  helper=roles.get(seq[0])=='helper'
  full=chain and not helper and all(crits[x]==100 for x in seq)
  if bonuses:
   power=first_card_power(seq,values,crits,colors)
  else:
   buster=colors[seq[0]]=='R'
   power=sum(values[x]*(1+i*.2)+(.45 if buster else 0)*(1+crits[x]/100) for i,x in enumerate(seq))
  extra=(.38 if helper else 1.9) if chain else 0
  palette={colors[x] for x in seq}
  if bonuses:
   if chain and not helper:
    # Color Brave: 3.5 instead of 2. A leading Buster or Mighty
    # chain also applies the Buster first-card bonus to Extra Attack.
    if len(palette)==1:extra*=3.5/2
    if colors[seq[0]]=='R' or len(palette)==3:extra*=1.5
   elif (palette=={'B'} and len({owners[x] for x in seq})==3
         and any(roles.get(x)!='helper' and crits[x]>=80 for x in seq)):
    # A tie-breaker for 20 NP on three allies with a strong damage card.
    # This is a strategy weight, not a damage multiplier.
    power+=1.15
  return (full,power+extra+(1.15 if palette=={'R'} else 0))
 best=max(permutations(allowed,3),key=score)
 # In a Mighty chain all three lead effects apply in any order. For the
 # same cards at essentially equal damage, give the last slot to the DPS.
 if (bonuses and roles.get(best[-1])=='helper' and len({colors[x] for x in best})==3
     and any(roles.get(x)=='attacker' for x in best)):
  last=max((s for s in permutations(best) if roles.get(s[-1])=='attacker'),key=score)
  if score(last)[1]>=.99*score(best)[1]:return last
 return best
def charge_chain(a,original,values,owners,crits,colors):
 # Use an Arts chain to top up three different allies before a burst turn.
 # This is only called when no NP was selected.
 if len({owners[x] for x in original})==1 or any(enemy_gauges(a)):return original
 pool=[x for x in XS if colors[x]=='B' and crits[x]>=80]
 if len({owners[x] for x in pool})<3:return original
 levels=[(a[408,x:x+82,2]>=90).mean() for x in (94,286,478)]
 if min(levels)<.63 or sum(v>=.78 for v in levels)<2:return original
 choices=[seq for seq in permutations(pool,3) if len({owners[x] for x in seq})==3]
 return max(choices,key=lambda seq:sum((1+i*.2)*values[x] for i,x in enumerate(seq)))

def np_cards(im,x,owners):
 # Use the visible NP portrait, independent of the servant's initial position.
 portrait=im[64:128,x-57:x+57]
 scores={p:max(sim(portrait,im[y:y+23,p-20:p+17]) for y in (261,268,275)) for p in XS}
 lead=max(scores,key=scores.get)
 if scores[lead]<.82:return []
 return [p for p in XS if owners[p]==owners[lead] and scores[p]>.70]
def finish_charge(best,values,owners,crits,colors,borrowed):
 # A nearly ready attacker is worth one low-crit card in place of a
 # different ally's chain. Leave premium chains and existing Arts hits alone.
 if not borrowed or len({owners[x] for x in borrowed})!=1:return best
 arts=[x for x in borrowed if colors[x]=='B']
 if not arts or set(arts).intersection(best) or min(crits[x] for x in best)>=80:return best
 target=max(arts,key=values.get)
 keep=sorted(best,key=values.get,reverse=True)[:2]
 return max(permutations(keep),key=lambda pair:(
     colors[pair[0]]=='B', colors[pair[0]]=='R',values[pair[1]]))+(target,)

def orion_chain(nps,same,colors,crits,values,threat):
 # The archer's own NP is a buff. Reserve at least one hit for his
 # high-crit Buster, with Waver's drain first against a charged enemy.
 red=[x for x in same if colors[x]=='R' and crits[x]>=60]
 buff=next((p for p in nps if p[0]=='月女神的纯洁之爱'),None)
 if not red or not buff:return None
 last=max(red,key=values.get)
 maze=next((p for p in nps if p[0]=='石兵八阵'),None)
 if threat and maze:return [maze,buff],[last]
 other=[x for x in same if x!=last]
 if other:return [buff],[max(other,key=values.get),last]
 if len(nps)==2:return nps,[last]
 return None

def normal_finish(hp,best,crits,colors,roles,effective):
 # A support's class advantage alone must not cancel a damaging NP.
 if not 0<hp<=15000:return False
 hits=[x for x in best if x in effective and roles.get(x)!='helper' and colors[x]=='R']
 if hp<=3000:return any(crits[x]>=80 for x in hits)
 return len(hits)>=2 and max(crits[x] for x in hits)>=80

def guest_opener(hp,best,owners,roles,colors,effective):
 # Only a verified high-level Kintoki with both party attack buffs.
 # Prefer two Busters and a Brave Chain over an AoE against one enemy.
 return (0<hp<=70000 and len(best)==len(set(best))==3
         and len({owners[x] for x in best})==1
         and all(roles.get(x)=='attacker' and x in effective for x in best)
         and colors[best[0]]=='R' and sum(colors[x]=='R' for x in best)>=2)

def defense_arts(nps,owners,roles,colors,crits,values,caster):
 # Castoria's NP is Arts. Fill the remaining positions without moving
 # the defensive NP or accidentally reviving a reserved damage NP.
 # The empty case is used only during the scripted resistance turns.
 if nps not in ((),(523,),(385,523),(523,246)):return ()
 if any(colors[x]!='B' and crits[x]>=80 and roles[x]!='helper' for x in XS):return ()
 if any(sum(owners[x]==o and crits[x]==100 for x in XS)>=3 for o in set(owners.values())):return ()
 pool=[x for x in XS if colors[x]=='B']
 if len(pool)<3-len(nps):return ()
 def rank(seq):
  # Prefer more participants. Put Castoria's ordinary Arts card late
  # to help her recharge after spending her NP.
  participants={owners[x] for x in seq}
  if caster:participants.add(owners[caster[0]])
  coverage=len(participants)
  if nps==(523,246):coverage=int(seq[0] not in caster and roles[seq[0]]=='helper')
  if nps==(385,523):coverage=int(roles[seq[0]]=='attacker')
  return (coverage,int(seq[-1] in caster),sum((1+.2*i)*values[x] for i,x in enumerate(seq)))
 choices=(seq for seq in permutations(pool,3-len(nps))
          if len(nps)==2 or len({owners[x] for x in seq})>=2)
 return max(choices,key=rank,default=())

def duo_arts(best,roles,colors,crits,values):
 # When the Caster cannot Brave Chain, use Mash's Arts cards to give
 # her the extra 20 NP. Keep a strong critical or a full damage chain.
 if (all(roles[x]=='attacker' for x in best)
     or any(roles[x]=='attacker' and crits[x]>=80 for x in XS)
     or any(not roles[x] for x in XS)):return ()
 pool=[x for x in XS if colors[x]=='B']
 if len(pool)<3 or not any(roles[x]=='attacker' for x in pool):return ()
 return tuple(sorted(pool,key=lambda x:(roles[x]=='attacker',values[x]))[-3:])

def team_arts(best,owners,roles,colors,crits,values):
 # Keep the same damage dealer's Arts card and every strong crit. Only
 # replace a weak support lead when all three can earn the chain bonus.
 if len({owners[x] for x in best})!=3:return ()
 damage=[x for x in best if roles[x]=='attacker']
 if len(damage)!=1 or colors[damage[0]]!='B':return ()
 if any(roles[x]!='helper' for x in best if x!=damage[0]):return ()
 replace=[x for x in best if colors[x]!='B']
 if len(replace)!=1 or crits[replace[0]]>30:return ()
 options=[x for x in XS if colors[x]=='B' and owners[x]==owners[replace[0]]
          and roles[x]=='helper' and crits[x]+20>=crits[replace[0]]]
 if not options:return ()
 helpers=[x for x in best if x!=damage[0] and x!=replace[0]]
 helpers.append(max(options,key=values.get))
 return (*sorted(helpers,key=values.get),damage[0])

def helper_arts(nps,owners,roles,colors,crits,values):
 # In an all-support hand, charge both helpers. A participating servant
 # receives the chain bonus only once, regardless of their card count.
 if (tuple(nps) not in ((),(246,)) or len(set(owners.values()))!=2
     or not all(roles.get(x)=='helper' for x in XS)
     or any(colors[x]=='R' and crits[x]>=80 for x in XS)
     or any(sum(owners[x]==owner and crits[x]==100 for x in XS)>=3
            for owner in set(owners.values()))):return ()
 pool=[x for x in XS if colors[x]=='B']
 options=(seq for seq in permutations(pool,3-len(nps)) if len({owners[x] for x in seq})==2)
 return max(options,key=lambda seq:sum((1+.2*i)*values[x] for i,x in enumerate(seq)),default=())

def after_np(title,same,xs,values,roles,owners):
 # A single matching card cannot make a Brave Chain. Keep comparing
 # the actual damage estimates for both remaining hits, including
 # non-Buster crits, instead of going back to the initial color sort.
 if title=='石兵八阵' or any(roles[x]=='helper' for x in same):
  pool=XS
 elif len(same)>=2:
  # With more than two matches, the first color sort can leave out a
  # stronger crit. Compare every matching face before fixing the pair.
  if len(same)==2 and set(xs[:2])<=set(same):return xs
  pool=same
 elif (any(roles.values()) or title in ('兽冠','就绪宝具','黄金冲击','尚未知晓的无垢湖光','伊吹御灵·八脉怒涛')
       or (owners[xs[0]]!=owners[xs[1]] and title in ('群攻宝具','五行山','誓约胜利之剑','摩根宝具'))):
  pool=XS
 else:
  return xs
 return sorted(sorted(pool,key=values.get,reverse=True)[:2],key=values.get)

def india_refund(nps,same,colors,crits):
 # In 19-4 use the divine burst and an Arts finisher for the next bar.
 spear=[p for p in nps if p[0]=='贯穿死翔之枪']
 if len(spear)!=1:return None
 good=[x for x in same if crits[x]>=70]
 if len(good)<2:return None
 order=sorted(good,key=lambda x:('BRG'.index(colors[x]),-crits[x]))
 return spear,[order[1],order[0]]

def optimize(im,result,xs,red,blue,advantage,charge_single=False,orion_duel=False,role='',boosted=False,blocked=(),played=(),*,cleanup=False,drain_read=None,finish_hp=0,ibuki_team=False,opener_hp=0,defensive_arts=False,dual=False,break_limit=0,break_log=None,india=False):
 owners=faces(im)
 crits={x:rate(im,x) for x in XS}
 colors={}
 values={}
 resisted=set()
 effective=set()
 for x in XS:
  a=im[301:385,x-63:x+65]
  colors[x]='R' if sim(a,red)>.72 else 'B' if sim(a,blue)>.72 else 'G'
  sign=im[185:256,x+9:x+74]
  weak=sim(sign,advantage)>.72 or sim(sign,pic('frame246')[198:225,414:443])>.76
  resist=sim(sign,pic('frame246')[211:240,261:290])>.75
  if resist:resisted.add(x)
  elif weak:effective.add(x)
  values[x]=dict(R=1.5,B=1,G=.8)[colors[x]]*(1+crits[x]/100)*(1.9 if weak else .5 if resist else 1)
 roles=card_roles(im,owners,role,local=True)
 if (ibuki_team and role=='ibuki_castoria' and len(set(owners.values()))==3
     and len({owners[x] for x in XS if roles[x]=='helper'})==2):
  # Both helpers and all three portraits were identified on this hand.
  roles={x:roles[x] or 'attacker' for x in XS}
 values=dual_np_values(im,values,owners,roles) if dual else weighted(values,roles)
 if blocked or played:return restricted_hand(result,values,owners,crits,colors,roles,blocked,played)
 if defensive_arts and role=='ibuki_castoria' and (ibuki_team or not result):
  same=np_cards(im,523,owners) if result else ()
  chain=defense_arts(tuple(p[1] for p in result),owners,roles,colors,crits,values,same)
  if chain:return result,chain
 if (ibuki_team and role=='ibuki_castoria' and not any(enemy_gauges(im))
     and not hand_meter(im,1) and not hand_meter(im,2)):
  chain=helper_arts(tuple(p[1] for p in result),owners,roles,colors,crits,values)
  if chain:return result,chain
 # The template path calls every non-red, non-blue card green. Require
 # independent color evidence for a new Quick or Mighty bonus.
 bonuses=not result and all(card_color(im,x)==colors[x] for x in XS)
 best=select(values,owners,crits,colors,roles=roles,bonuses=bonuses)
 if result and break_limit:
  estimate=break_budget(best,colors,roles,crits,effective,resisted)
  if break_log:break_log('多血条 HP%d 普攻估算%d %s',break_limit,estimate,'留宝具' if estimate>=break_limit else '继续爆发')
  if estimate>=break_limit:return [],best
 if india and not break_limit:
  for name,x,_ in result:
   if name!='贯穿死翔之枪':continue
   same=[u for u in np_cards(im,x,owners) if u not in resisted and card_color(im,u)==colors[u]]
   chain=india_refund(result,same,colors,crits)
   if chain:
    if break_log:break_log('阿周那 斯卡哈宝具接同人高暴击，优先蓝卡回收')
    return chain
 if (ibuki_team and role=='ibuki_castoria' and not result and not cleanup and not finish_hp
     and not any(enemy_gauges(im)) and sum(1 for _ in _enemy_bars(im))>=2
     and not any(hand_meter(im,i) for i in range(3))):
  arts=team_arts(best,owners,roles,colors,crits,values)
  if arts:return [],arts
 if role=='prologue_pair' and not result and 30<=filled_np(im,1)<=68:
  arts=duo_arts(best,roles,colors,crits,values)
  if arts:return [],arts
 if (opener_hp and not boosted and role=='single' and len(result)==1 and result[0][1]==246
     and guest_opener(opener_hp,best,owners,roles,colors,effective)):
  return [],best
 if not boosted and normal_finish(finish_hp,best,crits,colors,roles,effective):return [],best
 if cleanup:
  same=np_cards(im,523,owners)
  if any(colors[x]=='R' and x not in resisted and roles[x]!='helper'
         and (roles[x]=='attacker' or x in same) for x in best):return [],best
 if (drain_read and len(result)==2 and result[0][:2]==('石兵八阵',385) and result[1][1]==523):
  pair=drain_pair(im,owners,roles,colors,effective,values,read=drain_read)
  if pair:return result[:1],pair
 if (not boosted and roles[best[0]]!='helper' and len({owners[x] for x in best})==1 and min(crits[x] for x in best)==100
     and not (any(p[0]=='石兵八阵' for p in result) and enemy_gauges(im)[0])):return [],best
 if any(p[0]=='月女神的纯洁之爱' for p in result):
  same=[x for x in XS if sim(im[228:323,x-48:x+46],pic('frame240')[262:292,51:100])>.8]
  if orion_duel:
   chain=orion_chain(result,same,colors,crits,values,enemy_gauges(im)[0])
   if chain:return chain
  if len(result)==1 and len(same)>=2:return result[:1],sorted(sorted(same,key=values.get,reverse=True)[:2],key=values.get)
 if not result:
  chosen=charge_chain(im,best,values,owners,crits,colors)
  if (charge_single and chosen==best and not any(enemy_gauges(im))
      and 74<=(im[408,478:560,2]>90).sum()<81):
   badge=pic('frame240')[245:260,89:137]
   borrowed=[x for x in XS if sim(im[237:266,x+4:x+70],badge)>.73]
   chosen=finish_charge(best,values,owners,crits,colors,borrowed)
  return [],chosen
 if len(result)==1:
  same=np_cards(im,result[0][1],owners)
  return result,after_np(result[0][0],same,xs,values,roles,owners)
 if len(result)==2 and any(roles.values()):
  return result,[max(XS,key=values.get)]
 return result,xs

def living(a):
 # The HP labels stay in the original party slots even after a KO.
 alive=[]
 for i,x in enumerate((82,273,464)):
  score=sim(a[380:397,x-17:x+17],pic('frame239')[383:393,73:90])
  if score>.74:
   alive.append(i)
  elif score>=.70:
   # Snow fields wash out the label. Require both the blue HP bar
   # and the matching NP frame at the same slot before allowing skills.
   b,g,r=a[388,x+17:x+24].astype(np.int16).T
   if ((b>165)&(b-g>55)&(g-r>35)).sum()>=5 and sim(
       a[401:418,x-18:x+21],pic('frame239')[404:414,73:90])>.70:
    alive.append(i)
 return alive

def target_x(a,slot):
 if slot not in (0,1,2):return None
 alive=living(a)
 # Locate lit portraits against the darkened selection dialog.
 region=a[162:293,110:658]
 mask=(region.max(axis=2)>88).astype(np.float32)
 col=mask.sum(axis=0)
 runs=[]
 occupied=cv.morphologyEx((col>9).astype(np.uint8)[None,:],cv.MORPH_CLOSE,np.ones((1,19),np.uint8))[0]
 edges=np.flatnonzero(np.diff(np.r_[0,occupied,0]))
 for start,end in edges.reshape(-1,2):
  if end-start>=32:
   if end-start>175:return None
   runs.append((110+int(start),110+int(end)))
 if len(runs)==3 and len(alive)==2:
  # A bright background can lower one HP label's similarity. Require all
  # three separate portraits at their usual positions before rechecking.
  missing=next(i for i in range(3) if i not in alive)
  x=(82,273,464)[missing]
  if (all(left+10<center<right-10 and abs((left+right)//2-center)<28
          for (left,right),center in zip(runs,(195,384,573)))
      and sim(a[380:397,x-17:x+17],pic('frame239')[383:393,73:90])>=.70):
   alive=[0,1,2]
 if len(runs)!=len(alive) or slot not in alive:return None
 left,right=runs[alive.index(slot)]
 center=(left+right)//2
 if not 140<=center<=630:return None
 # Keep canonical centers only when they are inside detected portraits.
 nominal=195+189*slot
 return nominal if abs(nominal-center)<28 and left+10<nominal<right-10 else center

def hand_meter(a,i):
 # The hand darkens the HUD. Check orange across the end of the gauge,
 # then require a visible NP card separately to exclude seals and near-full bars.
 x=(94,286,478)[i]
 b,g,r=a[408,x+73:x+82].mean(axis=0)
 return bool(r>=90 and r-g>=22 and g-b>=18)

def filled_np(a,i):
 # An incoming crit star can light the right cap of an almost empty
 # meter. Do not count detached light after a long gap as charge.
 x=(94,286,478)[i]
 lit=a[408,x:x+82,2]>120
 n=int(lit.sum())
 if n<74 and lit[-5:].any():
  hits=np.flatnonzero(lit)
  gap=np.flatnonzero(np.diff(hits)>7)
  if hits[0]>7:return 0
  if len(gap):return int(gap[0])+1
 return n

# Ivan replaces the Mystic Code in both fights of section 21.
# https://fgo.wiki/w/第一异闻带
GOLEM={544:('魔偶拳击',3),596:('魔偶防御',5),650:('魔偶蓄力',5)}

def outfit_slots(im):
 # Each button has a light double top edge and a second light/dark
 # edge below. All three frames must be present, even on cooldown.
 slots=set()
 for x in (544,596,650):
  band=im[165:210,x-14:x+14]
  gray=cv.cvtColor(band,cv.COLOR_BGR2GRAY)
  top,lip,inner,foot,rim=gray[[1,2,3,42,43]].mean(axis=1)
  if min(top,lip,foot)<125 or lip-inner<75 or foot-rim<62:return None
  if (band[6:37].max(axis=2)>192).mean()>.3:slots.add(x)
 return slots

def golem_skill(phase,turn,hp,ready,meters,danger,attempts):
 # Attempt at most once per cooldown. Recheck the real button and title
 # before use, since the boss can extend cooldowns after its NP.
 if phase not in ('survive','golem') or not 1<=turn<=99 or not any(hp):return None
 def available(x):
  return turn-attempts.get(x,-99)>=GOLEM[x][1]
 wounded=min(v for v in hp if v>0)<=.65
 if (danger or (phase=='survive' and turn==1)) and available(596):return 596
 bridge=any(hp[i] and i not in ready and 80<=meters.get(i,-1)<100 for i in (0,2))
 if (wounded or (phase=='golem' and bridge)) and available(650):return 650
 if phase=='golem' and turn>=2 and available(544):return 544
 return None

def gauges(a):
 hp=[]; ready=[]
 alive=living(a)
 for i,x in enumerate((94,286,478)):
  if i not in alive:
   hp.append(0.)
   continue
  hp.append(max(.001,float((a[387,x:x+83,0]>130).mean())))
  if a[408,x+77:x+82,2].mean()>125 and filled_np(a,i)>=74:ready.append(i)
 return hp,ready,*enemy_gauges(a)

def _enemy_bars(a):
 for x in (96,247,398):
  bar=a[23:30,x-49:x+43]
  red=(bar[:,:,2]>125)&(bar[:,:,1]<45)&(bar[:,:,0]<110)
  # Reject red backgrounds in empty enemy slots. A real bar has a dark rail.
  if (a[21,x-44:x+36].max(axis=1)<110).mean()<.65:continue
  if not (red[:,:12].sum(axis=0)>=4).any():
   # A purple break bar still has a charge gauge. Its remaining HP
   # cannot establish lethal damage, even if the player can break it.
   b,g,r=cv.split(bar[:,:12].astype(np.int16))
   columns=((b>120)&(g<60)&(r>45)&(b>r+25)).sum(axis=0)>=4
   if not (columns[:-1]&columns[1:]).any():continue
   red=None
  b,g,r=cv.split(a[43:50,x:x+53])
  yield x,bar,red,bool(((r>205)&(g<135)&(b<145)).sum()>60)

def pillar_gauges(a):
 # On a pillar finale, a second pair of rails spans the full width.
 # Require both, plus the start of a live HP bar, before reading the
 # lower charge arrows.  The longest gauge has five cells, the shortest three.
 for y in (38,47):
  b,g,r=cv.split(a[y:y+1,58:393])
  if ((r>141)&(g>123)&(r.astype(int)-b>16)).sum()<235:return None
 if (a[23:28,48:52,2]>120).sum()<2:return None
 b,g,r=cv.split(a[51:60,85:115])
 hot=(r>185)&(g<136)&(b<130)
 danger=all(hot[:,i:i+10].sum()>=24 for i in (0,10,20))
 bar=a[23:30,119:345]
 finish=(bar.max(axis=2)<110).mean()>.92
 return danger,bool(finish)

def enemy_gauges(a):
 from party_ai import quest_key
 if re.fullmatch(r'100083[0-6]-1',quest_key or ''):
  wide=pillar_gauges(a)
  if wide is not None:return wide
 danger=False; finish=False
 for x,bar,red,charged in _enemy_bars(a):
  danger|=charged
  if red is None:continue
  finish|=bool(red[:,21:].sum()<10 and (bar[:,21:].max(axis=2)<110).mean()>.60)
 return danger,finish

def healthy_bar(a,x,minimum):
 b,g,r=cv.split(a[386:389,x:x+79].astype(np.int16))
 blue=((b>110)&(b>r+60)&(b>g+12)).sum(axis=0)>=2
 return blue[:3].any() and blue.sum()>=minimum

def drain_pair(a,owners,roles,colors,effective,values,*,rows=(),read=None):
 # Caller verified an early wave, Waver's NP, and a single-target guest NP.
 # Delay one turn with the charge drain. Never assume the stun will land.
 candidates=[x for x in XS if colors[x]=='R' and x in effective and roles[x]=='attacker']
 if len(candidates)<2:return []
 portraits=np_cards(a,523,owners)
 pair=[x for x in candidates if x in portraits]
 if len(pair)<2 or not all(healthy_bar(a,x,38) for x in (96,287,478)):return []
 hp=lone_charged_hp(a,read=read,rows=rows,drain=True)
 if not 2000<hp<=45000:return []
 return sorted(sorted(pair,key=values.get,reverse=True)[:2],key=values.get)

def hold_burst(a,wave,own,role,*,rows=(),read=None):
 # A charged trash mob with a sliver of HP can bait both Waver and the
 # boss killer. A short *relative* bar alone says nothing about absolute HP.
 if own or role!='single' or wave not in (1,2):return False
 if not healthy_bar(a,478,45):return False
 return 0<lone_charged_hp(a,rows=rows,read=read)<=2000

def lone_charged_hp(a,*,rows=(),read=None,drain=False):
 bars=list(_enemy_bars(a))
 if len(bars)!=1:return 0
 x,bar,red,charged=bars[0]
 if red is None or not charged:return 0
 if not drain and (red[:,11:].sum()>4 or (bar[:,11:].max(axis=2)<110).mean()<.75):return 0
 if read is not None:
  # Two different full-width crops catch a truncated leading digit. Do
  # not read only the rightmost four digits of a five-digit HP number.
  crops=(a[27:46,532:585],a[20:43,x-37:x+42],a[23:40,x-35:x+38])
  labels=read([cv.resize(c,None,fx=3,fy=3) for c in crops])[0]
  if not labels or len(labels)!=3 or any(not score>=limit for (_,score),limit in
                                         zip(labels,(.86 if drain else .88,.94,.94))):return 0
  counts=[labels[0][0]]
  digits=[s for s,_ in labels[1:]]
 else:
  counts=[s for s,u,y in rows if 517<u<595 and 29<y<47 and '还剩' in s]
  digits=[s for s,u,y in rows if x-17<u<x+34 and 24<=y<=39]
  if len(digits)!=1:return 0
 if len(counts)!=1 or counts[0] not in ('还剩1名','还剩1久'):return 0
 return _agreed_hp(digits)

def cleanup_hp(a,read,*,opening=False):
 bars=list(_enemy_bars(a))
 if len(bars)!=1:return 0
 x,bar,red,charged=bars[0]
 if red is None or charged:return 0
 if opening:
  if x!=398 or red[:,15:74].sum()<250:return 0
 elif red[:,18:].sum()>4 or (bar[:,18:].max(axis=2)<110).mean()<.75:return 0
 crops=(a[27:46,532:585],a[23:40,x-21:x+42],a[24:40,x-34:x+43])
 labels=read([cv.resize(c,None,fx=4,fy=4,interpolation=cv.INTER_CUBIC) for c in crops])[0]
 if (not labels or len(labels)!=3 or labels[0][0]!='还剩1名'
     or any(not score>=.93 for _,score in labels)):return 0
 return _agreed_hp([s for s,_ in labels[1:]])

def _agreed_hp(digits):
 values=set()
 for s in digits:
  text=unicodedata.normalize('NFKC',s)
  if not re.fullmatch(r'[1-9][0-9]{0,4}|[1-9][0-9]?,[0-9]{3}',text):return 0
  values.add(int(text.replace(',','')))
 return values.pop() if len(values)==1 else 0

OLGA_SKILLS = {
 'attack': {426:'空前绝后',478:'惊天动地',532:'天衣无缝'},
 'support': {426:'究极宣言',478:'核能设施',532:'终极U'},
}


def olga_chain(hand,wave):
 # Only order executable cards. Save the other damage NP for its own wave.
 order={1:(246,),2:(523,),3:(523,246)}[wave]
 return [card for x in order for card in hand if card[1]==x]


def olga_enemy_hp(im,read):
 # AoE damage must cover the largest individual HP, not the sum.
 crops=[cv.resize(im[top:bottom,x-left:x+42],None,fx=3,fy=3)
        for x,*_ in _enemy_bars(im) for top,bottom,left in ((20,43,37),(23,40,35))]
 if not crops:return 0
 labels=read(crops)[0]
 if not labels or len(labels)!=len(crops):return 0
 values=[]
 for s,score in labels:
  text=unicodedata.normalize('NFKC',s)
  if not score>=.94 or not re.fullmatch(r'[1-9][0-9]{0,5}|[1-9][0-9]{0,2},[0-9]{3}',text):return 0
  values.append(int(text.replace(',','')))
 return max(values) if values[::2]==values[1::2] else 0


def olga_order(final,available,ready,pct,hp,danger,spent,*,wave=0,enemy_hp=0,guest_np=0):
 """Logres/Waver/Olga. Never drain the only charged attacker or assume a refund."""
 def can(x):return x in available and x not in spent
 form=spent.get('olga_form')
 def cast(x):
  titles=[skills[x] for key,skills in OLGA_SKILLS.items() if form is None or form==key]
  return x,'助战·'+'/'.join(titles),None
 if wave in (1,2,3):
  if can(45):return 45,'Finis Dracon',None
  if can(97):return 97,'Rex Miroir',None
  if form=='support' and can(426):return cast(426)
  if wave!=1:
   if 2 not in ready and can(478) and (form=='support' or min(hp)>.30):return cast(478)
   if form=='attack':
    # Never spend a charged NP on the basis of a predicted refill alone.
    if (enemy_hp>=40000 and not danger and 2 in ready and 100<=guest_np<=300
        and can(532) and can(478) and min(hp)>.30):return cast(532)
    if can(426) and (wave==3 or danger or (2 in ready and enemy_hp>=60000)):return cast(426)
   elif 2 in ready and can(426):return cast(426)
  for x,title in ((341,'军师的指挥'),(288,'军师的忠言')):
   if can(x):return x,title,None
  if wave==3 and can(150):return 150,'Ynys Gutrin',None
  for i in {1:(0,),2:(2,),3:(0,2)}[wave]:
   if i in ready:continue
   if can(235) and 50<=pct[i]<100:return 235,'领主单充',i
   if 596 not in spent and 80<=pct[i]<100:return 596,'充能',i
  return
 if form is None:
  # Both forms share the NP. Identify via an independently validated skill title.
  if 2 not in ready and can(478) and min(hp)>.30:return cast(478)
  if can(426):return cast(426)
 elif form=='attack':
  if 2 in ready and can(532) and can(478) and min(hp)>.30:return cast(532)
  if 2 not in ready and can(478) and min(hp)>.30:return cast(478)
  if can(426) and (2 in ready or danger):return cast(426)
 elif form=='support':
  # Spend NP only for an immediately available Logres burst, never expecting a full refill.
  if 2 in ready and 0 in ready and can(532) and not final and not danger:return cast(532)
  if can(478) and (0 not in ready or 2 not in ready):return cast(478)
  if can(426):return cast(426)
 for x,title in ((341,'军师的指挥'),(288,'军师的忠言')):
  if can(x):return x,title,None
 if can(235):
  for i in (0,2):
   if i not in ready and 70<=pct[i]<100:return 235,'领主单充',i
 if not final and not danger and 2 in ready and form!='support':return
 if can(45) and 0 not in ready:return 45,'Finis Dracon',None
 if can(97) and (0 in ready or 2 in ready):return 97,'Rex Miroir',None
 if can(150) and (danger or hp[0]<.35):return 150,'Ynys Gutrin',None


def lord_order(team,final,available,ready,pct,hp,danger,spent,cd):
 """One action per fresh HUD. Return button, validated title and target."""
 if team not in (12,13) or not all(hp):return
 if team==13 and 544 not in spent and (danger or min(hp)<.25):
  return 544,'欧西里斯之尘',2 if danger else hp.index(min(hp))
 for x,title in ((45,'Finis Dracon'),(426,'Finis Dracon'),(97,'Rex Miroir'),(478,'Rex Miroir'),
                 (341,'军师的指挥'),(288,'军师的忠言')):
  if x in available and (x not in (426,478) or team==12):return x,title,None
 if 235 in available:
  target=2 if team==13 and final else next((i for i in (0,2) if i not in ready and 70<=pct[i]<100),None)
  if target is not None:return 235,'领主单充',target
 if team==12 and 596 not in spent and not ({0,2}&set(ready)):
  for i in (0,2):
   if 80<=pct[i]<100:return 596,'充能',i
 if team==13 and final and 650 not in spent and 2 not in ready:
  # A CD reduction is useful only after the corresponding ability was used.
  if 0<cd.get(478,99)<=2 and pct[2]>=50:return 650,'梅杰德之眼',2
  if 0<cd.get(235,99)<=2 and pct[2]>=70:return 650,'梅杰德之眼',1
 if final or danger:
  for i,x in ((0,150),(2,532)):
   if i==2 and team!=12:continue
   if x in available and x not in spent and (i in ready or danger or team==13 and 478 in spent and 2 not in ready):
    return x,'Ynys Gutrin',None


# Offensive or full dispels only. Quest phase and wave, from Atlas Academy JP.
# Enemy self-cleanses and defensive-only dispels do not remove attack buffs.
_STRIP_NP = frozenset("""
3000318-1:1 3000318-1:2 3000318-2:1 3000318-2:2 3000318-4:1 3000318-4:2 3000319-2:1
3000403-2:1 3000404-1:2 3000405-3:3 3000405-4:2 3000409-2:1 3000409-2:2 3000412-1:2
3000413-2:1 3000414-4:1 3000414-4:2 3000418-3:1 3000418-4:1 3000418-5:1 3000418-5:2
3000527-2:1 3000528-1:2 3000528-3:1 3000531-3:1 3000602-3:1 3000605-2:1 3000606-3:1
3000606-4:1 3000611-1:1 3000611-2:1 3000613-2:1 3000616-1:2 3000616-2:1 3000616-3:1
3000619-4:2 3000620-2:3 3000701-4:1 3000703-4:1 3000704-1:1 3000706-2:1 3000709-3:2
3000709-4:1 3000709-4:2 3000711-2:1 3000711-3:1 3000712-1:1 3000712-2:1 3000712-3:1
3000713-2:2 3000713-2:3 3000714-2:1 3000714-2:2 3000801-4:1 3000808-4:1 3000902-2:3
3000907-2:1 3000916-1:1 3000917-3:2 3000991-2:1 3001008-3:1
""".split())
_STRIP_SKILL = frozenset("""
3000124-2:1 3000125-1:1 3000413-2:2 3000418-4:1 3000418-5:3 3000420-4:1 3000420-5:1
3000531-3:1 3000531-4:1 3000705-2:1 3000911-1:2 3000915-5:1
""".split())

# Turn/phase reactions are possible windows, not guaranteed casts.
_STRIP_REACTION = frozenset("""
3000320-2:1 3000420-1:2 3000607-2:1 3000624-3:1 3000627-2:1 3001007-4:1 3001007-5:1
""".split())


def strip_risk(key, wave, charged):
 marker=f'{key}:{wave}'
 return marker in _STRIP_SKILL or marker in _STRIP_REACTION or (charged and marker in _STRIP_NP)

def break_hp(im,read):
 bars=list(_enemy_bars(im))
 if len(bars)!=1:return 0
 x,_,red,_=bars[0]
 if red is not None:return 0
 # Next-bar diamond and visible change to the underlying bar within 25%.
 b,g,r=im[36:39,x-47:x-44].mean((0,1))
 if not (b>125 and r>90 and g<70):return 0
 b,g,r=im[24:27,x-26:x-23].mean((0,1))
 if not (r>120 and b<85 and g<65):return 0
 hits=read([cv.resize(im[23:42,x-l:x+41],None,fx=4,fy=4,interpolation=cv.INTER_CUBIC) for l in (39,35)])[0]
 if len(hits)!=2 or hits[0][0]!=hits[1][0] or min(h[1] for h in hits)<.91:return 0
 s=hits[0][0]
 if not re.fullmatch(r'[1-9]\d{0,2}|[1-9]\d?,\d{3}',s):return 0
 hp=int(s.replace(',',''))
 return hp if hp<=30000 else 0

def break_budget(best,colors,roles,crits,effective,resisted):
 # Discount uncertain crits completely. No bonus for buffs, Extra or overkill.
 if not any(roles[x]=='attacker' for x in best):return 0
 return int(sum((1750 if roles[x]=='attacker' else 850)
                *dict(R=1.5,B=1,G=.8)[colors[x]]
                *(1.5 if x in effective else .5 if x in resisted else 1)
                *(2 if crits[x]==100 else 1) for x in best))

def qin_order(bar,ready):
 if bar==1:return (45,341,288,478,426)+(() if ready else (235,))
 if bar==2:return (97,532,235)
 return ()

def qin_bar(im):
 b,g,r=im[24:27,202:206].mean((0,1))
 if b>135 and b>r+20:return 1 if g>55 and r<90 else 2
 return 0
