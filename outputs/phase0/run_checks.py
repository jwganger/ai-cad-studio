"""Supervisor: successful assertions alone do not hide native worker crashes."""
import json
import subprocess
import sys
import time
from pathlib import Path

base = Path(__file__).resolve().parent
root = base.parent.parent
records = []
started_ns = time.time_ns()
for script, args in [('probe.py', ['--out', str(root / 'work/probe-final')]),
                     ('inspect_samples.py', []), ('inspect_fusion.py', [])]:
    try:
        result = subprocess.run([sys.executable, str(base / script), *args], cwd=root,
                                capture_output=True, text=True, timeout=180)
        (base / (script + '.log')).write_text(result.stdout + result.stderr, encoding='utf-8')
        records.append({'script': script, 'exit_code': result.returncode,
                        'process_passed': result.returncode == 0})
    except subprocess.TimeoutExpired:
        records.append({'script': script, 'process_passed': False, 'error': 'timeout after 180 seconds'})
probe_path = root / 'work/probe-final/test-results.json'
if probe_path.exists():
    (base / 'test-results.json').write_bytes(probe_path.read_bytes())
samples = json.loads((base / 'sample-inspection.json').read_text(encoding='utf-8'))
fusion = json.loads((base / 'fusion-inspection.json').read_text(encoding='utf-8'))
fresh = all(p.exists() and p.stat().st_mtime_ns >= started_ns for p in
            [probe_path, base / 'sample-inspection.json', base / 'fusion-inspection.json'])
report = {'processes': records,
          'reports_fresh': fresh,
          'real_step_roundtrip_passed': bool(samples) and all(not x.get('error') and x.get('roundtrip_check_passed', True) for x in samples),
          'fusion_basic_import_checks_passed': fusion['all_import_gates_passed'],
          'inspected_originals_unchanged': all(x.get('source_unchanged', False) for x in samples),
          'phase0_complete': False,
          'note': 'Real target solid edits, verified standards and physical constraints still required.'}
(base / 'run-status.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2))
sys.exit(0 if fresh and all(x['process_passed'] for x in records) and report['real_step_roundtrip_passed'] and report['fusion_basic_import_checks_passed'] else 1)
