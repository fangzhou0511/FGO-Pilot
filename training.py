"""Single-batch EXP-only guard. Returns actions; never interacts with the game."""
import re
import unicodedata
from pathlib import Path

import cv2 as cv
import numpy as np


def _read(path):
    if not path.is_file():
        return None
    image = cv.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1)
    if image is None or abs(image.shape[1]/image.shape[0]-16/9) > .025:
        return None
    return cv.resize(image,(768,432),interpolation=cv.INTER_AREA)


def _count(im, ref, confirm):
    """All filled tiles must be locally calibrated EXP. Reject partial matches."""
    if confirm:
        area = im[103:221,110:654]
        scores = cv.matchTemplate(area,ref,cv.TM_CCOEFF_NORMED)
        peaks = (scores == cv.dilate(scores,np.ones((31,31),np.uint8))) & (scores>.89)
        ys,xs = np.where(peaks)
        remaining = area.max(2)>155
        for y,x in zip(ys,xs):
            remaining[max(0,y-5):y+53,max(0,x-5):x+47] = False
        return len(xs) if remaining.sum()<28 and 1<=len(xs)<=20 else -1
    count = 0
    for y in (141,200):
        for col in range(10):
            x = round(260+52.5*col)
            region = im[y-28:y+28,x-25:x+25]
            if cv.matchTemplate(region,ref,cv.TM_CCOEFF_NORMED).max()>.89:
                count += 1
            elif (region[6:-6,6:-6].max(2)>153).sum()>30:
                return -1
    return count


def _amount(rows, y):
    for text,x,cy in rows:
        if not (386<x<550 and abs(cy-y)<=7):
            continue
        m = re.fullmatch(r'(?:持有量子:?)?([0-9][0-9,.]*)',text)
        if m:
            return int(re.sub('[.,]','',m[1]))
    return None


def _levels(rows, cap, right=False):
    for text,x,y in rows:
        if not (275<=y<=297 and (525<x<624 if right else 240<x<360)):
            continue
        # In this font the slash between yellow digits and the cap often
        # becomes a narrow 1. Only accept the already-known denominator.
        match = re.fullmatch(r'(?:等级)?(\d{1,3})[/1]'+str(cap), text)
        if match and 1 <= int(match[1]) <= cap:
            return int(match[1])
    return None


class TrainingSession:
    """Do not carry a session across restarts. One action maximum per fresh frame."""
    def __init__(self, level, target_level, max_level, *, samples=None):
        self.level, self.target_level, self.max_level = level,target_level,max_level
        self.phase, self.reason = 'selected',''
        self.count = self.qp = self.projected = self.balance = None
        self._portrait = None
        self._closed = False
        if not 1<=level<=max_level<=120 or not level<target_level<=120:
            self._stop('等级无效或已经达到目标')
            return
        if target_level < max_level:
            self._stop('大成功可能超过指定等级，本批次不消耗素材')
            return
        folder = Path(samples) if samples else Path(__file__).resolve().parent/'samples'
        a,b = _read(folder/'frame310.png'),_read(folder/'frame311.png')
        if a is None or b is None:
            self._stop('缺少本机五星经验卡标定图')
            return
        self._exp = a[117:164,239:281].copy()
        self._confirm = b[110:156,122:164].copy()
        if (_count(a,self._exp,False)!=20 or _count(b,self._confirm,True)!=20
                or self._exp.std()<25 or self._confirm.std()<25):
            self._stop('经验卡标定图不完整')

    def _stop(self, reason):
        self.phase,self.reason = 'blocked',reason
        return []

    def step(self, rows, im):
        if self.phase in ('done','blocked'):
            return []
        if im is None or im.shape != (432,768,3):
            return self._stop('画面尺寸不符')
        rows = [(unicodedata.normalize('NFKC',s).replace(' ',''),x,y) for s,x,y in rows]
        text = '|'.join(s for s,x,y in rows)
        if re.search('圣晶|灵基变还|支付|购买|出售|兑换|灵衣|圣杯|芙芙|解除锁定|技能强化',text):
            return self._stop('发现非经验强化操作')
        if not rows:
            return []

        def near(label,x,y):
            return any(s==label and abs(x-u)<40 and abs(y-v)<16 for s,u,v in rows)

        current = _levels(rows,self.max_level)
        if self.phase == 'result':
            if '经验值溢出' in text and near('关闭',384,338) and not self._closed:
                self._closed = True
                return [('关闭经验溢出提示',384,338)]
            if '请点击游戏界面' in text and '强化结果' in text:
                return [('继续强化结算',383,405)]
            if near('从者强化',692,21) and current is not None and current > self.level:
                self.level = current
                self.phase = 'done'
                self.reason = f'本批次完成，当前{current}级'
            return []
        if self.phase == 'selected':
            if not (near('从者强化',692,21) and '强化用素材' in text and
                    '请选择想在强化时使用的卡牌' in text and near('推荐选择',654,101)):
                return []
            if current != self.level or _count(im,self._exp,False)!=0:
                return self._stop('起始等级或空素材槽不符')
            self._portrait = im[95:325,21:99].copy()
            self.phase = 'recommend'
            return [('选择推荐经验卡',654,101)]
        if self.phase == 'recommend':
            if '推荐素材选择' not in text:
                return []
            if not ('经验值' in text and near('执行',504,379) and near('关闭',264,379)
                    and near('关',479,263)):
                return self._stop('推荐选项未确认仅经验卡且自动配置关闭')
            self.phase = 'preview'
            return [('执行推荐经验卡',504,379)]
        if self.phase == 'preview':
            if '推荐素材选择' in text or not near('强化',684,404):
                return []
            if not ('强化结果' in text and '强化用素材' in text and '请点击' in text):
                return []
            if current != self.level or cv.absdiff(im[95:325,21:99],self._portrait).mean()>12:
                return self._stop('强化对象变更')
            self.projected = _levels(rows,self.max_level,True)
            if self.projected is None or not current < self.projected <= self.target_level:
                return self._stop('预览等级未确认或越界')
            self.count = _count(im,self._exp,False)
            self.qp,self.balance = _amount(rows,390),_amount(rows,416)
            if self.count<=0 or self.balance is None or not self.qp or self.qp>self.balance:
                return self._stop('未逐张匹配经验卡或量子不足')
            self.phase = 'confirm'
            return [('预览经验强化',684,404)]
        if self.phase == 'confirm':
            if '是否进行强化合成' not in text:
                return []
            if not (near('从者强化',384,84) and near('决定',504,354) and near('取消',266,354)
                    and _amount(rows,240)==self.qp and _amount(rows,261)==self.balance
                    and _count(im,self._confirm,True)==self.count
                    and cv.absdiff(im[95:325,21:99],self._portrait).mean()<12):
                return self._stop('确认页的从者、素材、量子或控件与预览不符')
            self.phase = 'result'
            return [('确认仅经验卡强化',504,354)]
        return []
