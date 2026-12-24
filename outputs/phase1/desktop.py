"""Small local Phase 1 library console. The Phase 2 modeling workspace is not built."""
import json,threading,time,queue,traceback
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog,filedialog
from design_system.store import Store,IntegrityError
from design_system.backup import Backups,restore_live
from design_system.connection import Connection
from design_system.onedrive import GraphDrive

ROOT=Path(__file__).resolve().parents[2];DATA=ROOT/'work/phase1-live';BACKUPS=ROOT/'work/phase1-backups'
CONFIG=ROOT/'work/phase1-private/connection.json';TOKEN=ROOT/'work/phase1-private/token.dpapi'

class App:
    def __init__(self,root):
        self.root=root;self.busy=False;self.results=queue.Queue();self.jobs=[];self.after_success=None
        root.title('3D Design System — Library');root.geometry('1120x730');root.minsize(900,600)
        root.protocol('WM_DELETE_WINDOW',self.close)
        style=ttk.Style();style.theme_use('clam');style.configure('Treeview',rowheight=28);style.configure('TButton',padding=6)
        top=ttk.Frame(root,padding=16);top.pack(fill='x')
        ttk.Label(top,text='3D Design System',font=('Segoe UI',22,'bold')).pack(anchor='w')
        ttk.Label(top,text='Phase 1 · Library, protected references and recovery',font=('Segoe UI',11)).pack(anchor='w',pady=(4,0))
        self.status=tk.StringVar(value='Local saved · OneDrive not connected')
        self.status_label=ttk.Label(top,textvariable=self.status,wraplength=1040)
        self.status_label.pack(anchor='w',pady=(10,0))
        root.bind('<Configure>',lambda e:self.status_label.configure(wraplength=max(300,root.winfo_width()-50)) if e.widget==root else None)
        self.tabs=ttk.Notebook(root);self.tabs.pack(fill='both',expand=True,padx=16)
        self.projects=self.table('Projects',('Name','Kind','Saved checkpoint'))
        self.library=self.table('Pending review',('Name','Format','Import status','Review'))
        self.standards=self.table('Standards',('Name','Category','Version','Status'))
        self.history=self.table('History',('When','Action','Note'))
        self.versions=self.table('Saved versions',('When','Note','Version'))
        self.backups=self.table('Backups',('When','Status','Details'))
        self.projects.bind('<<TreeviewSelect>>',lambda e:self.show_history())
        bar=ttk.Frame(root,padding=12);bar.pack(fill='x')
        for label,cmd in [('New project',self.new),('Branch selected',self.branch),('Milestone',self.milestone),('Pin version',self.pin),('Back up now',self.backup),('Restore…',self.restore),('OneDrive status',self.connect),('Sync backup',self.sync)]:
            b=ttk.Button(bar,text=label,command=cmd);b.pack(side='left',padx=3);self.jobs.append(b)
        more=ttk.Frame(root,padding=(12,0,12,8));more.pack(fill='x')
        for label,cmd in [('Import file',self.import_file),('Import folder',self.import_folder),('Rename project',self.rename),('Review selected',self.review),('Standard details',self.standard_details),('Edit log note',self.annotate),('Roll back version',self.rollback)]:
            b=ttk.Button(more,text=label,command=cmd);b.pack(side='left',padx=3);self.jobs.append(b)
        ttk.Label(root,text='Originals are preserved. Imported designs and candidate standards are not automatically approved.',padding=(16,0,16,12)).pack(anchor='w')
        self.refresh();root.after(200,self.poll);root.after(2000,self.daily)

    def table(self,label,columns):
        frame=ttk.Frame(self.tabs);self.tabs.add(frame,text=label)
        tree=ttk.Treeview(frame,columns=columns,show='headings',selectmode='browse')
        for c in columns:tree.heading(c,text=c);tree.column(c,width=210,stretch=True)
        scroll=ttk.Scrollbar(frame,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set)
        tree.pack(side='left',fill='both',expand=True);scroll.pack(side='right',fill='y');return tree
    def fill(self,tree,rows):
        selected=tree.selection();tree.delete(*tree.get_children())
        for key,values in rows:tree.insert('','end',iid=key,values=values)
        if selected and tree.exists(selected[0]):tree.selection_set(selected[0])
    def refresh(self):
        s=Store(DATA)
        try:
            self.fill(self.projects,[(p['id'],(p['name'],'Original reference' if p['reference'] else 'Working project','Saved' if p['head'] else 'Empty')) for p in s.list_projects()])
            self.fill(self.library,[(r['id'],(r['name'],r['source_format'],r['classification'].replace('_',' '),r['review_status'])) for r in s.list_library()])
            self.fill(self.standards,[(r['id'],(r['family'],r['category'],r['revision'],'Confirmed lock' if r['confirmed_at'] else 'Candidate — needs confirmation')) for r in s.search_standards()])
            rows=Backups(s,BACKUPS).status();self.fill(self.backups,[(r['id'],(r['started'][:19],r['status'].replace('_',' '),r['error'] or '')) for r in rows])
            if not self.busy:
                from design_system.backup_health import describe
                self.status.set(describe(rows))
        finally:s.close()
    def selected(self):
        ids=self.projects.selection()
        if not ids:raise IntegrityError('Select a project first')
        return ids[0]
    def run(self,label,fn,after_success=None):
        if self.busy:return
        self.busy=True;self.status.set(label);self.after_success=after_success
        for b in self.jobs:b.state(['disabled'])
        def work():
            s=None
            try:
                s=Store(DATA);result=fn(s);self.results.put((True,result))
            except Exception as exc:self.results.put((False,str(exc)))
            finally:
                if s:
                    try:s.close()
                    except Exception:pass
        threading.Thread(target=work,daemon=False).start()
    def poll(self):
        try:
            ok,result=self.results.get_nowait();self.busy=False;callback=self.after_success;self.after_success=None
            for b in self.jobs:b.state(['!disabled'])
            self.refresh()
            if not ok:messagebox.showerror('Action could not complete',result)
            elif result:messagebox.showinfo('Complete',str(result))
            if ok and callback:callback()
        except queue.Empty:pass
        self.root.after(200,self.poll)
    def action(self,fn):
        try:fn()
        except Exception as exc:messagebox.showerror('Action unavailable',str(exc))
    def new(self):
        name=simpledialog.askstring('New project','Project name:')
        if name:self.run('Creating project…',lambda s:s.create_project(name) and None)
    def close(self):
        if self.busy:messagebox.showinfo('Work in progress','Please let the current save, backup or restore finish before closing.');return
        self.root.destroy()
    def import_file(self):
        path=filedialog.askopenfilename(title='Preserve an original file')
        if path:self.run('Preserving original bytes…',lambda s:s.import_file(path) and None)
    def import_folder(self):
        path=filedialog.askdirectory(title='Choose a folder of original designs')
        if not path:return
        files=[p for p in Path(path).rglob('*') if p.is_file() and p.suffix.lower() in ('.stl','.3mf','.step','.stp','.f3d')]
        if not files:messagebox.showinfo('No designs','No supported design files were found.');return
        def import_confirmed():
            if not messagebox.askyesno('Preserve catalog originals',f'Import {len(files)} files as unchanged references awaiting review? Source files will remain intact.'):return
            def work(s):
                errors=[];count=0
                for p in files:
                    try:s.import_file(p,classification='reference_only');count+=1
                    except Exception as exc:errors.append(p.name+': '+str(exc))
                if errors:raise IntegrityError(f'Preserved {count} files; {len(errors)} need attention.\n'+'\n'.join(errors[:8]))
                return f'Preserved {count} original files. Review remains pending.'
            self.run('Preserving catalog…',work)
        dialog=tk.Toplevel(self.root);dialog.title('Back up before bulk import');dialog.transient(self.root);dialog.grab_set()
        text=tk.StringVar();ttk.Label(dialog,textvariable=text,padding=20).pack();deadline=time.monotonic()+10;active=[True]
        def dismiss():active[0]=False;dialog.grab_release();dialog.destroy()
        def start_backup():
            if not active[0]:return
            dismiss();self.run('Backing up before bulk import…',lambda s:Backups(s,BACKUPS).create() and None,import_confirmed)
        def skip():dismiss();import_confirmed()
        ttk.Button(dialog,text='Back up now',command=start_backup).pack(side='left',padx=10,pady=10)
        ttk.Button(dialog,text='Skip backup',command=skip).pack(side='left',padx=10,pady=10)
        ttk.Button(dialog,text='Cancel',command=dismiss).pack(side='left',padx=10,pady=10)
        dialog.protocol('WM_DELETE_WINDOW',dismiss)
        def tick():
            if not active[0]:return
            remaining=max(0,int(deadline-time.monotonic()+.999))
            text.set(f'A safety backup starts in {remaining} seconds.\nImport will still require your confirmation afterward.')
            if remaining==0:start_backup()
            else:dialog.after(200,tick)
        tick()
    def rename(self):
        def go():
            pid=self.selected();name=simpledialog.askstring('Rename project','New display name (saved folder identity stays the same):')
            if name:self.run('Renaming project…',lambda s:s.rename(pid,name))
        self.action(go)
    def review(self):
        def go():
            selected=self.library.selection()
            if not selected:raise IntegrityError('Select an imported file in Pending review first')
            note=simpledialog.askstring('Record your review','Describe what you checked. This records a review, not a physical fit approval or geometry certification:')
            if note and messagebox.askyesno('Record review','Mark this original as reviewed with your note?'):
                self.run('Recording review…',lambda s:s.review(selected[0],note,True))
        self.action(go)
    def standard_details(self):
        def go():
            ids=self.standards.selection()
            if not ids:raise IntegrityError('Select a standard candidate first')
            s=Store(DATA)
            try:r=next(r for r in s.search_standards() if r['id']==ids[0])
            finally:s.close()
            dialog=tk.Toplevel(self.root);dialog.title('Standard provenance and exact definition');dialog.geometry('780x520')
            field=tk.Text(dialog,wrap='word');field.pack(fill='both',expand=True);field.insert('1.0',json.dumps(r,indent=2));field.configure(state='disabled')
        self.action(go)
    def annotate(self):
        def go():
            ids=self.history.selection()
            if not ids:raise IntegrityError('Select a history entry first')
            note=simpledialog.askstring('Edit log note','Updated note (the original entry remains in history):')
            if note is not None:self.run('Saving note correction…',lambda s:s.annotate_log(ids[0],note) and None)
        self.action(go)
    def rollback(self):
        def go():
            pid=self.selected();ids=self.versions.selection()
            if not ids:raise IntegrityError('Select a saved version first')
            if messagebox.askyesno('Roll back project','Use this saved version as the working version? All newer saved versions remain available.'):
                self.run('Restoring saved version…',lambda s:s.rollback(pid,ids[0],True))
        self.action(go)
    def branch(self):
        def go():
            pid=self.selected();name=simpledialog.askstring('Branch','Name for the new working project:')
            if not name:return
            note=simpledialog.askstring('Optional note','Why make this branch? Leave blank to skip.') or ''
            self.run('Creating independent branch…',lambda s:s.branch(s.project(pid)['head'],name,note) and None)
        self.action(go)
    def milestone(self):
        def go():
            pid=self.selected();label=simpledialog.askstring('Milestone','Milestone name:')
            if label:self.run('Saving milestone…',lambda s:s.milestone(pid,label))
        self.action(go)
    def pin(self):
        def go():
            pid=self.selected();self.run('Pinning version…',lambda s:s.pin(s.project(pid)['head']))
        self.action(go)
    def show_history(self):
        if self.busy:return
        try:
            pid=self.selected();s=Store(DATA)
            try:
                self.fill(self.history,[(r['id'],(r['created'][:19],r['kind'],json.loads(r['payload']).get('note',''))) for r in s.history(pid)])
                self.fill(self.versions,[(r['id'],(r['created'][:19],r['note'],r['id'])) for r in s.db.execute('SELECT * FROM versions WHERE project_id=? ORDER BY created',(pid,))])
            finally:s.close()
        except IntegrityError:pass
    def backup(self):self.run('Creating and verifying local backup…',lambda s:'Local backup verified. Cloud status remains separate.\n'+str(Backups(s,BACKUPS).create()))
    def restore(self):
        path=filedialog.askdirectory(title='Choose a complete snapshot',initialdir=BACKUPS)
        if not path:return
        if not messagebox.askyesno('Restore saved work','This replaces the current local project record with the selected snapshot. A verified safety backup and the previous store will be retained first. Restore now?'):return
        self.run('Verifying snapshot and preserving current work…',lambda s:restore_live(s,Backups(s,BACKUPS),path,True) and 'Restore complete. Previous work remains in its safety checkpoint.')
    def connect(self):
        from design_system.desktop_sync import sync_root
        messagebox.showinfo('Existing OneDrive connection','This app uses your already configured OneDrive desktop client. No Azure registration is needed.\n\nBackup folder: '+str(sync_root())+'\n\nSync backup stages a verified archive. Cloud recovery requires a separate downloaded-copy check.')
    def sync(self):
        def upload(s):
            from design_system.desktop_sync import daily
            receipt=daily(Backups(s,BACKUPS));return ('Latest backup already passed cloud recovery.' if receipt['cloud_verified'] else 'Verified backup staged for your existing OneDrive client. Cloud recovery is not yet verified.')+'\n'+receipt['archive']
        self.run('Preparing backup for OneDrive desktop sync…',upload)
    def daily(self):
        if not self.busy:
            s=Store(DATA)
            try:due=Backups(s,BACKUPS).due()
            finally:s.close()
            if due:
                def daily_backup(s):
                    from design_system.desktop_sync import daily
                    daily(Backups(s,BACKUPS))
                self.run('Daily catch-up backup…',daily_backup)
            else:self.refresh()
        self.root.after(60000,self.daily)

if __name__=='__main__':
    import os,ctypes
    if os.name=='nt':ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('AICADStudio.DesignSystem.Library')
    root=tk.Tk();App(root);root.mainloop()
