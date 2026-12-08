from pathlib import Path
import sys
from PIL import Image, ImageDraw

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for name, size in [('StoreLogo', 50), ('Square150x150Logo', 150), ('Square44x44Logo', 44)]:
    im = Image.new('RGBA', (400, 400), '#101412')
    draw = ImageDraw.Draw(im)
    # Simple geometric wolf emblem, temporary packaging artwork.
    draw.polygon([(65,65),(155,130),(200,108),(245,130),(335,65),(310,255),(200,340),(90,255)], fill='#92ed35')
    draw.polygon([(100,112),(172,165),(200,147),(228,165),(300,112),(275,240),(200,307),(125,240)],fill='#101412')
    draw.polygon([(128,191),(181,210),(157,225)],fill='#92ed35')
    draw.polygon([(272,191),(219,210),(243,225)],fill='#92ed35')
    draw.polygon([(180,253),(220,253),(200,275)],fill='#92ed35')
    im.resize((size,size),Image.Resampling.LANCZOS).save(out/(name+'.png'))
