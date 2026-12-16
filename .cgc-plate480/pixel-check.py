import sys,hashlib,json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
D=Path(sys.argv[1]); manifest=json.loads((D/sys.argv[2]).read_bytes())
def inspect(x):
    with Image.open(x['new'],formats=('PNG',)) as im:
        assert im.size==(512,512) and im.mode=='RGBA'
        return x['new'],hashlib.sha256(im.tobytes()).hexdigest()
with ThreadPoolExecutor(max_workers=8) as ex: pixels=dict(ex.map(inspect,manifest))
if len(sys.argv)==4:
    assert sys.argv[3]=='record'
    (D/'expected.json').write_text(json.dumps(pixels,separators=(',',':')))
else:
    assert len(pixels)==2412
    assert pixels==json.loads((D/'expected.json').read_bytes()),'RGBA pixels differ from locally approved images'
