"""Controller smoke test on a temporary store. This is not visual UI acceptance."""
import tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
import desktop
from design_system.store import Store

class DesktopSmoke(unittest.TestCase):
    def test_controls_and_error_banner_fit_minimum_window(self):
        from datetime import datetime,timezone
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            with patch.object(desktop,'DATA',base/'live'),patch.object(desktop,'BACKUPS',base/'backups'):
                root=tk.Tk()
                try:
                    app=desktop.App(root);root.geometry('900x600');root.update_idletasks()
                    s=Store(base/'live');stamp=datetime.now(timezone.utc).isoformat()
                    s.db.execute('INSERT INTO backup_runs VALUES(?,?,?,?,?,?,?)',('test',stamp,stamp,'sync_error',None,'OneDrive staging failed: disk full',None));s.close()
                    app.refresh();root.update_idletasks()
                    self.assertIn('disk full',app.status.get())
                    for b in app.jobs:
                        self.assertTrue(b.winfo_ismapped(),b.cget('text'))
                        self.assertLessEqual(b.winfo_rootx()+b.winfo_width(),root.winfo_rootx()+root.winfo_width(),b.cget('text'))
                        self.assertGreaterEqual(b.winfo_width(),b.winfo_reqwidth(),b.cget('text'))
                    self.assertLessEqual(app.status_label.winfo_width(),root.winfo_width())
                finally:root.destroy()

    def test_countdown_backups_only_and_cancelled_restore_changes_nothing(self):
        from design_system.backup import Backups
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);source=base/'imports';source.mkdir();(source/'fixture.stl').write_bytes(b'fixture')
            with patch.object(desktop,'DATA',base/'live'),patch.object(desktop,'BACKUPS',base/'backups'):
                root=tk.Tk();root.withdraw()
                try:
                    app=desktop.App(root)
                    with patch.object(desktop.filedialog,'askdirectory',return_value=str(source)),patch.object(desktop.simpledialog,'askstring'),patch.object(desktop.messagebox,'askyesno',return_value=False) as confirm,patch.object(desktop.messagebox,'showerror') as error,patch.object(desktop.time,'monotonic',return_value=100) as clock:
                        app.import_folder();root.update_idletasks()
                        dialogs=[w for w in root.winfo_children() if isinstance(w,tk.Toplevel)]
                        self.assertEqual(len(dialogs),1)
                        labels=[w.cget('text') for w in dialogs[0].winfo_children() if isinstance(w,desktop.ttk.Label)]
                        self.assertIn('10 seconds',labels[0]);clock.return_value=111
                        # Run the real Tk timer callback and worker; declining import must keep library empty.
                        end=time.perf_counter()+3
                        while time.perf_counter()<end and not confirm.called:root.update();time.sleep(.02)
                        self.assertTrue(confirm.called);error.assert_not_called()
                        s=Store(base/'live')
                        try:
                            self.assertEqual(s.list_library(),[]);snap=Backups(s,base/'backups').status()[0]['path'];self.assertTrue(Path(snap).exists())
                        finally:s.close()
                    with patch.object(desktop.filedialog,'askdirectory',return_value=snap),patch.object(desktop.messagebox,'askyesno',return_value=False),patch.object(desktop,'restore_live') as restore:
                        app.restore();restore.assert_not_called()
                finally:root.destroy()
    def test_project_selection_and_branch_preserve_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);source=base/'original.stl';source.write_bytes(b'original fixture')
            s=Store(base/'live');original=s.import_file(source)['project_id'];head=s.project(original)['head'];s.close()
            with patch.object(desktop,'DATA',base/'live'),patch.object(desktop,'BACKUPS',base/'backups'),patch.object(desktop,'TOKEN',base/'no-token'),patch.object(desktop,'CONFIG',base/'no-config'):
                root=tk.Tk();root.withdraw()
                try:
                    app=desktop.App(root);app.projects.selection_set(original);app.show_history()
                    self.assertEqual(len(app.library.get_children()),1);self.assertEqual(len(app.versions.get_children()),1)
                    with patch.object(desktop.simpledialog,'askstring',side_effect=['Independent branch','UI controller test']),patch.object(desktop.messagebox,'showinfo'),patch.object(desktop.messagebox,'showerror') as error:
                        app.branch();deadline=time.monotonic()+10
                        while app.busy and time.monotonic()<deadline:root.update();time.sleep(.01)
                        self.assertFalse(app.busy);error.assert_not_called()
                    s=Store(base/'live')
                    try:self.assertEqual(len(s.list_projects()),2);self.assertEqual(s.project(original)['head'],head);s.verify()
                    finally:s.close()
                finally:root.destroy()
