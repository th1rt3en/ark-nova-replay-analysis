"""Our own winter map 13 (Hollywood-free, BGA has no winter picture for it): the regular picture's rivers and rock ridges
redrawn in BGA's winter palette on a board of BGA's plain winter hexes. Run: python scripts/build_winter_map13.py
(venv python; needs numpy, opencv-python, Pillow and the BGA winter pictures like build_winter_maps.py). Writes web/maps/winter/map-13.jpg."""
import sys; from pathlib import Path; sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np, cv2
from PIL import Image
import build_winter_maps as B
d=B.Donors()
t13=B.terrain('13')
# 1) BGA's winter board with the two rock ridges as donor pairs (on their dark ground); the water hexes as plain for now
saved=B.terrain
B.terrain=lambda m: {k:'plain' for k,v in saved(m).items()} if m=='13' else saved(m)
B.split_chain=lambda dd,v,c: [sorted(c)[:2], sorted(c)[2:]]
B.assemble(d,'13'); B.terrain=saved
out=np.asarray(Image.open(B.OUT/'map-13.jpg').convert('RGB')).astype(np.float32)
reg=np.asarray(Image.open(B.ROOT/'web'/'maps'/'map-13.jpg').convert('RGB')).astype(np.float32)
R,G,Bc=reg[...,0],reg[...,1],reg[...,2]
wh=[k for k,v in t13.items() if v=='water']
hexm=B.hexes_mask(wh,-2.5,0.7)[...,0]
union=(B.hexes_mask(wh,0.5,0)[...,0]>0.5).astype(np.uint8)
inner=cv2.erode(union,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(15,15)))>0          # (the ice runs across the lines between the river's hexes, as on BGA's lakes)
# 2) + 3) the water, coloured by the distance to the edge of the ice as on BGA's winter lakes (median colours measured on them):
# the ground of the hex a grey cobalt, darkest just outside the ice, a white frosty edge, then pale cyan, the full blue in the middle
union=(B.hexes_mask(wh,0.5,0)[...,0]>0.5).astype(np.uint8)
inner=cv2.erode(union,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(15,15)))>0
w=((Bc>R+35)&(Bc>G-5)&(B.hexes_mask(wh,14,0)[...,0]>0.5)).astype(np.uint8)
w=cv2.morphologyEx(w,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9)))
w=cv2.dilate(w,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(15,15)))
w=(w*inner).astype(np.uint8)
rng=np.random.default_rng(3); noise=cv2.GaussianBlur(rng.standard_normal(w.shape).astype(np.float32),(0,0),3)
di=cv2.distanceTransform(w,cv2.DIST_L2,5); do=cv2.distanceTransform(1-w,cv2.DIST_L2,5)
noise2=cv2.GaussianBlur(rng.standard_normal(w.shape).astype(np.float32),(0,0),7); noise2/=noise2.std()
sd=di-do+noise*2.0+noise2*3.5
prof=[(-40,(150,166,176)),(-20,(140,158,170)),(-11,(118,140,156)),(-6,(132,156,170)),(-2.5,(205,226,234)),(0,(240,249,252)),(5,(236,248,253)),(9,(192,235,246)),(14,(158,222,243)),(20,(134,210,239)),(28,(120,200,237)),(60,(112,192,234))]
xs=np.array([p[0] for p in prof],np.float32); cs=np.array([p[1] for p in prof],np.float32)
col=np.stack([np.interp(sd,xs,cs[:,i]) for i in range(3)],-1)
# texture: the fine detail of BGA's lake ice (its high-pass) and of the snow, so it is not flat
def clouds(seed, scales=((24,1.0),(9,0.6),(3,0.35))):
    r=np.random.default_rng(seed); acc=np.zeros((976,1122),np.float32)
    for sg,amp in scales:
        n=cv2.GaussianBlur(r.standard_normal((976,1122)).astype(np.float32),(0,0),sg); acc+=amp*n/(n.std()+1e-6)
    return acc/acc.std()
lake_hp=clouds(11)*6.0+clouds(12,((0.8,1.0),(1.6,0.5)))*7.0                    # soft cloudy variation and the fine grain of BGA's ice                                                          # soft cloudy variation of the ice
snow_hp=out.mean(2)-cv2.GaussianBlur(out.mean(2),(0,0),6)
grain=clouds(13,((0.8,1.0),(2.5,0.6)))*6.0
tex=np.where(sd>0,lake_hp,snow_hp*0.5+grain)
col=col+tex[...,None]*np.array([0.8,0.9,1.0])
crys=np.clip(1-np.abs(sd-2)/6,0,1)*np.clip(cv2.GaussianBlur(rng.random(w.shape).astype(np.float32),(0,0),1.0)*2.2-0.6,0,1)
col=col*(1-crys[...,None]*0.6)+255*crys[...,None]*0.6                         # sparkling crystals along the edge
hexm=B.hexes_mask(wh,-2.5,0.7)[...,0]
out=out*(1-hexm[...,None])+col*hexm[...,None]
ice=(sd>0).astype(np.float32)
print('ice share', ice[B.hexes_mask(wh,0,0)[...,0]>0.5].mean())
def edge_band(cells, half):
    a=B.hexes_mask(cells,half,0)[...,0]; b=B.hexes_mask(cells,-half,0)[...,0]
    return np.clip(a-b,0,1)
lines=cv2.GaussianBlur(edge_band(wh,1.6),(0,0),0.6)*np.where(ice>0.5,0.3,1.0)
out=out*(1-lines[...,None])+d.pics['T1']*lines[...,None]
# 3b) the rock ridges: the regular picture's ridges (one piece each), their light and shade matched to BGA's winter rock hexes
# (rank by rank to BGA's luminance distribution, coloured by BGA's luminance -> colour table), on the dark ground of BGA's rock hexes
# BGA's winter rock hexes: luminance -> median colour, and the luminance distribution
pix=[]
for m in ['2a','3a','4','6','8a','T1']:
    t=d.t[m]; rh=[k for k,v in t.items() if v=='rock']
    if rh: pix.append(d.pics[m][B.hexes_mask(rh,-8,0)[...,0]>0.5])
pix=np.concatenate(pix); L=pix.mean(1)
bins=np.arange(0,257,4); lut=np.zeros((256,3),np.float32)
for i in range(len(bins)-1):
    s=(L>=bins[i])&(L<bins[i+1])
    if s.sum()>30: lut[bins[i]:bins[i+1]]=np.median(pix[s],0)
# fill empty bins by interpolation
idx=np.where(lut.sum(1)>0)[0]
for c in range(3): lut[:,c]=np.interp(np.arange(256),idx,lut[idx,c])
qs=np.percentile(L,np.linspace(0,100,101))

rh=[k for k,v in t13.items() if v=='rock']
hsv=cv2.cvtColor(reg.astype(np.uint8),cv2.COLOR_RGB2HSV).astype(np.float32)
rk=((Bc>R-40)&(hsv[...,1]<110)&~((G>R+10)&(G>Bc+10))&(B.hexes_mask(rh,16,0)[...,0]>0.5)).astype(np.uint8)
rk=cv2.morphologyEx(rk,cv2.MORPH_OPEN,np.ones((2,2),np.uint8)); rk=cv2.morphologyEx(rk,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9)))
runion=(B.hexes_mask(rh,0.5,0)[...,0]>0.5).astype(np.uint8); rinner=cv2.erode(runion,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9)))
rk=rk*rinner
ff=rk.copy(); h,w_=ff.shape; m2=np.zeros((h+2,w_+2),np.uint8); cv2.floodFill(ff,m2,(0,0),1); rk=(rk|(1-ff)).astype(np.uint8)          # (no holes in the ridge)
Lr=reg.mean(2); Lr=np.clip(Lr+1.2*(Lr-cv2.GaussianBlur(Lr,(0,0),4)),0,255); vals=Lr[rk>0]          # (crevices and edges a little stronger, as on BGA's rocks)
ranks=np.searchsorted(np.sort(vals),Lr)/len(vals); ranks=np.searchsorted(np.sort(vals),Lr)/len(vals)
Lm=np.interp(np.clip(ranks,0,1)*100,np.arange(101),qs)
rockc=lut[np.clip(Lm,0,255).astype(int)]
shade=np.clip(1-Lm/175,0,1)[...,None]; rockc=np.clip(rockc+shade*np.array([-28,-14,40]),0,255)          # (the blue of BGA's crevices)
rdi=cv2.distanceTransform(rk,cv2.DIST_L2,5); rdo=cv2.distanceTransform(1-rk,cv2.DIST_L2,5)
ra=np.clip(rdi/1.5,0,1)
groundr=lut[np.full(Lr.shape,175)]*np.clip(0.72+0.28*np.clip(rdo/14,0,1),0,1)[...,None]          # light grey-blue snow between the rocks, darker right at them (as on BGA's rock hexes)
groundr=groundr+(out.mean(2)-cv2.GaussianBlur(out.mean(2),(0,0),6))[...,None]*0.4
rhexm=B.hexes_mask(rh,-2.5,0.7)[...,0]
col=groundr*(1-ra[...,None])+rockc*ra[...,None]
out=out*(1-rhexm[...,None])+col*rhexm[...,None]
lines=cv2.GaussianBlur(edge_band(rh,1.6),(0,0),0.6)*np.where(ra>0.5,0.25,1.0)
out=out*(1-lines[...,None])+d.pics['T1']*lines[...,None]
print('rock share', ra[B.hexes_mask(rh,0,0)[...,0]>0.5].mean())
# 4) the areas' shading (purple on the regular picture), slate blue, on the plain hexes only
p=np.clip((Bc-(R+G)/2+80)/75,0,1)
plain=B.hexes_mask([k for k,v in t13.items() if v=='plain'],-2.5,0.7)[...,0]
m=cv2.GaussianBlur(p,(0,0),3)*plain
k=0.6; out=out*(1-k*m[...,None])+out*np.array([0.60,0.68,0.85])*(k*m[...,None])
Image.fromarray(np.clip(out,0,255).astype(np.uint8)).save(B.OUT/'map-13.jpg',quality=92)
