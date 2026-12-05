# step 3: the plants and rocks of the desert as sprites (one atlas)
import numpy as np, cv2, json
from PIL import Image
from scipy import ndimage as ndi
im=np.array(Image.open('park-sunbaked-gouache.webp').convert('RGB'))
H,W=im.shape[:2]
dist=np.load('dist.npy').astype(np.float32)
core=(dist>14)
core=ndi.binary_opening(core,iterations=1)
grp=ndi.binary_dilation(core,iterations=5)           # one object = core pixels close together (plant + its shadow)
lab,n=ndi.label(grp)
objs=ndi.find_objects(lab)
sprites=[]
for i,sl in enumerate(objs):
    ys,xs=sl; x0,x1,y0,y1=xs.start,xs.stop,ys.start,ys.stop
    cx,cy=(x0+x1)/2,(y0+y1)/2
    if not (1640<cx<3920): continue
    if ((cx-2480)/560)**2+((cy-1035)/200)**2<1.2: continue           # Uluru
    if x0<4 or y0<4 or x1>W-4 or y1>H-4: continue
    w,h=x1-x0,y1-y0
    if w<14 or h<10: continue
    pad=10; X0,Y0,X1,Y1=max(0,x0-pad),max(0,y0-pad),min(W,x1+pad),min(H,y1+pad)
    own=(lab[Y0:Y1,X0:X1]==i+1)
    a=np.clip((dist[Y0:Y1,X0:X1]-5)/12,0,1)*ndi.gaussian_filter(own.astype(np.float32),2)
    a=ndi.gaussian_filter(a,0.8)
    if a.sum()<120: continue
    if h>1.5*w and h>120: continue                                    # the odd column where the picture was stitched
    fl=a[:, ::-1]; sym=(np.minimum(a,fl).sum()/max(1e-3,a.sum()))
    if sym>0.8 and w>40: continue                                     # a mirrored pair from the tiled picture
    rgb=im[Y0:Y1,X0:X1]
    sub=rgb.astype(np.float32); g=(sub[...,1]-sub[...,0])  # greenness
    green=float(((g>-35)&(a>0.5)).sum()/max(1,(a>0.5).sum()))
    sprites.append(dict(img=np.dstack([rgb,(a*255).astype(np.uint8)]),w=X1-X0,h=Y1-Y0,green=green,area=float(a.sum()),src=[int(X0),int(Y0)]))
print('sprites',len(sprites))
# de-duplicate: drop sprites nearly identical in size and look
uniq=[]
for s in sorted(sprites,key=lambda s:-s['area']):
    small=cv2.resize(s['img'][...,:3],(16,16)).astype(np.float32)
    if any(abs(u['w']-s['w'])<6 and abs(u['h']-s['h'])<6 and np.abs(u['sig']-small).mean()<12 for u in uniq): continue
    s['sig']=small; uniq.append(s)
print('unique',len(uniq))
# atlas (shelf packing)
uniq.sort(key=lambda s:-s['h']); AW=2048; x=y=rowh=0; meta=[]
for s in uniq:
    if x+s['w']>AW: x=0; y+=rowh+2; rowh=0
    s['ax'],s['ay']=x,y; x+=s['w']+2; rowh=max(rowh,s['h'])
AH=y+rowh
atlas=np.zeros((AH,AW,4),np.uint8)
for s in uniq:
    atlas[s['ay']:s['ay']+s['h'],s['ax']:s['ax']+s['w']]=s['img']
    al=s['img'][...,3]>128; c=s['img'][...,:3][al].astype(np.float32).mean(0) if al.any() else np.array([0,0,0.])
    r,g,b=c
    if r>g*1.55 and r<200: kind='rock'
    elif g>r*0.85: kind='bush' if s['area']>1800 else 'shrub'
    else: kind='tuft'
    meta.append([s['ax'],s['ay'],s['w'],s['h'],kind])
Image.fromarray(atlas).save('outback-plants.webp',quality=88,method=6)
json.dump(meta,open('atlas.json','w'))
import collections; print(AW,AH,collections.Counter(m[4] for m in meta))
bg=Image.new('RGBA',(AW,AH),(200,120,60,255)); bg.alpha_composite(Image.fromarray(atlas)); bg.convert('RGB').resize((AW//2,AH//2)).save('atlas_s.png')
import os; print(os.path.getsize('outback-plants.webp')//1024,'KB')
