"""Explicitly isolated browser fixture; provider disabled, no live owner changes."""
import json
import app,jobs
from phase3_store import CaptureStore,ROOT,uid
root=ROOT/'work'/('phase3-browser-fixture-'+uid());root.mkdir();app.DATA=root/'store';jobs.DATA=app.DATA;jobs.KEY=root/'NO-API-KEY-IN-THIS-FIXTURE';app.PORT=8772
s=CaptureStore(app.DATA);pid=s.bootstrap('SOFTWARE TEST — phone capture',ROOT/'work/phase2-trials/baseline-v2');s.close()
(ROOT/'work/phase3-browser-fixture.json').write_text(json.dumps({'store':str(app.DATA),'project':pid,'url':'http://127.0.0.1:8772/phone'}))
app.ThreadingHTTPServer(('127.0.0.1',8772),app.Handler).serve_forever()
