const assert=require('assert'),fs=require('fs');
(async()=>{const {parseVoice}=await import('data:text/javascript;base64,'+fs.readFileSync('outputs/tool-studio/web/voice-cad.js').toString('base64'));
for(const [text,type,value] of [['extrude fifty millimeters','extrude',50],['fillet the selected edge two millimeters','fillet',2],['draw a circle, diameter twenty millimeters','circle',20],['chamfer zero point five inches','chamfer',.5],['cut five millimeters','cut',5],['extrude minus ten','extrude',-10]]){const c=parseVoice(text);assert.equal(c.type,type);assert.equal(c.value,value);}
for(const text of ['delete all bodies','fillet minus two','extrude fifty and apply','extrude 5000','cut through everything'])assert.throws(()=>parseVoice(text));
assert.equal(parseVoice('show the top view').value,'top');console.log('PASS numeric words, decimals, inches, selected-edge phrase, unknown and compound command rejection');})().catch(e=>{console.error(e);process.exit(1)});
