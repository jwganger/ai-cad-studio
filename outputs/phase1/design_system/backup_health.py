"""Conservative user-facing backup status; sync-folder presence never proves upload."""
from datetime import datetime,timezone,timedelta

def describe(rows,at=None):
    at=at or datetime.now(timezone.utc)
    verified=next((r for r in rows if r['status']=='remote_verified'),None)
    last='Last cloud recovery verified: '+verified['finished'][:19]+' UTC.' if verified else 'No cloud recovery has been verified yet.'
    if not rows:return 'No backup yet. '+last
    row=rows[0];state=row['status']
    if state=='remote_verified':return 'Local saved. Latest backup passed cloud download and restore. '+last
    if state in ('failed','sync_error'):return 'BACKUP NEEDS ATTENTION: '+(row.get('error') or 'Backup could not complete.')+' Previous verified backups are retained. '+last
    started=datetime.fromisoformat(row.get('finished') or row['started'])
    if started.tzinfo is None:started=started.replace(tzinfo=timezone.utc)
    overdue=at-started>=timedelta(minutes=15)
    if state=='sync_pending':
        return ('CLOUD VERIFICATION OVERDUE. ' if overdue else 'OneDrive upload / cloud verification pending. ')+ 'Backup is saved locally. Upload may be waiting, paused or stalled; check the OneDrive client for network or storage errors. A completed upload still needs independent verification. '+last
    if state=='local_verified':return 'Local backup verified; not yet staged for OneDrive. '+last
    if state=='creating':return ('BACKUP TAKING LONGER THAN EXPECTED. ' if overdue else 'Backup in progress. ')+last
    return 'Backup status: '+state.replace('_',' ')+'. '+last
