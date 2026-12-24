from pathlib import Path
import trimesh
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

mesh=trimesh.load_mesh('work/repaired-dcb-outward-trial/proposal_INTERNAL_ONLY.stl')
vertices=mesh.vertices;triangles=mesh.triangles
centers=triangles.mean(axis=1)
colors=[]
for x,y,z in centers:
    cy=-24.3441214388219 if y>-75 else -127.06330061074
    r=((x-62.4283476065883)**2+(y-cy)**2)**0.5
    changed=29.0000002<=z<=33.500001 and r>26.64057 and x>55 and (y>-30 or y<-120)
    colors.append('#ee9b26' if changed else '#8397a9')
fig=plt.figure(figsize=(13,9),facecolor='#f4f7fa')
ax=fig.add_subplot(111,projection='3d',computed_zorder=False)
ax.set_facecolor('#f4f7fa')
ax.add_collection3d(Poly3DCollection(triangles,facecolors=colors,shade=True,linewidths=0))
lo,hi=vertices.min(axis=0),vertices.max(axis=0)
ax.set_xlim(lo[0]-2,hi[0]+2);ax.set_ylim(lo[1]-2,hi[1]+2);ax.set_zlim(lo[2]-1,hi[2]+3)
ax.set_box_aspect(hi-lo);ax.view_init(elev=30,azim=-44);ax.set_axis_off()
fig.suptitle('DCB115 — 2 mm outward trial',fontsize=23,color='#182b3a',x=.08,ha='left',y=.95)
fig.text(.08,.9,'Orange marks the added material at the bases of the two tall curves.',fontsize=13,color='#384d5e')
fig.text(.08,.06,'FEASIBILITY PREVIEW • Not approved for printing • Blend and fit checks remain open',fontsize=11,color='#384d5e')
fig.subplots_adjust(left=0,right=1,bottom=.09,top=.88)
fig.savefig('outputs/phase0/DCB115-outward-trial-preview.png',dpi=130,facecolor=fig.get_facecolor())
print('Preview generated',len(triangles),'triangles')
