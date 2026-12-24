"""Slice an STL with the shop profile, or an editable Bambu 3MF with its own settings."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import math
from zipfile import ZipFile, BadZipFile


SETTINGS = "Metadata/project_settings.config"
ENGINE = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Bambu Studio/bambu-studio.exe"


def run_engine(directory, *arguments):
    report = directory / "result.json"
    report.unlink(missing_ok=True)
    process = subprocess.run([str(ENGINE), *map(str, arguments)], cwd=directory,
                             capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    result = json.loads(report.read_bytes()) if report.exists() else {}
    if process.returncode or result.get("return_code", 0):
        raise ValueError(result.get("error_string") or process.stderr.decode(errors="replace")[-1000:]
                         or f"Bambu Studio exited with code {process.returncode}")
    return result


def place_stl(mesh, profile, position):
    """Position the generated build instance by its complete XY footprint."""
    bed = [tuple(map(float, point.split("x"))) for point in profile["printable_area"]]
    if position is None:
        position = [(min(axis) + max(axis)) / 2 for axis in zip(*bed)]
    document = mesh.read("3D/3dmodel.model")
    root = ET.fromstring(document)
    item, = root.findall("{*}build/{*}item")
    transform = list(map(float, item.attrib["transform"].split()))
    obj = root.find(f".//{{*}}object[@id='{item.attrib['objectid']}']")
    low = [math.inf, math.inf]
    high = [-math.inf, -math.inf]
    for component in obj.findall("{*}components/{*}component"):
        path = next(v for k,v in component.attrib.items() if k.endswith("}path"))
        model = ET.fromstring(mesh.read(path.lstrip("/")))
        geometry = model.find(f".//{{*}}object[@id='{component.attrib['objectid']}']")
        part = list(map(float, component.get("transform", "1 0 0 0 1 0 0 0 1 0 0 0").split()))
        for vertex in geometry.iterfind("{*}mesh/{*}vertices/{*}vertex"):
            xyz = [float(vertex.attrib[k]) for k in "xyz"]
            local = [part[9+i]+sum(xyz[j]*part[3*j+i] for j in range(3)) for i in range(3)]
            for i in range(2):
                coord = sum(local[j]*transform[3*j+i] for j in range(3))
                low[i], high[i] = min(low[i], coord), max(high[i], coord)
    for i, axis in enumerate(zip(*bed)):
        offset = position[i] - (low[i]+high[i])/2
        if not math.isfinite(offset) or low[i]+offset < min(axis)-1e-5 or high[i]+offset > max(axis)+1e-5:
            raise ValueError("Part extends beyond the build plate at this position.")
        transform[9+i] = offset
    # Preserve Bambu's namespace prefixes and package metadata verbatim.
    return re.sub(rb'(<item\b[^>]*?\btransform=")[^"]+', lambda m: m[1]+" ".join(map(str,transform)).encode(), document, count=1)


def shop_profile():
    """Check the actual hardware list, not the parent preset's display name."""
    profile = json.loads(Path(__file__).with_name("shop-profile.json").read_bytes())
    printer = profile["printer_settings_id"]
    if (profile["printer_model"] != "Bambu Lab P1S" or profile["nozzle_diameter"] != ["0.6"]
            or printer != "Bambu Lab P1S 0.6 nozzle" or printer not in profile["print_compatible_printers"]
            or profile["filament_type"] != ["PETG"] or profile["filament_ids"] != ["GFG00"]
            or profile["filament_settings_id"] != ["Bambu PETG Basic - AI CAD Studio P1S 0.6 nozzle"]):
        raise ValueError("Shop profile requires P1S 0.6 mm, compatible process and PETG Basic.")
    parent = profile["inherits_group"][1]
    if parent != "Bambu PETG Basic @BBL X1C 0.8 nozzle":
        raise ValueError("Unrecognized shop filament parent.")
    roots = [Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming")) / "BambuStudio/system",
             ENGINE.parent / "resources/profiles"]
    for root in roots:
        path = root / "BBL/filament" / (parent + ".json")
        if path.is_file():
            data = json.loads(path.read_bytes())
            if data.get("name") == parent and printer in data.get("compatible_printers", []):
                return profile
            break
    raise ValueError("Cannot verify P1S 0.6 mm compatibility in the installed PETG Basic preset.")


def prepare_stl(source, directory, position=None):
    run_engine(directory, "--arrange", "1", "--export-3mf", "mesh.3mf", "--outputdir", directory, source)
    profile = json.dumps(shop_profile()).encode()
    prepared = directory / "prepared.3mf"
    with ZipFile(directory / "mesh.3mf") as mesh, ZipFile(prepared, "w") as project:
        mesh.getinfo(SETTINGS)
        for item in mesh.infolist():
            content = mesh.read(item)
            if item.filename == SETTINGS:
                content = profile
            elif item.filename == "3D/3dmodel.model":
                content = place_stl(mesh,json.loads(profile),position)
            elif item.filename == "Metadata/model_settings.config":
                # Bambu can omit the instance when the original STL is off the plate.
                # The centered build still needs an explicit plate association.
                config = ET.fromstring(content)
                plate, = config.findall("plate")
                obj, = config.findall("object")
                if not plate.findall("model_instance"):
                    instance = ET.SubElement(plate, "model_instance")
                    for key, value in (("object_id", obj.attrib["id"]), ("instance_id", "0"), ("identify_id", "1")):
                        ET.SubElement(instance, "metadata", key=key, value=value)
                    content = ET.tostring(config, encoding="utf-8", xml_declaration=True)
            project.writestr(item, content)
    return prepared


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--plate", type=int, default=1)
    parser.add_argument("--position", type=float, nargs=2, metavar=("X","Y"))
    parser.add_argument("--support-paint", type=Path, help="Studio brush marks in model coordinates")
    args = parser.parse_args()
    source = args.model.resolve(strict=True)
    target = (args.output or source.with_suffix(".gcode.3mf")).resolve()
    if target.exists():
        raise ValueError(f"Output already exists. Choose another filename: {target}")
    if args.plate < 1 or not target.name.lower().endswith(".gcode.3mf"):
        raise ValueError("Choose a positive plate number and a .gcode.3mf output filename.")
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        if source.suffix.lower() == ".stl":
            if args.plate != 1:
                raise ValueError("An STL has one plate.")
            prepared = prepare_stl(source, work, args.position)
        elif source.suffix.lower() == ".3mf":
            with ZipFile(source) as project:
                if SETTINGS not in project.namelist() or any(n.endswith(".gcode") for n in project.namelist()):
                    raise ValueError("Expected an editable Bambu project or an STL.")
            prepared = source
        else:
            raise ValueError("Expected an STL or an editable Bambu 3MF.")
        if args.support_paint:
            if source.suffix.lower() != ".stl":
                raise ValueError("Paint supports on the Studio model before slicing.")
            from painted_support import make_project, verify
            painted = work / "painted.3mf"
            regions = make_project(prepared, source, json.loads(args.support_paint.read_bytes()), painted)
            prepared = painted
        result = run_engine(work, "--slice", args.plate, "--export-3mf", "result.gcode.3mf", prepared)
        sliced = work / "result.gcode.3mf"
        with ZipFile(sliced) as package:
            name = f"Metadata/plate_{args.plate}.gcode"
            gcode = package.read(name)
            checksum = package.read(name + ".md5").strip().lower()
            if hashlib.md5(gcode).hexdigest().encode() != checksum or not re.search(rb"^G1 [^\n]* E[.]?[0-9]", gcode, re.M):
                raise ValueError("The exported plate failed G-code verification.")
        if args.support_paint:
            support_lines=[]
            verify(sliced, regions, support_lines)
            if support_lines:
                with ZipFile(sliced,"a") as package:
                    package.writestr("Metadata/studio_support_preview.json",json.dumps({
                        "lines":support_lines,"count":len(regions),
                        "gcode_md5":checksum.decode()
                    }))
        with tempfile.TemporaryDirectory(dir=target.parent) as staging:
            ready = Path(staging) / target.name
            shutil.copyfile(sliced, ready)
            ready.rename(target)  # Windows refuses to replace an existing output.
        print(target)
        for line in gcode.splitlines()[:12]:
            if b"printing time:" in line or b"weight [g]" in line:
                print(line.decode().lstrip("; "))
        for plate in result.get("sliced_plates", []):
            if plate.get("warning_message"):
                print(plate["warning_message"])


if __name__ == "__main__":
    try:
        main()
    except (OSError, BadZipFile, ValueError, KeyError) as error:
        sys.exit(str(error))
