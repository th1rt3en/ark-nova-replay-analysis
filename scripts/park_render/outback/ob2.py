# step 2: the bare desert (vegetation painted out, Uluru kept)
import numpy as np, cv2
from PIL import Image
im=np.array(Image.open('park-sunbaked-gouache.webp').convert('RGB')).astype(np.float32)
H,W=im.shape[:2]
m=np.load('mask.npy').astype(np.uint8)
yy,xx=np.mgrid[0:H,0:W]
ul=(((xx-2480)/520.)**2+((yy-1035)/165.)**2)
keep=np.clip((1.15-ul)/0.3,0,1)            # Uluru and its foot stay as painted
hole=(m>0)&(ul>1.0)
# inpaint at half size
h2=cv2.resize(im,(W//2,H//2),interpolation=cv2.INTER_AREA).astype(np.uint8)
m2=cv2.resize(hole.astype(np.uint8)*255,(W//2,H//2),interpolation=cv2.INTER_NEAREST)
m2=cv2.dilate(m2,np.ones((5,5),np.uint8))
f2=cv2.inpaint(h2,m2,12,cv2.INPAINT_TELEA)
# smooth the fill (inpainting streaks) using a big median of the bare ground
f2=cv2.medianBlur(f2,21)
fill=cv2.resize(f2,(W,H),interpolation=cv2.INTER_CUBIC).astype(np.float32)
# grain: the brush texture of bare ground, copied from nearby bare pixels
low=cv2.GaussianBlur(im,(0,0),5)
hp=im-low
holeb=cv2.dilate(hole.astype(np.uint8),np.ones((15,15),np.uint8))>0
grain=np.zeros_like(im); got=np.zeros((H,W),bool)
for dx,dy in [(311,0),(-311,0),(0,173),(0,-173),(587,91),(-587,-91),(201,263),(-201,-263),(733,0),(-733,0)]:
    src=np.roll(np.roll(hp,dy,0),dx,1); ok=np.roll(np.roll(~holeb,dy,0),dx,1)&~got
    grain[ok]=src[ok]; got|=ok
grain*=0.9
mf=cv2.GaussianBlur(hole.astype(np.float32),(0,0),3)
mf=np.clip(mf*1.6,0,1)[...,None]
out=im*(1-mf)+(fill+grain)*mf
out=out*(1-0)+0
k=keep[...,None]; out=out*(1-k)+im*k
out=np.clip(out,0,255).astype(np.uint8)
Image.fromarray(out).save('bare.png')
Image.fromarray(out).resize((1652,352),Image.LANCZOS).save('bare_s.png')
print('left holes',(hole&~got).sum())
