"""Headless daily backup job. Logs errors and never calls restore or geometry edits."""
import json,sys
from pathlib import Path
from datetime import datetime,timezone
from design_system.store import Store
from design_system.backup import Backups
from design_system.connection import Connection
from design_system.onedrive import GraphDrive

ROOT=Path(__file__).resolve().parents[2]
def main():
    result={'time':datetime.now(timezone.utc).isoformat()};store=None
    try:
        store_type=Store
        if (ROOT/'outputs/phase3/phase3_store.py').exists():
            sys.path.insert(0,str(ROOT/'outputs/phase3'))
            from phase3_store import CaptureStore
            store_type=CaptureStore
        store=store_type(ROOT/'work/phase1-live');backups=Backups(store,ROOT/'work/phase1-backups')
        from design_system.desktop_sync import daily
        receipt=daily(backups)
        result.update(ok=True,staging=receipt,cloud_verified=bool(receipt and receipt['cloud_verified']))
        return 0
    except Exception as exc:result.update(ok=False,error=str(exc));return 1
    finally:
        if store:store.close()
        log=ROOT/'work/phase1-backup-job.json';log.write_text(json.dumps(result,indent=2))
if __name__=='__main__':sys.exit(main())
