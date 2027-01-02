"""No network, profile, Android input or screenshots needed."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import party_ai as p
from support_book import Book,Missing,preferred
from support_directory import DEFAULTS, OFFERS, selection
from support_follow import Frame,Search,Uncertain,changed

DUMMY=dict(serial='test-virtual-device')
FIRST,SECOND=DEFAULTS[:2]
BLANK=np.zeros((432,768,3),dtype=np.uint8)
OWNER='000,000,000,001'


def page(uid='',master='',typed=False,count=5):
    rows=[('好友',724,22),('关闭',66,25),('关注数',495,38),(f'{count}/10',597,38),
          ('好友数',496,14),('7/93',593,14),('好友',184,71),('搜索',184,85),('列表',34,85),
          ('输人用户ID，可以搜索',384,131),('想要申请好友或者添加关注的用户',384,150),
          ('搜索',571,186)]
    if uid or not typed:
        rows.append((uid or '输入用户ID',346,186))
    if typed:
        rows.extend([(uid or '输入用户ID',59,409),('确定',739,410)])
    if master:
        rows.extend([('搜索结果',92,232),(master,187,281),('等级149',476,281),
                     ('2小时前',619,278),('助战',700,273),('编队确认',700,286),
                     ('从者',179,319),('样本从者',294,318),('宝具',180,340),
                     ('关注',705,313),('好友',705,343),('申请',705,353)])
    else:
        rows.extend([('你的用户ID',384,268),(OWNER,386,315),('复制',385,359)])
    im=BLANK.copy()
    if master=='示例乙':
        im[262:359,44:141]=221
    return Frame(im,rows)


def already():
    return Frame(BLANK,[('已关注',385,81),('已关注的玩家。',378,205),('关闭',384,338)])


class Replay(Search):
    def __init__(self,frames):
        self.sent=[]
        self.frames=iter(frames)
        self.pending=None

    def frame(self,label=''):
        return next(self.frames)

    def act(self,f,action,*args,**kwargs):
        self.sent.append(action)


class Directory(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.book=Book(self.root,DUMMY)

    def test_exact_directory_and_input_validation(self):
        self.assertEqual(len(OFFERS),16)
        self.assertEqual(selection(['100100704753']),['100100704753'])
        self.assertIn('五宝所长',OFFERS['100100704753']['title'])
        self.assertNotIn('100100704753',DEFAULTS)
        self.assertEqual(DEFAULTS,('100107430433','100101682637','100113778389','100100310396'))
        for uid,row in OFFERS.items():
            self.assertRegex(uid,r'^100[0-9]{9}$')
            self.assertTrue(row['usage'] and row['observed'] and row['offer'])
        self.assertEqual(self.book.ids,list(DEFAULTS))
        self.assertFalse(self.book.path.exists())
        for invalid in (None,FIRST,[FIRST,FIRST],[FIRST+' '],['0'*12],list(OFFERS)[:11],[{}],[9]):
            with self.assertRaises(ValueError):
                selection(invalid)
        self.assertEqual(selection([]),[])

    def test_reopening_is_local_and_removal_is_not_an_unfollow(self):
        book=self.book
        book.configure([FIRST,SECOND])
        book.bind(OWNER)
        book.receipt(FIRST,dict(master='example-local-only',unit='样本从者'),'existing')
        book.receipt(SECOND,dict(master='示例乙'),'followed')
        fresh=Book(self.root,DUMMY)
        self.assertEqual(fresh.pending(),[])
        self.assertEqual(Replay([]).apply(fresh),0)
        fresh.configure([SECOND])
        self.assertEqual(fresh.pending(),[])
        self.assertEqual(fresh.preferences(),{'示例乙':1})
        fresh.configure([FIRST,SECOND])
        self.assertEqual(fresh.pending(),[])
        self.assertNotIn('example-local-only',json.dumps(fresh.public()))
        self.assertNotIn(OWNER,book.path.read_text('utf8'))
        self.assertFalse(Book(self.root,dict(serial='other')).known())
        with self.assertRaises(ValueError):
            fresh.bind('000000000002')

    def test_fresh_search_and_existing_receipt(self):
        self.book.configure([FIRST])
        frames=[page(),page(),page(typed=True),page(FIRST,typed=True),page(FIRST),
                page(FIRST,'示例甲'),already(),page(FIRST,'示例甲')]
        runner=Replay(frames)
        self.assertEqual(runner.apply(self.book),0)
        self.assertEqual(runner.sent,[(343,186),FIRST,(738,409),(571,186),(704,313),(384,338),(66,25)])
        self.assertEqual(self.book.records[FIRST]['state'],'existing')
        self.assertEqual(self.book.data['slots'],[5,10])

    def test_filling_last_slot_does_not_start_second_query(self):
        self.book.configure([FIRST,SECOND])
        runner=Replay([page(count=9),page(count=9),page(typed=True,count=9),
                       page(FIRST,typed=True,count=9),page(FIRST,count=9),page(FIRST,'示例甲',count=9),
                       page(FIRST,'示例甲',count=10),page(FIRST,'示例甲',count=10)])
        self.assertEqual(runner.apply(self.book),1)
        self.assertEqual(self.book.records[FIRST]['state'],'followed')
        self.assertNotIn(SECOND,runner.sent)
        self.assertEqual(self.book.data['slots'],[10,10])
        full=Replay([page(count=10),page(count=10)])
        self.assertEqual(full.apply(self.book),1)
        self.assertEqual(full.sent,[(66,25)])

    def test_counter_increment_for_a_different_player_is_not_success(self):
        self.book.configure([FIRST])
        runner=Replay([page(),page(),page(typed=True),page(FIRST,typed=True),page(FIRST),
                       page(FIRST,'示例甲'),page(FIRST,'示例乙',count=6)])
        with self.assertRaises(Uncertain):
            runner.apply(self.book)
        self.assertEqual(self.book.records[FIRST]['state'],'uncertain')
        self.assertEqual(self.book.pending(),[])
        self.assertEqual(runner.sent.count((704,313)),1)

    def test_changed_query_alone_does_not_change_the_owner(self):
        old=page(SECOND,'示例甲')
        self.assertFalse(changed(old,page(SECOND,'示例甲')))
        self.assertTrue(changed(old,page(SECOND,'示例乙')))
        runner=Replay([page(FIRST,'示例甲'),page(FIRST,'示例甲',True),
                       page('','示例甲',True),page(SECOND,'示例甲',True),old,old,old,old])
        with patch('support_follow.time.sleep'),self.assertRaises(Uncertain):
            runner.lookup(SECOND)
        self.assertFalse(runner.pending)
        self.assertEqual(runner.sent,[(343,186),'clear',SECOND,(738,409),(571,186)])

    def test_unexpected_prompt_cannot_be_retried_or_confirmed(self):
        self.book.configure([FIRST])
        frames=[page(),page(),page(typed=True),page(FIRST,typed=True),page(FIRST),
                page(FIRST,'示例甲'),Frame(BLANK,[('是否发送好友申请',380,168),('确定',490,334)])]
        runner=Replay(frames)
        with self.assertRaises(Uncertain):
            runner.apply(self.book)
        self.assertEqual(runner.sent[-1],(704,313))
        self.assertEqual(self.book.pending(),[])
        self.assertFalse(self.book.known())
        with self.assertRaises(Uncertain):
            runner.follow()

    def test_id_and_button_fail_closed(self):
        f=page(FIRST,'示例甲')
        self.assertTrue(f.can_follow())
        self.assertFalse(page(FIRST,'示例甲',count=10).can_follow())
        self.assertFalse(page(FIRST,'示例甲',typed=True).can_follow())
        self.assertFalse(page(FIRST).result())
        for bad in [('解除关注',698,314),('好友申请确认',379,208),('5/10',585,37),
                    ('使用圣晶石',383,255),('关注',706,313),(SECOND,346,187)]:
            self.assertFalse(Frame(BLANK,f.rows+[bad]).can_follow(),bad)
        for field in ('从者','搜索结果','助战','编队确认','关注','申请','关注数','搜索'):
            self.assertFalse(Frame(BLANK,[r for r in f.rows if r[0]!=field]).can_follow())
        wrong=page(FIRST,typed=True)
        wrong.rows=[(SECOND if s==FIRST and y>395 else s,x,y) for s,x,y in wrong.rows]
        runner=Replay([page(),page(typed=True),wrong])
        with self.assertRaises(Uncertain):
            runner.lookup(FIRST)
        self.assertEqual(runner.sent,[(343,186),FIRST])
        with self.assertRaises(Uncertain):
            runner.lookup('0'*12)

    def test_changed_frame_and_manual_stop_each_veto_input(self):
        raw=np.zeros((720,1280,3),dtype=np.uint8)
        sent=[]
        run=Search(lambda:raw,None,sent.append,lambda:None,lambda *a:None)
        raw[:]=255
        with self.assertRaises(Uncertain):
            run.act(page(),(704,313),[(666,298,728,327)],'测试')
        raw[:]=0
        def stop():
            raise Uncertain('停止')
        run.guard=stop
        with self.assertRaises(Uncertain):
            run.act(page(),(704,313),[(666,298,728,327)],'测试')
        self.assertFalse(sent)

    def test_miss_needs_exhausted_different_pages_and_is_per_encounter(self):
        self.book.configure([FIRST,SECOND])
        self.book.bind(OWNER)
        self.book.receipt(FIRST,dict(master='示例甲'),'existing')
        self.book.receipt(SECOND,dict(master='示例乙'),'existing')
        watch=Missing(self.book)
        party=SimpleNamespace(quest_key='A',fixed_party=False,preferences={},tries=14)
        rows=[('助战选择',687,19),('等级90/90',84,133)]
        for i in range(18):
            self.assertFalse(watch.observe(party,rows+[('示例甲',172,140)],[]))
        self.assertFalse(watch.observe(party,rows+[('路人',180,138)],[]))
        self.assertFalse(watch.observe(party,rows+[('第三人',179,141)],[('高等级助战',335,163)]))
        self.assertFalse(watch.observe(party,rows+[('客将从者',181,138)],[]))
        self.assertFalse(watch.observe(party,rows+[('第三人',179,141)],[]))
        self.assertEqual(watch.observe(party,rows+[('第三人',179,141)],[]),[SECOND])
        self.book.data['rechecked']='A'
        self.assertFalse(watch.observe(party,rows+[('第三人',179,141)],[]))
        party.quest_key='B'
        self.assertFalse(watch.observe(party,rows+[('第四人',179,141)],[]))
        self.assertEqual(len(watch.pages),1)

    def test_preference_is_a_tiebreaker_only(self):
        units=[('坂田金时','黄金冲击','berserker','single'),
               ('弗拉德三世','鲜血的传承','berserker','single'),
               ('诸葛孔明','石兵八阵','caster','support')]
        def row(i,user,lv,y):
            return [(f'等级{lv}/{lv}',85,y),(user,186,y+6),('从者'+units[i][0],245,y+45),
                    ('宝具'+units[i][1]+'等级3',251,y+66)]
        names={'示例甲':2,'示例乙':1}
        duplicate=row(0,'示例甲',90,132)+row(1,'示例甲',90,251)
        self.assertFalse(preferred(duplicate,132,names))
        with patch.multiple(p,preferences={},quest_key='3000999-1',mode='single',enemy='caster',
                            fixed_party=False,own=False,units=units,tries=0,preferred_masters=names,
                            borrowed_role='',borrowed_name='',borrowed_class=''):
            for rows,want in [(row(0,'示例甲',90,132)+row(1,'路人',90,251),162),
                              (row(0,'示例甲',90,132)+row(1,'路人',120,251),281),
                              (row(2,'示例甲',90,132)+row(1,'路人',90,251),281)]:
                self.assertEqual(p.choose(rows,None),[('高等级助战',335,want)])
