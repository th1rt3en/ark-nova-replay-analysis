import cv2, numpy as np, json, re
from PIL import Image
U='/mnt/user-data/uploads/ark-nova-replay-analysis-main/web/'
meta=json.loads(re.search(r'const META = (\{.*\});',open(U+'js/park-rendered.js').read()).group(1))
def trace(key,thr=150,eps=2.0,dil=6):
    m=meta[key]; a=np.array(Image.open(U+f'assets/attractions/{key}.webp').convert('RGBA'))[...,3]
    hist=np.bincount(a.ravel(),minlength=256)
    mask=(a>thr).astype(np.uint8)*255
    k=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(dil*2+1,dil*2+1))
    mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,k)            # bridge small gaps
    cs,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    out=[];tot=0
    for c in cs:
        if cv2.contourArea(c)<40*40: continue
        c=cv2.approxPolyDP(c,eps,True)[:,0,:]
        pts=[((x-m['anchor'][0])/m['ppu'],(y-m['anchor'][1])/m['ppu']) for x,y in c]
        out.append('M'+'L'.join(f'{x:.1f} {y:.1f}' for x,y in pts)+'Z'); tot+=len(c)
    print(key,m['size'],'alpha>0 share',round(float((a>0).mean()),2),'>150 share',round(float((a>150).mean()),2),'contours',len(out),'pts',tot)
    cv2.imwrite(f'bh/{key}_mask.png',mask)
    return ''.join(out)
res={k:trace(k) for k in ['arcade','booktower','observatory','studio','tower','tower-rock','well']}
json.dump(res,open('bh/paths.json','w'))
print({k:len(v) for k,v in res.items()})
