"""Run mount detection outside the web server and its writer lease."""
import sys,json
from pathlib import Path
from tool_adapt_geometry import analyze,cq

if __name__=='__main__':
    mounts=analyze(cq.importers.importStep(sys.argv[1]).val())['mounts']
    Path(sys.argv[2]).write_text(json.dumps(mounts),encoding='utf-8')
