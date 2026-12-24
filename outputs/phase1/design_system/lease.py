"""Cross-process Windows store lease, including directory replacement during restore."""
import os,time
from pathlib import Path

class Lease:
    def __init__(self,root,timeout=20):
        from .store import Conflict
        self.file=None;root=Path(root);root.parent.mkdir(parents=True,exist_ok=True)
        path=root.parent/('.'+root.name+'.writer.lock')
        f=path.open('a+b');f.seek(0,os.SEEK_END)
        if f.tell()==0:f.write(b'0');f.flush()
        deadline=time.monotonic()+timeout
        while True:
            try:
                f.seek(0)
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
                self.file=f;return
            except OSError:
                if time.monotonic()>=deadline:f.close();raise Conflict('Another save, backup or restore is using this store; retry shortly')
                time.sleep(.05)
    def close(self):
        if self.file:
            self.file.close();self.file=None
    def __del__(self):self.close()
