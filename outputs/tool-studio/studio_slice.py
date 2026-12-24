"""Local Studio slicing of a kept CAD revision and its deposited toolpaths."""
import base64
import io
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
from urllib.request import Request, urlopen
import uuid
from zipfile import ZipFile

import tool_api

ENGINE = Path(__file__).resolve().parents[2] / "studio-slicer" / "slice.py"
LOCK = threading.Lock()
PROFILE = ENGINE.with_name("shop-profile.json")
WORDS = re.compile(r"([XYEIJ])(-?[\d.]+)")


def preview_layers(gcode, folder, support_ids=(), support_lines=()):
    x = y = None
    paths = {}
    heights = []
    bounds = [math.inf, math.inf, -math.inf, -math.inf]
    role = ""
    active_support = False
    relative_e = False
    extruder = 0
    support_layers=[]
    def flush():
        if heights:
            if "Painted support" in paths:support_layers.append(len(heights))
            (folder / f"{len(heights)}.json").write_text(json.dumps({k: "".join(v) for k,v in paths.items()}))
        paths.clear()
    for index,line in enumerate(gcode.splitlines()):
        if line.startswith("; filament end gcode"):
            break
        if line.startswith("; OBJECT_ID:"):
            active_support = line.split(":")[1].strip() in support_ids
        if line.startswith("; CHANGE_LAYER"):
            active_support = False
            flush()
            heights.append(None)
            role = ""
        elif heights and line.startswith("; Z_HEIGHT:"):
            heights[-1] = float(line.split(":")[1])
        elif line.startswith("; FEATURE:"):
            role = line[10:].strip()
        cmd = line.partition(";")[0].strip().split()
        if not cmd:
            continue
        op = cmd[0]
        if op in ("M82", "M83"):
            relative_e = op == "M83"
        if op not in ("G0", "G1", "G2", "G3", "G92"):
            continue
        a = {k: float(v) for k,v in WORDS.findall(" ".join(cmd[1:]))}
        nx, ny = a.get("X", x), a.get("Y", y)
        e = a.get("E")
        deposit = e is not None and (e if relative_e else e-extruder) > 0
        if e is not None:
            extruder = e if op=="G92" or not relative_e else extruder+e
        if op!="G92" and heights and role and role!="Custom" and deposit and None not in (x,y,nx,ny) and (x,y)!=(nx,ny):
            start = f"M{x:g} {-y:g}"
            if op in ("G2","G3") and ("I" in a or "J" in a):
                cx,cy=x+a.get("I",0),y+a.get("J",0)
                radius=math.hypot(x-cx,y-cy)
                angle=math.atan2(ny-cy,nx-cx)-math.atan2(y-cy,x-cx)
                sweep=angle%(2*math.pi) if op=="G3" else (-angle)%(2*math.pi)
                start+=f"A{radius:g} {radius:g} 0 {int(sweep>math.pi)} {int(op=='G2')} "
            else:
                start+="L"
            paths.setdefault("Painted support" if active_support or index in support_lines else role,[]).append(f"{start}{nx:g} {-ny:g}")
            bounds=[min(bounds[0],x,nx),min(bounds[1],-y,-ny),max(bounds[2],x,nx),max(bounds[3],-y,-ny)]
        x,y=nx,ny
    flush()
    if not heights or not all(math.isfinite(v) for v in bounds):
        raise ValueError("No deposited layer paths found")
    def header(pattern):
        match=re.search(pattern,gcode[:4096])
        return match.group(1).strip() if match else None
    return dict(heights=heights,bounds=bounds,support_layers=support_layers,grams=header(r"total filament weight \[g\] : ([\d.]+)"),
                time=header(r"total estimated time: ([^\r\n]+)"))


def handle(store, data):
    project=data["project"]
    revision=data["revision"]
    design=tool_api.read(store,project)
    rev=next((r for r in design["revisions"] if r["id"]==revision),None)
    if not rev:
        raise ValueError("Keep this revision before slicing.")
    asset=rev["assets"]["model.stl"]
    position=data.get("position")
    placement_args=[]
    if position is not None:
        if not isinstance(position,list) or len(position)!=2 or not all(type(v) in (int,float) and math.isfinite(v) for v in position):
            raise ValueError("Enter a plate position in millimeters.")
        placement_args=["--position",*map(lambda v:str(float(v)),position)]
    key=hashlib.sha256((project+revision+asset).encode()+PROFILE.read_bytes()+ENGINE.read_bytes()+json.dumps(placement_args).encode()).hexdigest()
    marks = data.get("support_paint", [])
    if not isinstance(marks,list) or len(marks)>2000:
        raise ValueError("Invalid support brush marks.")
    if marks:
        key=hashlib.sha256(key.encode()+ENGINE.with_name("painted_support.py").read_bytes()+json.dumps(marks,allow_nan=False).encode()).hexdigest()
    cache=store.root/"studio-slices"
    dest=cache/key
    action=data["action"]
    if action=="slice":
        with LOCK:
            if not dest.exists():
                cache.mkdir(exist_ok=True)
                with tempfile.TemporaryDirectory(dir=cache) as temp:
                    folder=Path(temp)
                    (folder/"part.stl").write_bytes(store.asset(asset))
                    paint_args=[]
                    if marks:
                        paint_file=folder/"paint.json"
                        paint_file.write_text(json.dumps(marks))
                        paint_args=["--support-paint",str(paint_file)]
                    proc=subprocess.run([sys.executable,str(ENGINE),str(folder/"part.stl"),"-o",str(folder/"plate.gcode.3mf"),*placement_args,*paint_args],capture_output=True,text=True,errors="replace",timeout=900,creationflags=subprocess.CREATE_NO_WINDOW)
                    if proc.returncode:
                        raise ValueError(proc.stderr.strip()[-1000:] or "Slicing failed")
                    with ZipFile(folder/"plate.gcode.3mf") as z:
                        support_ids=set()
                        if marks:
                            import xml.etree.ElementTree as ET
                            info=ET.fromstring(z.read("Metadata/slice_info.config"))
                            support_ids={o.get("identify_id") for o in info.findall(".//plate/object") if o.get("name","").startswith("Studio painted support ")}
                        overlay={}
                        if "Metadata/studio_support_preview.json" in z.namelist():
                            overlay=json.loads(z.read("Metadata/studio_support_preview.json"))
                            if overlay["gcode_md5"]!=z.read("Metadata/plate_1.gcode.md5").decode().strip().lower():
                                raise ValueError("Support preview does not match the sliced plate.")
                        meta=preview_layers(z.read("Metadata/plate_1.gcode").decode(),folder,support_ids,set(overlay.get("lines",[])))
                        meta["painted_supports"]=overlay.get("count",len(support_ids))
                    settings=json.loads(PROFILE.read_bytes())
                    meta.update(sha256=hashlib.sha256((folder/"plate.gcode.3mf").read_bytes()).hexdigest(),
                                source_asset=asset, project=project)
                    meta.update(printer=settings["printer_settings_id"],filament=settings["filament_settings_id"][0],process=settings["print_settings_id"],revision=revision)
                    (folder/"part.stl").unlink()
                    (folder/"meta.json").write_text(json.dumps(meta))
                    folder.rename(dest)
        return dict(json.loads((dest/"meta.json").read_text()), queue_available=bool(os.environ.get("DASHBOARD_API_TOKEN") and os.environ.get("INVENTORY_API_URL", "").startswith("https://")))
    if not dest.is_dir():
        raise ValueError("Slice this revision first.")
    if action=="download":
        return (dest/"plate.gcode.3mf").read_bytes()
    if action=="layer":
        return json.loads((dest/f"{int(data['layer'])}.json").read_text())
    if action=="queue":
        # The request reader holds a SQLite snapshot. Reopen to see intervening edits.
        reader = tool_api.Reader(store.root)
        try:
            latest = tool_api.read(reader, project)
        finally:
            reader.close()
        latest_asset = next((r.get("assets", {}).get("model.stl") for r in latest["revisions"]
                             if r["id"] == latest.get("current")), None)
        if latest.get("current") != revision or latest.get("proposal") or latest_asset != asset:
            raise ValueError("The current design has changed or has a pending preview. Review it before sending.")
        meta = json.loads((dest/"meta.json").read_text())
        if (meta.get("project"), meta.get("revision"), meta.get("source_asset")) != (project, revision, asset):
            raise ValueError("The cached plate does not match this design. Slice again.")
        return queue(dest,design["identity"]["name"],revision,meta["sha256"])
    raise ValueError("Unknown slice command")


def queue(folder,name,revision,expected_digest):
    url=os.environ.get("INVENTORY_API_URL","").rstrip("/")
    token=os.environ.get("DASHBOARD_API_TOKEN","")
    if not token or not url.startswith("https://"):
        raise ValueError("Configure the shop Inventory API connection on the Studio host.")
    def send(**body):
        req=Request(url+"/api/dashboard/print-command/designs",data=json.dumps(body).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+token})
        with urlopen(req,timeout=60) as response:
            result=json.load(response)
        if not result.get("ok"):
            raise ValueError(result.get("error","Shop upload failed"))
        return result["data"]
    file=folder/"plate.gcode.3mf"
    payload = file.read_bytes()
    digest=hashlib.sha256(payload).hexdigest()
    if digest != expected_digest:
        raise ValueError("The plate changed after slicing. Refusing upload.")
    ident=str(uuid.uuid5(uuid.NAMESPACE_URL,revision+digest))
    state=send(action="begin",id=ident,fileName=f"{name} - {revision[:8]}.gcode.3mf",sizeBytes=len(payload),sha256=digest)
    if state["status"]=="uploading":
        with io.BytesIO(payload) as stream:
            index=0
            while chunk:=stream.read(1048576):
                send(action="chunk",id=ident,index=index,data=base64.b64encode(chunk).decode())
                index+=1
        state=send(action="finish",id=ident)
    # Persist only the returned handoff state. A successful upload is not a physical test.
    receipt={"status":state["status"],"id":ident,"revision":revision,"sha256":digest}
    try:
        with tempfile.TemporaryDirectory(dir=folder) as scratch:
            tmp=Path(scratch)/"receipt.json"
            tmp.write_text(json.dumps(receipt))
            tmp.replace(folder/"print-command.json")
    except OSError:
        receipt["warning"]="Local receipt unavailable. Check the existing Print Command ID before retrying."
    return receipt

