"""Restore a portable workspace to a new location, without overwriting live work."""
import sys,zipfile,tempfile,shutil
from pathlib import Path,PurePosixPath
from release_store import ReleaseStore,IntegrityError
from design_system.backup import inspect_snapshot,restore_to_new
def restore(package,destination,confirmed=False):
    if confirmed is not True:raise IntegrityError('Explicit confirmation is required for portable recovery')
    destination=Path(destination)
    if destination.exists():raise IntegrityError('Recovery destination already exists; existing work will not be overwritten')
    with tempfile.TemporaryDirectory(prefix='design-portable-') as tmp:
        root=Path(tmp)
        with zipfile.ZipFile(package) as z:
            entries=z.infolist()
            if len(entries)>200000 or sum(x.file_size for x in entries)>100*1024**3:raise IntegrityError('Portable archive exceeds recovery limits')
            names=set()
            for e in entries:
                p=PurePosixPath(e.filename)
                if p.is_absolute() or '..' in p.parts or '\\' in e.filename or ':' in e.filename or not p.parts or e.filename in names or ((e.external_attr>>16)&0o170000)==0o120000:raise IntegrityError('Unsafe portable archive path')
                names.add(e.filename);target=root.joinpath(*p.parts)
                if e.is_dir():target.mkdir(parents=True,exist_ok=True);continue
                target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(e) as src,target.open('xb') as out:shutil.copyfileobj(src,out)
        snapshots=list(root.iterdir())
        if len(snapshots)!=1 or not snapshots[0].is_dir():raise IntegrityError('Choose one complete portable workspace')
        inspect_snapshot(snapshots[0]);restore_to_new(snapshots[0],destination,True)
    s=ReleaseStore(destination)
    try:s.verify()
    finally:s.close()
    return destination
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('package');p.add_argument('destination');p.add_argument('--confirm-recovery',action='store_true');a=p.parse_args();print(restore(a.package,a.destination,a.confirm_recovery))
