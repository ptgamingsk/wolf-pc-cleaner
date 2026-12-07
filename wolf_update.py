"""Update transport. Only the configured GitHub release repository is trusted."""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from urllib.error import HTTPError

VERSION = '2.0.5'
REPO = 'ptgamingsk/wolf-pc-cleaner'
BASE = f'https://github.com/{REPO}/releases'
ASSET = 'WOLF-PC-Cleaner.exe'
MAX_BYTES = 150 * 1024 * 1024
HOSTS = {'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com', 'github-releases.githubusercontent.com'}

def check_url(url):
    p = urlparse(url)
    if p.scheme != 'https' or p.hostname not in HOSTS or p.username or p.password or p.port not in (None,443):
        raise ValueError('Nepovolená adresa aktualizácie.')
    return url

class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, check_url(newurl))

def fetch(url):
    return build_opener(Redirect()).open(Request(check_url(url), headers={'User-Agent':'WOLF-PC-Cleaner/'+VERSION, 'Accept-Encoding':'identity'}), timeout=15)

def version_tuple(v):
    if not isinstance(v,str) or not re.fullmatch(r'(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}',v):
        raise ValueError('Neplatné číslo verzie.')
    return tuple(map(int,v.split('.')))

def validate_manifest(m):
    if not isinstance(m,dict): raise ValueError('Neplatný manifest.')
    version_tuple(m.get('version'))
    if not isinstance(m.get('sha256'),str) or not re.fullmatch(r'[0-9a-f]{64}',m['sha256']): raise ValueError('Neplatný kontrolný súčet.')
    if type(m.get('size')) is not int or not 1 <= m['size'] <= MAX_BYTES: raise ValueError('Neplatná veľkosť aktualizácie.')
    return {k:m[k] for k in ('version','sha256','size')}

def check():
    try:
        with fetch(BASE+'/latest/download/wolf-update.json') as r:
            raw=r.read(16385)
    except HTTPError as e:
        if e.code==404: raise RuntimeError('Aktualizačný kanál zatiaľ nie je dostupný (GitHub 404).') from e
        raise
    if len(raw)>16384: raise ValueError('Manifest je príliš veľký.')
    m=validate_manifest(json.loads(raw))
    return m if version_tuple(m['version']) > version_tuple(VERSION) else None

def download(m):
    m=validate_manifest(m)
    if version_tuple(m['version'])<=version_tuple(VERSION): raise ValueError('Aktualizácia nie je novšia.')
    if os.name!='nt' or not getattr(sys,'frozen',False): raise RuntimeError('Automatická inštalácia je určená pre hotové Windows EXE.')
    target=Path(sys.executable).resolve()
    fd,name=tempfile.mkstemp(prefix='.wolf-update-',suffix='.download',dir=target.parent)
    path=Path(name)
    try:
        h=hashlib.sha256(); size=0
        with os.fdopen(fd,'wb') as f, fetch(BASE+'/download/v'+m['version']+'/'+ASSET) as r:
            while True:
                chunk=r.read(1024*1024)
                if not chunk: break
                size+=len(chunk)
                if size>m['size']: raise ValueError('Veľkosť súboru nesúhlasí.')
                f.write(chunk); h.update(chunk)
        if size!=m['size'] or h.hexdigest()!=m['sha256']: raise ValueError('Kontrola SHA-256 alebo veľkosti zlyhala.')
        with path.open('rb') as f:
            if f.read(2)!=b'MZ': raise ValueError('Súbor nie je Windows EXE.')
        return path,m['sha256']
    except BaseException:
        path.unlink(missing_ok=True); raise

# Paths are passed via environment, not interpolated into the command.
PS = r'''
$ErrorActionPreference = 'Stop'
$target = $env:WOLF_TARGET
$stage = $env:WOLF_STAGE
$expected = $env:WOLF_HASH
$backup = $target + '.previous'
$log = $target + '.update-error.txt'
$done = $false
try {
    if ((Get-FileHash -LiteralPath $stage -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw 'SHA-256 mismatch' }
    # File.Replace is atomic on supported Windows filesystems. Retry while the old EXE is still locked.
    for ($i=0; $i -lt 60; $i++) {
        try {
            [System.IO.File]::Replace($stage, $target, $backup, $false)
            $done = $true
            break
        } catch [System.IO.IOException] { Start-Sleep -Seconds 1 }
        catch [System.UnauthorizedAccessException] { Start-Sleep -Seconds 1 }
    }
    if (-not $done) { throw 'Cannot replace EXE; close all running instances and check permissions.' }
    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
    Start-Process -FilePath $target -WorkingDirectory ([System.IO.Path]::GetDirectoryName($target))
    if (Test-Path -LiteralPath $log) { Remove-Item -LiteralPath $log -Force }
} catch {
    if ($done -and (Test-Path -LiteralPath $backup)) {
        try { [System.IO.File]::Replace($backup, $target, $null, $false) } catch {}
    }
    try { $_ | Out-String | Set-Content -LiteralPath $log -Encoding UTF8 } catch {}
    Add-Type -AssemblyName System.Windows.Forms
    [void][System.Windows.Forms.MessageBox]::Show('WOLF PC Cleaner: Aktualizacia zlyhala. Skontroluj subor .update-error.txt vedla EXE.', 'WOLF PC Cleaner')
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Force -ErrorAction SilentlyContinue }
}
'''

def install(result):
    path,digest=result
    target=Path(sys.executable).resolve()
    env=os.environ.copy(); env.update(WOLF_TARGET=str(target), WOLF_STAGE=str(path), WOLF_HASH=digest)
    ps=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:
        subprocess.Popen([str(ps),'-NoProfile','-NonInteractive','-WindowStyle','Hidden','-EncodedCommand',base64.b64encode(PS.encode('utf-16-le')).decode('ascii')], env=env, cwd=str(target.parent), creationflags=subprocess.CREATE_NO_WINDOW)
    except BaseException:
        path.unlink(missing_ok=True); raise
