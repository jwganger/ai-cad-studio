from OCP.STEPControl import STEPControl_Reader
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps

def read(path):
    r=STEPControl_Reader()
    r.ReadFile(path)
    r.TransferRoots()
    return r.OneShape()

for p in ['work/fusion-exports/Milwaukee Packout Cleat.step','work/real-samples/Dewalt Foldable Hose Hanger Bracket.step']:
    a,b=read(p),read(p)
    op=BRepAlgoAPI_Cut(a,b)
    op.Build()
    d=op.Shape()
    props=GProp_GProps()
    BRepGProp.VolumeProperties_s(d,props)
    print(p,'valid',BRepCheck_Analyzer(d).IsValid(),'cut volume',props.Mass(),flush=True)
