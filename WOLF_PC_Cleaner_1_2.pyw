import sys
if hasattr(sys, '_wolf_boot_stream'):
    sys._wolf_boot_stream.write('Application entry reached\n')
import os
import stat
import shutil
import tempfile
import threading
import time
import queue
import ctypes
from ctypes import wintypes
import re
import socket
import subprocess
from pathlib import Path
import wolf_update

BG='#0c1114'; PANEL='#151e22'; GREEN='#53FC18'; TEXT='#f1f5f4'; MUTED='#aab8bc'
MIN_AGE=24*3600
REPARSE=getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400)

def fmt(n):
    n=float(n)
    for unit in ('B','KB','MB','GB','TB'):
        if n<1024 or unit=='TB': return f'{n:.1f} {unit}'
        n/=1024

def safe_stat(p):
    s=os.lstat(p)
    if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&REPARSE:
        raise OSError('Odkaz alebo presmerovanie')
    return s

CATEGORIES = {
    'temp': 'Dočasné súbory používateľa',
    'chrome': 'Google Chrome – cache',
    'edge': 'Microsoft Edge – cache',
    'firefox': 'Mozilla Firefox – cache',
    'directx': 'DirectX Shader Cache',
    'crash': 'Windows – chybové výpisy',
}

def check_dir(root):
    for p in (root,*root.parents):
        if not stat.S_ISDIR(safe_stat(p).st_mode): raise OSError('Neplatný priečinok')
    return root

def subdirs(root):
    try:
        check_dir(root)
        with os.scandir(root) as entries:
            for e in entries:
                p=Path(e.path)
                try:
                    if stat.S_ISDIR(safe_stat(p).st_mode): yield p
                except OSError: pass
    except OSError: return

def category_roots(category):
    if os.name!='nt' or not os.environ.get('LOCALAPPDATA'):
        raise OSError('Čistenie je určené pre Windows 10/11.')
    local=Path(os.environ['LOCALAPPDATA']).absolute()
    if category=='temp': yield local/'Temp'
    elif category=='directx': yield local/'D3DSCache'
    elif category=='crash': yield local/'CrashDumps'
    elif category in ('chrome','edge'):
        base=local/('Google/Chrome/User Data' if category=='chrome' else 'Microsoft/Edge/User Data')
        for profile in subdirs(base):
            if profile.name in ('Default','Guest Profile','System Profile') or (profile.name.startswith('Profile ') and profile.name[8:].isdigit()):
                for name in ('Cache','Code Cache','GPUCache'): yield profile/name
    elif category=='firefox':
        for profile in subdirs(local/'Mozilla/Firefox/Profiles'):
            yield profile/'cache2'

def scan_selected(categories,progress=None,cancel=None):
    results=[]; skipped=0; seen=set(); found_bytes=0
    for category in categories:
        if cancel and cancel.is_set(): break
        if progress: progress(category,len(results),found_bytes)
        for root in category_roots(category):
            if cancel and cancel.is_set(): break
            if root in seen: continue
            seen.add(root)
            try: check_dir(root)
            except FileNotFoundError: continue
            except OSError: skipped+=1; continue
            def report(n,size):
                if progress: progress(category,len(results)+n,found_bytes+size)
            items,missed=scan(root,cancel=cancel,progress=report,only_dmp=(category=='crash')); skipped+=missed
            if category=='crash': items=[x for x in items if x[0].suffix.lower()=='.dmp']
            results.extend((category,root,*item) for item in items)
            found_bytes+=sum(x[1] for x in items)
            if progress: progress(category,len(results),found_bytes)
    results.sort(key=lambda x:x[3],reverse=True)
    return results,skipped

def clean_selected(items,progress=None,cancel=None):
    count=total=skipped=0; grouped={}
    for category,root,*item in items:
        grouped.setdefault((category,root),[]).append(tuple(item))
    done=0; target=len(items)
    for (category,root),files in grouped.items():
        if cancel and cancel.is_set(): skipped+=len(files); continue
        # Re-evaluate the exact approved root and never follow redirected folders.
        try:
            if root not in set(category_roots(category)): raise OSError('Nepovolená cesta')
            check_dir(root)
        except OSError:
            skipped+=len(files); done+=len(files)
            if progress: progress(category,done,target)
            continue
        def report(n):
            if progress: progress(category,done+n,target)
        a,b,c=clean(root,files,report,cancel); count+=a; total+=b; skipped+=c
        done+=len(files)
    return count,total,skipped

def scan(root,cancel=None,progress=None,only_dmp=False):
    items=[]; skipped=0; cutoff=time.time()-MIN_AGE; size_sum=0; last_report=0
    stack=[root]
    while stack:
        if cancel and cancel.is_set(): break
        folder=stack.pop()
        try:
            if not stat.S_ISDIR(safe_stat(folder).st_mode): continue
            with os.scandir(folder) as entries:
                for e in entries:
                    if cancel and cancel.is_set(): break
                    p=Path(e.path)
                    try:
                        s=safe_stat(p)
                        if stat.S_ISDIR(s.st_mode): stack.append(p)
                        elif stat.S_ISREG(s.st_mode) and s.st_mtime<cutoff and s.st_nlink==1:
                            if only_dmp and p.suffix.lower()!='.dmp': continue
                            items.append((p,s.st_size,s.st_mtime_ns,s.st_ino)); size_sum+=s.st_size
                            if progress and time.monotonic()-last_report>=0.1:
                                progress(len(items),size_sum); last_report=time.monotonic()
                    except OSError: skipped+=1
        except OSError: skipped+=1
    return items,skipped

def clean(root,items,progress=None,cancel=None):
    count=total=skipped=0
    for index,(p,size,mtime,ino) in enumerate(items):
        if cancel and cancel.is_set():
            skipped+=len(items)-index; break
        try:
            if root not in p.parents: raise OSError('Mimo povoleného priečinka')
            # Recheck path and file immediately before deletion.
            for parent in p.parents:
                if not stat.S_ISDIR(safe_stat(parent).st_mode): raise OSError('Neplatná cesta')
            s=safe_stat(p)
            if (not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_size!=size or s.st_mtime_ns!=mtime or s.st_ino!=ino or s.st_mtime>=time.time()-MIN_AGE):
                raise OSError('Súbor sa zmenil')
            p.unlink(); count+=1; total+=size
        except OSError: skipped+=1
        if progress: progress(index+1)
    return count,total,skipped

def drives():
    if os.name=='nt':
        mask=ctypes.windll.kernel32.GetLogicalDrives()
        for i in range(26):
            if mask & (1<<i):
                path=f'{chr(65+i)}:\\'
                # Only fixed local disks, not network or removable media.
                if ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(path))==3: yield path
    else: yield '/'

def system_executable(name):
    if os.name != 'nt':
        raise OSError('Táto funkcia je určená pre Windows 10/11.')
    # Use the Windows system directory, never executable names from PATH.
    directory=ctypes.create_unicode_buffer(32768)
    length=ctypes.windll.kernel32.GetSystemDirectoryW(directory,len(directory))
    if not length or length>=len(directory):
        raise OSError('Nepodarilo sa zistiť systémový priečinok Windows.')
    return str(Path(directory.value)/name)

def network_command(name, *args):
    exe=system_executable(name)
    return subprocess.run([exe,*args],capture_output=True,timeout=10,
                          creationflags=subprocess.CREATE_NO_WINDOW,check=False)

def diagnose_network():
    # Five independent IPv4 ICMP samples. TTL distinguishes echo replies from
    # local unreachable messages; the timing expression is language independent.
    replies=0; samples=[]
    for _ in range(5):
        result=network_command('ping.exe','-4','-n','1','-w','1000','1.1.1.1')
        for line in result.stdout.splitlines():
            if not re.search(rb'\bTTL\s*=',line,re.IGNORECASE):
                continue
            replies+=1
            timing=re.search(rb'([=<])\s*(\d+)\s*ms\b',line,re.IGNORECASE)
            if timing:
                samples.append(float(timing[2]))
            break
    loss=100*(5-replies)//5
    lines=[f'Ping 1.1.1.1: {replies}/5 odpovedí • bez odpovede: {loss} %']
    if samples:
        lines.append(f'Priemerná odozva (približne): {sum(samples)/len(samples):.1f} ms')
        if len(samples)>1:
            lines.append(f'Rozpätie odozvy: {max(samples)-min(samples):.0f} ms')
    else:
        lines.append('Odozvu sa nepodarilo zmerať.')
    try:
        with socket.create_connection(('1.1.1.1',443),timeout=3):
            tcp=True
    except OSError:
        tcp=False
    lines.append('TCP port 443 (1.1.1.1): '+('dostupný' if tcp else 'bez spojenia'))
    try:
        socket.getaddrinfo('www.microsoft.com',443,type=socket.SOCK_STREAM)
        dns=True
    except OSError:
        dns=False
    lines.append('Preklad DNS (www.microsoft.com): '+('funguje' if dns else 'nepodaril sa'))
    lines.append('')
    if loss:
        lines.append('ICMP môže byť filtrované. Výpadky pingu samy osebe nepotvrdzujú problém internetu.')
    if not dns and tcp:
        lines.append('Možný problém DNS. Skús vyčistiť DNS cache a test zopakovať.')
    if not tcp:
        lines.append('Skontroluj pripojenie, router a prípadnú VPN. Tento test používa jediný cieľ.')
    lines.append('Hry a stream: použi LAN, pozastav veľké sťahovania a sleduj stratené snímky v OBS. Krátky test nemeria rýchlosť ani stabilitu dlhého streamu.')
    return '\n'.join(lines)

def elevated_flush_dns():
    # Elevate only the trusted Windows executable with fixed arguments.
    exe=system_executable('ipconfig.exe')
    class ShellExecuteInfo(ctypes.Structure):
        _fields_=[
            ('cbSize',wintypes.DWORD),('fMask',wintypes.ULONG),
            ('hwnd',wintypes.HWND),('lpVerb',wintypes.LPCWSTR),
            ('lpFile',wintypes.LPCWSTR),('lpParameters',wintypes.LPCWSTR),
            ('lpDirectory',wintypes.LPCWSTR),('nShow',ctypes.c_int),
            ('hInstApp',wintypes.HINSTANCE),('lpIDList',ctypes.c_void_p),
            ('lpClass',wintypes.LPCWSTR),('hkeyClass',wintypes.HKEY),
            ('dwHotKey',wintypes.DWORD),('hIcon',wintypes.HANDLE),
            ('hProcess',wintypes.HANDLE)]
    shell=ctypes.WinDLL('shell32',use_last_error=True)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    ole=ctypes.WinDLL('ole32')
    ole.CoInitializeEx.argtypes=[ctypes.c_void_p,wintypes.DWORD]
    ole.CoInitializeEx.restype=ctypes.c_long
    ole.CoUninitialize.argtypes=[]
    ole.CoUninitialize.restype=None
    shell.ShellExecuteExW.argtypes=[ctypes.POINTER(ShellExecuteInfo)]
    shell.ShellExecuteExW.restype=wintypes.BOOL
    kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
    kernel.WaitForSingleObject.restype=wintypes.DWORD
    kernel.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
    kernel.GetExitCodeProcess.restype=wintypes.BOOL
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    kernel.CloseHandle.restype=wintypes.BOOL
    initialized=ole.CoInitializeEx(None,0x2|0x4)
    if initialized<0:
        raise OSError('Nepodarilo sa inicializovať požiadavku na oprávnenia správcu.')
    info=ShellExecuteInfo()
    info.cbSize=ctypes.sizeof(info)
    info.fMask=0x40|0x100|0x400  # retain process handle, synchronous launch, no extra error UI
    info.lpVerb='runas'
    info.lpFile=exe
    info.lpParameters='/flushdns'
    info.lpDirectory=str(Path(exe).parent)
    info.nShow=0
    try:
        if not shell.ShellExecuteExW(ctypes.byref(info)):
            error=ctypes.get_last_error()
            if error==1223:
                return None
            raise OSError(f'Windows nepovolil spustenie čistenia DNS (kód {error}).')
        if not info.hProcess:
            raise OSError('Windows neposkytol výsledok čistenia DNS.')
        wait=kernel.WaitForSingleObject(info.hProcess,30000)
        if wait==0x102:
            raise OSError('Čistenie DNS ešte neskončilo; výsledok nie je potvrdený.')
        if wait!=0:
            raise OSError('Nepodarilo sa počkať na dokončenie čistenia DNS.')
        code=wintypes.DWORD()
        if not kernel.GetExitCodeProcess(info.hProcess,ctypes.byref(code)):
            raise OSError('Nepodarilo sa overiť výsledok čistenia DNS.')
        return code.value
    finally:
        if info.hProcess:
            kernel.CloseHandle(info.hProcess)
        ole.CoUninitialize()

def flush_dns():
    system_executable('ipconfig.exe')  # reject unsupported systems first
    if ctypes.windll.shell32.IsUserAnAdmin():
        code=network_command('ipconfig.exe','/flushdns').returncode
    else:
        code=elevated_flush_dns()
    if code is None:
        return 'Čistenie DNS bolo zrušené. Oprávnenia správcu neboli udelené.'
    if code:
        raise OSError(f'Windows odmietol vyčistenie DNS (kód {code}).')
    return 'DNS cache bola vyčistená. Windows ju automaticky obnoví podľa potreby. Zopakuj diagnostiku. Táto operácia nezvyšuje rýchlosť linky.'

if __name__=='__main__':
    import sys
    import traceback
    import faulthandler
    log_path=Path(os.environ.get('LOCALAPPDATA') or tempfile.gettempdir())/'PTGamingSK'/'WOLF PC Cleaner'/'startup.log'
    log=None
    try:
        log_path.parent.mkdir(parents=True,exist_ok=True)
        log=log_path.open('w',encoding='utf-8',buffering=1)
    except OSError:
        try:
            log_path=Path(tempfile.gettempdir())/'WOLF-PC-Cleaner-startup.log'
            log=log_path.open('w',encoding='utf-8',buffering=1)
        except OSError:
            pass
    if log is not None:
        log.write('WOLF PC Cleaner '+wolf_update.VERSION+' startup\n')
        faulthandler.enable(log)
        if sys.stdout is None: sys.stdout=log
        if sys.stderr is None: sys.stderr=log
    try:
        import wolf_qt
        if log is not None:
            from PySide6.QtCore import qInstallMessageHandler
            def qt_message(mode,context,message):
                log.write(str(mode)+': '+message+'\n')
            qInstallMessageHandler(qt_message)
            log.write('Qt imported\n')
        sys.exit(wolf_qt.run(sys.modules[__name__]))
    except Exception:
        if log is not None:
            traceback.print_exc(file=log)
        if os.name=='nt' and '--self-test' not in sys.argv:
            ctypes.windll.user32.MessageBoxW(None,'Program sa nepodarilo spustiť. Diagnostika: '+str(log_path),'WOLF PC Cleaner',0x10)
        sys.exit(1)
