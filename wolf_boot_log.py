"""Record early boot progress before the GUI entry point."""
import os
import tempfile
from pathlib import Path
try:
    p=Path(os.environ.get('LOCALAPPDATA') or tempfile.gettempdir())/'PTGamingSK'/'WOLF PC Cleaner'/'boot.log'
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text('PyInstaller runtime hook reached\n',encoding='utf-8')
except OSError:
    pass
