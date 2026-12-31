"""Read-only FGO CN route planner. Running --build explicitly refreshes local data.

Sources: Atlas Academy (https://atlasacademy.io/about-us/, ODC-By 1.0 for
their collected data), CN nice_servant, nice/CN/war, JP quest drop estimates,
and https://github.com/chaldea-center/chaldea-data (dist/questPhases.*.json).
The CN names and AP costs identify a route. JP drop rates estimate runs only.
No account information or search parameters are transmitted. The MAA combat
manual informed the separation of run limits from stock targets.
"""
from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import json
from math import ceil
from pathlib import Path
import re
import unicodedata

DATA = Path(__file__).resolve().with_name('routine_data.json')
LEVELS = ('初级','中级','上级','超级','极级')
CLASSES = dict(zip('剑弓枪骑术暗狂',('saber','archer','lancer','rider','caster','assassin','berserker')))
CLASS_ID = {100:'saber',101:'lancer',102:'archer',103:'rider',104:'caster',105:'assassin',
            106:'berserker',107:'shielder',108:'ruler',109:'alterEgo',110:'avenger',
            115:'moonCancer',117:'foreigner',120:'pretender'}
CLASS_WORDS = {'剑士':'剑','弓兵':'弓','枪兵':'枪','骑兵':'骑','魔术师':'术','暗杀者':'暗',
               '杀':'暗','狂战士':'狂', **{c:c for c in CLASSES}}
STONES = {6000:'之辉石',6100:'之魔石',6200:'之秘石',7000:'阶银棋',7100:'阶金像'}
DAYS = (4,1,2,4,5,3,3)
PAIRS = ('暗·枪','骑·剑','术·弓','枪·暗','剑·骑','弓·术','随机')
NAMES = {704300:['水伊吹','泳装伊吹','泳装伊吹童子','狂伊吹','水伊吹童子'],
         104600:['剑伊吹'], 501900:['诸葛孔明','孔明','韦伯'], 700700:['大公','狂大公','弗拉德'],
         100100:['棉被王','呆毛王','蓝呆','剑呆'], 301300:['师匠','枪斯卡哈'],
         602400:['泳装斯卡哈','杀师匠'], 503900:['CBA','丝卡蒂','术斯卡蒂'],
         504500:['术呆','C呆','卡斯特'], 704700:['狂呆','泳装卡斯特'],
         3300200:['兽艾蕾','水艾蕾','埃列什基伽勒(Beast)','太空埃列什基伽勒'],303200:['枪艾蕾'],
         704000:['狂摩根','摩根陛下']}
ALIASES = {'钱':'QP','量子':'QP','宝物库':'QP','宝物库之门':'QP','打开宝物库之门':'QP',
           '狗粮':'种火','丸子':'种火','丸子种火':'种火','种火集结':'种火','搜集种火':'种火',
           '凶骨':'祸骨','骨头':'祸骨','骨':'祸骨','尘':'虚影之尘','灰尘':'虚影之尘',
           '英雄证':'英雄之证','证':'英雄之证','龙牙':'龙之牙','锁链':'愚者之锁',
           '贝壳':'追忆的贝壳','鬼灯':'鬼炎鬼灯','灯':'封魔之灯','爪子':'混沌之爪',
           '心脏':'蛮神心脏','齿轮':'无间齿轮','书页':'禁断书页','羽毛':'凤凰羽毛',
           '八连':'八连双晶','锁':'愚者之锁','提灯':'鬼魂提灯','黑油':'黑兽脂'}
STAR_EXP = {'睿智的种火':1000,'睿智的灯火':3000,'睿智的大火':9000,'睿智的猛火':27000,'睿智的业火':81000}
CN = timezone(timedelta(hours=8))


def _norm(value):
    return re.sub(r'[\s·・･\[\]【】〔〕()（）<>《》「」『』]', '', unicodedata.normalize('NFKC',str(value))).lower()


def _num(value,low=0,high=10**12):
    if type(value)!=int or not low<=value<=high:
        raise ValueError(f'数值应在 {low} 至 {high} 之间')
    return value


def _class(value):
    if not value or value in ('自动','全部'):return ''
    text=_norm(value).removesuffix('阶')
    name=CLASSES.get(CLASS_WORDS.get(text))
    if name:return name
    matches=[s for s in (*CLASS_ID.values(),'beast','beastEresh','unBeastOlgaMarie') if _norm(s)==text]
    if not matches:raise ValueError('未知职阶 '+str(value))
    return matches[0]


def _day():
    return (datetime.now(CN)-timedelta(hours=4)).isoweekday()


def _pairs(flat):
    return dict(zip(flat[::2],flat[1::2]))


def _daily():
    """CN /nice/CN/war/1002, weekdays bit 1 = Sunday, bit 2 = Monday."""
    all_days=list(range(1,8))
    for i,diff in enumerate(LEVELS):
        ap=(10,20,30,40,40)[i]
        for j,label in enumerate((*PAIRS,'QP',*CLASSES)):
            gems=j>=8
            level=((10,25,40,60,80) if gems else (5,10,25,40,60))[i]
            if gems:
                k='剑弓枪狂骑术暗'.index(label)
                qid=94006801+4*k+i if i<4 else 94066101+'弓枪狂骑术暗剑'.index(label)
                days=[DAYS[j-8],6,7]
                name=label+'之修炼场'
                category='修炼场'
                tags=[name,name.replace('暗','杀')]
                enemy=CLASSES[label]
                icon=label+'阶'
            elif label=='QP':
                qid=94061636+i
                name='打开宝物库之门'
                category='宝物库之门'
                tags=[name,'宝物库之门']
                enemy='caster'
                icon='宝物库'
                days=all_days
            else:
                qid=94061601+5*j+i
                name='搜集种火<'+label+'篇>'
                category='种火集结'
                tags=['搜集种火','种火集结']
                enemy='' if label=='随机' else CLASSES[label[0]]
                icon=label
                days=[(1,2,3,4,5,2,6)[j],6,7] if j!=6 else [6,7]
            options={name,name.replace('暗','杀')}
            if not gems and label!='QP':
                options.update(s.replace('搜集种火','种火集结') for s in list(options))
            aliases=sorted({prefix+s+' '+diff for s in options for prefix in ('','每日替换 ')})
            quest=('' if label=='QP' else '每日替换 ')+name+' '+diff
            yield dict(id=str(qid),kind='daily',quest=quest,aliases=aliases,chapter='每日任务',
                       chapter_aliases=['每日任务'],war=1002,entry='迦勒底之门',entry_aliases=['迦勒底之门'],spot='',
                       category=category,category_aliases=sorted(set(tags)),difficulty=diff,
                       recommend_level=level,icon=icon,days=days,enemy=enemy,target='aoe',ap=ap)


def _free(data):
    for qid,war,spot,title,ap,level,phase,enemy,count,drops,profile in data['free']:
        long=data['chapters'][str(war)]
        chapter=long.split()[-1]
        # Short labels also occur in the terminal's chapter carousel.
        if war in (105,203,303,308):chapter={105:'北美神话大战',203:'下总国',303:'人智统合真国',308:'阿瓦隆'}[war]
        yield dict(id=str(qid),kind='free',quest=title,aliases=[title],war=war,chapter=chapter,
                   chapter_aliases=sorted({long,chapter,long.split()[0]}-{'Lostbelt'}),
                   entry='主线记录',entry_aliases=['主线物语记录','主要记录 '+('1' if war<200 else '1.5' if war<300 else '2')],
                   spot=spot,category='自由关卡',category_aliases=['Free Quest'],difficulty='',
                   recommend_level=level,icon='自由关卡',days=list(range(1,8)),
                   enemy=CLASS_ID.get(enemy,''),target='single' if count==1 else 'aoe',ap=ap,
                   _drops=_pairs(drops),_enemies=[frozenset(data['traits'][v]) for v in profile])


def _raw():
    return _load(DATA,DATA.stat().st_mtime_ns if DATA.is_file() else None)


@lru_cache(2)
def _load(path,modified):
    raw=json.loads(path.read_text('utf-8-sig')) if modified else _starter()
    if raw['schema']!=1:raise ValueError('请更新关卡资料')
    raw['items']={int(k):v for k,v in raw['items'].items()}
    for offset,part in STONES.items():
        for i,c in enumerate(CLASSES,1): raw['items'][offset+i]=c+part
    raw['routes']=[*_daily(),*_free(raw)]
    raw['labels']={v:k for k,v in raw['items'].items()}
    raw['available']={k for q in raw['routes'] for k in q.get('_drops',{})}
    raw['short']=modified is None
    return raw


def _public(task):
    return {k:list(v) if isinstance(v,list) else v for k,v in task.items() if not k.startswith('_')}


def catalog():
    data=_raw()
    mats=[name for k,name in data['items'].items() if k in data['available'] or k//100*100 in STONES]
    return dict(resources=['QP','种火',*sorted(mats)],difficulties=list(LEVELS),
                servants=[dict(id=str(uid),name=name,class_name=cls,rarity=stars,
                               aliases=NAMES.get(uid,[])[:],max_level=caps[-1])
                          for uid,name,cls,stars,caps,_ in data['servants']],
                quests=[_public(t) for t in data['routes']],limited=data['short'])


def _resolve(data,text,cls=''):
    if not isinstance(text,str) or not _norm(text):raise ValueError('请输入资源名称')
    text=unicodedata.normalize('NFKC',text).strip()
    if text.startswith('杀'):text='暗'+text[1:]
    if text in ('辉石','魔石','秘石','银棋','金像','技能石','修炼场'):
        label=next((c for c,v in CLASSES.items() if v==cls),None)
        if not label:raise ValueError('请指定修炼场职阶')
        if text in ('技能石','修炼场'):return label+'之修炼场'
        text=label+text
    for v in STONES.values():
        if text[0] in CLASSES and text[1:].removeprefix('阶').removeprefix('之')==v[1:]:
            text=text[0]+v
    if text.lower()=='qp':return 'QP'
    if text.lower()=='exp':return 'EXP'
    return ALIASES.get(text,text)


def _source(data,resource,req,weekday):
    difficulty=req.get('difficulty','') if req['kind']=='resource' else ''
    if difficulty in ('自动','推荐'):difficulty=''
    if difficulty and difficulty not in LEVELS:raise ValueError('未知难度')
    cls=_class(req.get('class_name','')) if req['kind']=='resource' else ''
    daily=data['daily']
    routes=data['routes']
    if resource=='QP':
        q=next(t for t in routes if t['category']=='宝物库之门' and t['difficulty']==(difficulty or '极级'))
        return q,daily[q['id']][0],'QP'
    if resource in ('种火',*STAR_EXP):
        if resource in STAR_EXP and resource not in ('睿智的业火','睿智的猛火'):
            raise ValueError('低星种火掉落无法单独保证')
        diff=difficulty or ('超级' if resource=='睿智的猛火' else '极级')
        if resource in STAR_EXP and diff!=('极级' if resource=='睿智的业火' else '超级'):
            raise ValueError('难度与指定种火等级不匹配')
        group=[t for t in routes if t['category']=='种火集结' and t['difficulty']==diff]
        if cls in CLASSES.values() and cls!='berserker':
            letter=next(c for c,v in CLASSES.items() if v==cls)
            group=[q for q in group if letter in q['icon']]
        q=min(group,key=lambda q:(weekday not in q['days'],q['icon']=='随机',q['id']))
        return q,daily[q['id']][0],'EXP'
    stone=data['labels'].get(resource,0)
    if stone//100*100 in STONES or resource.endswith('修炼场') and resource[0] in CLASSES:
        letter=resource[0]
        if resource not in (letter+'修炼场',letter+'之修炼场') and not stone:
            raise ValueError('修炼场标题不明确')
        if cls and cls!=CLASSES[letter]:raise ValueError('材料和职阶不一致')
        diff=difficulty or {60:'初级',61:'上级',62:'极级',70:'初级',71:'极级'}.get(stone//100,'极级')
        q=next(t for t in routes if t['category']=='修炼场' and t['difficulty']==diff and t['enemy']==CLASSES[letter])
        expected=_pairs(daily[q['id']]).get(stone,0)/10000 if stone else 1
        if not expected:raise ValueError(f'{q["quest"]} 没有可核验的 {resource} 掉落')
        return q,expected,'个'
    if resource=='传承结晶':raise ValueError('传承结晶没有常驻可重复刷取的关卡')
    if stone not in data['available']:raise ValueError('暂无已核实掉落关卡 '+resource)
    opts=[q for q in routes if q.get('_drops',{}).get(stone) and q['war']<=req.get('max_war',999)]
    if not opts:raise ValueError('已开放章节内暂无可用关卡 '+resource)
    q=min(opts,key=lambda q:q['ap']/q['_drops'][stone])
    return q,q['_drops'][stone]/10000,'个'


def _servant(data,req,roster):
    query=_norm(req.get('servant',''))
    if not query:raise ValueError('请指定从者')
    cls=_class(req.get('class_name',''))
    choices=[s for s in data['servants'] if (not cls or s[2]==cls)
             and query in {str(s[0]),_norm(s[1]),*map(_norm,NAMES.get(s[0],()))}]
    if not choices:raise ValueError('未找到从者，请检查名字、职阶或更新资料')
    if len(choices)>1:raise ValueError('同名从者，请补充职阶或使用专属别名')
    uid,name,cls,stars,caps,costs=choices[0]
    if hasattr(roster,'entries'):roster=roster.entries()
    matches=[s for s in (roster or []) if isinstance(s,dict) and s.get('class_name')==cls
             and _norm(s.get('name','')) in {_norm(name),*map(_norm,NAMES.get(uid,()))}]
    record=matches[0] if len(matches)==1 else {}
    current=req.get('level',record.get('level'))
    if current is None and 'target_level' in req:raise ValueError('请填写当前等级，或先识别唯一对应的从者')
    if current is None and 'target_skills' not in req:raise ValueError('请填写等级或技能目标')
    level=_num(current if current is not None else caps[-1],1,caps[-1])
    target=_num(req.get('target_level',level),level,caps[-1])
    if 'target_level' not in req and 'target_skills' not in req:
        raise ValueError('请指定等级或技能目标')
    skills=req.get('skills',record.get('skills'))
    goals=req.get('target_skills')
    if goals is not None:
        if not all(isinstance(v,(tuple,list)) and len(v)==3 for v in (skills,goals)):
            raise ValueError('技能目标需要同时提供三个当前技能等级')
        for a,b in zip(skills,goals):_num(b,_num(a,1,10),10)
    needed=Counter()
    def add(index):
        recipe=data['recipes'][costs[index]]
        needed['QP']+=recipe[0]*100
        for item,n in _pairs(recipe[1:]).items():needed[data['items'][item]]+=n
    # Ascending at the exact level cap is optional. Prefer explicit status
    # or the observed level ceiling, otherwise present the conservative cost.
    asc=next(i for i,v in enumerate(caps) if level<=v)
    known=record.get('max_level')
    if 'ascension' in req:asc=_num(req['ascension'],0,4)
    elif known in caps and record.get('level')==level:asc=caps.index(known)
    if level>caps[asc] or (asc and level<caps[asc-1]):raise ValueError('当前等级与灵基再临阶段不一致')
    end=next(i for i,v in enumerate(caps) if target<=v)
    for stage in range(asc,end):add(stage)
    if goals is not None:
        for a,b in zip(skills,goals):
            for step in range(a,b):add(3+step)
    if target>level:
        needed['种火']=data['exp'][target-1]-data['exp'][level-1]
    return needed,dict(id=str(uid),name=name,class_name=cls,level=current,target_level=target if current else None,
                       ascension=asc,skills=skills,target_skills=goals)


# Arrays are alternatives. Different categories on the same line are ANDed
# for one and the same enemy, not counted on independent defeated groups.
TRAITS={'男性':1,'女性':2,'从者':1000,'人类':1001,'死灵':1002,'魔兽':1004,
        '士兵':1100,'亚马逊人':1101,'骷髅兵':1102,'骷髅':1102,'僵尸':1103,
        '幽灵':1104,'自动人偶':1105,'魔偶':1106,'魔导书':1107,'人工生命体':1108,
        '双足飞龙':1117,'恶魔':1119,'影从者':1122,'鬼':1132,'人类威胁':1172,
        '妖精':1177,'神性':2000,'人型':2001,'人形':2001,'龙':2002,'罗马':2004,
        '猛兽':2005,'骑乘':2009,'魔性':2019,'超巨大':2076,'王':2113,'巨人':2666,
        '机械':2781,'神灵':2797,'天':200,'地':201,'人':202,'星':203,
        '秩序':300,'混沌':301,'中立':302,'善':303,'恶':304,'中庸':305}
_CLASS_TAG={v:k for k,v in CLASS_ID.items()}
_CLASS_TAG.update({k:_CLASS_TAG[CLASSES[c]] for k,c in CLASS_WORDS.items()})
_CLASS_TAG.update({'复仇者':110,'裁定者':108,'降临者':117,'月之癌':115,'他人格':109,'身披角色者':120})
_CLASS_TAG.update({k.lower():v for k,v in list(_CLASS_TAG.items()) if k.isascii()})
_RESTRICTED=re.compile('活动|限定|特异点|异闻带|助战|编入|编队|携带|队伍中|好友|召唤|登录|登陆|强化|灵基再临|牵绊|御主礼装|宝具|暴击|战斗中使用|指定关卡|特定关卡|AP消耗|消耗AP|使用道具')
_REWARDS=re.compile('以战利品|通过战利品|获得|收集|掉落')
_RATIO=re.compile(r'(?<!\d)(\d{1,5})/(\d{1,5})(?!\d)')


def _mission(text):
    s=re.sub(r'\s+','',unicodedata.normalize('NFKC',text)).replace('打倒','击败')
    s=re.sub('[A-Za-z]+',lambda m:m[0].lower() if m[0].lower() in _CLASS_TAG else m[0],s)
    ratios=_RATIO.findall(s)
    def error(why):
        return dict(text=text,kind='unknown',reason=why,remaining=0,done=False)
    if len(ratios)>1:return error('同一行包含多个进度')
    current=0
    if re.search('完成.*所有.*任务|完成.*全部.*任务|完成.*本周.*任务',s):
        return dict(text=text,kind='summary',remaining=0,done=False)
    if ratios:
        current,total=map(int,ratios[0])
        s=_RATIO.sub('',s)
        label=re.search(r'(\d{1,4})(?:个|次|骑|名|体|件|枚|场|只|位|种|关)',s)
        if label and int(label[1])!=total:return error('任务数量与进度分母不符')
    else:
        m=re.search(r'(\d{1,4})(?:个|次|骑|名|体|件|枚|场|只|位|种|关)',s)
        if not m:return error('任务数量不明')
        total=int(m[1])
    if total<1 or current>total:return error('进度不合法')
    base=dict(text=text,current=current,total=total,remaining=total-current,
              done=current==total or bool(re.search('已完成|已领取|可领取',s)))
    if base['done']:return dict(base,kind='done',remaining=0)
    s=re.sub(r'未完成|未达成|任务进度|进度|进行中','',s)
    # The standard CN exclusion refers to summoned reinforcements only.
    # Free-route traits count the fixed deck. Do not remove arbitrary qualifiers.
    s=re.sub(r'\(?(?:(?:不包括|不包含)在?战斗中被召唤的敌人|战斗中被召唤的敌人除外)\)?','',s)
    # A CN weekly mission may exclude some bosses. Restrict the count to
    # ordinary monster families instead of assuming every enemy is eligible.
    s=s.replace('BOSS','boss').replace('Boss','boss')
    no_boss=bool(re.search(r'从者(?:以及|、|和|及)部分(?:boss|首领)除外',s))
    exclude=no_boss or '从者除外' in s
    if exclude:s=re.sub(r'\(?从者(?:(?:以及|、|和|及)部分(?:boss|首领))?除外\)?','',s)
    if re.search('除外|不包括|不包含|不含',s):return error('任务排除条件未核实')
    if _RESTRICTED.search(s):return error('含有额外限制，不能仅靠选关完成')
    if _REWARDS.search(s):
        if any(x in s for x in STAR_EXP) or '种火' in s:
            if re.search(r'职阶|[「『〔](?:剑|弓|枪|骑|术|暗|杀|狂|saber|archer|lancer|rider|caster|assassin|berserker)[」』〕]',s):
                return error('指定职阶的种火掉落无法估算')
            if not ('业火' in s or '猛火' in s or '种火' in s and '睿智的' not in s):
                return error('非稳定掉落的指定低星种火')
            return dict(base,kind='loot',resources=['睿智的业火' if '业火' in s else '睿智的猛火'])
        stones=[v for v in ('辉石','魔石','秘石','银棋','金像') if v in s]
        if stones and '战利品' in s:
            resources=[]
            for part in stones:
                names=re.findall('([剑弓枪骑术暗杀狂])(?:之|阶)?'+part,s)
                if not names and not re.search('任意|职阶|技能石|各阶|全阶',s):
                    return error('战利品职阶不明')
                resources.extend(_resolve(_raw(),letter+part) for letter in (names or CLASSES))
            return dict(base,kind='loot',resources=sorted(set(resources)))
        mats=[k for k in _raw()['labels'] if k in s]
        if len(mats)==1:return dict(base,kind='loot',resources=mats)
        return error('战利品种类不明')
    if re.search('击败|击倒|消灭|讨伐|打败|击杀|击破',s):
        codes=set()
        clauses=re.findall(r'[「〔【『〈《\[]([^」〕】』〉》\]]+)[」〕】』〉》\]]',s)
        for clause in clauses:
            for word in re.split(r'[、,·/]|或',clause):
                word=word.removesuffix('职阶').removesuffix('阶').removesuffix('属性').removesuffix('之力')
                if word in TRAITS:codes.add(TRAITS[word])
                elif word in _CLASS_TAG:codes.add(_CLASS_TAG[word])
                else:return error('未收录的敌人条件 '+word)
        if not clauses:
            for word,tag in _CLASS_TAG.items():
                if word+'阶' in s or word+'职阶' in s or len(word)>1 and word in s:codes.add(tag)
            remainder=s
            for word,tag in sorted(TRAITS.items(),key=lambda item:-len(item[0])):
                if word=='从者':continue
                if word in remainder and (len(word)>1 or word+'属性' in remainder
                    or word+'特性' in remainder or word+'的敌人' in remainder or word+'之力' in remainder):
                    codes.add(tag)
                    remainder=remainder.replace(word,'')
            if not codes and re.search('特性|属性|之力|职阶|持有|拥有',s):
                return error('存在未识别的敌人条件')
        if '从者' in s:codes.add(1000)
        if not codes and not re.search(r'(?:任意|[个只名体位])敌人(?:$|[（(。])',s):return error('无法确认敌人条件')
        groups=[]
        for lo,hi in [(100,199),(200,204),(300,302),(303,308),(1,2)]:
            members=sorted(i for i in codes if lo<=i<=hi)
            if members:groups.append(members)
        rest=sorted(i for i in codes if i>=1000)
        if len(rest)>1 and '或' in s and 1000 not in rest:groups.append(rest)
        else:groups.extend([[i] for i in rest])
        if no_boss:groups.append(list(range(1100,1109)))
        return dict(base,kind='enemy',filters=groups,exclude_servants=exclude)
    if re.search('通关|完成|成功挑战',s) and re.search('关卡|副本',s):
        remainder=re.sub(r'通关|完成|成功挑战|关卡|副本|任意|任一|打开宝物库之门|宝物库之门|宝物库|'
                         r'搜集种火|种火集结|种火|未完成|未达成|累计|[「」『』〔〕【】()。.,:的]|[0-9]+(?:个|次|场)','',s)
        if remainder:
            return error('指定区域或编队任务未覆盖')
        return dict(base,kind='clear',resource='QP' if '宝物库' in s else '种火' if '种火' in s else '')
    return error('未识别任务')


def parse_weekly(text):
    if isinstance(text,str):text=text.splitlines()
    if not isinstance(text,(list,tuple)) or len(text)>100:raise ValueError('每周任务应为文本或逐行列表')
    lines=[]
    for row in text:
        if isinstance(row,(list,tuple)) and row:row=row[0]
        if not isinstance(row,str) or len(row)>500:raise ValueError('无效的任务行')
        row=row.strip()
        if not row:continue
        if lines and _RATIO.fullmatch(unicodedata.normalize('NFKC',row).replace(' ','')) and not _RATIO.search(lines[-1]):
            lines[-1]+=' '+row
        else:lines.append(row)
    return [_mission(s) for s in lines]


def _weekly(data,req,day,result):
    missions=parse_weekly(req.get('weekly',[]))
    result['missions']=missions
    valid=[m for m in missions if m['kind'] not in ('unknown','summary')]
    if not valid:raise ValueError('未识别可规划的周任务，请核对任务文字与进度')
    for mission in missions:
        if mission['kind']=='unknown':result['warnings'].append(mission['reason']+'，已跳过该条')
    active=[m for m in valid if not m['done']]
    if not active:return
    candidates={q['id']:q for q in data['routes'] if q['kind']=='free' and q['war']<=req.get('max_war',999)}
    rewards={}
    for i,m in enumerate(active):
        if m['kind']=='loot':
            for resource in m['resources']:
                try:q,rate,unit=_source(data,resource,req,day)
                except ValueError:continue
                candidates[q['id']]=q
                if unit=='EXP': rate=9 if q['difficulty']=='极级' else 7
                rewards[i,q['id']]=rewards.get((i,q['id']),0)+rate
        if m['kind']=='clear' and m['resource']:
            q,_,_=_source(data,m['resource'],dict(req,difficulty='初级'),day)
            candidates[q['id']]=q
    def credit(i,m,q):
        if m['kind']=='loot':return rewards.get((i,q['id']),0)
        if m['kind']=='clear':
            return int(not m['resource'] or m['resource']=='QP' and q['category']=='宝物库之门'
                       or m['resource']=='种火' and q['category']=='种火集结')
        return sum(all(enemy.intersection(group) for group in m['filters'])
                   and not (m['exclude_servants'] and 1000 in enemy)
                   for enemy in q.get('_enemies',()))
    yields={k:[credit(i,m,q) for i,m in enumerate(active)] for k,q in candidates.items()}
    left=[m['remaining'] for m in active]
    while any(v>0 for v in left):
        # Finish specific goals first: one ember run also counts as a clear.
        # Otherwise a cheap Fuyuki node could spend the clear quota twice.
        specific=[i for i,m in enumerate(active) if left[i]>0 and (m['kind']!='clear' or m['resource'])]
        def value(q):
            rates=yields[q['id']]
            gain=sum(min(1,rate/n) for rate,n in zip(rates,left) if n>0)
            return (any(rates[i]>0 for i in specific),bool(gain and day in q['days']),gain/q['ap'],-q['ap'],-int(q['id']))
        if not candidates:raise ValueError('没有可用的周任务关卡')
        q=max(candidates.values(),key=value)
        gains=yields[q['id']]
        covered=[i for i,n in enumerate(left) if n>0 and gains[i]>0]
        if not covered:raise ValueError('没有满足周任务全部已识别条件的可核实关卡')
        runs=min(ceil(left[i]/gains[i]) for i in covered)
        _task(result,q,runs,'周任务',day,'兼顾第'+'、'.join(str(missions.index(active[i])+1) for i in covered)+'条任务')
        left=[max(0,round(n-runs*credit,6)) for n,credit in zip(left,gains)]


def _task(result,q,runs,resource,day,reason):
    if not 1<=runs<=999:raise ValueError('估算超过单个任务 999 次上限，请分批规划')
    if resource=='周任务' and result['tasks'] and result['tasks'][-1]['id']==q['id']:
        # These are residual runs after the previous tranche was subtracted.
        prev=result['tasks'][-1]
        prev['runs']=_num(prev['runs']+runs,1,999)
        return
    # The same run can award both a gem and a class piece. A second demand
    # for the route consumes only the extra runs, not both batches in full.
    if 'servant' in result:
        for old in result['tasks']:
            if old['id']==q['id']:
                old['runs']=max(old['runs'],runs)
                old['reason']+='，兼顾'+resource+'（'+reason+'）'
                old['resource']+='、'+resource
                return
    out=dict(_public(q),runs=runs,resource=resource,reason=reason,available_today=day in q['days'])
    if not out['available_today']:
        result['warnings'].append(q['quest']+' 常规开放日为周'+'、'.join('一二三四五六日'[i-1] for i in q['days'])+'，以游戏实际显示为准')
    result['tasks'].append(out)


def plan(request,roster=None):
    result=dict(ok=False,reason='',warnings=[],tasks=[],needs=[],missions=[])
    try:
        if not isinstance(request,dict):raise ValueError('请提供任务类型')
        data=_raw()
        day=_num(request.get('weekday',_day()),1,7)
        kind=request.get('kind')
        _num(request.get('max_war',999),100,999)
        if data['short']:result['warnings'].append('仅使用基础路线，运行 routine_planner.py --build 可补全从者和素材')
        if kind=='weekly':
            _weekly(data,request,day,result)
        elif kind in ('resource','servant'):
            inv=request.get('inventory',{})
            if not isinstance(inv,dict):raise ValueError('库存应按材料名填写')
            owned=Counter()
            for item,n in inv.items():
                resource=_resolve(data,item)
                if resource not in ('种火','QP','EXP',*STAR_EXP) and resource not in data['labels']:
                    raise ValueError('库存材料名无法核实 '+str(item))
                if resource in owned:raise ValueError('库存内重复材料 '+resource)
                owned[resource]=_num(n)
            if kind=='servant':
                needed,unit=_servant(data,request,roster)
                result['servant']=unit
                if any(i not in owned for i in needed):
                    result['warnings'].append('未填写的材料库存按零计算')
                if '种火' in needed:
                    result['warnings'].append('种火按基础经验折算，不计职阶加成、大成功、当前等级内已有经验及喂卡所需 QP')
            else:
                cls=_class(request.get('class_name',''))
                name=_resolve(data,request.get('resource',''),cls)
                if 'amount' not in request:
                    q,_,_=_source(data,name,request,day)
                    _task(result,q,_num(request.get('runs',1),1,999),name,day,'按指定次数')
                    needed={}
                else:needed={name:_num(request['amount'],1)}
                if 'amount' in request and name not in ('种火','QP',*STAR_EXP) and name not in data['labels']:
                    raise ValueError('没有可核验的数量目标 '+name)
            missing=[]
            for resource,total in needed.items():
                unit='EXP' if resource=='种火' else 'QP' if resource=='QP' else '个'
                have=owned[resource]
                if unit=='EXP':
                    have=have*81000+sum(owned[k]*exp for k,exp in STAR_EXP.items())+owned['EXP']
                    if kind=='resource':total*=81000
                deficit=max(0,total-have)
                result['needs'].append(dict(resource=resource,total=total,owned=have,missing=deficit,unit=unit))
                if not deficit:continue
                try:
                    q,rate,_=_source(data,resource,request,day)
                    if resource in STAR_EXP:rate=9 if q['difficulty']=='极级' else 7
                    runs=ceil(deficit/rate)
                    _task(result,q,runs,resource,day,f'缺 {deficit} {unit}，每次预计 {rate:g} {unit}')
                except ValueError as exc:missing.append(str(exc))
            if missing:raise ValueError('，'.join(missing))
            if needed and result['tasks']:result['warnings'].append('掉落为统计估算，结算后请复核库存')
        else:raise ValueError('未知任务类型')
        result['tasks'].sort(key=lambda t:not t['available_today'])
        result['ok']=True
    except (ValueError,KeyError,OSError,TypeError,IndexError) as exc:
        result.update(ok=False,tasks=[],reason=str(exc))
    return result


def _starter():
    """Small independently usable examples, verified against Atlas CN and JP.
    Rounded daily yields are conservative approximations in this profile.
    """
    daily={}
    for q in _daily():
        i=LEVELS.index(q['difficulty'])
        if q['category']=='宝物库之门':
            rates=[(149000,335000,866000,1978000,3363000)[i]]
        elif q['category']=='种火集结':
            rates=[(19000,50000,125000,325000,729000)[i],0]
        else:
            cls=list(CLASSES.values()).index(q['enemy'])+1
            rates=[]
            for offset,row in ((6000,(12000,12000,1800,1500,1800)),(6100,(0,5000,12000,10000,10000)),
                               (6200,(0,0,800,1800,4500)),(7000,(4000,7000,9000,7000,5000)),
                               (7100,(400,1500,3800,5000,7000))):
                if row[i]:rates.extend([offset+cls,row[i]])
        daily[q['id']]=rates
    items={6503:'英雄之证',6505:'虚影之尘',6516:'祸骨',6512:'龙之牙',6522:'愚者之锁',
           6526:'追忆的贝壳',6548:'鬼炎鬼灯',6521:'黑兽脂',6507:'混沌之爪',6523:'封魔之灯',6999:'传承结晶'}
    recipes=[[1000,7007,5],[3000,7007,12,6523,5],[10000,7107,5,6521,6,6507,3],
             [30000,7107,12,6507,6,6548,5],[2000,6007,5],[4000,6007,12],[12000,6107,5],
             [16000,6107,12,6521,3],[40000,6207,5,6521,6],[50000,6207,12,6523,3],
             [100000,6523,6,6526,6],[120000,6526,18,6548,10],[200000,6999,1]]
    names={'100':'特异点F 冬木','101':'第一特异点 奥尔良','103':'第三特异点 俄刻阿诺斯',
           '105':'第五特异点 北美神话大战','106':'第六特异点 卡美洛','107':'第七特异点 巴比伦尼亚',
           '304':'Lostbelt No.4 由伽·刹多罗','307':'地狱界曼荼罗 平安京','308':'Lostbelt No.6 阿瓦隆'}
    traits=[[100,202,1002,1102,2019],[101,202,1002,1102,2019],[102,202,1002,1102,2019],
            [1,105,202,300,304,1000,2001,1122],[1,101,202,301,303,1000,2001,1122],
            [1,100,202,1001,2001],[1,101,202,1001,2001],[1,102,202,1001,2001],[201,2002,103]]
    routes=[
        [93000001,100,'未确认坐标Ｘ－Ａ','宅邸残迹',3,1,3,100,2,[6516,885],[0]*3],
        [93000003,100,'未确认坐标Ｘ－Ｃ','大桥',4,2,3,100,3,[6516,2307],[0]*4+[1]*3],
        [93000006,100,'未确认坐标Ｘ－Ｆ','烧尽崩塌的校舍',6,8,3,105,2,[6505,888,6516,1994],[0]*3+[2]*3+[3,4]],
        [93000101,101,'栋雷米','贞德诞生之地',7,10,3,100,3,[6503,2250],[6]*2+[5]*5],
        [93000301,103,'海盗船','私掠船团',12,28,3,100,3,[6503,6912],[5]*4+[7]*5],
        [93000306,103,'翼龙之岛','龙群的乐园',14,38,3,103,3,[6512,6010],[8]*8],
        [93000512,105,'夏洛特','淘金热',20,70,3,106,3,[6503,5622,6505,7969],[]],
        [93000603,106,'死之荒野','热血沸腾的狂宴',19,64,3,106,2,[6522,7433],[]],
        [93000708,107,'观测所','母亲之海',21,76,3,100,2,[6526,4741],[]],
        [93030503,304,'隐遁窟','冥想的岩室',21,74,3,105,3,[6521,2355],[]],
        [93030813,307,'三条三坊','鬼之游乐场',21,80,3,106,2,[6548,1364],[]],
        [93000509,105,'得梅因','监视据点',18,56,3,101,1,[6507,2088],[]],
        [93031002,308,'索尔兹伯里','星光圣堂',21,74,3,104,3,[6523,2308],[]]]
    return dict(schema=1,chapters=names,traits=traits,free=routes,daily=daily,items=items,recipes=recipes,
                servants=[[704300,'伊吹童子','berserker',5,[50,60,70,80,90],list(range(13))]],
                exp=[100*(lv-1)*lv*(lv+1)//6 for lv in range(1,91)])

def _compile(servants,wars,phases,daily):
    """Extract numerical costs, names, routing keys and enemy predicates only."""
    items,recipes,index,units={},{},{},[]
    exp=None
    for s in sorted(servants,key=lambda a:a['collectionNo']):
        if s['type']!='normal' or len(s['ascensionMaterials'])!=4 or len(s['skillMaterials'])!=9:
            continue
        if s['id']==704300:exp=s['expGrowth'][:90]
        stages=[]
        for key in ('ascensionMaterials','skillMaterials'):
            for _,step in sorted(s[key].items(),key=lambda pair:int(pair[0])):
                if step['qp']%100:raise ValueError('QP 单位变化，取消更新')
                row=[step['qp']//100]
                for item in step['items']:
                    code=item['item']['id']
                    items[code]=item['item']['name']
                    row.extend((code,item['amount']))
                stages.append(index.setdefault(tuple(row),len(index)))
        caps=[limit['lvMax'] for limit in s['limits'][:5]]
        if len(caps)!=5 or len(stages)!=13:raise ValueError('再临数据不完整')
        units.append([s['id'],s['name'],s['className'],s['rarity'],caps,stages])
    if not exp or len(units)<400:raise ValueError('国服从者表不完整')
    recipes=list(index)
    titles={}
    free_meta={}
    for war in wars:
        w=war['id']
        titles[str(w)]=war['longName'].replace('\n',' ')
        for spot in war['spots']:
            for q in spot['quests']:
                if q['type']=='free' and q['afterClear']=='repeatLast':
                    free_meta[q['id']]=(w,spot['name'],q['name'],q['consume'],
                                         int(q['recommendLv']),max(q['phases']))
    allowed=set(TRAITS.values())|set(CLASS_ID)
    profiles={}
    free=[]
    for q in sorted(phases,key=lambda phase:phase['id']):
        key=q['id']
        if key not in free_meta:continue
        w,spot,title,ap,level,phase=free_meta[key]
        if q['phase']!=phase or q['consume']!=ap:continue
        enemies=[]
        for stage in q['stages']:
            final=[e for e in stage.get('enemies',[]) if e.get('deck','enemy')=='enemy']
            for e in final:
                traits=tuple(sorted(t['id'] for t in e['traits'] if t['id'] in allowed))
                enemies.append(profiles.setdefault(traits,len(profiles)))
        if not enemies or not final:continue
        lead=max(final,key=lambda x:x['hp'])
        enemy=next((t['id'] for t in lead['traits'] if t['id'] in CLASS_ID),0)
        rates=[]
        for d in q.get('drops',[]):
            code=d['objectId']
            if code not in items or not 6500<=code<6999 or d.get('runs',0)<100:continue
            rate=round(d.get('dropCount',0)*d.get('num',1)*10000/d['runs'])
            if rate:rates.extend([code,rate])
        free.append([key,w,spot,title,ap,level,phase,enemy,len(final),rates,sorted(enemies)])
    if len(free)<200:raise ValueError('自由关卡数据不完整')
    return dict(schema=1,chapters=titles,items=items,exp=exp,servants=units,recipes=recipes,
                traits=list(profiles),free=free,daily=daily)


def build(source=None):
    """Network is used only here. No network call contains a player's search or roster."""
    from concurrent.futures import ThreadPoolExecutor
    import tempfile
    from time import sleep
    from urllib.request import urlopen
    atlas='https://api.atlasacademy.io/'
    def get(url):
        for attempt in range(3):
            try:
                with urlopen(url,timeout=90) as response:return json.load(response)
            except (OSError,ValueError):
                if attempt==2:raise
                sleep(2**attempt)
    def fetch_war(number):
        return get(atlas+'nice/CN/war/'+str(number))
    gate=fetch_war(1002)
    listed={q['id']:q for spot in gate['spots'] for q in spot['quests']}
    def fetch_daily(route):
        i=route['id']
        cn=listed[int(i)]
        days=next((r['targetId'] for r in cn['releaseConditions'] if r['type']=='weekdays'),254)
        if (_norm(cn['name'])!=_norm(route['quest']) or cn['consume']!=route['ap']
                or int(cn['recommendLv'])!=route['recommend_level']
                or days!=sum(2<<(d%7) for d in route['days'])):
            raise ValueError('国服每日任务标题、开放日、等级或 AP 已变更 '+i)
        q=get(atlas+'nice/JP/quest/'+i+'/1')
        if q['id']!=int(i) or not q.get('drops'):raise ValueError('无统计 '+i)
        if route['category']=='修炼场':
            values=[n for d in q['drops'] if d['objectId']//100*100 in STONES
                    for n in (d['objectId'],round(d['dropExpected']*10000))]
        elif route['category']=='宝物库之门':
            values=[round(sum(d['num']*d['dropExpected'] for d in q['drops'] if d['objectId']==1))]
        else:
            rows=[d for d in q['drops'] if d['type']=='servant' and 9700000<=d['objectId']<9710000]
            xp=[0,*STAR_EXP.values()]
            values=[round(sum(xp[d['objectId']%1000//100]*d['dropExpected'] for d in rows)),
                    round(sum(d['dropExpected'] for d in rows if d['objectId']%1000>=300)*1000)]
        if not values or values[0]<=0:raise ValueError('统计不完整 '+i)
        return i,values
    servants=(json.loads(Path(source).read_text('utf-8-sig')) if source else
              get(atlas+'export/CN/nice_servant.json'))
    phases=[]
    for i in (1,2,3):
        phases+=get(f'https://raw.githubusercontent.com/chaldea-center/chaldea-data/main/dist/questPhases.{i}.json')
    with ThreadPoolExecutor(3) as pool:
        wars=list(pool.map(fetch_war,[*range(100,108),*range(201,205),*range(301,309)]))
        daily=dict(pool.map(fetch_daily,_daily()))
    raw=_compile(servants,wars,phases,daily)
    # A network or format failure must leave the previous complete cache intact.
    stream=tempfile.NamedTemporaryFile(dir=DATA.parent,delete=False,mode='w',encoding='utf8')
    temp=Path(stream.name)
    try:
        with stream:json.dump(raw,stream,ensure_ascii=False,separators=(',',':'))
        temp.replace(DATA)
    finally:temp.unlink(missing_ok=True)
    _load.cache_clear()
    return len(raw['servants']),len(raw['free']),len(daily)


if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(description='更新本地国服养成和副本规划索引')
    ap.add_argument('--build',action='store_true',help='只下载公开资料并本地提炼，保留原有缓存直至成功')
    ap.add_argument('--source',help='可选的 Atlas CN nice_servant.json 路径')
    cfg=ap.parse_args()
    if cfg.build:
        print('从者 %s，自由关卡 %s，每日任务 %s'%build(cfg.source))
    else:
        ap.print_help()
