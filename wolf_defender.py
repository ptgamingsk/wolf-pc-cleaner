"""Local Windows Defender integration. No independent malware engine or remote reporting."""
import base64
import ctypes
import json
import os
import queue
import subprocess
import threading
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

BG='#101412'; PANEL='#1a211e'; GREEN='#92ed35'; TEXT='#e8eee8'; MUTED='#a4b2a7'

def powershell():
    if os.name!='nt':
        raise RuntimeError('Funkcia je dostupná iba vo Windows.')
    # Query the actual Windows directory, not PATH or a user-controlled executable.
    buf=ctypes.create_unicode_buffer(32768)
    n=ctypes.windll.kernel32.GetSystemWindowsDirectoryW(buf,len(buf))
    if not n or n>=len(buf): raise OSError('Nedá sa nájsť Windows.')
    path=Path(buf.value)/'System32/WindowsPowerShell/v1.0/powershell.exe'
    if not path.is_file(): raise OSError('Windows PowerShell nie je dostupný.')
    return str(path)

STATUS=r"""
$ErrorActionPreference='Stop'
$OutputEncoding=[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$s=Get-MpComputerStatus -ErrorAction Stop
if ($null -eq $s) { throw 'Defender status unavailable' }
[pscustomobject]@{
  antivirus=$s.AntivirusEnabled
  realtime=$s.RealTimeProtectionEnabled
  service=$s.AMServiceEnabled
  mode=$s.AMRunningMode
  signature=$s.AntivirusSignatureVersion
  signature_age=$s.AntivirusSignatureAge
} | ConvertTo-Json -Compress
"""
def encoded(command):
    return base64.b64encode(command.encode('utf-16-le')).decode('ascii')

def status():
    exe=powershell()
    p=subprocess.run([exe,'-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',encoded(STATUS)],
                     capture_output=True,timeout=25,creationflags=subprocess.CREATE_NO_WINDOW,
                     cwd=str(Path(exe).parent))
    if p.returncode!=0: raise RuntimeError('Stav Defendera sa nepodarilo zistiť. Over ho v Zabezpečení Windows.')
    data=json.loads(p.stdout.decode('utf-8-sig'))
    if not isinstance(data,dict): raise ValueError('Neznámy stav Defendera.')
    return data

def open_security():
    if os.name!='nt': raise RuntimeError('Zabezpečenie Windows nie je dostupné.')
    os.startfile('windowsdefender:')

def show(parent):
    existing=getattr(parent,'_wolf_defender_window',None)
    if existing is not None and existing.winfo_exists():
        existing.lift(); existing.focus_set(); return
    win=tk.Toplevel(parent); parent._wolf_defender_window=win
    win.title('WOLF PC Cleaner | Ochrana počítača'); win.configure(bg=BG); win.geometry('650x510'); win.minsize(530,465)
    win.transient(parent)
    def label(text,color=TEXT,size=11):
        tk.Label(win,text=text,bg=BG,fg=color,font=('Segoe UI',size),wraplength=490,justify='left',anchor='w').pack(fill='x',padx=20,pady=(5,2))
    label('OCHRANA POČÍTAČA',GREEN,22)
    label('Microsoft Defender Antivirus • vstavaná ochrana Windows',MUTED,10)
    state=tk.StringVar(value='Načítavam stav ochrany…')
    tk.Label(win,textvariable=state,bg=PANEL,fg=TEXT,font=('Segoe UI',11),wraplength=480,justify='left',anchor='w',padx=12,pady=12).pack(fill='x',padx=20,pady=10)
    q=queue.Queue(); pending=False
    def refresh():
        nonlocal pending
        if pending: return
        pending=True; state.set('Načítavam stav ochrany…')
        def work():
            try: q.put((status(),None))
            except Exception as e: q.put((None,str(e)))
        threading.Thread(target=work,daemon=True).start()
    def poll():
        nonlocal pending
        try:
            d,e=q.get_nowait(); pending=False
            if e: state.set(e)
            else:
                def yes(v): return 'zapnutá' if v is True else 'vypnutá' if v is False else 'nezistená'
                state.set('Antivírusová ochrana: '+yes(d.get('antivirus'))+
                          '\nOchrana v reálnom čase: '+yes(d.get('realtime'))+
                          '\nRežim: '+str(d.get('mode') or 'nezistený')+
                          '\nVírusová databáza: '+str(d.get('signature') or 'nezistená'))
        except queue.Empty: pass
        win.after(150,poll)
    def security():
        try: open_security()
        except Exception as e: messagebox.showerror('Zabezpečenie Windows',str(e),parent=win)
    def button(text,fn,primary=False):
        tk.Button(win,text=text,command=fn,bg=GREEN if primary else '#303932',fg=BG if primary else TEXT,
                  relief='flat',font=('Segoe UI',10,'bold'),padx=8,pady=6).pack(fill='x',padx=20,pady=3)
    label('Kontrolu vírusov a aktualizáciu definícií spusti v Zabezpečení Windows.',MUTED,10)
    button('Obnoviť stav ochrany',refresh)
    button('Otvoriť Zabezpečenie Windows / história ochrany',security)
    label('Výsledky: Zabezpečenie Windows → Ochrana pred vírusmi a hrozbami → História ochrany. Stav ochrany nie je dôkazom, že počítač je bez vírusov.',MUTED,9)
    refresh(); win.after(150,poll)
