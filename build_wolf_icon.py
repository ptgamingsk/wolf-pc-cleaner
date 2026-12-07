"""Generate a multi-resolution Windows icon from the existing WOLF logo."""
import os
import struct
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
from wolf_qt import pix

app=QApplication([])
entries=[]
for size in (16,24,32,48,64,128,256):
    image=pix('wolf',size).toImage().convertToFormat(QImage.Format.Format_RGBA8888)
    stride=image.bytesPerLine()
    raw=bytes(image.constBits())
    pixels=bytearray()
    mask=bytearray()
    mask_stride=((size+31)//32)*4
    for y in range(size-1,-1,-1):
        m=bytearray(mask_stride)
        for x in range(size):
            r,g,b,a=raw[y*stride+x*4:y*stride+x*4+4]
            pixels.extend((b,g,r,a))
            if a==0: m[x//8] |= 1 << (7-x%8)
        mask.extend(m)
    header=struct.pack('<IiiHHIIiiII',40,size,size*2,1,32,0,len(pixels),0,0,0,0)
    entries.append((size,header+pixels+mask))
offset=6+16*len(entries)
out=bytearray(struct.pack('<HHH',0,1,len(entries)))
for size,data in entries:
    out.extend(struct.pack('<BBBBHHII',size%256,size%256,0,0,1,32,len(data),offset))
    offset+=len(data)
for _,data in entries: out.extend(data)
Path('wolf.ico').write_bytes(out)
print('WOLF multi-resolution icon created')
