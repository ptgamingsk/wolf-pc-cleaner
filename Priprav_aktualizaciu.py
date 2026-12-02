import hashlib,json,shutil
from pathlib import Path
from wolf_update import VERSION, ASSET, MAX_BYTES
base=Path(__file__).resolve().parent
src=base/'dist'/'WOLF PC Cleaner.exe'
if not src.is_file(): raise SystemExit('Najprv vytvor EXE cez Vytvor_EXE.bat.')
if not 1 <= src.stat().st_size <= MAX_BYTES: raise SystemExit('Neplatná veľkosť EXE.')
out=base/'release'/('v'+VERSION); out.mkdir(parents=True,exist_ok=True)
exe=out/ASSET; shutil.copy2(src,exe)
with exe.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else hashlib.sha256(f.read()).hexdigest()
(out/'wolf-update.json').write_text(json.dumps({'version':VERSION,'sha256':digest,'size':exe.stat().st_size},indent=2)+'\n',encoding='utf-8')
print('GitHub Release tag: v'+VERSION+'\nNahraj oba subory z: '+str(out))
