import subprocess,json,re
from urllib.parse import urlsplit
from pathlib import Path
urls=set()
for path,key in [('Apps.json','url'),('VPN.json','url'),('Flags.json','url'),('Stable/Index.json','pinned_url')]:
 for r in json.loads(Path(path).read_bytes())['icons']:urls.add(r[key])
out=set()
for u in urls:
 p=urlsplit(u)
 assert p.scheme=='https' and p.netloc=='raw.githubusercontent.com',u
 part=p.path.split('/')
 assert part[1:3]==['CGC0526','CGC-Icons'] and re.fullmatch('[a-f0-9]{40}',part[3]),u
 pin=part[3]
 if subprocess.run(['git','cat-file','-e',pin],capture_output=True).returncode:out.add(pin)
print('\n'.join(sorted(out)))
