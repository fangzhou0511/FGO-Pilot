"""Data-only CN event guides. No web fetch, expressions, tap coordinates or shell."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from session_state import save
from settings import LOCAL

CN = timezone(timedelta(hours=8))
CLASSES = ('', 'saber','archer','lancer','rider','caster','assassin','berserker',
           'ruler','avenger','moonCancer','alterEgo','foreigner','pretender','beast','shielder')
DANGER = re.compile('圣[晶品]|晶石|聖晶|交换|兑换|购买|支付|充值|召唤|消耗道具|账号|复活|续关|重置|确认|删除|使用果实|关闭|返回|撤退|取消|菜单|决定')


def _text(s, limit=60):
    if not isinstance(s, str) or not s.strip() or len(s)>limit or not s.isprintable():
        raise ValueError('攻略字段不能为空、过长或含控制字符')
    return s.strip()


def _name(s):
    s = _text(s)
    if len(s)<2 or DANGER.search(s) or not re.search(r'[\u3400-\u9fffA-Za-z]',s):
        raise ValueError('关卡或入口名称无效')
    return s


def _int(n, cap):
    if type(n)!=int or not 1<=n<=cap:
        raise ValueError(f'攻略数值应在 1 至 {cap} 之间')
    return n


def _date(s):
    try:
        return datetime.strptime(_text(s), '%Y-%m-%d %H:%M').replace(tzinfo=CN)
    except ValueError:
        raise ValueError('请用北京时间 YYYY-MM-DD HH:MM') from None


def _record(obj, required, optional=()):
    if not isinstance(obj,dict) or not set(required)<=obj.keys()<=set(required)|set(optional):
        raise ValueError('攻略字段缺失或含不支持的字段，请对照示例')


def validate(g):
    _record(g, ('id','version','name','server','start','end','sources','stages'))
    if g['server']!='CN' or not re.fullmatch('[a-z0-9][a-z0-9_-]{1,39}',_text(g['id'])):
        raise ValueError('仅支持国服 CN，编号须用小写字母、数字、短横线或下划线')
    _int(g['version'],999999)
    _name(g['name'])
    start,end=_date(g['start']),_date(g['end'])
    if not start<end<=start+timedelta(days=120):
        raise ValueError('请检查活动起止时间，最长 120 天')
    if not isinstance(g['sources'],list) or not 1<=len(g['sources'])<=8:
        raise ValueError('必须注明攻略来源')
    for source in g['sources']:
        url=urlsplit(_text(source,600))
        if url.scheme!='https' or not url.hostname or url.username is not None or '\\' in source:
            raise ValueError('来源必须是 HTTPS 链接')
    if not isinstance(g['stages'],list) or not 1<=len(g['stages'])<=50:
        raise ValueError('攻略需要 1 至 50 个关卡')
    ids=set()
    names=set()
    for s in g['stages']:
        _record(s, ('id','quest','ap','target','enemy','drops','strategy'),
                ('opens','closes','spot','support','requires'))
        if not re.fullmatch('[a-z0-9][a-z0-9_-]{0,39}',_text(s['id'])) or s['id'] in ids:
            raise ValueError('关卡编号无效或重复')
        ids.add(s['id'])
        key=(_name(s.get('spot',g['name'])),_name(s['quest']))
        if key in names:
            raise ValueError('同一地点存在同名关卡')
        names.add(key)
        if not start<=_date(s.get('opens',g['start']))<_date(s.get('closes',g['end']))<=end:
            raise ValueError('关卡窗口超出活动期限')
        _int(s['ap'],99)
        _text(s['strategy'],500)
        if 'requires' in s:_text(s['requires'],200)
        if (s['target'] not in ('aoe','single') or s['enemy'] not in CLASSES
                or s.get('support','auto') not in ('auto','aoe','single','castoria')):
            raise ValueError('关底类型、职阶或助战策略无效')
        if not isinstance(s['drops'],list) or not 1<=len(s['drops'])<=15:
            raise ValueError('缺少掉落物')
        for item in s['drops']:_text(item,40)
    return g


def window(g,s,now=None):
    now=now or datetime.now(CN)
    if now<_date(s.get('opens') or g['start']):return '尚未开放'
    if now>=_date(s.get('closes') or g['end']):return '已结束'
    return '开放中'


class Guides:
    def __init__(self,folder=LOCAL):
        self.path=Path(folder)/'event_guides.json'

    def read(self):
        return json.loads(self.path.read_text('utf8')) if self.path.exists() else {}

    def preview(self,g,now=None):
        validate(g)
        old=self.read().get(g['id'])
        return dict(guide=g,previous=old['version'] if old else 0,
                    windows={s['id']:window(g,s,now) for s in g['stages']})

    def update(self,g):
        data=self.read()
        result=self.preview(g)
        if g['version']<=result['previous']:
            raise ValueError('攻略版本没有增加，拒绝覆盖')
        if len(data)>=60 and g['id'] not in data:
            raise ValueError('最多保存 60 项活动')
        data[g['id']]=g
        self.path.parent.mkdir(exist_ok=True,parents=True)
        save(self.path,data)
        return result

    def task(self,request,now=None):
        g=self.read().get(request.get('event'))
        if not g or validate(g)['version']!=request.get('version'):
            raise ValueError('活动攻略已变化，请重新预览')
        s=next((s for s in g['stages'] if s['id']==request.get('stage')),None)
        if not s:raise ValueError('没有此活动关卡')
        state=window(g,s,now)
        if state!='开放中':raise ValueError('所选活动关卡'+state)
        return dict(kind='event',entry=g['name'],id=g['id']+'/'+s['id'],
                    quest=s['quest'],chapter=g['name'],spot=s.get('spot',''),
                    ap=s['ap'],target=s['target'],enemy=s['enemy'],
                    support=s.get('support','auto'),runs=_int(request.get('runs'),999),
                    resource='、'.join(s['drops']),reason=s['strategy'],requires=s.get('requires',''),
                    opens=s.get('opens',g['start']),closes=s.get('closes',g['end']),
                    version=g['version'],sources=g['sources'])
