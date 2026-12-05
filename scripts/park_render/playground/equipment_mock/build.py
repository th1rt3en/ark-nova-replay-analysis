import json, base64, io, os
from PIL import Image
H='.'; POS=dict(S=(1125,772),R=(962,758))
def uri(im,q=82):
    b=io.BytesIO(); im.save(b,'WEBP',quality=q,method=6); return 'data:image/webp;base64,'+base64.b64encode(b.getvalue()).decode()
full=Image.open('/tmp/pg_full.png').convert('RGB')
base_full=uri(full,72); base_close=uri(Image.open('base_close.png').convert('RGB'),82)
opts={}
NAMES=dict(S1='Classic plank',S2='Bush log',S3='Spring board',S4='Four-way cross',S5='Rocking boat',
           R1='Classic steel',R2='Timber deck',R3='Spinning bowl',R4='Canopy',R5='Rope spinner')
for i in NAMES:
    m=json.load(open(f'out/{i}.json')); u0,v0,u1,v1=m['box']; ax,ay=POS[i[0]]
    opts[i]=dict(name=NAMES[i],doc=m['doc'].strip().split(':',1)[1].strip().capitalize() if ':' in m['doc'] else m['doc'],
      x=ax+u0,y=ay+v0,w=u1-u0,h=v1-v0,body=uri(Image.open(f'out/{i}_body.png'),88),ground=uri(Image.open(f'out/{i}_ground.png'),80))
html=open('tmpl.html').read().replace('__OPTS__',json.dumps(opts)).replace('__FULL__',base_full).replace('__CLOSE__',base_close)
open('playground-mock.html','w').write(html); print(len(html)//1024,'KB')
