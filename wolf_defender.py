"""Local Windows Defender integration. No independent malware engine or remote reporting."""
import base64
import ctypes
import json
import os
import queue
import subprocess
import threading
from pathlib import Path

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

ACTIONS={'quick':'Start-MpScan -ScanType QuickScan -ErrorAction Stop',
         'full':'Start-MpScan -ScanType FullScan -ErrorAction Stop',
         'update':'Update-MpSignature -ErrorAction Stop'}

def run_action(action):
    if action not in ACTIONS: raise ValueError('Neplatná operácia.')
    exe=powershell()
    command=r"""
$ErrorActionPreference='Stop'
try {
    $s=Get-MpComputerStatus -ErrorAction Stop
    if ($null -eq $s -or -not $s.AMServiceEnabled -or -not $s.AntivirusEnabled -or $s.AMRunningMode -ne 'Normal') {
        throw 'Microsoft Defender nie je aktivny v normalnom rezime. Skontrolujte Zabezpecenie Windows.'
    }
    Write-Host 'Microsoft Defender: operacia prebieha...'
    """+ACTIONS[action]+r"""
    Write-Host 'Prikaz Defendera sa dokoncil. Vysledky a pripadne hrozby overte v Zabezpeceni Windows.'
} catch {
    Write-Host ('Operacia sa nepodarila: '+$_.Exception.Message) -ForegroundColor Red
}
Read-Host 'Stlacte Enter na zatvorenie okna'
"""
    # Only the OS-owned PowerShell process is elevated, after explicit user consent.
    shell=ctypes.windll.shell32.ShellExecuteW
    shell.argtypes=[ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_int]
    shell.restype=ctypes.c_void_p
    result=shell(None,'runas',exe,'-NoLogo -NoProfile -EncodedCommand '+encoded(command),str(Path(exe).parent),1)
    if not result or result<=32: raise RuntimeError('Operácia nebola spustená. Možno bolo zamietnuté potvrdenie správcu.')

def open_security():
    if os.name!='nt': raise RuntimeError('Zabezpečenie Windows nie je dostupné.')
    os.startfile('windowsdefender:')

