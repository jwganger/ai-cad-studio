"""Run Studio's saved CAD regressions without touching the live workspace."""
import argparse,json,subprocess,sys,time,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
TESTS=[('browser','test-voice-parser.cjs'),('browser','test-voice-ui.cjs'),('native','test-incremental-cad.py'),('native','test-native-dimension-links.py'),('native','test-signed-extrude.py'),('native','test-to-face-native.py'),('native','test-triangle-cut.py'),('browser','test-staged-preview.cjs'),('browser','test-circle-cut-ui.cjs'),('browser','test-triangle-cut-ui.cjs'),('browser','test-sketch-snaps-undo.cjs'),('browser','test-right-angle-snaps.cjs'),('browser','test-vertical-intersection.cjs'),('browser','test-sketch-unrolled.cjs'),('browser','test-sketch-no-highlight.cjs'),('browser','test-measure-all-targets.cjs'),('browser','test-extrude-both-directions.cjs')]
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--native-only',action='store_true');args=parser.parse_args()
 if not args.native_only:
  try:
   project=(ROOT/'work/dimension-test-project.txt').read_text().strip()
   with urllib.request.urlopen('http://127.0.0.1:8879/api/tool?project='+project,timeout=5) as r:assert json.load(r)['current']
  except Exception as exc:raise SystemExit('Start the isolated QA server with work/resume-command-test.py and retain its dimension fixture. Live port 8767 is never used. '+str(exc))
 results=[];folder=ROOT/'work/regression-results';folder.mkdir(exist_ok=True)
 for kind,name in TESTS:
  if args.native_only and kind!='native':continue
  start=time.perf_counter();command=[sys.executable if name.endswith('.py') else 'node',str(Path(__file__).resolve().parent/'qa'/'regression'/name)]
  try:
   run=subprocess.run(command,cwd=ROOT,capture_output=True,timeout=150);output=(run.stdout+run.stderr).decode('utf-8',errors='replace');passed=run.returncode==0
  except subprocess.TimeoutExpired as exc:output='TIMEOUT\n'+str(exc);passed=False
  seconds=round(time.perf_counter()-start,2);(folder/(name+'.log')).write_text(output,encoding='utf-8');results.append({'test':name,'passed':passed,'seconds':seconds});print(('PASS' if passed else 'FAIL')+' '+name+' '+str(seconds)+'s',flush=True)
  if not passed:print(output[-2000:],flush=True)
 (folder/'report.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
 print(str(sum(r['passed'] for r in results))+'/'+str(len(results))+' passed. Reports: '+str(folder),flush=True)
 return 0 if all(r['passed'] for r in results) else 1
if __name__=='__main__':sys.exit(main())
