"""Built-in calibrated silhouette extraction. Uses existing image/numeric libraries.

A contour is an observation, not proof of unseen surfaces or physical fit.
"""
import hashlib,math,json,io
from pathlib import Path
import numpy as np
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase3'))
from safe_images import rgb
from scipy.ndimage import label,binary_fill_holes

def extract(path):
    path=Path(path)
    return extract_bytes(path.read_bytes(),str(path))

def extract_bytes(raw,source='stored reference'):
    image=np.asarray(rgb(raw))
    # This adapter is specifically for isolated manufacturer photos on white.
    # It must reject busy captures instead of treating their background as a part.
    mask=image.min(axis=2)<200
    components,n=label(mask);sizes=np.bincount(components.ravel());sizes[0]=0
    if n==0:raise ValueError('No object silhouette found')
    mask=binary_fill_holes(components==sizes.argmax());ys,xs=np.where(mask)
    if len(xs)<100 or xs.min()==0 or ys.min()==0 or xs.max()==image.shape[1]-1 or ys.max()==image.shape[0]-1:raise ValueError('Object is missing, too small, or clipped; another view is needed')
    points=[]
    for y in range(int(ys.min()),int(ys.max())+1):
        xx=np.where(mask[y])[0]
        if len(xx):points.append({'row':y,'left':int(xx.min()),'right':int(xx.max())})
    return {'source':source,'sha256':hashlib.sha256(raw).hexdigest(),'image_size':[int(image.shape[1]),int(image.shape[0])],'bounds_px':[int(xs.min()),int(ys.min()),int(xs.max()),int(ys.max())],'rows':points,'projection_assumption':'approximately orthographic; uncalibrated lens/perspective','critical_fit_verified':False}

def scale(profile,width_mm):
    if type(width_mm) not in (int,float) or not math.isfinite(width_mm) or width_mm<=0:raise ValueError('A positive scale span is required')
    x0,y0,x1,y1=profile['bounds_px'];factor=width_mm/(x1-x0)
    return {'mm_per_pixel':factor,'height_mm':(y1-y0)*factor,'width_mm':width_mm,'critical_fit_verified':False,'profile':profile}

def paired(front,side,width_mm,published_length_mm=None,published_height_mm=None):
    f=scale(front,width_mm);x0,y0,x1,y1=side['bounds_px'];factor=f['height_mm']/(y1-y0)
    inferred_length=(x1-x0)*factor
    discrepancies={}
    if published_length_mm is not None:discrepancies['length_vs_published_mm']=inferred_length-published_length_mm
    if published_height_mm is not None:discrepancies['height_vs_published_mm']=f['height_mm']-published_height_mm
    return {'front':f,'side':{'mm_per_pixel':factor,'profile':side},'inferred_length_mm':inferred_length,'inferred_height_mm':f['height_mm'],'comparison_residuals_mm':discrepancies,'owner_width_mm':width_mm,'critical_fit_verified':False,'unknowns':['Camera perspective and lens calibration','Occluded rail underside and depth','Latch motion and engagement','Independent fit-surface validation'],'note':'Width sets scale only. Agreement with that same width is not an independent accuracy test.'}

def section_constraints(pair,samples=32):
    if not 4<=samples<=128:raise ValueError('Unsupported section count')
    profiles=[pair['front']['profile'],pair['side']['profile']];answer=[]
    for frac in np.linspace(.01,.99,samples):
        spans=[]
        for i,p in enumerate(profiles):
            x0,y0,x1,y1=p['bounds_px'];row=min(p['rows'],key=lambda r:abs(r['row']-(y1-frac*(y1-y0))))
            factor=pair['front' if i==0 else 'side']['mm_per_pixel'];spans.append([(row['left']-x0)*factor,(row['right']-x0)*factor])
        answer.append({'z_mm':float(frac*pair['inferred_height_mm']),'x_interval_mm':spans[0],'y_interval_mm':spans[1]})
    return answer
