# Park Nova, Reconstruction: recolours the sand of the sandbox picture into realistic playground sand.
# Source: sandbox-castle-oat-beige.webp (next to this script). Sand = sand-coloured pixels inside the frame (+ the castle),
# rougher grain + a few small pebbles, the moat kept as water and widened 5 px each side (its original pixels stay, the new rim
# takes the median water colour), the sand along it darkened as wet. Toys, frame, flag untouched.
# Run: python recolor_sand.py I   -> sand-I.png in this folder; then save as webp q90 to web/assets/reconstruction/sandbox-castle.webp
# Shades: I = Yellow play sand (shipped). D/F/G/H/J = the other mock shades.
import sys, numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as ndi
import os
HERE=os.path.dirname(os.path.abspath(__file__))
SRC=os.environ.get('SAND_SRC',os.path.join(HERE,'sandbox-castle-oat-beige.webp'))   # the delivered Oat Beige picture, kept as the source
OUT=os.environ.get('SAND_OUT',HERE)
src=Image.open(SRC).convert('RGBA'); W,H=src.size
A=np.array(src).astype(np.float32); rgb=A[...,:3]/255; alpha=A[...,3]
R,G,B=rgb[...,0],rgb[...,1],rgb[...,2]
mx=rgb.max(-1); mn=rgb.min(-1); sat=(mx-mn)/np.maximum(mx,1e-4); V=mx
hue=np.zeros_like(R); d=np.maximum(mx-mn,1e-4)
hue=np.where(mx==R,((G-B)/d)%6,np.where(mx==G,(B-R)/d+2,(R-G)/d+4))*60
Y=0.299*R+0.587*G+0.114*B
def sm(x,a,b): t=np.clip((x-a)/(b-a),0,1); return t*t*(3-2*t)
def poly_mask(pts,grow=0,blur=4):
    im=Image.new('L',(W,H),0); ImageDraw.Draw(im).polygon(pts,fill=255)
    if grow>0: im=im.filter(ImageFilter.MaxFilter(grow*2+1))
    return np.array(im.filter(ImageFilter.GaussianBlur(blur))).astype(np.float32)/255
inner=poly_mask([(78,352),(796,196),(1486,356),(1520,672),(792,846),(58,668)],grow=7)
castle=poly_mask([(598,120),(1000,120),(1000,360),(598,360)],blur=6)
region=np.maximum(inner,castle)
cast=poly_mask([(600,120),(1000,120),(1000,200),(1145,380),(1145,545),(415,545),(415,380),(600,200)],blur=14)
sticks=poly_mask([(812,566),(868,560),(952,632),(900,646)],grow=6)
# colour rules: sand-like hue, not strongly saturated (toys), not wood (reddish + saturated)
sandc=sm(hue,22,29)*(1-sm(hue,52,60))*(1-sm(sat,0.60,0.70))*sm(V,0.40,0.52)
woodc=sm(sat,0.56,0.66)*(1-sm(hue,27,32))
sandw=region*sandc*(1-woodc)*(1-sticks)*(alpha/255)
rb=(R-B)*255
yy,xx=np.mgrid[0:H,0:W]
moatbox=((xx>165)&(xx<1215)&(yy>335)&(yy<660)).astype(np.float32)
core=((rb<64)&(V>0.5)&(moatbox>0)&(inner>0.9))
core=ndi.binary_opening(core,iterations=1)
lab,nl=ndi.label(core); sizes=ndi.sum(core,lab,range(1,nl+1))
keep=np.isin(lab,[i+1 for i,z in enumerate(sizes) if z>3000])
print('moat parts',sorted(int(z) for z in sizes if z>250))
core=ndi.binary_closing(keep,iterations=3)          # the one moat ring, gaps closed
wide=ndi.binary_dilation(core,iterations=5)               # more water: the ring 5 px wider each side
water=np.clip(ndi.gaussian_filter(wide.astype(np.float32),1.6)*1.15,0,1)
bank=np.clip(ndi.gaussian_filter(ndi.binary_dilation(wide,iterations=14).astype(np.float32),5)*1.1,0,1)*(1-water)
wref=rgb[core].reshape(-1,3); WMED=np.median(wref,0); YW=np.median(Y[core])
moat=water
sandw=np.clip(sandw*(1-water),0,1)

rng=np.random.default_rng(7)
def noise(sig,seed):
    r=np.random.default_rng(seed).standard_normal((H,W)).astype(np.float32)
    n=ndi.gaussian_filter(r,sig); return n/n.std()
n_grain=noise(0.9,1); n_a=noise(3.5,2); n_b=noise(9,3); n_c=noise(26,4); n_d=noise(70,5)
# crumbly relief (light from upper-left): gradient of a smooth clod field
clod=noise(6.5,11)
gy,gx=np.gradient(clod)
relief=(-(gx*-0.52+gy*-0.74))   # lit where the surface faces up-left
relief/= (np.abs(relief).std()+1e-6)

lo,hi=np.percentile(Y[sandw>0.8],[3,97])
def ramp(t,sh,mid,hi_):
    t=np.clip(t,0,1)[...,None]
    a=sh+(mid-sh)*np.clip(t/0.5,0,1); b=mid+(hi_-mid)*np.clip((t-0.5)/0.5,0,1)
    return np.where(t<0.5,a,b)

def hexc(s): s=s.lstrip('#'); return np.array([int(s[i:i+2],16) for i in (0,2,4)],np.float32)/255

def pebbles(canvas,mask,pal,seed,count=190):
    rng=np.random.default_rng(seed)
    out=canvas.copy(); sh=np.zeros((H,W),np.float32)
    ys,xs=np.where(mask>0.9)
    L=np.array([-0.52,-0.62,0.58]); L/=np.linalg.norm(L)
    layer=Image.fromarray((out*255).astype('uint8'))
    for _ in range(count):
        i=rng.integers(len(ys)); cx,cy=xs[i],ys[i]
        r=rng.uniform(3.0,8.5); asp=rng.uniform(0.55,0.9); rot=rng.uniform(0,np.pi)
        x0,x1=int(cx-r*1.6),int(cx+r*1.6)+1; y0,y1=int(cy-r*1.6),int(cy+r*1.6)+1
        if x0<2 or y0<2 or x1>W-2 or y1>H-2: continue
        gx_,gy_=np.meshgrid(np.arange(x0,x1)-cx,np.arange(y0,y1)-cy)
        u=gx_*np.cos(rot)+gy_*np.sin(rot); v=-gx_*np.sin(rot)+gy_*np.cos(rot)
        q=(u/r)**2+(v/(r*asp))**2
        m=np.clip((1-q)*r*0.9,0,1)            # soft edge
        z=np.sqrt(np.clip(1-q,0,1))
        nx,ny=u/r*np.cos(rot)-v/(r*asp)*np.sin(rot)*0,0
        # normal in image axes
        ux,uy=np.cos(rot),np.sin(rot)
        nxi=(u/r)*ux/1.0-(v/(r*asp))*uy*asp*0+ (u/r)*0
        # simple dome shading
        nxs=gx_/(r*1.15); nys=gy_/(r*1.15*asp+1e-3)
        nzs=np.sqrt(np.clip(1-nxs**2-nys**2,0,1))
        shade=np.clip(0.55+0.65*(nxs*L[0]+nys*L[1]+nzs*L[2]),0.25,1.25)
        col=pal[rng.integers(len(pal))]*(0.88+0.24*rng.random())
        pc=np.clip(col[None,None,:]*shade[...,None],0,1)
        # contact shadow, offset down-right
        sx=int(round(r*0.35)); sy=int(round(r*0.3))
        sm_=ndi.shift(m,(sy,sx),order=1)*0.38
        sub=out[y0:y1,x0:x1]
        sub=sub*(1-sm_[...,None]*(1-m[...,None]))
        sub=sub*(1-m[...,None])+pc*m[...,None]
        out[y0:y1,x0:x1]=sub
    return out

def make(name,sh,mid,hi_,wet,rough=1.0,seed=0):
    sh,mid,hi_,wet=map(hexc,(sh,mid,hi_,wet))
    Yn=Y.copy()
    # flatten the very bright ripple highlights a little so the sand does not read as pale beach
    t=(Yn-lo)/(hi-lo)
    t=0.5+(t-0.5)*0.92
    rr=rough*(1-0.65*cast)
    t=t+rr*(0.020*n_grain+0.022*n_a+0.030*n_b+0.036*n_c+0.040*n_d+0.030*relief*np.clip(0.4+0.6*(n_a*0.5+0.5),0,1))
    col=ramp(t,sh,mid,hi_)
    # darkening in the cracks between clods
    crack=np.clip(-(clod)-1.1,0,1)*0.5*rough*(1-cast*0.7)
    col=col*(1-crack[...,None]*0.22)
    base=rgb.copy()
    out=base*(1-sandw[...,None])+col*sandw[...,None]
    out=out*(1-0.20*bank[...,None]*sandw[...,None])                    # wet sand along the banks
    shade=np.clip(Y/YW,0.8,1.2)[...,None]
    wfill=np.where(core[...,None],rgb,np.clip(WMED*shade,0,1))           # the original water, the new rim in its colour
    wfill=wfill*0.92+(col*0.62)*0.08                                    # a touch of the sand bed showing through
    wfill=np.clip(wfill*np.array([0.95,1.0,1.07],np.float32),0,1)
    wfill=np.where(core[...,None],rgb,wfill)
    out=out*(1-water[...,None])+wfill*water[...,None]
    # moat -> wet soil with a faint sky sheen
    wy=(Y-0.30)/0.45
    wcol=ramp(np.clip(wy,0,1)*0.8+0.1,wet*0.86,wet,np.clip(wet*1.18+0.02,0,1))
    sheen=np.clip((B-R)*0+(Y-0.62)*2.2,0,1)[...,None]*0.25
    wcol=wcol*(1-sheen)+np.array([0.72,0.76,0.78],np.float32)*sheen
    # pebbles + specks on the sand
    pal=[mid*1.22,mid*0.80,mid*0.95+np.array([.04,.03,.02],np.float32),np.array([.55,.50,.43],np.float32),mid*1.12]
    pal=[np.clip(p,0,1) for p in pal]
    pm=(sandw*(1-castle*0.0))
    ok=ndi.binary_erosion(sandw>0.97,iterations=14)&(cast<0.05)&(bank<0.05)
    out=pebbles(out,ok.astype(np.float32),pal,seed+1,count=int(30*rough))
    rs=np.random.default_rng(seed+2)
    for tone,cnt in ((mid*0.66,900),(np.clip(mid*1.25,0,1),900)):
        ys,xs=np.where(sandw>0.9); idx=rs.integers(len(ys),size=int(cnt*rough))
        for i in idx:
            x,y=xs[i],ys[i]; s=rs.integers(1,3)
            out[y:y+s,x:x+s]=out[y:y+s,x:x+s]*0.4+tone*0.6
    img=np.clip(out,0,1)
    res=Image.fromarray(np.dstack([(img*255).astype('uint8'),alpha.astype('uint8')]),'RGBA')
    res.save(os.path.join(OUT,f'sand-{name}.png'))
    return res

if __name__=='__main__':
    V_=dict(
      D=('#7A6650','#AB9078','#D6C0A2','#000000'),   # Silt taupe (kept)
      F=('#857560','#B4A28A','#DCCFB8','#000000'),   # Washed play sand
      G=('#7C6E5C','#A79884','#D2C6B2','#000000'),   # Grey-buff coarse sand
      H=('#83694A','#B39770','#DAC39C','#000000'),   # Warm buff sand
      I=('#8C6C40','#BF9C62','#E2C690','#000000'),   # Yellow play sand
      J=('#8F6834','#C69A56','#E6C280','#000000'),   # Builder's yellow sand
    )
    which=sys.argv[1:] or list(V_)
    for k in which:
        make(k,*V_[k],seed=ord(k)); print('done',k,flush=True)
