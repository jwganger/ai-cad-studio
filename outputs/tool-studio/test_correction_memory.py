import sys,tempfile,hashlib
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'outputs/tool-studio'))
from tool_memory import cq,check,remember
class Store:
 def __init__(self):self.data={}
 def asset(self,k):return self.data[k]
 def putshape(self,x):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'s.step';cq.exporters.export(x,str(p));raw=p.read_bytes()
  k=hashlib.sha256(raw).hexdigest();self.data[k]=raw;return k
s=Store();base=cq.Solid.makeBox(20,20,10);cut=cq.Solid.makeBox(3,5,2,cq.Vector(2,0,8));corrected=base.cut(cut)
a=s.putshape(base);b=s.putshape(corrected)
d={'current':'old','revisions':[{'id':'old','assets':{'model.step':a}}]}
p={'kind':'correct','revision':{'id':'new','assets':{'model.step':b},'note':'Preserve rear groove'}}
remember(s,d,p);assert len(d['accepted_corrections'])==1
check(s,d,p)
def proposal(x,kind='build'):return {'kind':kind,'revision':{'assets':{'model.step':s.putshape(x)}}}
try:check(s,d,proposal(base));raise AssertionError('Regression accepted')
except ValueError as e:assert 'accepted correction' in str(e)
check(s,d,proposal(corrected.cut(cq.Solid.makeBox(2,2,2,cq.Vector(15,15,8)))))
scaled=proposal(corrected.scale(2),'scale');scaled['scale']={'factor':2};check(s,d,scaled);remember(s,d,scaled);check(s,d,proposal(corrected.scale(2)))
assert d['accepted_corrections'][0]['asset']==scaled['revision']['assets']['model.step']
print('PASS: correction remembered; regression blocked; unrelated edit allowed; uniform scale preserved')
