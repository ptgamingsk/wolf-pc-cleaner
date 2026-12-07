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
        super().__init__()
        self.title(f'PTGamingSK | WOLF PC Cleaner {wolf_update.VERSION}')
        self.geometry('1240x840'); self.minsize(800,600); self.configure(bg=BG)
        self.items=[]; self.root_path=None; self.busy=False; self.results=queue.Queue()
        self.update_manual=False; self.update_pending=False; self.netwin=None
        self.status=tk.StringVar(value='Pripravené. Analýza nič nevymaže.')
        self.update_status=tk.StringVar(value='Aktualizácie • GitHub')
        self.reclaim=tk.StringVar(value='—'); self.last_clean=tk.StringVar(value='Zatiaľ nečistené')
        self.storage_summary=tk.StringVar(value='Načítavam disky…')
        style=ttk.Style(self); style.theme_use('clam')
        style.configure('Wolf.Horizontal.TProgressbar',troughcolor='#29343b',background=GREEN,bordercolor=PANEL,lightcolor=GREEN,darkcolor=GREEN,thickness=9)
        style.configure('Treeview',background=PANEL,fieldbackground=PANEL,foreground=TEXT,rowheight=29,borderwidth=0,font=('Segoe UI',10))
        style.configure('Treeview.Heading',background='#263139',foreground=TEXT,font=('Segoe UI',10,'bold'),relief='flat')
        style.map('Treeview',background=[('selected','#294323')])
        style.configure('Vertical.TScrollbar',background='#263139',troughcolor=BG,arrowcolor=MUTED,bordercolor=BG)
        def label(parent,text='',size=11,color=TEXT,bg=PANEL,bold=False,**kw):
            return tk.Label(parent,text=text,font=('Segoe UI',size,'bold' if bold else 'normal'),fg=color,bg=bg,anchor='w',**kw)
        def button(parent,text,command,primary=False,**kw):
            return tk.Button(parent,text=text,command=command,bg=GREEN if primary else '#253037',fg='#0b1109' if primary else TEXT,
                activebackground='#a3ff75' if primary else '#34443b',activeforeground='#0b1109' if primary else GREEN,
                disabledforeground='#77847c',relief='flat',bd=0,padx=12,pady=10,cursor='hand2',font=('Segoe UI',10,'bold'),**kw)
        def panel(parent):
            return tk.Frame(parent,bg=PANEL,highlightbackground='#2b393e',highlightthickness=1)
        def wolf(parent,size):
            c=tk.Canvas(parent,width=size,height=size,bg=parent.cget('bg'),highlightthickness=0)
            pts=[(8,7),(27,20),(50,14),(73,20),(92,7),(86,53),(75,75),(50,94),(25,75),(14,53)]
            c.create_polygon(*[v*size/100 for p in pts for v in p],outline=GREEN,fill='#14241b',width=2)
            for coords in [(17,25,30,44,44,48,29,53),(83,25,70,44,56,48,71,53),(30,62,50,78,70,62)]:
                c.create_line(*[v*size/100 for v in coords],fill=GREEN,width=2,joinstyle='round')
            c.create_polygon(*[v*size/100 for v in (43,62,57,62,50,70)],fill=GREEN)
            return c
        side=tk.Frame(self,bg='#11191d',width=206,highlightbackground='#29343b',highlightthickness=1)
        side.pack(side='left',fill='y'); side.pack_propagate(False)
        brand=tk.Frame(side,bg='#11191d'); brand.pack(fill='x',padx=16,pady=(24,18))
        wolf(brand,54).pack(side='left',padx=(0,8))
        logo=tk.Frame(brand,bg='#11191d'); logo.pack(side='left')
        label(logo,'WOLF',19,TEXT,'#11191d',True).pack(anchor='w')
        label(logo,'PC CLEANER',10,GREEN,'#11191d',True).pack(anchor='w')
        label(side,'WOLF EDITION',10,GREEN,'#11191d',True).pack(anchor='w',padx=20,pady=(0,20))
        outer=tk.Frame(self,bg=BG); outer.pack(side='left',fill='both',expand=True)
        self.viewport=tk.Canvas(outer,bg=BG,highlightthickness=0,bd=0)
        scroll=ttk.Scrollbar(outer,orient='vertical',command=self.viewport.yview)
        self.viewport.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y'); self.viewport.pack(side='left',fill='both',expand=True)
        body=tk.Frame(self.viewport,bg=BG)
        window=self.viewport.create_window((0,0),window=body,anchor='nw')
        body.bind('<Configure>',lambda e:self.viewport.configure(scrollregion=self.viewport.bbox('all')))
        header=tk.Frame(body,bg='#121b1e',highlightbackground='#2b393e',highlightthickness=1)
        header.pack(fill='x',padx=20,pady=(20,12))
        wolf(header,82).pack(side='right',padx=22,pady=16)
        heading=tk.Frame(header,bg='#121b1e'); heading.pack(side='left',fill='both',expand=True,padx=20,pady=18)
        label(heading,'WOLF PC CLEANER',25,GREEN,'#121b1e',True).pack(anchor='w')
        label(heading,f'PTGamingSK  /  WOLF EDITION  •  v{wolf_update.VERSION}',11,TEXT,'#121b1e').pack(anchor='w',pady=4)
        label(heading,'Bezpečné čistenie a údržba počítača',10,MUTED,'#121b1e').pack(anchor='w')
        cards=tk.Frame(body,bg=BG); cards.pack(fill='x',padx=20,pady=(0,12))
        card_frames=[]
        def card(col,title,value,detail):
            cards.columnconfigure(col,weight=1,uniform='cards')
            frame=panel(cards); frame.grid(row=0,column=col,sticky='nsew',padx=(0 if col==0 else 5,0 if col==2 else 5))
            card_frames.append(frame)
            label(frame,title,10,MUTED).pack(fill='x',padx=14,pady=(12,3))
            label(frame,size=19,color=GREEN,bold=True,textvariable=value).pack(fill='x',padx=14)
            label(frame,detail,9,MUTED,wraplength=180,justify='left').pack(fill='x',padx=14,pady=(3,12))
        version=tk.StringVar(value='v'+wolf_update.VERSION)
        card(0,'Ochrana počítača',tk.StringVar(value='Kontrola'), 'Otvoriť ochranu v menu')
        card(1,'Možné uvoľnenie',self.reclaim,'Výsledok poslednej analýzy')
        card(2,'Verzia programu',version,'WOLF EDITION')
        content=tk.Frame(body,bg=BG); content.pack(fill='x',padx=20,pady=(0,12))
        self.diskbox=panel(content); options=panel(content)
        self.diskbox.columnconfigure(0,weight=1); options.columnconfigure(0,weight=1)
        label(self.diskbox,'Úložisko',16,TEXT,bold=True).pack(fill='x',padx=15,pady=(14,3))
        label(self.diskbox,size=10,color=MUTED,textvariable=self.storage_summary,wraplength=360,justify='left').pack(fill='x',padx=15,pady=(0,8))
        self.diskrows=tk.Frame(self.diskbox,bg=PANEL); self.diskrows.pack(fill='x',padx=15,pady=(0,12))
        label(options,'Kategórie čistenia',16,TEXT,bold=True).pack(fill='x',padx=15,pady=(14,8))
        self.choices={}; self.checks=[]
        for key,name in CATEGORIES.items():
            var=tk.BooleanVar(value=key=='temp'); self.choices[key]=var
            cb=tk.Checkbutton(options,text=name,variable=var,command=self.invalidate,bg=PANEL,fg=TEXT,selectcolor=BG,
                activebackground=PANEL,activeforeground=GREEN,disabledforeground=MUTED,font=('Segoe UI',11),anchor='w',highlightthickness=0)
            cb.pack(fill='x',padx=15,pady=2); self.checks.append(cb)
        label(options,'Cache sa môže obnoviť. Pred čistením zatvor prehliadače a hry.',9,MUTED,wraplength=280,justify='left').pack(fill='x',padx=15,pady=(8,14))
        actions=tk.Frame(body,bg=BG); actions.pack(fill='x',padx=20,pady=(0,10))
        self.scanbtn=button(actions,'Analyzovať',self.start_scan,True); self.scanbtn.grid(row=0,column=0,sticky='ew',padx=(0,6),pady=3)
        self.cleanbtn=button(actions,'Vyčistiť',self.start_clean,state='disabled'); self.cleanbtn.grid(row=0,column=1,sticky='ew',padx=(0,6),pady=3)
        self.netbtn=button(actions,'Optimalizácia internetu',self.show_network); self.netbtn.grid(row=1,column=0,sticky='ew',padx=(0,6),pady=3)
        self.updatebtn=button(actions,'Skontrolovať aktualizácie',lambda:self.start_update(True)); self.updatebtn.grid(row=1,column=1,sticky='ew',padx=(0,6),pady=3)
        for i in range(4): actions.columnconfigure(i,weight=1 if i<2 else 0)
        statusbox=panel(body); statusbox.pack(fill='x',padx=20,pady=(0,12))
        statuslabel=label(statusbox,size=11,color=GREEN,textvariable=self.status,justify='left',wraplength=700)
        statuslabel.pack(fill='x',padx=14,pady=(10,3))
        updatelabel=label(statusbox,size=10,color=MUTED,textvariable=self.update_status,justify='left',wraplength=700)
        updatelabel.pack(fill='x',padx=14,pady=2)
        label(statusbox,size=10,color=MUTED,textvariable=self.last_clean).pack(fill='x',padx=14,pady=(2,10))
        preview=panel(body); preview.pack(fill='x',padx=20,pady=(0,12))
        label(preview,'Náhľad súborov',16,TEXT,bold=True).pack(fill='x',padx=14,pady=(12,2))
        label(preview,'Iba súbory staršie ako 24 hodín • bez hesiel, histórie a registra',9,MUTED,wraplength=440,justify='left').pack(fill='x',padx=14,pady=(0,8))
        table=tk.Frame(preview,bg=PANEL); table.pack(fill='x',padx=14,pady=(0,14))
        self.tree=ttk.Treeview(table,columns=('category','file','size'),show='headings',height=7)
        for key,title,width in [('category','Kategória',175),('file','Súbor',300),('size','Veľkosť',85)]:
            self.tree.heading(key,text=title); self.tree.column(key,width=width,minwidth=60,anchor='e' if key=='size' else 'w',stretch=key!='size')
        sb=ttk.Scrollbar(table,orient='vertical',command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set); self.tree.pack(side='left',fill='both',expand=True); sb.pack(side='right',fill='y')
        label(body,'PTGamingSK  •  WOLF EDITION',9,MUTED,BG).pack(anchor='w',padx=20,pady=(0,16))
        layout_mode=None; card_mode=None
        def layout(event):
            nonlocal layout_mode,card_mode
            self.viewport.itemconfigure(window,width=event.width)
            wide=event.width>=900
            compact=event.width<720
            if compact!=card_mode:
                card_mode=compact
                for i,frame in enumerate(card_frames):
                    frame.grid_forget()
                    cards.columnconfigure(i,weight=1 if not compact or i==0 else 0)
                    frame.grid(row=i if compact else 0,column=0 if compact else i,sticky='nsew',padx=0 if compact else (0 if i==0 else 5,0 if i==2 else 5),pady=(0,5) if compact else 0)
            statuslabel.configure(wraplength=max(240,event.width-84)); updatelabel.configure(wraplength=max(240,event.width-84))
            if wide==layout_mode: return
            layout_mode=wide
            for widget in (self.diskbox,options): widget.grid_forget()
            content.columnconfigure(0,weight=1); content.columnconfigure(1,weight=1 if wide else 0)
            self.diskbox.grid(row=0,column=0,sticky='nsew',padx=(0,6) if wide else 0,pady=(0,0 if wide else 8))
            options.grid(row=0 if wide else 1,column=1 if wide else 0,sticky='nsew',padx=(6,0) if wide else 0)
            for i,widget in enumerate((self.scanbtn,self.cleanbtn,self.netbtn,self.updatebtn)):
                widget.grid_configure(row=0 if wide else i//2,column=i if wide else i%2)
                actions.columnconfigure(i,weight=1 if wide or i<2 else 0)
        self.viewport.bind('<Configure>',layout)
        def wheel(event):
            if event.widget.winfo_toplevel()!=self or event.widget==self.tree: return
            self.viewport.yview_scroll(-int(event.delta/120) if abs(event.delta)>=120 else (-1 if event.delta>0 else 1),'units')
        self.bind('<MouseWheel>',wheel)
        nav={}
        def navigate(name,target):
            for key,btn in nav.items():
                btn.configure(bg='#233b25' if key==name else '#11191d',fg=GREEN if key==name else TEXT)
            if callable(target): target(); return
            self.update_idletasks()
            region=self.viewport.bbox('all')
            if region and region[3]>0:
                y=target.winfo_rooty()-body.winfo_rooty()
                self.viewport.yview_moveto(max(0,y)/region[3])
        def settings():
            messagebox.showinfo('Nastavenia / O programe',f'WOLF PC Cleaner v{wolf_update.VERSION}\nPTGamingSK • WOLF EDITION\n\nMotív: tmavý / neónová zelená\nAktualizácie: GitHub, kontrola pri štarte.\nČistenie: iba vybrané súbory staršie ako 24 hodín.',parent=self)
        for name,caption,target in [
            ('overview','⌂  Prehľad',header),('clean','◆  Čistenie',options),('storage','▤  Úložisko',self.diskbox),
            ('protect','◇  Ochrana počítača',lambda:wolf_defender.show(self) if not self.busy else None),
            ('internet','≋  Optimalizácia internetu',self.show_network),('settings','⚙  Nastavenia',settings)]:
            b=tk.Button(side,text=caption,anchor='w',command=lambda n=name,t=target:navigate(n,t),bg='#11191d',fg=TEXT,
                activebackground='#233b25',activeforeground=GREEN,relief='flat',bd=0,padx=12,pady=12,font=('Segoe UI',10,'bold'),cursor='hand2')
            b.pack(fill='x',padx=8,pady=2); nav[name]=b
        nav['overview'].configure(bg='#233b25',fg=GREEN)
        label(side,'PTGamingSK',11,GREEN,'#11191d',True).pack(side='bottom',anchor='w',padx=20,pady=18)
        self.refresh_disks(); self.after(100,self.poll); self.after(900,lambda:self.start_update(False))
        self.protocol('WM_DELETE_WINDOW',self.close_window)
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
        all_total=all_free=0
        for path in drives():
            try: total,used,free=shutil.disk_usage(path)
            except OSError: continue
            all_total+=total; all_free+=free
            pct=100*used/total if total else 0
            row=tk.Frame(self.diskrows,bg=PANEL); row.pack(fill='x',pady=(4,0))
            tk.Label(row,text=f'{path}  •  {pct:.0f} % využité',bg=PANEL,fg=TEXT,font=('Segoe UI',11,'bold'),anchor='w').pack(fill='x')
            tk.Label(row,text=f'Voľné {fmt(free)} z {fmt(total)}',bg=PANEL,fg=MUTED,font=('Segoe UI',10),anchor='w').pack(fill='x')
            ttk.Progressbar(row,style='Wolf.Horizontal.TProgressbar',maximum=100,value=pct).pack(fill='x',pady=(5,8))
        self.storage_summary.set(f'Celkovo {fmt(all_total)}  •  Voľné {fmt(all_free)}' if all_total else 'Žiadne dostupné lokálne disky')
    def invalidate(self):
        self.items=[]; self.reclaim.set('—'); self.tree.delete(*self.tree.get_children()); self.cleanbtn.config(state='disabled'); self.status.set('Výber zmenený. Spusti novú analýzu.')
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
        self.items=[]; self.reclaim.set('…'); self.tree.delete(*self.tree.get_children()); self.status.set('Analyzujem vybrané kategórie…')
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
                if error: self.items=[]; self.reclaim.set('—'); self.status.set('Operácia zlyhala: '+error); messagebox.showerror('Chyba',error); continue
                if kind=='scan':
                    self.items,skipped=data
                    self.reclaim.set(fmt(sum(x[3] for x in self.items)))
                    for category,root,p,size,*_ in self.items[:1000]: self.tree.insert('', 'end',values=(CATEGORIES[category],str(p.relative_to(root)),fmt(size)))
                    suffix=f' • Náhľad prvých 1 000' if len(self.items)>1000 else ''
                    self.status.set(f'Nájdené: {len(self.items)} súborov • {fmt(sum(x[3] for x in self.items))} • preskočené položky: {skipped}'+suffix)
                    if self.items: self.cleanbtn.config(state='normal')
                else:
                    count,total,skipped=data; self.reclaim.set('—'); self.last_clean.set(f'Posledné čistenie: {count} súborov • {fmt(total)}'); self.items=[]; self.tree.delete(*self.tree.get_children()); self.refresh_disks(); self.status.set(f'Odstránené: {count} súborov • {fmt(total)} • neodstránené: {skipped}')
        except queue.Empty: pass
        self.after(100,self.poll)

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
