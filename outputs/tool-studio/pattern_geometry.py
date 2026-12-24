"""Body pattern transforms. Original body is always instance zero."""
import math
from OCP.gp import gp_Pnt, gp_Dir, gp_Ax1, gp_Trsf, gp_Vec

def scalar(value, limit=10000):
    if type(value) not in (int, float) or not math.isfinite(value) or abs(value)>limit:
        raise ValueError('Pattern values must be finite and within range')
    return value

def vector(value):
    if not isinstance(value, list) or len(value)!=3:
        raise ValueError('Pattern axis needs three coordinates')
    return [scalar(v) for v in value]

def direction(value):
    value=vector(value); length=math.sqrt(sum(v*v for v in value))
    if length<1e-9: raise ValueError('Select a nonzero pattern axis')
    return [v/length for v in value]

def quantity(value):
    if type(value) not in (int,float) or not math.isfinite(value) or value!=int(value) or not 1<=value<=100:
        raise ValueError('Pattern quantity must be a whole number from 1 to 100')
    return int(value)

def distances(count, distance, distribution, symmetric=False):
    count=quantity(count); distance=scalar(distance)
    if distribution not in ('extent','spacing'): raise ValueError('Choose Extent or Spacing')
    if count==1 or distance==0: return [0.0]
    positive=math.ceil((count-1)/2) if symmetric else count-1
    step=distance/positive if distribution=='extent' else distance
    indices=list(range(1,positive+1))
    if symmetric: indices+=list(range(-1,-(count-1-positive)-1,-1))
    return [0.0]+[i*step for i in indices]

def transforms(op):
    mode=op.get('pattern_type')
    if mode=='rectangular':
        axes=op.get('axes',[])
        if len(axes)!=2: raise ValueError('Select two rectangular pattern directions')
        units=[direction(a['direction']) for a in axes]
        if abs(sum(a*b for a,b in zip(*units)))>1e-6:
            raise ValueError('Rectangular pattern directions must be perpendicular')
        offsets=[distances(a.get('quantity',3),a.get('distance',0),op.get('distribution','extent'),a.get('symmetric',False)) for a in axes]
        if len(offsets[0])*len(offsets[1])>100: raise ValueError('Pattern exceeds 100 instances')
        result=[]
        for j,y in enumerate(offsets[1]):
            for i,x in enumerate(offsets[0]):
                if i==j==0: continue
                t=gp_Trsf();t.SetTranslation(gp_Vec(*[x*a+y*b for a,b in zip(*units)]))
                result.append((f'{i}-{j}',t))
        return result
    if mode=='circular':
        axis=op.get('pattern_axis',{}); origin=vector(axis.get('origin',[0,0,0])); unit=direction(axis.get('direction',[0,0,1]))
        count=quantity(op.get('quantity',3)); distribution=op.get('distribution','full')
        if distribution=='full': angles=[360*i/count for i in range(1,count)]
        elif distribution in ('partial','symmetric'):
            angle=scalar(op.get('angle',180),360)
            angles=distances(count,angle/2 if distribution=='symmetric' else angle,'extent',distribution=='symmetric')[1:]
        else: raise ValueError('Choose Full, Partial or Symmetric')
        result=[]
        for i,angle in enumerate(angles,1):
            t=gp_Trsf();t.SetRotation(gp_Ax1(gp_Pnt(*origin),gp_Dir(*unit)),math.radians(angle));result.append((str(i),t))
        return result
    raise ValueError('Unknown pattern type')
