"""Single-model engineering preview from the independently validated mesh."""
from pathlib import Path
import vtk,trimesh,numpy as np
from vtk.util.numpy_support import numpy_to_vtk,numpy_to_vtkIdTypeArray
m=trimesh.load_mesh('work/repaired-dcb-outward-trial/proposal_INTERNAL_ONLY.stl')
p=vtk.vtkPoints();p.SetData(numpy_to_vtk(np.asarray(m.vertices),deep=True))
c=vtk.vtkCellArray();c.SetCells(len(m.faces),numpy_to_vtkIdTypeArray(np.column_stack((np.full(len(m.faces),3),m.faces)).astype(np.int64).ravel(),deep=True))
poly=vtk.vtkPolyData();poly.SetPoints(p);poly.SetPolys(c)
x,y,z=m.triangles_center.T;cy=np.where(y>-75,-24.3441214388219,-127.06330061074)
rad=np.sqrt((x-62.4283476065883)**2+(y-cy)**2)
mask=(z>=29.0000002)&(z<=33.500001)&(rad>26.64057)&(x>55)&((y>-30)|(y<-120))
colors=np.tile(np.array([131,151,169],dtype=np.uint8),(len(m.faces),1));colors[mask]=[238,155,38]
poly.GetCellData().SetScalars(numpy_to_vtk(colors,deep=True,array_type=vtk.VTK_UNSIGNED_CHAR))
norm=vtk.vtkPolyDataNormals();norm.SetInputData(poly);norm.SetFeatureAngle(35);norm.ConsistencyOn();norm.Update()
mapper=vtk.vtkPolyDataMapper();mapper.SetInputConnection(norm.GetOutputPort());mapper.SetScalarModeToUseCellData()
actor=vtk.vtkActor();actor.SetMapper(mapper);actor.GetProperty().SetInterpolationToPhong();actor.GetProperty().SetAmbient(.25);actor.GetProperty().SetDiffuse(.75)
ren=vtk.vtkRenderer();ren.SetBackground(.957,.969,.98);ren.AddActor(actor)
center=m.bounds.mean(axis=0);camera=ren.GetActiveCamera();camera.SetFocalPoint(*center);camera.SetPosition(*(center+np.array([165,-165,150])));camera.SetViewUp(0,0,1);camera.ParallelProjectionOn();camera.SetParallelScale(115)
def text(s,x,y,size):
 a=vtk.vtkTextActor();a.SetInput(s);a.SetPosition(x,y);a.GetTextProperty().SetFontSize(size);a.GetTextProperty().SetColor(.09,.17,.23);ren.AddActor2D(a)
text('DCB115: 2 mm outward trial',70,1005,36)
text('Orange shows reinforcement at the bases of both tall curves.',70,957,22)
text('Visual feasibility proposal | Not approved for printing | Fit and blend review pending',70,45,19)
win=vtk.vtkRenderWindow();win.SetOffScreenRendering(1);win.AddRenderer(ren);win.SetSize(1500,1100);win.Render()
capture=vtk.vtkWindowToImageFilter();capture.SetInput(win);capture.Update()
writer=vtk.vtkPNGWriter();writer.SetFileName('outputs/phase0/DCB115-outward-trial-preview.png');writer.SetInputConnection(capture.GetOutputPort());writer.Write();win.Finalize()
print('Rendered validated candidate')
