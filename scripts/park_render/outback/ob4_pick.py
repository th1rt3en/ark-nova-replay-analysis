# step 4: the hand-picked sprites of the atlas (ob3.py numbers them; see atlas_idx.png) packed into the shipped atlas
# web/assets/park-outback-plants.webp and their boxes (OUTBACK_SPRITES in web/js/landing.js)
import json, numpy as np, os
from PIL import Image
meta=json.load(open('atlas.json')); at=np.array(Image.open('outback-plants.webp').convert('RGBA'))
pick={'bush':[5,8,9],'shrub':[6,7,10,11,12,13,16,17,19],'grass':[1,3],'rock':[20,21,22,23],'tuft':[24,25,26,27,28]+list(range(29,40))}
items=[]
for k,ids in pick.items():
    for i in ids:
        x,y,w,h,_=meta[i]; items.append((k,at[y:y+h,x:x+w]))
items.sort(key=lambda t:-t[1].shape[0])
AW=1600; x=y=rowh=0; out=[]
for k,im in items:
    h,w=im.shape[:2]
    if x+w>AW: x=0; y+=rowh+2; rowh=0
    out.append([k,x,y,w,h,im]); x+=w+2; rowh=max(rowh,h)
AH=y+rowh; A=np.zeros((AH,AW,4),np.uint8)
for k,x,y,w,h,im in out: A[y:y+h,x:x+w]=im
Image.fromarray(A).save('park-outback-plants.webp',quality=88,method=6)
js={k:[] for k in pick}
for k,x,y,w,h,_ in out: js[k].append([x,y,w,h])
json.dump(js,open('sprites.json','w')); print(json.dumps(js))
Image.open('bare.png').save('park-outback-bare.webp',quality=86,method=6)
