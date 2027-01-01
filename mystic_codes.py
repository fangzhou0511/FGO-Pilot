"""CN master skills. No device input. Icon references stay on the user's machine."""
import json
import re
from functools import lru_cache
from pathlib import Path
import cv2 as cv
import numpy as np

ROOT = Path(__file__).resolve().parent / 'local' / 'master_icons'
BUTTONS = (544,596,650)
# Names in profile 1 and 110 differ despite identical icons. Confirmation
# must agree with one of the two names, and targeting agrees in both cases.
CODES = {
    1: ('迦勒底',(600,300,402),('应急处置','瞬间强化','紧急回避')),
    20: ('迦勒底战斗服',(300,508,704),('全体强化','Gandr','Order Change')),
    30: ('魔术协会制服',(600,601,703),('全体回复','灵子转让','洗牌')),
    40: ('阿特拉斯院制服',(403,608,609),('欧西里斯之尘','伊西斯之雨','梅杰德之眼')),
    110: ('极地用迦勒底制服',(600,300,402),('净化回复','幻想强化','预测回避')),
    210: ('决战用迦勒底制服',(300,600,704),('决战强化','前线回复','Order Change')),
}
ICONS = sorted({i for _,icons,_ in CODES.values() for i in icons})
GROUPS = {icons for _,icons,_ in CODES.values()}

def install():
    """Optional, explicit local cache initialization. No network during battle."""
    from urllib.request import urlopen
    ROOT.mkdir(parents=True,exist_ok=True)
    resources=[('SkillIcons',f'skill_{n:05}.png',decode) for n in ICONS]
    resources.extend(('BuffIcons',f'bufficon_{n}.png',decode_status) for n in LOCKS)
    for folder,name,parse in resources:
        path=ROOT/name
        if path.is_file() and parse(path.read_bytes()) is not None:continue
        with urlopen('https://static.atlasacademy.io/CN/'+folder+'/'+name,timeout=12) as res:
            data=res.read(512*1024)
        if parse(data) is None:raise ValueError(name)
        path.write_bytes(data)
    refs.cache_clear()
    statuses.cache_clear()

def decode(data):
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):return
    a=cv.imdecode(np.frombuffer(data,np.uint8),cv.IMREAD_COLOR)
    if a is not None and a.shape==(110,110,3) and a.std()>10:
        return cv.resize(a,(37,37),interpolation=cv.INTER_AREA)[3:-3,3:-3]

@lru_cache(None)
def refs():
    try:
        icons={n:decode((ROOT/f'skill_{n:05}.png').read_bytes()) for n in ICONS}
        return icons if all(v is not None for v in icons.values()) else {}
    except (OSError,cv.error):
        return {}

def identify(im,icons):
    if not icons or im.shape[:2]!=(432,768):return
    hits={}
    for i,x in enumerate(BUTTONS):
        region=im[165:210,x-23:x+23]
        scores=sorted((cv.matchTemplate(region,ref,cv.TM_CCOEFF_NORMED).max(),n)
                      for n,ref in icons.items())
        best,n=scores[-1]
        if best>.84 and best-scores[-2][0]>.055:hits[i]=n
    if len(hits)<2:return
    choices=[g for g in GROUPS if all(g[i]==n for i,n in hits.items())]
    if len(choices)!=1:return
    code=min(k for k,v in CODES.items() if v[1]==choices[0])
    return code,{BUTTONS[i] for i in hits}

def eye_lit(im,ref):
    # The Eye of Medjed has a dark hood. Only ~18% of the icon exceeds
    # the generic brightness cutoff, even when fully available.
    roi=im[165:210,627:673]
    best,_,(u,v),_=cv.minMaxLoc(cv.matchTemplate(roi,ref,cv.TM_SQDIFF))
    crop=roi[v:v+31,u:u+31]
    return best<ref.size*32**2 and crop[ref.max(axis=2)>190].mean()>.78*ref[ref.max(axis=2)>190].mean()

def title(code,x):
    return '/'.join(v[2][BUTTONS.index(x)] for v in CODES.values() if v[1]==CODES[code][1])

TITLES={title(code,x) for code in CODES for x in BUTTONS}

def action(code,intent,slot):
    # Never improvise an exchange or destroy a good hand.
    table={
        1: {'save':2,'heal':0,'burst':1},
        110: {'save':2,'heal':0,'burst':1},
        20: {'save':1,'burst':0,'swap':2},
        30: {'heal':0,'charge':1,'shuffle':2},
        40: {'save':0,'cleanse':1,'reduce':2},
        210: {'heal':1,'burst':0,'swap':2},
    }
    pos=table.get(code,{}).get(intent)
    if pos is None:return
    target=None if intent in ('swap','shuffle') or code==20 or (pos==0 and code in (30,210)) else slot
    return BUTTONS[pos],target

def reduction(names,hp,pct,ready,cd):
    # Only reductions that can make a useful skill available right now.
    candidates=[]
    for i,name in enumerate(names):
        if not hp[i]:continue
        for tag,skill,amount in [('伊吹童子',2,40),('坂田金时',1,50),('诸葛孔明',0,30),
                                 ('阿尔托莉雅·卡斯特',0,30),('埃列什基伽勒',2,50),
                                 ('弗拉德三世',0,30),('领主洛格雷斯',1,0)]:
            if tag not in name:continue
            if not 1<=cd.get((i,skill),99)<=2:continue
            if not amount:
                if i in ready:candidates.append((1,i,skill))
                continue
            for j in (range(3) if tag in ('诸葛孔明','阿尔托莉雅·卡斯特') else [i]):
                if not hp[j] or any(s in names[j] for s in ('诸葛孔明','阿尔托莉雅·卡斯特','玛修')):continue
                if j not in ready and 100-amount<=pct[j]<100:candidates.append((0,i,skill))
    if candidates:return min(candidates)[1:]

LOCKS=(501,502,511,512)

def decode_status(data):
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):return
    a=cv.imdecode(np.frombuffer(data,np.uint8),cv.IMREAD_UNCHANGED)
    if a is not None and a.shape==(44,44,4) and a.std()>10:return a

@lru_cache(None)
def statuses():
    try:
        masks=[]
        for n in LOCKS:
            a=decode_status((ROOT/f'bufficon_{n}.png').read_bytes())
            if a is None:return ()
            for size in (15,16,17,18):
                ref=cv.resize(a,(size,size),interpolation=cv.INTER_AREA)
                mask=(ref[:,:,3]>150).astype(np.uint8)
                if mask.sum()>=35:masks.append((ref[:,:,:3],mask))
        return masks
    except (OSError,cv.error):
        return ()

def impaired(im,i):
    # Scan just the servant's status row. Ignore transparent surroundings.
    roi=im[303:331,20+191*i:187+191*i]
    for ref,mask in statuses():
        diff=cv.matchTemplate(roi,ref,cv.TM_SQDIFF,mask=mask)
        if diff.min()<mask.sum()*3*24**2:return True
    return False

if __name__=='__main__':
    install()
    print('Master icon cache ready:',len(refs()))

@lru_cache(None)
def script(key):
    if not re.fullmatch('[0-9]{7}-[0-9]{1,2}',key):return
    folder=ROOT.parent/'master_plans'/key
    try:
        plan=json.loads((folder/'plan.json').read_text(encoding='utf-8-sig'))
        wave,turn,kind=plan['wave'],plan['turn'],plan['action']
        if type(wave)!=int or type(turn)!=int or not 1<=wave<=9 or not 1<=turn<=99:return
        if kind=='shuffle':return wave,turn,kind,()
        if kind!='swap' or len(plan['points'])!=3:return
        frames=[]
        for i,(x,y) in enumerate(plan['points']):
            if type(x)!=int or type(y)!=int:return
            if i==0 and not (30<x<380 and 100<y<315):return
            if i==1 and not (388<x<738 and 100<y<315):return
            if i==2 and not (200<x<620 and 315<y<408):return
            im=cv.imdecode(np.fromfile(folder/f'{i}.png',np.uint8),cv.IMREAD_COLOR)
            if im is None or im.shape!=(432,768,3) or im.std()<20:return
            if any(cv.absdiff(im[v-23:v+23,u-23:u+23],old[v-23:v+23,u-23:u+23]).mean()<10
                   for old,u,v in frames):return
            frames.append((im,x,y))
        return wave,turn,kind,frames
    except (OSError,ValueError,KeyError,TypeError,cv.error):
        return

def swap_step(im,rows,frames,index):
    if not 0<=index<3 or len(frames)!=3:return []
    text=''.join(s for s,_,_ in rows)
    if (not re.search('交换|替换|更换|换人|OrderChange',text,re.I)
        or re.search('圣晶|令咒|支付|购买|是否|出售|召唤|续关|账号|道具',text)):return []
    ref,x,y=frames[index]
    for left,top,right,bottom in [(34,65,734,322)]+[(u-23,v-23,u+23,v+23) for _,u,v in frames]:
        diff=cv.absdiff(im[top:bottom,left:right],ref[top:bottom,left:right])
        if diff.mean()>9 or (diff.max(axis=2)>55).mean()>.05:return []
    if index==2 and not any(s in ('确定','确认','决定','交换','替换','更换') and abs(u-x)<55 and abs(v-y)<19 for s,u,v in rows):return []
    return [(('礼装选择先发','礼装选择后备','礼装确认交换')[index],x,y)]

def cooldowns(text):
    hit=re.fullmatch(r'剩余([-0-9]{1,2})/([-0-9]{1,2})/([-0-9]{1,2})',text)
    if hit and all(v=='-' or v.isdecimal() for v in hit.groups()):
        return tuple(0 if v=='-' else int(v) for v in hit.groups())

def needs_panel(x,cd,available):
    possible={b for i,b in enumerate(BUTTONS) if not cd or not cd[i]}
    if available is not None:
        possible.intersection_update(available)
    return x in possible if x else bool(possible)
