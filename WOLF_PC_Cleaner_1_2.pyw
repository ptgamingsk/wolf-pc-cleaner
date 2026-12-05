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
import tkinter as tk
from tkinter import ttk, messagebox
import wolf_update
import wolf_defender

BG='#101412'; PANEL='#1a211e'; GREEN='#92ed35'; TEXT='#e8eee8'; MUTED='#a4b2a7'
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

def scan_selected(categories):
    results=[]; skipped=0; seen=set()
    for category in categories:
        for root in category_roots(category):
            if root in seen: continue
            seen.add(root)
            try: check_dir(root)
            except FileNotFoundError: continue
            except OSError: skipped+=1; continue
            items,missed=scan(root); skipped+=missed
            if category=='crash': items=[x for x in items if x[0].suffix.lower()=='.dmp']
            results.extend((category,root,*item) for item in items)
    results.sort(key=lambda x:x[3],reverse=True)
    return results,skipped

def clean_selected(items):
    count=total=skipped=0; grouped={}
    for category,root,*item in items:
        grouped.setdefault((category,root),[]).append(tuple(item))
    for (category,root),files in grouped.items():
        # Re-evaluate the exact approved root and never follow redirected folders.
        try:
            if root not in set(category_roots(category)): raise OSError('Nepovolená cesta')
            check_dir(root)
        except OSError: skipped+=len(files); continue
        a,b,c=clean(root,files); count+=a; total+=b; skipped+=c
    return count,total,skipped

def scan(root):
    items=[]; skipped=0; cutoff=time.time()-MIN_AGE
    stack=[root]
    while stack:
        folder=stack.pop()
        try:
            if not stat.S_ISDIR(safe_stat(folder).st_mode): continue
            with os.scandir(folder) as entries:
                for e in entries:
                    p=Path(e.path)
                    try:
                        s=safe_stat(p)
                        if stat.S_ISDIR(s.st_mode): stack.append(p)
                        elif stat.S_ISREG(s.st_mode) and s.st_mtime<cutoff and s.st_nlink==1:
                            items.append((p,s.st_size,s.st_mtime_ns,s.st_ino))
                    except OSError: skipped+=1
        except OSError: skipped+=1
    return items,skipped

def clean(root,items):
    count=total=skipped=0
    for p,size,mtime,ino in items:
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

class App(tk.Tk):
    def __init__(self):
        super().__init__(); self.title(f'PTGamingSK | WOLF PC Cleaner {wolf_update.VERSION}'); self.geometry('930x760'); self.minsize(750,620); self.configure(bg=BG)
        self.items=[]; self.root_path=None; self.busy=False; self.results=queue.Queue(); self.update_manual=False; self.update_pending=False; self.netwin=None
        style=ttk.Style(self); style.theme_use('clam'); style.configure('Wolf.Horizontal.TProgressbar',troughcolor='#303932',background=GREEN,bordercolor=PANEL,lightcolor=GREEN,darkcolor=GREEN)
        style.configure('Treeview',background=PANEL,fieldbackground=PANEL,foreground=TEXT,rowheight=24,borderwidth=0); style.configure('Treeview.Heading',background='#303932',foreground=TEXT); style.map('Treeview',background=[('selected','#3a5427')])
        def label(parent,text,size=11,color=TEXT,bg=BG): return tk.Label(parent,text=text,font=('Segoe UI',size),fg=color,bg=bg,anchor='w')
        top=tk.Frame(self,bg=BG); top.pack(fill='x',padx=24,pady=(20,12)); label(top,'WOLF PC CLEANER',25,GREEN).pack(anchor='w'); label(top,f'PTGamingSK  /  WOLF EDITION  •  v{wolf_update.VERSION}',10,MUTED).pack(anchor='w')
        tools=tk.Frame(top,bg=BG); tools.pack(anchor='e')
        tk.Button(tools,text='Ochrana počítača',command=lambda: wolf_defender.show(self),bg='#303932',fg=GREEN,relief='flat',padx=10,pady=5).pack(side='left',padx=(0,8))
        self.updatebtn=tk.Button(tools,text='Skontrolovať aktualizácie',command=lambda: self.start_update(True),bg='#303932',fg=TEXT,relief='flat',padx=10,pady=5); self.updatebtn.pack(side='left')
        self.update_status=tk.StringVar(value='Aktualizácie • GitHub'); tk.Label(top,textvariable=self.update_status,bg=BG,fg=MUTED,font=('Segoe UI',9),anchor='e').pack(anchor='e')
        self.diskbox=tk.Frame(self,bg=PANEL); self.diskbox.pack(fill='x',padx=24,pady=5)
        self.storage_title=label(self.diskbox,'ÚLOŽISKO',11,GREEN,PANEL); self.storage_title.pack(anchor='w',padx=14,pady=(10,4)); self.diskrows=tk.Frame(self.diskbox,bg=PANEL); self.diskrows.pack(fill='x',padx=14,pady=(0,12))
        options=tk.Frame(self,bg=PANEL); options.pack(fill='x',padx=24,pady=(8,0))
        label(options,'KATEGÓRIE ČISTENIA',11,GREEN,PANEL).grid(row=0,column=0,columnspan=2,sticky='w',padx=12,pady=(8,2))
        self.choices={}; self.checks=[]
        for i,(key,name) in enumerate(CATEGORIES.items()):
            var=tk.BooleanVar(value=key=='temp'); self.choices[key]=var
            cb=tk.Checkbutton(options,text=name,variable=var,command=self.invalidate,bg=PANEL,fg=TEXT,selectcolor=BG,activebackground=PANEL,activeforeground=GREEN,font=('Segoe UI',10),anchor='w')
            cb.grid(row=1+i//2,column=i%2,sticky='w',padx=12,pady=2); self.checks.append(cb)
        label(options,'Cache sa môže obnoviť. Pred čistením zatvor prehliadače a hry.',9,MUTED,PANEL).grid(row=4,column=0,columnspan=2,sticky='w',padx=12,pady=(2,8))
        actions=tk.Frame(self,bg=BG); actions.pack(fill='x',padx=24,pady=12)
        self.scanbtn=tk.Button(actions,text='Analyzovať vybrané kategórie',command=self.start_scan,bg=GREEN,fg=BG,activebackground='#b1ff62',font=('Segoe UI',11,'bold'),relief='flat',padx=12,pady=8); self.scanbtn.pack(side='left')
        self.cleanbtn=tk.Button(actions,text='Vyčistiť nájdené súbory',command=self.start_clean,bg='#303932',fg=TEXT,disabledforeground='#788078',font=('Segoe UI',11),relief='flat',padx=12,pady=8,state='disabled'); self.cleanbtn.pack(side='left',padx=8)
        self.netbtn=tk.Button(actions,text='Optimalizácia internetu',command=self.show_network,bg='#303932',fg=GREEN,font=('Segoe UI',10),relief='flat',padx=10,pady=8); self.netbtn.pack(side='left')
        self.status=tk.StringVar(value='Pripravené. Analýza nič nevymaže.'); tk.Label(self,textvariable=self.status,bg=BG,fg=GREEN,font=('Segoe UI',11),anchor='w',wraplength=760,justify='left').pack(fill='x',padx=24)
        label(self,'NÁHĽAD  /  súbory staršie ako 24 hodín',10,MUTED).pack(anchor='w',padx=24,pady=(10,4))
        table=tk.Frame(self,bg=BG); table.pack(fill='both',expand=True,padx=24,pady=(0,10)); self.tree=ttk.Treeview(table,columns=('category','file','size'),show='headings'); self.tree.heading('category',text='Kategória'); self.tree.column('category',width=180); self.tree.heading('file',text='Súbor'); self.tree.heading('size',text='Veľkosť'); self.tree.column('file',width=440); self.tree.column('size',width=100,anchor='e',stretch=False); sb=ttk.Scrollbar(table,orient='vertical',command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set); self.tree.pack(side='left',fill='both',expand=True); sb.pack(side='right',fill='y')
        label(self,'Iba vybrané používateľské cache a dočasné súbory. Bez registra, hesiel a histórie prehliadania.',10,MUTED).pack(anchor='w',padx=24,pady=(0,12))
        self.refresh_disks(); self.after(100,self.poll); self.after(900,lambda: self.start_update(False)); self.protocol("WM_DELETE_WINDOW",self.close_window)
    def show_network(self):
        if self.busy or self.update_pending: return
        if self.netwin is not None:
            self.netwin.lift(); return
        win=tk.Toplevel(self); self.netwin=win
        win.title('WOLF Internet Optimizer'); win.geometry('660x490'); win.minsize(480,380)
        win.configure(bg=BG); win.transient(self); win.grab_set()
        tk.Label(win,text='WOLF INTERNET OPTIMIZER',bg=BG,fg=GREEN,font=('Segoe UI',20,'bold'),anchor='w').pack(fill='x',padx=20,pady=(18,4))
        tk.Label(win,text='Diagnostika a bezpečná údržba pripojenia',bg=BG,fg=MUTED,font=('Segoe UI',10),anchor='w').pack(fill='x',padx=20,pady=(0,12))
        row=tk.Frame(win,bg=BG); row.pack(fill='x',padx=20,pady=(0,12))
        frame=tk.Frame(win,bg=PANEL); frame.pack(fill='both',expand=True,padx=20,pady=(0,10))
        output=tk.Text(frame,bg=PANEL,fg=TEXT,insertbackground=GREEN,font=('Segoe UI',11),wrap='word',relief='flat',padx=12,pady=12)
        scroll=ttk.Scrollbar(frame,orient='vertical',command=output.yview)
        output.config(yscrollcommand=scroll.set); output.pack(side='left',fill='both',expand=True); scroll.pack(side='right',fill='y')
        def write(text):
            output.config(state='normal'); output.delete('1.0','end'); output.insert('end',text); output.config(state='disabled')
        write('Spusti diagnostiku alebo vyčisti DNS cache pri problémoch s načítavaním stránok. Test odošle päť pingov na 1.1.1.1, overí TCP a preklad DNS. Bez automatických zmien nastavení siete.')
        pending=queue.Queue(); running=False
        def poll_network():
            nonlocal running
            if self.netwin is not win: return
            try:
                result=pending.get_nowait()
            except queue.Empty:
                self.after(100,poll_network); return
            running=False; write(result)
            for btn in (testbtn,dnsbtn): btn.config(state='normal')
        def run(fn):
            nonlocal running
            if running: return
            running=True
            for btn in (testbtn,dnsbtn): btn.config(state='disabled')
            write('Pracujem…')
            def worker():
                try: pending.put(fn())
                except Exception as e: pending.put('Operácia zlyhala: '+str(e))
            threading.Thread(target=worker,daemon=True).start()
            self.after(100,poll_network)
        def confirm_dns():
            if messagebox.askyesno('Čistenie DNS','Vyčistiť dočasnú DNS cache Windows? Windows môže zobraziť potvrdenie UAC iba pre túto operáciu. Nastavenia DNS serverov sa nezmenia.',parent=win):
                run(flush_dns)
        testbtn=tk.Button(row,text='Otestovať pripojenie',command=lambda: run(diagnose_network),bg=GREEN,fg=BG,relief='flat',padx=12,pady=8,font=('Segoe UI',10,'bold')); testbtn.pack(side='left')
        dnsbtn=tk.Button(row,text='Vyčistiť DNS cache',command=confirm_dns,bg='#303932',fg=TEXT,relief='flat',padx=12,pady=8,font=('Segoe UI',10)); dnsbtn.pack(side='left',padx=8)
        tk.Label(win,text='Bez zmien registra, adaptéra, firewallu alebo DNS serverov.',bg=BG,fg=MUTED,wraplength=440,justify='left').pack(anchor='w',padx=20,pady=(0,14))
        def close():
            self.netwin=None; win.destroy()
        win.protocol('WM_DELETE_WINDOW',close)
    def close_window(self):
        if self.update_pending:
            messagebox.showinfo('Aktualizácia','Prebieha sťahovanie aktualizácie. Po dokončení sa aplikácia reštartuje.'); return
        self.destroy()
    def start_update(self,manual):
        if self.netwin is not None:
            if not manual: self.after(1000,lambda: self.start_update(False))
            return
        if self.busy or self.update_pending: return
        self.update_manual=manual; self.update_status.set('Kontrolujem aktualizácie…'); self.launch('update_check',wolf_update.check)
    def handle_update(self,kind,data,error):
        if error:
            self.update_pending=False; self.update_status.set('Aktualizácie: '+error[:110])
            if self.update_manual or kind=='update_download': messagebox.showerror('Aktualizácia',error)
            return
        if kind=='update_check':
            if data is None:
                self.update_status.set('Máš najnovšiu verziu.')
                if self.update_manual: messagebox.showinfo('Aktualizácia','Máš najnovšiu verziu.')
                return
            self.update_status.set('Dostupná verzia '+data['version'])
            if not getattr(__import__('sys'),'frozen',False):
                messagebox.showinfo('Aktualizácia','Automatická inštalácia funguje iba v hotovom EXE.'); return
            if messagebox.askyesno('Nová verzia',f"Dostupná verzia {data['version']} ({fmt(data['size'])}). Stiahnuť, nainštalovať a reštartovať aplikáciu?"):
                self.update_pending=True; self.update_status.set('Sťahujem a overujem aktualizáciu…'); self.launch('update_download',lambda: wolf_update.download(data))
        else:
            try:
                wolf_update.install(data)
            except Exception as e:
                self.update_pending=False; self.update_status.set('Inštalácia zlyhala.'); messagebox.showerror('Aktualizácia',str(e)); return
            self.destroy()
    def refresh_disks(self):
        for w in self.diskrows.winfo_children(): w.destroy()
        for path in drives():
            try: total,used,free=shutil.disk_usage(path)
            except OSError: continue
            tk.Label(self.diskrows,text=f'{path}   Voľné {fmt(free)} z {fmt(total)}',bg=PANEL,fg=TEXT,font=('Segoe UI',10),anchor='w').pack(fill='x')
            ttk.Progressbar(self.diskrows,style='Wolf.Horizontal.TProgressbar',maximum=100,value=100*used/total if total else 0).pack(fill='x',pady=(3,7))
    def invalidate(self):
        self.items=[]; self.tree.delete(*self.tree.get_children()); self.cleanbtn.config(state='disabled'); self.status.set('Výber zmenený. Spusti novú analýzu.')
    def launch(self,kind,fn):
        self.busy=True; self.netbtn.config(state='disabled'); self.updatebtn.config(state='disabled'); self.scanbtn.config(state='disabled'); self.cleanbtn.config(state='disabled')
        for cb in self.checks: cb.config(state='disabled')
        def work():
            try: self.results.put((kind,fn(),None))
            except Exception as e: self.results.put((kind,None,str(e)))
        threading.Thread(target=work,daemon=True).start()
    def start_scan(self):
        if self.busy: return
        categories=[k for k,v in self.choices.items() if v.get()]
        if not categories: self.status.set('Vyber aspoň jednu kategóriu.'); return
        self.items=[]; self.tree.delete(*self.tree.get_children()); self.status.set('Analyzujem vybrané kategórie…')
        self.launch('scan',lambda: scan_selected(categories))
    def start_clean(self):
        if self.busy or not self.items: return
        if not messagebox.askyesno('Potvrdenie čistenia',f'Natrvalo odstrániť {len(self.items)} nájdených súborov ({fmt(sum(x[3] for x in self.items))})?\n\nPred čistením ulož prácu a zatvor ostatné aplikácie. Súbory nepôjdu do Koša.'): return
        self.status.set('Čistím potvrdené súbory…'); items=list(self.items); self.launch('clean',lambda: clean_selected(items))
    def poll(self):
        try:
            while True:
                kind,data,error=self.results.get_nowait(); self.busy=False; self.netbtn.config(state='normal'); self.updatebtn.config(state='normal'); self.scanbtn.config(state='normal')
                for cb in self.checks: cb.config(state='normal')
                if kind.startswith('update_'):
                    self.cleanbtn.config(state='normal' if self.items else 'disabled'); self.handle_update(kind,data,error)
                    if kind=='update_download' and not error and self.update_pending: return
                    continue
                if error: self.items=[]; self.status.set('Operácia zlyhala: '+error); messagebox.showerror('Chyba',error); continue
                if kind=='scan':
                    self.items,skipped=data
                    for category,root,p,size,*_ in self.items[:1000]: self.tree.insert('', 'end',values=(CATEGORIES[category],str(p.relative_to(root)),fmt(size)))
                    suffix=f' • Náhľad prvých 1 000' if len(self.items)>1000 else ''
                    self.status.set(f'Nájdené: {len(self.items)} súborov • {fmt(sum(x[3] for x in self.items))} • preskočené položky: {skipped}'+suffix)
                    if self.items: self.cleanbtn.config(state='normal')
                else:
                    count,total,skipped=data; self.items=[]; self.tree.delete(*self.tree.get_children()); self.refresh_disks(); self.status.set(f'Odstránené: {count} súborov • {fmt(total)} • neodstránené: {skipped}')
        except queue.Empty: pass
        self.after(100,self.poll)

if __name__=='__main__': App().mainloop()
