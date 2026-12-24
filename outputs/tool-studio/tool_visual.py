"""Deterministic CAD views for reference review; never a dimensional photo calibration."""
import io,math
from collections import Counter
import numpy as np
from PIL import Image,ImageDraw,ImageOps
VIEWS={'front':(0,1,0),'back':(0,-1,0),'left':(-1,0,0),'right':(1,0,0),'top':(0,0,1),'bottom':(0,0,-1),'front-left':(-1,1,.8),'front-right':(1,1,.8),'back-left':(-1,-1,.8),'back-right':(1,-1,.8),'underside-angle':(-1,-1,-.8)}
def jpeg(im):
 b=io.BytesIO();im.convert('RGB').save(b,'JPEG',quality=80);return b.getvalue()
def render(view,angle='back-left',size=480):
 direction=np.array(VIEWS.get(angle,VIEWS['back-left']),dtype=float);direction/=np.linalg.norm(direction)
 up=np.array([0.,0.,1.]) if abs(direction[2])<.99 else np.array([0.,1.,0.])
 right=np.cross(direction,up);right/=np.linalg.norm(right);up=np.cross(right,direction)
 faces=view['faces'];polys=[]
 for face in faces:
  pts=np.array(face['positions']);tri=np.array(face['triangles'])
  if pts.size==0 or tri.size==0:continue
  counts=Counter(tuple(sorted((int(t[i]),int(t[(i+1)%3])))) for t in tri for i in range(3))
  for t,xyz in zip(tri,pts[tri]):
   n=np.cross(xyz[1]-xyz[0],xyz[2]-xyz[0]);norm=np.linalg.norm(n)
   if norm<1e-12:continue
   light=.38+.50*abs(np.dot(n/norm,direction));color=tuple(int(v*light) for v in [115,145,155])
   xy=np.column_stack((xyz@right,-xyz@up));polys.append((float((xyz@direction).mean()),xy,color,[i for i in range(3) if counts[tuple(sorted((int(t[i]),int(t[(i+1)%3]))))]==1]))
 if not polys:raise ValueError('No renderable model')
 allpts=np.concatenate([x[1] for x in polys]);lo=allpts.min(0);hi=allpts.max(0);scale=(size-50)/max(hi-lo);center=(lo+hi)/2
 im=Image.new('RGB',(size,size),'white');draw=ImageDraw.Draw(im)
 for _,xy,color,boundary in sorted(polys,key=lambda p:p[0]):
  projected=[tuple(v) for v in ((xy-center)*scale+size/2)];draw.polygon(projected,fill=color)
  for i in boundary:draw.line([projected[i],projected[(i+1)%3]],fill=(45,60,65),width=1)
 draw.text((8,8),angle,fill='black');return im

def atlas(view):
 im=Image.new('RGB',(1440,1080),'white')
 for i,a in enumerate(VIEWS):im.paste(render(view,a,360),(i%4*360,i//4*360))
 return jpeg(im)

def pair(view,raw,angle):
 from safe_images import rgb
 ref=rgb(raw)
 pixels=np.asarray(ref);mask=np.min(pixels,axis=2)<225
 if np.mean(np.min(pixels[[0,-1],:,:],axis=2)>240)>.9 and mask.any():
  yy,xx=np.where(mask);ref=ref.crop((max(0,int(xx.min())-8),max(0,int(yy.min())-8),min(ref.width,int(xx.max())+9),min(ref.height,int(yy.max())+9)))
 ref.thumbnail((430,430));left=Image.new('RGB',(480,480),'white');left.paste(ref,((480-ref.width)//2,(480-ref.height)//2))
 im=Image.new('RGB',(960,480),'white');im.paste(left,(0,0));im.paste(render(view,angle),(480,0));ImageDraw.Draw(im).text((8,8),'Reference (perspective may differ)',fill='black');return jpeg(im)
