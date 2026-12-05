import numpy as np, cv2
from PIL import Image
SRC='/mnt/user-data/uploads/01a1282e-38d4-7540-91ad-5aaeb07b0514/'
PEL=SRC+'exec-ac1515ac-3da7-4cef-8745-e40c4ccb95c9.png'; MAL=SRC+'exec-29cec728-7e94-4d8f-8d7c-ad6279e35d7e.png'
W,H=1983,793; SPLIT=int(H*.451)
PAD=40
def cell(path,row,col=2,matte=False,cutoff=190):
    cols=[0,0.183,0.373,0.607,0.807,1]
    y0,y1=(0,SPLIT) if row==0 else (SPLIT,H)
    im=np.array(Image.open(path).convert('RGBA').crop((int(W*cols[col]),y0,int(W*cols[col+1]),y1))).astype(np.float32)
    if matte:   # the mallard sheet: pale backdrop -> alpha (as atlas.cjs neutralMatte, cutoff 210)
        rgb=im[:,:,:3]; lo=rgb.min(2); hi=rgb.max(2); lim=lambda t:np.clip(t,0,1)
        m=1-lim((lo-224)/24)*(1-lim((hi-lo-3)/15)); a=m*lim((im[:,:,3]-210)/(246-210))
        # take the pale backdrop out of the soft edge, then choke the edge a little
        bg=np.median(np.concatenate([rgb[:8].reshape(-1,3),rgb[-8:].reshape(-1,3)]),0)
        aa=np.clip(a,1e-3,1)[:,:,None]; rgb[:]=np.clip((rgb-bg*(1-aa))/aa,0,255)
        a=np.clip((a-.25)/.75,0,1); im[:,:,3]=a*255
    else: im[:,:,3]=255*np.clip((im[:,:,3]-cutoff)/(246-cutoff),0,1)
    return np.pad(im,((PAD,PAD),(PAD,PAD),(0,0)))
def smooth(t): t=np.clip(t,0,1); return t*t*(3-2*t)
def grid(im): h,w=im.shape[:2]; X,Y=np.meshgrid(np.arange(w,dtype=np.float32),np.arange(h,dtype=np.float32)); return X,Y
def remap(im,mx,my): return cv2.remap(im,mx.astype(np.float32),my.astype(np.float32),cv2.INTER_CUBIC,borderMode=cv2.BORDER_CONSTANT,borderValue=0)
def magnify(im,c,R,k):
    """grow everything within R of c by k (smoothly fading to nothing at 1.6 R)"""
    X,Y=grid(im); cx,cy=c[0]+PAD,c[1]+PAD; dx,dy=X-cx,Y-cy; r=np.hypot(dx,dy)
    w=1-smooth((r-R)/(R*.9)); s=1/(1+(k-1)*w)
    return remap(im,cx+dx*s,cy+dy*s)
def bill(im,base,tip,s,width=40):
    """shorten the bill (base->tip) to s of its length; pixels past the new tip come from past the old one (transparent)"""
    X,Y=grid(im); b=np.array(base,np.float32)+PAD; t=np.array(tip,np.float32)+PAD; v=t-b; L=np.hypot(*v); u=v/L; n=np.array([-u[1],u[0]])
    a=(X-b[0])*u[0]+(Y-b[1])*u[1]; p=(X-b[0])*n[0]+(Y-b[1])*n[1]
    w=smooth(a/12)*(1-smooth((np.abs(p)-width)/14))           # only the bill (and a little round it)
    a2=np.where(a>0,a/s,a); sx=b[0]+a2*u[0]+p*n[0]; sy=b[1]+a2*u[1]+p*n[1]
    return remap(im,X+(sx-X)*w,Y+(sy-Y)*w)
def lower_head(im,top,neck_y0,neck_y1,d,x0=0,x1=9999):
    """move everything above neck_y0 down by d, fading through the neck to nothing at neck_y1 (a shorter neck)"""
    X,Y=grid(im); y0,y1=neck_y0+PAD,neck_y1+PAD; w=1-smooth((Y-y0)/(y1-y0)); w=w*(1-smooth(((x0+PAD)-X)/30))
    return remap(im,X,Y-d*w)
def plump(im,c,rx,ry,k):
    """swell the body round c"""
    X,Y=grid(im); cx,cy=c[0]+PAD,c[1]+PAD; dx,dy=(X-cx)/rx,(Y-cy)/ry; r=np.hypot(dx,dy); w=1-smooth(r-0.2); s=1/(1+(k-1)*w)
    return remap(im,cx+(X-cx)*s,cy+(Y-cy)*s)
def save(im,path,bg=None):
    a=np.clip(im,0,255).astype(np.uint8); Image.fromarray(a,'RGBA').save(path)
