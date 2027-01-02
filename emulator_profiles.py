"""Local emulator selection. Discovery never boots, connects or sends Android input."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from functools import lru_cache

from session_state import save

PROFILE = Path(__file__).resolve().parent/'local'/'emulator.json'
DEFAULT_SERIAL = '127.0.0.1:16384'
SPECIAL = Path(r'C:\Program Files\YXArkNights-12.0\shell')
ROOTS = (SPECIAL, Path(r'C:\Program Files\Netease\MuMuPlayer-12.0\shell'),
         Path(r'C:\Program Files\Netease\MuMuPlayer-12.0\nx_main'),
         Path(r'C:\Program Files\MuMuPlayer-12.0\shell'),
         Path(r'C:\Program Files\MuMuPlayer-12.0\nx_main'))
FIELDS = ('adb','manager','serial','index')
HIDDEN = getattr(subprocess,'CREATE_NO_WINDOW',0)


def _tool(value, manager=False):
    names = ('mumumanager.exe',) if manager else ('adb.exe','adb_server.exe')
    if (not isinstance(value,str) or not value or len(value)>1024 or
            value.startswith(('\\','//')) or re.search(r'[\x00-\x1f"*?<>|]',value)):
        raise ValueError('请指定本机程序的绝对路径')
    path = Path(value)
    if (not path.is_absolute() or path.name.casefold() not in names or '..' in path.parts
            or ':' in value[len(path.drive):] or not path.is_file()):
        raise ValueError('找不到有效的 '+names[0]+' 文件')
    real = path.resolve(strict=True)
    if real!=path or real.name.casefold() not in names:
        raise ValueError('程序路径不能使用链接或重定向')
    return str(real)


@lru_cache(maxsize=24)
def _publisher(path,manager,size,mtime):
    # Never execute a user-selected binary just to ask for its version.
    if os.name!='nt':
        raise ValueError('此设备管理功能需要 Windows')
    with Path(path).open('rb') as stream:
        raw=stream.read(32*1024*1024).lower()
    markers=(b'mumumanager',b'adb_port') if manager else (b'android debug bridge',b'adb server')
    if not raw.startswith(b'mz') or not all(s in raw for s in markers):
        raise ValueError('文件内容与程序类型不符')
    shell=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    code=("$env:PSModulePath=$PSHOME+'/Modules'; "
          "$s=Get-AuthenticodeSignature -LiteralPath $env:PILOT_VERIFY_BIN; "
          "if($s.Status -eq 'Valid'){$s.SignerCertificate.GetNameInfo('SimpleName',$false)}")
    result=subprocess.check_output([str(shell),'-NoProfile','-NonInteractive','-Command',code],
                                   env={**os.environ,'PILOT_VERIFY_BIN':path},timeout=12,
                                   creationflags=HIDDEN,stderr=subprocess.DEVNULL)
    signer=result.decode('ascii','ignore').strip().lower()
    if not (signer.startswith('netease ') or (not manager and signer in ('google llc','google inc'))):
        raise ValueError('无法核实程序发布者。其他可信 ADB 可通过 PILOT_ADB 明确指定')


def executable(value,manager=False):
    path=_tool(value,manager)
    # An explicit environment setting is local operator authorization, never
    # taken from HTTP JSON. Untrusted paths still need publisher validation.
    if not manager and os.getenv('PILOT_ADB') and Path(path)==Path(os.environ['PILOT_ADB']):
        return path
    stat=Path(path).stat()
    try:
        _publisher(path,manager,stat.st_size,stat.st_mtime_ns)
    except (OSError,subprocess.SubprocessError) as exc:
        raise ValueError('无法核实模拟器程序签名') from exc
    return path


def _serial(value,explicit=False):
    if not isinstance(value,str) or len(value)>100:
        raise ValueError('ADB 地址无效')
    match=re.fullmatch(r'(?:(?:127\.0\.0\.1|localhost):|emulator-)([1-9]\d{0,4})',value)
    if match and 0<int(match[1])<=65535:
        return value
    if explicit and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,80}(?::[1-9][0-9]{0,4})?',value) \
            and (':' not in value or int(value.split(':')[1])<=65535):
        return value
    raise ValueError('只可选择已连接的本机模拟器')


def _index(value):
    if type(value) is not int or not 0<=value<=9999:
        raise ValueError('MuMu 实例编号无效')
    return value


def _profile(adb,manager,serial,index,source):
    if manager:
        _index(index)
        if not serial.startswith('127.0.0.1:'):
            raise ValueError('MuMu 需要本机 ADB 地址')
    elif index is not None:
        raise ValueError('普通 ADB 目标不能指定 MuMu 实例')
    special=bool(manager and re.fullmatch(r'yxarknights(?:-[0-9.]+)?',
                                        Path(manager).parent.parent.name,re.I))
    return dict(adb=adb,manager=manager,serial=serial,index=index,special=special,source=source)


def _default_adb():
    if os.getenv('PILOT_ADB'):
        return _tool(os.environ['PILOT_ADB'])
    for folder in ROOTS:
        if (folder/'adb.exe').is_file():
            return str(folder/'adb.exe')
    return shutil.which('adb.exe') or 'adb'


def current():
    override=os.getenv('PILOT_SERIAL') or os.getenv('PILOT_ADB')
    if not override and PROFILE.exists():
        data=json.loads(PROFILE.read_text('utf-8-sig'))
        if not isinstance(data,dict) or set(data)!=set(FIELDS):
            raise ValueError('模拟器选择记录已损坏，请重新选择')
        manager=data['manager']
        return _profile(_tool(data['adb']),_tool(manager,True) if manager!='' else '',
                        _serial(data['serial']),data['index'],'saved')
    serial=_serial(os.getenv('PILOT_SERIAL') or DEFAULT_SERIAL,explicit=bool(override))
    adb=_default_adb()
    manager=Path(adb).with_name('MuMuManager.exe')
    if serial==DEFAULT_SERIAL and manager.is_file():
        return _profile(adb,str(manager),serial,0,'environment' if override else 'default')
    return _profile(adb,'',serial,None,'environment' if override else 'default')


def _query(args,timeout=10):
    raw=subprocess.check_output(args,timeout=timeout,creationflags=HIDDEN,stderr=subprocess.DEVNULL)
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        return raw.decode('gb18030','replace')


def connected(adb):
    """Only authorized, responsive transports are selectable."""
    lines=_query([executable(adb),'devices','-l']).splitlines()
    found={}
    for line in lines:
        parts=line.split()
        if len(parts)<2 or parts[1]!='device':
            continue
        try:
            serial=_serial(parts[0],explicit=parts[0]==os.getenv('PILOT_SERIAL'))
        except ValueError:
            continue
        if serial in found:
            raise ValueError('ADB 地址重复，无法唯一确定目标')
        transport=next((s[13:] for s in parts[2:] if re.fullmatch('transport_id:[0-9]+',s)),None)
        found[serial]=transport
    return found


def _forwarded(manager,idx):
    # info -v all may report the Android guest (10.0.2.15:5555), or nothing
    # when stopped. Never connect to the guest or guess a port from the index.
    root=Path(manager).parent.parent
    vm=root.name+'-'+str(idx)
    path=root/'vms'/vm/(vm+'.nemu')
    if not path.is_file():
        return None
    if path.resolve()!=path or path.stat().st_size>4*1024*1024:
        raise ValueError('模拟器端口配置无效')
    try:
        tree=ET.parse(path)
    except ET.ParseError as exc:
        raise ValueError('无法读取模拟器端口配置') from exc
    ports=[el.get('hostport','') for el in tree.iter()
           if el.tag.rsplit('}',1)[-1]=='Forwarding' and el.get('name')=='ADB_PORT'
           and el.get('proto')=='1' and el.get('guestport')=='5555'
           and el.get('hostip')=='127.0.0.1']
    if len(ports)!=1:
        raise ValueError('模拟器未提供唯一的本地 ADB 转发端口')
    return _serial('127.0.0.1:'+ports[0])


def _owners(port):
    # Windows TCP_TABLE_OWNER_PID_LISTENER, IPv4. No netstat shell parsing.
    import ctypes
    import struct
    table=ctypes.windll.iphlpapi.GetExtendedTcpTable
    size=ctypes.c_uint32(0)
    for _ in range(3):
        buf=ctypes.create_string_buffer(size.value) if size.value else None
        err=table(buf,ctypes.byref(size),False,2,3,0)
        if err==122:continue
        if err or not buf:break
        pids=set()
        for i in range(struct.unpack_from('<I',buf)[0]):
            start=4+24*i
            ip,local=struct.unpack_from('!4sH',buf,start+4)
            if local==port and ip in (b'\x7f\x00\x00\x01',b'\x00'*4):
                pids.add(struct.unpack_from('<I',buf,start+20)[0])
        return pids
    raise OSError('无法核实 ADB 监听端口')


def instances(manager):
    data=json.loads(_query([executable(manager,True),'info','-v','all']))
    if isinstance(data,dict) and 'index' in data:
        data=[data]
    if isinstance(data,list):
        data=[(None,d) for d in data]
    elif isinstance(data,dict):
        data=list(data.items())
    else:
        raise ValueError('MuMu 实例列表格式无效')
    result={}
    for key,d in data:
        if not isinstance(d,dict):
            continue
        raw=d.get('index',key)
        if not re.fullmatch(r'0|[1-9]\d{0,3}',str(raw)) or (key is not None and key!=str(raw)):
            raise ValueError('MuMu 实例编号不一致')
        idx=_index(int(raw))
        running=d.get('is_process_started')
        if type(running) is not bool:
            raise ValueError('无法核实 MuMu 运行状态')
        serial=_forwarded(manager,idx)
        host,port=d.get('adb_host_ip','127.0.0.1'),d.get('adb_port','')
        if host in ('localhost','127.0.0.1') and port:
            reported=_serial('127.0.0.1:'+str(port))
            if serial and serial!=reported:
                raise ValueError('模拟器端口与转发配置不符')
            serial=reported
        elif not serial:
            if not running:continue
            raise ValueError('未找到此实例的本机 ADB 端口')
        if idx in result or any(p['serial']==serial for p in result.values()):
            raise ValueError('MuMu 实例或 ADB 端口重复')
        pid=d.get('headless_pid')
        verified=True
        if running and (pid or host not in ('localhost','127.0.0.1')):
            verified=bool(re.fullmatch('[1-9][0-9]{0,9}',str(pid)) and
                          _owners(int(serial.split(':')[1]))=={int(pid)})
        name=str(d.get('name') or d.get('player_name') or f'MuMu {idx}')[:80]
        result[idx]=dict(index=idx,name=name,running=running,serial=serial,verified=verified)
    return result


def instance(profile):
    row=instances(profile['manager']).get(_index(profile['index']))
    if not row or row['serial']!=profile['serial']:
        raise ValueError('MuMu 实例或端口已变化，停止操作，请重新选择')
    if not row['verified']:
        raise OSError('本地端口尚未由选中实例监听')
    return row


def check_foreground():
    """Read the already connected target only. No reconnect, launch or input."""
    profile=current()
    result=dict(index=profile['index'],serial=profile['serial'],connected=False,foreground=None)
    if profile['manager'] and not instance(profile)['running']:
        return result
    adb=executable(profile['adb'])
    online=connected(adb)
    if profile['serial'] not in online:
        return result
    transport=online[profile['serial']]
    target=['-t',transport] if transport else ['-s',profile['serial']]
    text=_query([adb,*target,'shell','dumpsys','window'])
    match=re.search(r'mCurrentFocus=.*?(?<![\w.])([\w.]+)/',text)
    if current()!=profile:
        raise ValueError('所选设备已改变，请重新核对')
    result.update(connected=True,foreground=match.group(1)=='com.bilibili.fatego' if match else None)
    return result


def discover(adb='',manager=''):
    warnings=[]
    try:
        active=current()
    except (ValueError,OSError):
        active=dict(adb='',manager='',serial='',index=None,special=False,source='invalid')
        warnings.append('已保存的设备路径失效，请重新选择')
    if not isinstance(adb,str) or not isinstance(manager,str):
        raise ValueError('程序路径必须为字符串')
    custom=bool(adb or manager)
    if manager:
        manager=_tool(manager,True)
        sibling=Path(manager).with_name('adb.exe')
        if not adb and sibling.is_file():adb=str(sibling)
    adb=_tool(adb) if adb else (active['adb'] or _default_adb())
    if adb=='adb':
        return dict(current=active,devices=[],warnings=warnings+['未找到 ADB，请指定 adb.exe'])
    devices=[]
    try:
        online=connected(adb)
    except (OSError,subprocess.SubprocessError,ValueError) as e:
        if isinstance(e,ValueError):raise
        warnings.append('无法读取 ADB 设备列表')
        online={}
    candidates=[manager] if manager else [Path(adb).with_name('MuMuManager.exe')]
    if not custom:
        candidates.extend(folder/'MuMuManager.exe' for folder in ROOTS)
        if active['manager']:candidates.append(active['manager'])
    for path in dict.fromkeys(map(Path,candidates)):
        if not path.is_file():continue
        try:
            rows=instances(str(path))
        except (OSError,subprocess.SubprocessError,ValueError):
            warnings.append('无法核实 MuMu 实例列表，请检查路径和端口')
            continue
        for idx,row in rows.items():
            serial=row['serial']
            if not row.pop('verified'):
                online.pop(serial,None)
                warnings.append(f'实例 {idx} 的本机端口尚未核实')
                continue
            device=_profile(adb,str(path),serial,idx,'saved')
            device.update(row,connected=serial in online and row['running'])
            devices.append(device)
    for serial in sorted(online):
        if any(d['serial']==serial and d['running'] for d in devices):continue
        device=_profile(adb,'',serial,None,'saved')
        device.update(name='ADB '+serial,connected=True,running=True)
        devices.append(device)
    return dict(current=active,devices=devices,warnings=warnings)


def select(payload):
    if os.getenv('PILOT_SERIAL') or os.getenv('PILOT_ADB'):
        raise ValueError('当前使用环境变量指定的设备，请先取消环境变量再切换')
    if not isinstance(payload,dict) or set(payload)-set(FIELDS)-{'name','special','running','connected','source'}:
        raise ValueError('设备选择参数无效')
    manager=payload.get('manager','')
    manager=_tool(manager,True) if manager!='' else ''
    profile=_profile(executable(payload.get('adb')),manager,_serial(payload.get('serial')),
                     payload.get('index'),'saved')
    if manager:
        try:
            instance(profile)
        except (OSError,subprocess.SubprocessError) as exc:
            raise ValueError('未能读取 MuMu 实例，请重新发现设备') from exc
    else:
        try:
            online=connected(profile['adb'])
        except (OSError,subprocess.SubprocessError) as exc:
            raise ValueError('未能读取 ADB 设备，请重新发现设备') from exc
        if profile['serial'] not in online:
            raise ValueError('只能选择 ADB 列表中已授权且在线的设备')
    PROFILE.parent.mkdir(parents=True,exist_ok=True)
    save(PROFILE,{k:profile[k] for k in FIELDS})
    return profile


def reset():
    PROFILE.unlink(missing_ok=True)
    return current()
