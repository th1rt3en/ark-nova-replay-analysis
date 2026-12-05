# Park Nova: removes the old brown patch inside the ring from the paths picture (it was a separate blob, not touching the ring)
import sys, numpy as np
from PIL import Image
from scipy import ndimage as ndi
p=sys.argv[1] if len(sys.argv)>1 else 'web/assets/park-oat-hardpack-entrance.webp'
a=np.array(Image.open(p).convert('RGBA')); lab,n=ndi.label(a[...,3]>0)
k=lab[495,1290]
if k: a[ndi.binary_dilation(lab==k,iterations=3),3]=0
Image.fromarray(a).save(p,quality=90,method=6)
