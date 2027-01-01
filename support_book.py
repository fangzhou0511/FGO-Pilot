"""Per-device selections and receipts. No device IDs or aliases in the web response."""
from hashlib import sha256
import json
from pathlib import Path
import re
import time
import unicodedata

from session_state import save
from support_directory import DEFAULTS, OFFERS, PUBLISHED, SOURCE, selection


def stop_stamp(root):
    """Identify the stop explicitly acknowledged in a one-time setup dialog."""
    try:
        stamp=(Path(root)/'STOP').stat()
    except FileNotFoundError:
        return 'clear'
    return f'{stamp.st_ino}-{stamp.st_mtime_ns}-{stamp.st_size}'


def device_key(profile):
    manager=profile.get('manager','')
    ref=(manager.casefold(),profile['index']) if manager else ('serial',profile['serial'])
    return sha256(json.dumps(ref).encode()).hexdigest()[:24]


def owner_key(identifier):
    clean=unicodedata.normalize('NFKC',identifier).replace(',','').replace(' ','')
    if not re.fullmatch(r'[0-9]{12}',clean):
        raise ValueError('无法核实当前账号，请停在好友搜索的空白页')
    return sha256(('pilot/cn-ios/'+clean).encode()).hexdigest()


def alias(text):
    return unicodedata.normalize('NFKC',text).strip().casefold()


class Book:
    def __init__(self, folder, profile=None):
        if profile is None:
            from emulator_profiles import current
            profile=current()
        self.device=device_key(profile)
        self.path=Path(folder)/'support_picks'/f'{self.device}.json'
        self.data=json.loads(self.path.read_text('utf-8-sig')) if self.path.is_file() else {}
        if not isinstance(self.data,dict):
            raise ValueError('助战选择记录损坏')
        self.ids=selection(self.data.get('selected',list(DEFAULTS)))
        self.records=self.data.get('records',{})
        if not isinstance(self.records,dict):
            raise ValueError('关注状态损坏')

    def commit(self):
        self.path.parent.mkdir(exist_ok=True,parents=True)
        self.data.update(selected=self.ids,records=self.records)
        save(self.path,self.data)

    def configure(self, chosen):
        self.ids=selection(chosen)
        self.data.update(configured=True)
        self.commit()

    def bind(self, owner):
        digest=owner_key(owner)
        if self.data.get('owner',digest)!=digest:
            raise ValueError('当前游戏账号与初次设置不一致，未执行关注')
        self.data['owner']=digest
        self.commit()

    def pending(self):
        return [uid for uid in self.ids if self.records.get(uid,{}).get('state') not in
                ('existing','followed','uncertain')]

    def capacity(self, slots):
        self.data['slots']=list(slots)
        self.data['checked']=int(time.time())
        self.commit()

    def receipt(self,uid,result,state):
        if uid not in self.ids or state not in ('existing','followed','uncertain'):
            raise ValueError('关注结果不属于所选名单')
        self.records[uid]=dict(state=state,master=result.get('master',''),unit=result.get('unit',''),
                               last=result.get('last',''),checked=int(time.time()))
        self.commit()

    def known(self):
        if not self.data.get('configured') or not self.data.get('owner'):
            return {}
        return {uid:alias(self.records[uid].get('master','')) for uid in self.ids
                if self.records.get(uid,{}).get('state') in ('existing','followed')}

    def preferences(self):
        known=list(self.known().values())
        return {name:len(known)-i for i,name in enumerate(known) if len(name)>=2 and known.count(name)==1}

    def public(self):
        statuses={}
        for uid in self.ids:
            record=self.records.get(uid,{})
            statuses[uid]={k:record[k] for k in ('state','checked','last') if k in record}
        return dict(source=SOURCE,date=PUBLISHED,offers=list(OFFERS.values()),defaults=list(DEFAULTS),
                    selected=self.ids,configured=bool(self.data.get('configured')),pending=self.pending(),
                    statuses=statuses,slots=self.data.get('slots'),checked=self.data.get('checked'),
                    device=self.device)


def preferred(rows,y,names):
    """A non-unique name can only break a tie between eligible servants."""
    if not names:
        return 0
    target=[alias(s) for s,x,v in rows if 137<x<431 and -6<=v-y<=19 and alias(s) in names]
    if len(target)!=1 or sum(137<x<431 and alias(s)==target[0] for s,x,v in rows)!=1:
        return 0
    return names[target[0]]


class Missing:
    """Require a failed, populated search. An unseen name on one page is not a miss."""
    def __init__(self,book):
        self.book=book
        self.key=''
        self.seen=set()
        self.pages=set()
        self.empty=0

    def observe(self,party,rows,actions):
        known=self.book.known()
        key=party.quest_key
        if (not key or not known or party.fixed_party or party.preferences.get('support','auto')!='auto'
                or party.preferences.get('mode','story')!='story' or party.preferences.get('enemy')
                or not any('助战选择' in s and x>548 and y<57 for s,x,y in rows)):
            return []
        if key!=self.key:
            self.key=key
            self.seen.clear()
            self.pages.clear()
            self.empty=0
        if any('客将从者' in s and 110<y<370 for s,x,y in rows):
            return []
        cards=[y for s,x,y in rows if x<135 and 112<y<390 and re.search(r'\d{2,3}[/／]\d+',s)]
        if not cards:
            return []
        names={alias(s) for s,x,v in rows if 137<x<431 and any(-6<=v-y<=19 for y in cards)}
        self.seen.update(uid for uid,name in known.items() if name in names)
        if names:
            self.pages.add(tuple(sorted(names)))
        if actions or party.tries<13 or len(self.pages)<3 or self.book.data.get('rechecked')==key:
            self.empty=0
            return []
        self.empty+=1
        if self.empty<2:
            return []
        return [uid for uid,name in known.items() if name and uid not in self.seen]
