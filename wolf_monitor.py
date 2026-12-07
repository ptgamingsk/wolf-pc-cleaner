"""Optional NVIDIA GPU telemetry. No elevated access, no driver installation."""
import ctypes
import os
import sys
from pathlib import Path

class NvidiaMonitor:
    def __init__(self):
        self.lib=None; self.handles=[]
        if sys.platform!='win32': return
        # Only load from known system/NVIDIA installation directories.
        candidates=[Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'nvml.dll',
                    Path(os.environ.get('ProgramW6432',r'C:\Program Files'))/'NVIDIA Corporation'/'NVSMI'/'nvml.dll']
        for path in candidates:
            try: self.lib=ctypes.WinDLL(str(path),winmode=0x1100); break
            except OSError: continue
        if not self.lib: return
        try:
            if self.lib.nvmlInit_v2()!=0: self.lib=None; return
            count=ctypes.c_uint()
            if self.lib.nvmlDeviceGetCount_v2(ctypes.byref(count))!=0: return
            for i in range(min(count.value,16)):
                h=ctypes.c_void_p()
                if self.lib.nvmlDeviceGetHandleByIndex_v2(ctypes.c_uint(i),ctypes.byref(h))==0:
                    self.handles.append(h)
        except (AttributeError,OSError): self.close()
    def sample(self):
        class Util(ctypes.Structure):
            _fields_=[('gpu',ctypes.c_uint),('memory',ctypes.c_uint)]
        results=[]
        if not self.lib: return results
        for h in self.handles:
            name=ctypes.create_string_buffer(128); u=Util(); t=ctypes.c_uint()
            try:
                n=self.lib.nvmlDeviceGetName(h,name,ctypes.c_uint(len(name)))
                g=self.lib.nvmlDeviceGetUtilizationRates(h,ctypes.byref(u))
                temp=self.lib.nvmlDeviceGetTemperature(h,ctypes.c_uint(0),ctypes.byref(t))
                results.append((name.value.decode('utf-8','replace') if n==0 else 'NVIDIA GPU',
                                min(100,u.gpu) if g==0 else None,t.value if temp==0 else None))
            except (AttributeError,OSError): continue
        return results
    def close(self):
        if self.lib:
            try: self.lib.nvmlShutdown()
            except (AttributeError,OSError): pass
            self.lib=None; self.handles=[]
