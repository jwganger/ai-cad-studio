"""Printable support columns bounded by Studio's painted XY footprints."""
import copy
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
sys.path.append(str(Path(__file__).resolve().parents[1]/"work/packout-fit-test/deps"))
import shapely
from shapely.geometry import Point, Polygon, LineString
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely.affinity import translate

NAME = "Studio painted support "
CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PROD = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
ET.register_namespace("", CORE)
ET.register_namespace("p", PROD)
ET.register_namespace("BambuStudio", "http://schemas.bambulab.com/package/2021")
IDENTITY = "1 0 0 0 1 0 0 0 1 "
def tag(name):
    return "{%s}%s" % (CORE,name)

def support_mesh(poly, top_z, volume, bottom=0.):
    vertices, indices, faces = [], {}, []
    def face(points):
        ids = []
        for x,y,z in points:
            key=(x,y,z)
            if key not in indices:
                indices[key]=len(vertices)
                vertices.append(key)
            ids.append(indices[key])
        faces.append(ids)
    poly=orient(poly,sign=1)
    for tri in shapely.constrained_delaunay_triangles(poly).geoms:
        pts=list(orient(tri,sign=1).exterior.coords)[:3]
        face([(x,y,top_z(x,y)) for x,y in pts])
        face([(x,y,bottom) for x,y in reversed(pts)])
    for ring in [poly.exterior,*poly.interiors]:
        for a,b in zip(ring.coords, list(ring.coords)[1:]):
            face([(*a,bottom),(*b,bottom),(*b,top_z(*b))])
            face([(*a,bottom),(*b,top_z(*b)),(*a,top_z(*a))])
    model=ET.Element(tag("model"),unit="millimeter")
    obj=ET.SubElement(ET.SubElement(model,tag("resources")),tag("object"),id=volume,type="model")
    mesh=ET.SubElement(obj,tag("mesh"))
    vs=ET.SubElement(mesh,tag("vertices"))
    for xyz in vertices:
        ET.SubElement(vs,tag("vertex"),dict(zip("xyz",map(str,xyz))))
    ts=ET.SubElement(mesh,tag("triangles"))
    for ids in faces:
        ET.SubElement(ts,tag("triangle"),dict(zip(("v1","v2","v3"),map(str,ids))))
    ET.SubElement(model,tag("build"))
    return ET.tostring(model)

def make_project(prepared, source, marks, output):
    if not isinstance(marks,list) or not 1<=len(marks)<=2000:
        raise ValueError("Paint between 1 and 2000 brush points.")
    data=source.read_bytes()
    dtype=np.dtype([("normal","<f4",3),("v","<f4",(3,3)),("attr","<u2")])
    mesh=np.frombuffer(data,dtype=dtype,offset=84)["v"].astype(float)
    low=mesh.min(axis=(0,1))
    disks=[]
    for mark in marks:
        if not isinstance(mark,list) or len(mark)!=4 or not all(type(v) in (int,float) and math.isfinite(v) for v in mark):
            raise ValueError("Invalid support brush point.")
        x,y,z,d=mark
        if not .1<=d<=30:
            raise ValueError("Brush diameter must be 0.1 to 30 mm.")
        disks.append(Point(x,y).buffer(d/2,quad_segs=24))
    paint=unary_union(disks)
    with ZipFile(prepared) as package:
        files={n:package.read(n) for n in package.namelist()}
    rootname="3D/3dmodel.model"
    cfgname="Metadata/model_settings.config"
    settingsname="Metadata/project_settings.config"
    relname="3D/_rels/3dmodel.model.rels"
    main=ET.fromstring(files[rootname])
    config=ET.fromstring(files[cfgname])
    rel=ET.fromstring(files[relname])
    obj=main.find("{*}resources/{*}object")
    item=main.find("{*}build/{*}item")
    transform=list(map(float,item.get("transform").split()))
    if not np.allclose(transform[:9],[1,0,0,0,1,0,0,0,1]):
        raise ValueError("Painted supports require the saved model orientation.")
    settings=json.loads(files[settingsname])
    settings.update(enable_support="0",enable_arc_fitting="0",print_sequence="by layer")
    layer=float(settings["layer_height"]);first=float(settings["initial_layer_print_height"])
    gap=max(layer,float(settings["support_top_z_distance"]))
    lower=mesh.min(axis=1);upper=mesh.max(axis=1)
    regions={}
    for i,patch in enumerate(paint.geoms if paint.geom_type=="MultiPolygon" else [paint],1):
        members=[m for m,d in zip(marks,disks) if patch.intersects(d.representative_point())]
        x,y,z,_=members[0]
        xmin,ymin,xmax,ymax=patch.bounds
        near=(upper[:,0]>=xmin)&(lower[:,0]<=xmax)&(upper[:,1]>=ymin)&(lower[:,1]<=ymax)
        triangles=mesh[near]
        roof_normal=None
        for tri in triangles:
            normal=np.cross(tri[1]-tri[0],tri[2]-tri[0])
            if normal[2]>=-1e-9 or not Polygon(tri[:,:2]).buffer(.0001).covers(Point(x,y)):continue
            if abs(np.dot(normal,np.array([x,y,z])-tri[0])/normal[2])<.02:
                roof_normal=normal
                break
        if roof_normal is None:raise ValueError("Paint the underside of a surface that needs support.")
        def roof(px,py):
            return z-((px-x)*roof_normal[0]+(py-y)*roof_normal[1])/roof_normal[2]
        if any(abs(roof(px,py)-pz)>.02 for px,py,pz,_ in members):
            raise ValueError("This stroke crosses different faces. Use separate smaller marks.")
        roofs=[]
        lower_surfaces=[]
        highest_obstruction=None
        for tri in triangles:
            delta=tri[:,2]-roof(tri[:,0],tri[:,1])
            if min(delta)>.02:continue
            xy=Polygon(tri[:,:2])
            if xy.area<1e-10:xy=LineString(tri[:,:2])
            common=xy.intersection(patch)
            if common.is_empty:continue
            if xy.geom_type=="Polygon":
                coords=shapely.get_coordinates(common)
                slope=np.cross(tri[1]-tri[0],tri[2]-tri[0])
                tz=tri[0,2]-((coords[:,0]-tri[0,0])*slope[0]+(coords[:,1]-tri[0,1])*slope[1])/slope[2]
                overlap_delta=tz-roof(coords[:,0],coords[:,1])
            else:
                overlap_delta=delta
            if min(overlap_delta)<-.02:
                # The first upward-facing surface below the painted roof can carry the column.
                if xy.geom_type=="Polygon":
                    high=float(max(tz))
                    if slope[2]>0 and max(tz)-min(tz)<.002:
                        lower_surfaces.append((high,common))
                else:
                    high=float(max(tri[:,2]))
                highest_obstruction=high if highest_obstruction is None else max(highest_obstruction,high)
            if xy.area and max(abs(delta))<.02:roofs.append(xy)
        patch=patch.intersection(unary_union(roofs))
        if patch.is_empty or patch.geom_type!="Polygon":
            raise ValueError("Keep each brush mark on its selected underside. Reduce the diameter near an edge.")
        bottom=0.
        if highest_obstruction is not None:
            landing=[area for h,area in lower_surfaces if abs(h-highest_obstruction)<.002]
            if not landing or patch.difference(unary_union(landing)).area>.0001:
                raise ValueError("This mark crosses the edge of its landing. Paint over one level surface.")
            bottom=highest_obstruction-low[2]+max(layer,float(settings["support_bottom_z_distance"]))
        def top_z(px,py):
            return roof(px,py)-low[2]-gap
        if min(top_z(px,py) for px,py in patch.exterior.coords)<bottom+first:
            raise ValueError("There is no room for support below this mark.")
        # Leave a small slicing tolerance inside the paint; validate deposited widths independently.
        inset=patch.buffer(-.065)
        if inset.is_empty or inset.geom_type!="Polygon" or inset.buffer(-float(settings["line_width"])/2).is_empty:
            raise ValueError("This mark is narrower than a printable bead. Increase the brush diameter.")
        volume=str(2*i+1);shape=support_mesh(inset,top_z,volume,bottom)
        ident=str(2*i+2);name=NAME+str(i)
        modelpath=f"/3D/Objects/paint_{i}.model"
        files[modelpath.lstrip("/")]=shape
        new=copy.deepcopy(obj);new.set("id",ident)
        comp=new.find("{*}components/{*}component")
        comp.set("{%s}path"%PROD,modelpath);comp.set("objectid",volume);comp.set("transform",IDENTITY+"0 0 0")
        build=copy.deepcopy(item);build.set("objectid",ident)
        build.set("transform",IDENTITY+f"{transform[9]} {transform[10]} 0")
        for el in [new,comp,build]:
            el.attrib.pop("{%s}UUID"%PROD,None)
        main.find("{*}resources").append(new);main.find("{*}build").append(build)
        relation=copy.deepcopy(next(iter(rel)));relation.set("Id",f"paint{i}");relation.set("Target",modelpath);rel.append(relation)
        c=ET.SubElement(config,"object",id=ident)
        for k,val in {"name":name,"extruder":"1","brim_type":"no_brim","brim_width":"0"}.items():
            ET.SubElement(c,"metadata",key=k,value=val)
        part=ET.SubElement(c,"part",id=volume,subtype="normal_part")
        ET.SubElement(part,"metadata",key="name",value=name)
        if bottom:
            # Raised supports belong to the model assembly so import cannot drop
            # them onto the plate as free-standing objects.
            main.find("{*}build").remove(build)
            main.find("{*}resources").remove(new)
            obj.find("{*}components").append(comp)
            comp.set("transform",IDENTITY+f"0 0 {-transform[11]}")
            config.remove(c)
            config.find("object").append(part)
        inst=ET.SubElement(config.find("plate"),"model_instance")
        if bottom:config.find("plate").remove(inst)
        for k,val in {"object_id":ident,"instance_id":"0","identify_id":str(5000+i)}.items():
            ET.SubElement(inst,"metadata",key=k,value=val)
        ox,oy=map(float,settings["extruder_offset"][0].split("x"))
        peak=max(top_z(px,py) for px,py in inset.exterior.coords)
        dx,dy=transform[9]-ox,transform[10]-oy
        # Roof plane in machine coordinates, before the top separation gap.
        sx,sy=-roof_normal[:2]/roof_normal[2]
        intercept=roof(-dx,-dy)-low[2]
        printable=inset.buffer(-float(settings["line_width"])/2)
        printable_peak=max(top_z(px,py) for px,py in shapely.get_coordinates(printable))
        regions[name]=(translate(patch,dx,dy),peak,layer,bottom,(sx,sy,intercept),printable_peak)
    files.update({rootname:ET.tostring(main),cfgname:ET.tostring(config),relname:ET.tostring(rel).replace(b"ns0:",b"").replace(b"xmlns:ns0=",b"xmlns="),settingsname:json.dumps(settings).encode()})
    with ZipFile(output,"w",ZIP_DEFLATED) as archive:
        for n,content in files.items():archive.writestr(n,content)
    return regions

def assembly_meshes(package, elevated):
    """Read back the slicing engine's actual part placements, in nozzle XY coordinates."""
    root=ET.fromstring(package.read("3D/3dmodel.model"))
    cfg=ET.fromstring(package.read("Metadata/model_settings.config"))
    options=json.loads(package.read("Metadata/project_settings.config"))
    nozzle=np.array([*map(float,options["extruder_offset"][0].split("x")),0.])
    parts={}
    def transform(vertices, element):
        t=np.fromstring(element.get("transform",IDENTITY+"0 0 0"),sep=" ")
        return vertices @ t[:9].reshape(3,3)+t[9:]
    for item in root.findall("{*}build/{*}item"):
        ident=item.get("objectid")
        names={p.get("id"):p.find("metadata[@key='name']").get("value")
               for p in cfg.findall(f"object[@id='{ident}']/part")}
        if not set(names.values()).intersection(elevated):continue
        obj=root.find(f"{{*}}resources/{{*}}object[@id='{ident}']")
        for component in obj.findall("{*}components/{*}component"):
            volume=component.get("objectid")
            doc=ET.fromstring(package.read(component.get("{%s}path"%PROD).lstrip("/")))
            mesh=doc.find(f".//{{*}}object[@id='{volume}']/{{*}}mesh")
            vs=np.array([[float(v.get(k)) for k in "xyz"] for v in mesh.find("{*}vertices")])
            vs=transform(transform(vs,component),item)-nozzle
            ix=[[int(t.get(k)) for k in ("v1","v2","v3")] for t in mesh.find("{*}triangles")]
            parts[names[volume]]=vs[ix]
    if set(elevated)-parts.keys():raise ValueError("Sliced plate lost a painted support part.")
    for name,(mask,_,_,bottom,(sx,sy,c),_) in elevated.items():
        triangles=parts[name]
        vertices=triangles.reshape(-1,3)
        if (vertices[:,2].min()<bottom-.001 or
            (vertices[:,2]>sx*vertices[:,0]+sy*vertices[:,1]+c).any()):
            raise ValueError("A support moved outside its landing or roof.")
        outline=unary_union([Polygon(t[:,:2]) for t in triangles if Polygon(t[:,:2]).area>1e-9])
        if not mask.buffer(.0001).covers(outline):
            raise ValueError("A sliced support part extends beyond the brush outline.")
    return parts


def section(mesh,z):
    # At a layer midpoint each crossing triangle contributes one outline segment.
    cross=mesh[(mesh[:,:,2].min(axis=1)<=z)&(mesh[:,:,2].max(axis=1)>z)]
    segments=[]
    for triangle in cross:
        points=[]
        for a,b in zip(triangle,triangle[[1,2,0]]):
            if (a[2]>z)!=(b[2]>z):
                xy=a[:2]+(b[:2]-a[:2])*((z-a[2])/(b[2]-a[2]))
                points.append(tuple(np.round(xy,5)))
        if len(points)==2 and points[0]!=points[1]:segments.append(LineString(points))
    return shapely.build_area(unary_union(segments))

def verify(package,regions,preview=None):
    with ZipFile(package) as z:
        info=ET.fromstring(z.read("Metadata/slice_info.config"))
        ids={o.get("identify_id"):o.get("name") for o in info.findall(".//plate/object") if o.get("name") in regions}
        lines=z.read("Metadata/plate_1.gcode").decode().splitlines()
    elevated={k:v for k,v in regions.items() if v[3]>0}
    with ZipFile(package) as z:
        meshes=assembly_meshes(z,elevated) if elevated else {}
    sections={}
    if set(ids.values())!=set(regions)-set(elevated):raise ValueError("Cannot identify all painted supports in the sliced plate.")
    active=None;relative=False;x=y=None;e=0.;width=None;height=0.
    all_heights=set()
    layers={name:set() for name in regions}
    for index,line in enumerate(lines):
        if line.startswith("; CHANGE_LAYER"):active=None
        if line.startswith("; Z_HEIGHT:"):
            height=float(line.split(":")[1]);all_heights.add(height)
        if line.startswith("; OBJECT_ID:"):active=ids.get(line.split(":")[1].strip())
        if line.startswith("; start printing object, unique label id:"):
            active=ids.get(line.rsplit(":",1)[1].strip())
        if line.startswith("; stop printing object, unique label id:"):active=None
        if line.startswith("; LINE_WIDTH:"):width=float(line.split(":")[1])
        if line.startswith("; FEATURE:") and "support" in line.lower():
            raise ValueError("Unexpected automatic support in output.")
        cmd=line.partition(";")[0].split()
        if not cmd:continue
        op=cmd[0]
        if op in ("M82","M83"):relative=op=="M83"
        if op not in ("G0","G1","G2","G3","G92"):continue
        a={k:float(v) for k,v in re.findall(r"([XYE])(-?[\d.]+)"," ".join(cmd[1:]))}
        nx,ny=a.get("X",x),a.get("Y",y)
        de=a.get("E",0) if relative else a.get("E",e)-e
        owner=active
        if elevated and op!="G92" and de>0 and (nx,ny)!=(x,y) and None not in (x,y,nx,ny):
            for candidate,(mask,peak,step,base,plane,_) in elevated.items():
                if not base<height<=peak+step/2+.005:continue
                lx,ly,rx,ry=mask.bounds
                if max(x,nx)<lx-1 or min(x,nx)>rx+1 or max(y,ny)<ly-1 or min(y,ny)>ry+1:continue
                # Use the cross sections of the exported parts for ownership,
                # independently of the brush polygon used for containment.
                if height not in sections:
                    sections.clear()
                    sections[height]={name:section(mesh,height-step/2) for name,mesh in meshes.items()}
                shapes=sections[height]
                shape=shapes[candidate]
                if shape.is_empty:continue
                mid=Point((x+nx)/2,(y+ny)/2)
                distance=shape.distance(mid)
                if distance<=1 and all(other.is_empty or other.distance(mid)>distance
                                       for name,other in shapes.items() if name!=candidate):
                    owner=candidate
                    if preview is not None:preview.append(index)
                    break
        if owner and op!="G92" and de>0 and (nx,ny)!=(x,y):
            if op not in ("G0","G1") or None in (x,y,nx,ny,width) or width<=0:
                raise ValueError(f"Cannot verify a painted support extrusion at {height}: {line}")
            region,limit,step,bottom,_,_=regions[owner]
            # Testing the entire centerline against the inset includes both rounded bead ends.
            segment=LineString([(x,y),(nx,ny)])
            clearance=segment.distance(region.boundary)
            if height<=bottom or height>limit+step/2+.005 or not region.covers(segment) or clearance < width/2:
                raise ValueError(f"The sliced support exceeds your paint on layer Z {height:g} mm. The plate was withheld.")
            layers[owner].add(height)
        x,y=nx,ny
        if "E" in a:e=a["E"] if op=="G92" or not relative else e+a["E"]
    for name,heights in layers.items():
        if not heights or max(heights)<regions[name][5]-regions[name][2]-.005 or heights!={z for z in all_heights if regions[name][3]+regions[name][2]/2-.005<z<=max(heights)}:
            raise ValueError("A painted support did not reach its contact layer. Try a wider mark.")
    return ids







