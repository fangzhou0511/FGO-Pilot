"""No calls to ADB, MuMu or a live account. Profiles use temporary folders."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch,Mock

import emulator_profiles as ep
import probe
import recovery as r
import settings


class Profiles(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.root=Path(stack.enter_context(TemporaryDirectory())).resolve()
        self.local=self.root/'local'
        self.folder=self.root/'YXArkNights-12.0'/'shell'
        self.folder.mkdir(parents=True)
        self.adb=str(self.folder/'adb.exe')
        self.manager=str(self.folder/'MuMuManager.exe')
        Path(self.adb).touch()
        Path(self.manager).touch()
        stack.enter_context(patch.dict(os.environ,{'PILOT_ADB':'','PILOT_SERIAL':''}))
        stack.enter_context(patch.multiple(ep,PROFILE=self.local/'emulator.json',
                                          SPECIAL=self.folder,ROOTS=(self.folder,)))
        stack.enter_context(patch.multiple(r,ROOT=self.root,LOCAL=self.local))
        stack.enter_context(patch.object(probe,'ROOT',self.root))
        self.sign=stack.enter_context(patch.object(ep,'_publisher'))
        self.query=stack.enter_context(patch.object(ep,'_query',side_effect=self.fake_query))
        # A mistaken live subprocess or network call must fail in the test harness.
        self.run=stack.enter_context(patch.object(subprocess,'run',side_effect=AssertionError))
        self.call=stack.enter_context(patch.object(subprocess,'check_output',side_effect=AssertionError))
        self.rows={str(i):dict(index=i,name=f'VM {i}',adb_host_ip='127.0.0.1',
                               adb_port=p,is_process_started=not i)
                   for i,p in ((0,16384),(3,17513))}
        self.online=('List of devices attached\n127.0.0.1:16384 device transport_id:1\n'
                     'emulator-5554 device transport_id:5\n'
                     '127.0.0.1:7555 unauthorized\n127.0.0.1:8800 offline\n'
                     'usbserial device\n10.0.0.5:5555 device\n')
        self.info=Mock()
        self.stop=threading.Event()
        self.device=ep.current()
        stack.enter_context(patch.multiple(probe,PROFILE=self.device,ADB=self.adb,
                                          SERIAL=self.device['serial'],_transport=None,_bound=False))
        stack.enter_context(patch.object(r,'PROFILE',self.device))

    def fake_query(self,argv):
        if argv==[self.manager,'info','-v','all']:return json.dumps(self.rows)
        if argv==[self.adb,'devices','-l']:return self.online
        self.fail('Unexpected query')

    def test_foreground_check_is_read_only_and_uses_selected_transport(self):
        target=[self.adb,'-t','1','shell','dumpsys','window']
        for window,expected in [('com.bilibili.fatego/Unity',True),
                                ('other.com.bilibili.fatego/Main',False),('null',None)]:
            self.query.side_effect=lambda args: ('mCurrentFocus=Window{123 u0 '+window+'}'
                                            if args==target else self.fake_query(args))
            result=ep.check_foreground()
            self.assertTrue(result['connected'])
            self.assertIs(result['foreground'],expected)
        self.online=''
        self.assertFalse(ep.check_foreground()['connected'])
        self.assertFalse(ep.PROFILE.exists())

    def test_discover_no_writes_and_persist(self):
        result=ep.discover()
        self.assertEqual(result['warnings'],[])
        first,other,plain=result['devices']
        self.assertTrue(first['connected'] and first['special'])
        self.assertEqual([d['index'] for d in result['devices']],[0,3,None])
        self.assertFalse(other['running'])
        self.assertFalse(ep.PROFILE.exists())
        other['special']=False
        self.assertTrue(ep.select(other)['special'])
        self.assertEqual(settings.SERIAL,'127.0.0.1:17513')
        self.assertEqual(set(json.loads(ep.PROFILE.read_text('utf8'))),set(ep.FIELDS))
        self.assertFalse(ep.select(plain)['special'])
        self.assertEqual(ep.current()['serial'],'emulator-5554')
        self.assertFalse(probe.selected())
        self.assertEqual(ep.reset(),self.device)
        self.assertFalse(ep.PROFILE.exists())
        self.call.assert_not_called()

    def test_ordinary_mumu_and_environment(self):
        folder=self.root/'MuMuPlayer-12.0'/'nx_main'
        folder.mkdir(parents=True)
        (folder/'MuMuManager.exe').touch()
        p=ep._profile(self.adb,str(folder/'MuMuManager.exe'),'127.0.0.1:16384',0,'saved')
        self.assertFalse(p['special'])
        saved=ep.select(ep.discover()['devices'][1])
        with patch.dict(os.environ,{'PILOT_SERIAL':'emulator-5554','PILOT_ADB':self.adb}):
            self.assertEqual(ep.current()['source'],'environment')
            self.assertFalse(ep.current()['manager'])
            self.assertRaises(ValueError,ep.select,saved)
        self.assertEqual(ep.current(),saved)

    def test_disconnected_device_keeps_previous_choice(self):
        saved=ep.select(ep.discover()['devices'][1])
        self.query.side_effect=subprocess.TimeoutExpired('adb',10)
        self.assertRaises(ValueError,ep.select,dict(adb=self.adb,serial='emulator-5554'))
        self.assertEqual(ep.current(),saved)
        with patch.dict(os.environ,{'PILOT_SERIAL':'127.0.0.1:99999'}):
            self.assertRaises(ValueError,ep.current)

    def test_guest_network_uses_only_verified_host_forward(self):
        # MuMu reports a private guest address, not the local ADB serial.
        for i,port in ((0,16384),(3,16480)):
            vm=self.folder.parent.name+'-'+str(i)
            folder=self.folder.parent/'vms'/vm
            folder.mkdir(parents=True)
            (folder/(vm+'.nemu')).write_text(
                '<Network xmlns="test"><Forwarding name="ADB_PORT_OLD" proto="1" '
                'hostip="127.0.0.1" hostport="7555" guestport="5555"/>'
                f'<Forwarding name="ADB_PORT" proto="1" hostip="127.0.0.1" hostport="{port}" '
                'guestport="5555"/></Network>',encoding='utf-8')
        self.rows['0'].update(adb_host_ip='10.0.2.15',adb_port=5555,headless_pid=6543)
        self.rows['3'].update(adb_host_ip='',adb_port='')
        with patch.object(ep,'_owners',return_value={6543}) as owners:
            devices=ep.discover()['devices']
            self.assertEqual([d['serial'] for d in devices],
                             ['127.0.0.1:16384','127.0.0.1:16480','emulator-5554'])
            owners.assert_called_once_with(16384)
            self.run.side_effect=None
            probe.reconnect()
            self.assertEqual(self.run.call_args.args[0],[self.adb,'connect','127.0.0.1:16384'])
            self.run.reset_mock()
            for replacement in (set(),{5000},{5000,6543}):
                owners.return_value=replacement
                self.assertRaises(OSError,probe.reconnect)
                self.assertRaises(ValueError,ep.select,devices[0])
                self.assertNotIn('127.0.0.1:16384',[d['serial'] for d in ep.discover()['devices']])
                self.run.assert_not_called()
            self.call.assert_not_called()

    def test_reject_invalid_programs_and_serials(self):
        invalid=self.root/'cmd.exe'
        invalid.touch()
        for value in [None,str(invalid),self.adb+' start','adb.exe',r'\\server\dir\adb.exe',
                      self.adb+'\n',str(self.folder/'..'/'shell'/'adb.exe')]:
            self.assertRaises(ValueError,ep.discover,value)
        self.query.assert_not_called()
        for serial in ('127.0.0.1:7555','127.0.0.1:8800','127.0.0.1:70000','0.0.0.0:1',
                       'usbserial','-s','emulator-5554 start','localhost:0',None):
            self.assertRaises(ValueError,ep.select,dict(adb=self.adb,serial=serial))
        self.sign.side_effect=ValueError('unknown signer')
        self.assertRaises(ValueError,ep.discover,self.adb)
        self.assertFalse(ep.PROFILE.exists())

    def test_reject_inconsistent_or_ambiguous_manager(self):
        p=ep.discover()['devices'][0]
        for index in (True,-1,99999,'0','0 launch','all',None):
            self.assertRaises(ValueError,ep.select,{**p,'index':index})
        for bad in (dict(adb_port=17333),dict(adb_host_ip='10.0.0.1'),dict(index=2),
                    dict(is_process_started='false'),dict(adb_port=17513)):
            with patch.dict(self.rows['0'],bad):
                self.assertRaises(ValueError,ep.select,p)
                self.assertRaises(ValueError,probe.reconnect)
        self.assertFalse(ep.PROFILE.exists())
        self.run.assert_not_called()

    def test_transport_is_pinned_and_manual_device_not_reconnected(self):
        p=ep.select(ep.discover()['devices'][2])
        with patch.multiple(probe,PROFILE=p,SERIAL=p['serial']):
            self.call.side_effect=None
            self.call.return_value=b'mCurrentFocus=Window{u0 com.bilibili.fatego/.EmptyClass}'
            self.assertTrue(probe.focus())
            self.assertEqual(self.call.call_args.args[0][:3],[self.adb,'-t','5'])
            self.online=self.online.replace('transport_id:5','transport_id:6')
            self.assertRaises(ValueError,probe.reconnect)
            self.run.assert_not_called()
            self.call.assert_called_once()

    def test_recovery_excludes_foreign_apps_or_ordinary_emulator(self):
        ordinary={**self.device,'special':False}
        for p,window,active in ((ordinary,r.ARK,b''),(self.device,'other.launcher',b''),
                                (self.device,'com.android.launcher3',r.FGO.encode())):
            with patch.object(r,'PROFILE',p),patch.object(r,'selected',return_value=True), \
                 patch.object(r,'_window',return_value=window),patch.object(r,'adb',return_value=active) as adb:
                self.assertFalse(r.recover_app(self.stop,self.info))
                self.assertFalse(any('am' in a.args for a in adb.call_args_list))

    def test_arknights_only_on_verified_special_device_and_stop_before_start(self):
        def fake(*args):
            if 'force-stop' in args:self.stop.set()
            return b''
        with patch.object(r,'adb',side_effect=fake) as adb,patch.object(r,'_window',return_value=r.ARK):
            self.assertFalse(r.recover_app(self.stop,self.info))
            self.assertIn('force-stop',adb.call_args.args)
            self.assertFalse(any('start' in a.args for a in adb.call_args_list))
            self.stop.clear()
            self.local.mkdir()
            (self.local/'game-takeover').touch()
            adb.reset_mock()
            self.assertFalse(r.recover_app(self.stop,self.info))
            adb.assert_not_called()

    def test_launch_exact_index_then_check_fgo_foreground(self):
        p=ep.select(ep.discover()['devices'][1])
        def launch_vm(argv,**kw):
            self.assertEqual(argv,[self.manager,'control','-v','3','launch'])
            self.rows['3']['is_process_started']=True
        self.call.side_effect=launch_vm
        with patch.object(probe,'PROFILE',p),patch.object(r,'PROFILE',p), \
                patch.object(r,'_wait',return_value=False),patch.object(r,'reconnect'), \
                patch.object(r,'_window',return_value=r.ARK),patch.object(r,'focus',return_value=True), \
                patch.object(r,'adb',side_effect=[b'1',b'package:base.apk',b'',b'']) as adb:
            result=r.launch()
            self.assertTrue(result['ok'] and result['started'])
            self.call.assert_called_once()
            self.assertEqual(adb.call_args_list[2].args,('shell','am','force-stop',r.ARK))
            self.assertEqual(adb.call_args_list[3].args[-1],r.FGO+'/.EmptyClass')
            self.assertFalse(any('input' in a.args for a in adb.call_args_list))

    def test_foreground_does_not_authorize_title_reentry(self):
        with patch.object(r,'reconnect'),patch.object(r,'_window',return_value=r.FGO), \
                patch.object(r,'adb',return_value=b'1') as adb:
            result=r.launch()
            self.assertTrue(result['ok'])
            self.assertFalse(result['started'])
            adb.assert_called_once_with('shell','getprop','sys.boot_completed')

    def test_refuse_stale_launch_and_no_external_input(self):
        (self.root/'STOP').touch()
        self.assertFalse(r.launch()['ok'])
        self.query.assert_not_called()
        (self.root/'STOP').unlink()
        self.rows['0']['adb_port']=16444
        self.assertFalse(r.launch()['ok'])
        self.call.assert_not_called()
        self.run.assert_not_called()

    def test_manual_switch_during_plain_adb_launch(self):
        p=ep.select(ep.discover()['devices'][2])
        with patch.object(probe,'PROFILE',p),patch.object(r,'PROFILE',p), \
                patch.object(r,'reconnect'),patch.object(r,'_wait',return_value=False), \
                patch.object(r,'_window') as window,patch.object(r,'focus',return_value=True), \
                patch.object(r,'adb') as adb:
            window.side_effect=['com.android.launcher3','other.app']
            adb.side_effect=[b'1',b'',b'package:base.apk']
            self.assertFalse(r.launch()['ok'])
            self.assertFalse(any('am' in a.args for a in adb.call_args_list))
            window.side_effect=['com.android.launcher3']*2
            adb.side_effect=[b'1',b'',b'package:base.apk',b'']
            self.assertTrue(r.launch()['ok'])
            self.assertEqual(adb.call_args.args[-1],r.FGO+'/.EmptyClass')
            self.assertFalse(any('force-stop' in a.args for a in adb.call_args_list))

    def test_cli_lock_contention(self):
        msvcrt=Mock()
        msvcrt.locking.side_effect=OSError
        with patch.object(sys,'argv',['recovery.py','--launch']), \
                patch.dict(sys.modules,msvcrt=msvcrt),patch.object(r,'launch') as launch:
            self.assertFalse(r._main()['ok'])
            launch.assert_not_called()

    def test_previous_ios_only_on_original_target(self):
        self.assertFalse(r.can_resume_ios())
        self.local.mkdir()
        (self.local/'resume-ios').touch()
        self.assertTrue(r.can_resume_ios())
        ep.select(ep.discover()['devices'][1])
        self.assertFalse(r.can_resume_ios())
        state=r.ResumeIOS(True)
        state.phase='list'
        rows=[('区服选择',384,80),('iOS',384,176),('哔哩安卓',384,245),
              ('享游安卓',384,315),('上次选择',437,160)]
        self.assertEqual(state.decide(rows,'出战')[0],[('确认上次iOS',384,176)])
        for bad in (rows[:-1],rows+[('密码',360,218)],rows+[('上次选择',437,236)]):
            self.assertTrue(state.decide(bad,'出战')[1])


if __name__=='__main__':
    unittest.main()
