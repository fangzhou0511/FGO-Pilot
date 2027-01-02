"""Opt-in, bounded ember redemption for a full servant inventory."""
import re
import cv2 as cv
import numpy as np

RISK = re.compile('圣晶|付费|购买|支付|召唤|令咒|灵基再临|解除锁定|概念礼装变还|出售从者|高稀有度|芙芙|改名|修改姓名')


def full(rows):
    text=''.join(s for s,x,y in rows if 100<x<666 and 70<y<265)
    return '从者数已超上限' in text or ('从者空位' in text and '无法执行任务出击' in text)


def button(rows, word, box):
    l,t,r,b=box
    hits=[(x,y) for s,x,y in rows if s==word]
    return hits[0] if len(hits)==1 and l<hits[0][0]<r and t<hits[0][1]<b else None


def load_refs(folder,n):
    refs=[]
    for name in ('ember.png',f'confirm-{n}.png'):
        path=folder/'overflow'/name
        if not path.is_file():return None
        try:
            im=cv.imdecode(np.frombuffer(path.read_bytes(),np.uint8),cv.IMREAD_COLOR)
        except (OSError,cv.error):
            return None
        if im is None or im.std()<30:return None
        refs.append(im)
    h,w=refs[0].shape[:2]
    H,W=refs[1].shape[:2]
    if 76<=w<=108 and 85<=h<=112 and 350<=W<=600 and 70<=H<=220:
        return refs


def matches(im,ref):
    h,w=ref.shape[:2]
    scores=cv.matchTemplate(im,ref,cv.TM_CCOEFF_NORMED)
    found=[]
    for _ in range(51):
        _,score,_,(x,y)=cv.minMaxLoc(scores)
        if score<.986:break
        diff=cv.absdiff(im[y:y+h,x:x+w],ref)
        if diff.mean()<6 and cv.blur(diff,(14,14)).max()<42:
            found.append((x+w//2,y+h//2))
        scores[max(0,y-h//2):y+h//2,max(0,x-w//2):x+w//2]=-1
    return found


def handle(cfg,folder,capture,small,read,tap,stop,info):
    mode,n=cfg['overflow'],cfg['burn_count']
    if mode=='stop':return '从者栏已满，按预设暂停'
    refs=load_refs(folder,n) if mode=='auto' else None
    if mode=='auto' and not refs:return '满仓变还缺少有效的本机种火或确认区样图'
    phase='enter'
    selected=0
    for _ in range(n+6):
        def inspect():
            a=capture()
            rows=read(a)
            im=small(a)
            text='|'.join(s for s,_,_ in rows)
            if RISK.search(text):return None
            if phase=='enter':
                if full(rows) and button(rows,'灵基保管室',(470,255,660,315)) and button(rows,'强化',(315,255,450,315)):
                    return button(rows,'变还',(130,255,290,315))
            elif phase=='result':
                if re.search('变还完成|已变还|变还结果|变还成功',text):
                    return button(rows,'关闭',(270,270,490,420))
            elif phase=='back':
                if '灵基变还' in text and not re.search('是否|确认|决定变还',text):
                    return button(rows,'关闭',(0,0,110,55)) or button(rows,'返回',(0,0,110,55))
            elif phase=='confirm':
                if (re.search('灵基变还确认|是否.*变还|确定.*变还',text)
                    and button(rows,'取消',(110,250,370,425))
                    and len(matches(im[65:310,70:698],refs[1]))==1):
                    return button(rows,'决定',(390,250,670,425))
            elif phase=='pick':
                count=re.search(r'已选[中择][:：]?\|?(\d+)/\d+',text)
                if ('灵基变还' not in text or not count or int(count[1])!=selected
                    or re.search('是否|确认|取消|已选择的从者',text)):return None
                if selected==n:return button(rows,'决定',(605,335,767,431))
                points=matches(im[102:430,38:604],refs[0])
                if len(points)>=n-selected:
                    x,y=points[0]
                    return x+38,y+102
        pos=inspect()
        if not pos or stop.wait(.2) or inspect()!=pos:
            return '满仓处理暂停，核对变还页面、数量与样图 '+phase
        label={'enter':'进入变还','pick':'选择种火' if selected<n else '预览变还',
               'confirm':'确认预设种火变还','result':'关闭变还结果','back':'返回任务'}[phase]
        if not tap((label,*pos)):return '满仓处理已停止'
        if mode=='review':return '已进入变还，请手动处理'
        if stop.wait(2.5 if phase in ('enter','confirm','back') else .85):return '满仓处理已停止'
        if phase=='back':return ''
        if phase=='enter':phase='pick'
        elif phase=='pick':
            if selected<n:selected+=1
            else:phase='confirm'
        elif phase=='confirm':phase='result'
        elif phase=='result':
            info('已核对种火变还结果，预设数量 %d',n)
            phase='back'
    return '满仓处理步数超限'
