# step 1: the vegetation mask of the desert picture
import numpy as np, cv2
from PIL import Image
im=np.array(Image.open('park-sunbaked-gouache.webp').convert('RGB'))
H,W=im.shape[:2]
lab=cv2.cvtColor(im,cv2.COLOR_RGB2LAB).astype(np.float32)
small=cv2.resize(lab,(W//4,H//4),interpolation=cv2.INTER_AREA)
bg=np.dstack([cv2.medianBlur(np.clip(small[...,i],0,255).astype(np.uint8),45) for i in range(3)]).astype(np.float32)
bg=cv2.resize(bg,(W,H),interpolation=cv2.INTER_LINEAR)
d=lab-bg
dist=np.sqrt((d[...,0]*0.7)**2+(d[...,1]*1.6)**2+(d[...,2]*1.3)**2)
np.save('dist.npy',dist.astype(np.float16)); np.save('bg.npy',bg.astype(np.float16))
m=(dist>14).astype(np.uint8)
m=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
m=cv2.dilate(m,np.ones((17,17),np.uint8))
print('mask frac',m.mean())
Image.fromarray((m*255).astype(np.uint8)).resize((1652,352)).save('mask_s.png')
np.save('mask.npy',m)
