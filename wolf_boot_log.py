"""Early diagnostic output for frozen GUI startup."""
import os
import sys
import tempfile
import faulthandler
from pathlib import Path
try:
    p=Path(os.environ.get('LOCALAPPDATA') or tempfile.gettempdir())/'PTGamingSK'/'WOLF PC Cleaner'/'boot.log'
    p.parent.mkdir(parents=True,exist_ok=True)
    stream=p.open('w',encoding='utf-8',buffering=1)
    stream.write('PyInstaller runtime hook reached\n')
    sys._wolf_boot_stream=stream
    faulthandler.enable(stream)
    if sys.stdout is None: sys.stdout=stream
    if sys.stderr is None: sys.stderr=stream
except OSError:
    pass
