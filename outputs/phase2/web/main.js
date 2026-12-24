import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
const $ = (id) => document.getElementById(id);
const token = document.querySelector('meta[name="design-session"]').content;
let state = null, proposal = null, selection = null, job = null, muted = false, initial = true;
const region = 'dcb115.entire-upper-retaining-sections';
function notice(text, error = false) { $('notice').textContent = text; $('notice').classList.toggle('error', error); }
async function read(url) { const r = await fetch(url); const d = await r.json(); if (!r.ok)
    throw Error(d.error); return d; }
async function action(d) { const r = await fetch('/api/action', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Design-Session': token }, body: JSON.stringify(d) }); const body = await r.json(); if (!r.ok)
    throw Error(body.error); return body; }
function bind(id, fn) { $(id).onclick = () => Promise.resolve().then(fn).catch(e => notice(e.message, true)); }
function busy(on) { for (const id of ['preview', 'coupon', 'approve', 'export', 'promote'])
    $(id).toggleAttribute('disabled', on); $('processing').hidden = !on; }
const view = $('viewport');
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(36, 1, .1, 5000);
camera.up.set(0, 0, 1);
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setClearColor(0x000000, 0);
renderer.outputColorSpace = THREE.SRGBColorSpace;
view.append(renderer.domElement);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = .1;
scene.add(new THREE.HemisphereLight(0xffffff, 0x688c85, 2.3));
const light = new THREE.DirectionalLight(0xffffff, 2.8);
light.position.set(180, 100, 260);
scene.add(light);
const fill = new THREE.DirectionalLight(0xdafff8, 1.2);
fill.position.set(-120, -200, 80);
scene.add(fill);
let groups = [];
let currentView = null;
function clear() { for (const g of groups) {
    g.traverse(o => { if (o instanceof THREE.Mesh) {
        o.geometry.dispose();
        o.material.dispose();
    } });
    scene.remove(g);
} groups = []; }
function meshGroup(data, ghost = false, underlay = false) { const g = new THREE.Group(); for (const face of data.faces) {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(face.positions.flat(), 3));
    geometry.setIndex(face.triangles.flat());
    geometry.computeVertexNormals();
    const material = new THREE.MeshStandardMaterial({ color: ghost ? 0x52b6a3 : 0x647c83, roughness: .66, metalness: .09, side: THREE.DoubleSide, transparent: ghost || underlay, opacity: underlay ? .14 : ghost ? .77 : 1, depthWrite: !underlay });
    const mesh = new THREE.Mesh(geometry, material);
    mesh.userData = { face: face.id, region: face.region, underlay };
    g.add(mesh);
} scene.add(g); groups.push(g); return g; }
function fit() { if (!currentView)
    return; const b = currentView.bounds; const center = new THREE.Vector3((b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2); const size = Math.max(b[3] - b[0], b[4] - b[1], b[5] - b[2]); controls.target.copy(center); camera.position.copy(center).add(new THREE.Vector3(size * 1.4, size * 1.35, size * 1.2)); camera.near = .1; camera.far = 5000; camera.updateProjectionMatrix(); controls.update(); }
function highlight() { for (const g of groups)
    g.traverse(o => { if (o instanceof THREE.Mesh && !o.userData.underlay) {
        const selected = o.userData.region === region && (selection?.region === region || $('system-directs').checked);
        o.material.color.set(selected ? 0xd1a752 : proposal ? 0x52b6a3 : 0x647c83);
    } }); }
function draw(data) { currentView = data; clear(); if (proposal)
    meshGroup(state.view, false, true); meshGroup(data, !!proposal); highlight(); $('empty').hidden = true; if (initial) {
    fit();
    initial = false;
} $('view-label').textContent = proposal ? 'Ghost preview · awaiting your decision' : 'Saved model'; }
new ResizeObserver(() => { const w = view.clientWidth, h = view.clientHeight; renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); }).observe(view);
renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); renderer.domElement.dataset.camera = camera.position.toArray().map(n => n.toFixed(3)).join(','); });
const ray = new THREE.Raycaster();
let down = [0, 0];
renderer.domElement.addEventListener('pointerdown', e => down = [e.clientX, e.clientY]);
renderer.domElement.addEventListener('pointerup', e => { if (!state || proposal || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4)
    return; const b = renderer.domElement.getBoundingClientRect(); ray.setFromCamera(new THREE.Vector2((e.clientX - b.left) / b.width * 2 - 1, -(e.clientY - b.top) / b.height * 2 + 1), camera); const hits = ray.intersectObjects(groups.flatMap(g => g.children)); if (!hits.length)
    return; const m = hits[0].object; selection = { version: state.head, face: m.userData.face, region: m.userData.region }; $('target').textContent = selection.region === region ? 'Both complete upper retaining sections selected' : 'Selected face — target needs clarification'; highlight(); });
function validation(report) { const c = report.checks; const items = [c.valid_solid ? 'Valid editable solid' : 'Invalid solid', c.mesh?.passed ? 'STL manifold and dimensional checks passed' : 'STL check incomplete', c.build_volume_pass ? 'Within conservative P1P build envelope' : 'Build envelope check failed', c.protected_outside_target ? 'Changes confined to the exact outward allowance' : report.kind === 'fit_coupon' ? 'Limited contact coupon from the saved design' : 'Preserved source baseline', ...(report.amount_mm === 0 ? ['Known weak upper transition: review the full-upper reinforcement proposal.'] : ['Upper reinforcement added; physical strength still untested.']), ...report.warnings]; $('validation').replaceChildren(...items.map(t => { const li = document.createElement('li'); li.textContent = t; return li; })); $('evidence').textContent = JSON.stringify({ checks: c, parameters: report.parameters }, null, 2); }
async function load(pid, reset = false) {
    state = await read('/api/state?id=' + encodeURIComponent(pid));
    if (state.release_workspace) {
        location.href = '/release?project=' + encodeURIComponent(pid);
        return;
    }
    if (state.family_workspace) {
        location.assign('/families?project=' + encodeURIComponent(pid));
        return;
    }
    localStorage.setItem('design-project', pid);
    if (reset)
        initial = true;
    selection = null;
    proposal = null;
    $('review').hidden = true;
    $('adoption').hidden = state.adopted;
    $('model-title').textContent = state.name;
    $('saved').textContent = 'Saved locally · physical approval pending';
    $('target').textContent = 'No region selected';
    $('export-name').value = state.name + '.stl';
    draw(state.view);
    validation(state.report);
    const checklist = [...state.proposals.filter((p) => !p.decision && p.base_version === state.head).map((p) => 'Decision waiting: ' + p.summary), state.adopted ? 'Working base accepted' : 'Review and accept the disclosed working base', state.stages.some((x) => x.base_version === state.head) ? 'Minimum fit coupon available' : 'Preview a minimum interface fit coupon', ...Object.entries(state.tests).map(([k, v]) => k.replaceAll('_', ' ') + ': ' + (v?.outcome ?? 'not run'))];
    $('checklist').replaceChildren(...checklist.map(t => { const li = document.createElement('li'); li.textContent = t; return li; }));
    const select = $('export-kind');
    select.replaceChildren(new Option('Current full model · test only', ''));
    for (const s of state.stages.filter((x) => x.base_version === state.head))
        select.add(new Option('Approved minimum interface coupon', s.id));
    $('history').replaceChildren(...state.history.map((e) => { const p = document.createElement('p'); const info = JSON.parse(e.payload); p.textContent = e.kind.replaceAll('_', ' ') + ': ' + (info.note ?? 'Saved'); const edit = document.createElement('button'); edit.className = 'quiet'; edit.textContent = 'Edit note'; edit.onclick = async () => { const note = prompt('New note (the original stays in history)', info.note ?? ''); if (note) {
        await action({ action: 'annotate', event: e.id, note });
        await load(state.id);
    } }; p.append(edit); if (e.kind === 'checkpoint') {
        const b = document.createElement('button');
        b.className = 'quiet';
        b.textContent = 'Restore this saved version';
        b.onclick = () => confirmText('Restore saved version?', 'Newer versions remain available. This changes which version you are working on.').then(async (ok) => { if (ok) {
            await action({ action: 'rollback', project: state.id, version: e.version_id, confirmed: true });
            await load(state.id);
        } }).catch(err => notice(err.message, true));
        p.append(b);
    } return p; }));
    resumeDetails();
    if (!muted)
        notice('Resumed saved work. ' + (state.release_ready ? 'Required physical results recorded; final approval remains yours.' : 'Physical tests remain unrun; test STL export is available after approval.'));
}
async function listProjects(selectId) { const list = await read('/api/projects'); const select = $('projects'); select.replaceChildren(new Option('Choose a project', '')); for (const p of list)
    select.add(new Option(p.name, p.id)); const id = selectId || localStorage.getItem('design-project') || (list.length === 1 ? list[0].id : null); if (id && list.some((p) => p.id === id)) {
    select.value = id;
    await load(id, true);
} }
function confirmText(title, text) { const dialog = $('dialog'); $('dialog-title').textContent = title; $('dialog-body').textContent = text; $('dialog-ok').textContent = 'Confirm'; dialog.showModal(); return new Promise(resolve => dialog.addEventListener('close', () => resolve(dialog.returnValue === 'ok'), { once: true })); }
async function poll() { if (!job)
    return; try {
    const j = await read('/api/job?id=' + job);
    $('progress').textContent = j.progress || j.status;
    if (j.status === 'ready') {
        job = null;
        busy(false);
        proposal = await read('/api/proposal?id=' + j.result);
        $('summary').textContent = proposal.summary;
        $('review').hidden = false;
        draw(proposal.view);
        validation(proposal.report);
        notice('Preview ready. Review the highlighted result, then approve or reject.');
        return;
    }
    if (['failed', 'cancelled', 'interrupted'].includes(j.status)) {
        job = null;
        busy(false);
        notice(j.error || 'Cancelled. Saved geometry is unchanged.', j.status !== 'cancelled');
        return;
    }
    setTimeout(poll, 1000);
}
catch (e) {
    busy(false);
    notice(e.message, true);
} }
async function start(request) { if (!state)
    throw Error('Create or choose a project first.'); if (job)
    throw Error('A geometry operation is already running.'); const r = await action({ ...request, project: state.id, version: state.head }); job = r.job; busy(true); poll(); }
$('new-project').onsubmit = e => { e.preventDefault(); action({ action: 'create', name: $('project-name').value }).then(r => listProjects(r.project)).catch(e => notice(e.message, true)); };
$('projects').onchange = e => { if (job) {
    notice('Wait for or cancel the current geometry job before switching projects.', true);
    return;
} const value = e.target.value; if (value)
    load(value, true).catch(e => notice(e.message, true)); };
bind('adopt', async () => { if (!state)
    throw Error('Choose a project first.'); if (await confirmText('Use this working base?', 'This separately repaired, editable DCB115 source remains physically unapproved. Your original is preserved. Use it for this design project?')) {
    await action({ action: 'adopt', project: state.id, confirmed: true });
    await load(state.id);
} });
bind('fit-view', fit);
bind('upper', () => { if (!state || proposal)
    throw Error('Select an area on the saved model before previewing.'); selection = { version: state.head, region }; $('target').textContent = 'Both complete upper retaining sections selected'; highlight(); });
$('system-directs').onchange = () => { highlight(); notice('Suggested target: both entire upper retaining sections. The camera has not moved.'); };
bind('preview', () => start({ action: 'propose', text: $('intent').value, selection }));
bind('coupon', () => start({ action: 'coupon' }));
bind('cancel', async () => { if (job)
    await action({ action: 'cancel', job }); });
bind('approve', async () => { if (!proposal)
    return; const kind = proposal.kind; await action({ action: 'decide', proposal: proposal.id, decision: 'approve', confirmed: true }); await load(state.id); notice(kind === 'fit_coupon' ? 'Fit coupon approved. Choose it in Test & delivery to review the STL export.' : 'Approved exact preview saved. Previous versions remain available.'); });
bind('reject', async () => { if (!proposal)
    return; await action({ action: 'decide', proposal: proposal.id, decision: 'reject', confirmed: true }); await load(state.id); notice('Proposal rejected. Saved geometry is unchanged.'); });
bind('mute', () => { muted = !muted; $('mute').textContent = muted ? 'Show reminders' : 'Mute reminders'; });
bind('milestone', async () => { if (!state)
    return; const label = prompt('Milestone name'); if (label) {
    await action({ action: 'milestone', project: state.id, label });
    await load(state.id);
} });
bind('export', async () => { if (!state)
    return; const stage = $('export-kind').value || null; const filename = $('export-name').value; if (await confirmText('Approve test STL export?', `Export ${filename} from ${stage ? 'the approved minimum interface coupon' : 'the saved full model'}? Units are millimetres. This creates a test file only; it does not print or release production.`)) {
    const result = await action({ action: 'export', project: state.id, version: state.head, stage, filename, purpose: 'test', confirmed: true, request_id: crypto.randomUUID().replaceAll('-', '') });
    const a = $('download');
    a.href = result.download || '/download/' + result.id;
    a.textContent = 'Download ' + result.filename;
    a.hidden = false;
    notice('Approved test STL saved. No print command was sent.');
} });
bind('feedback', async () => { if (!state)
    return; if (state.stage === 'interface_fit') {
    await interfaceFeedback();
    return;
} const d = $('dialog'); $('dialog-title').textContent = 'Record an actual physical test'; $('dialog-body').innerHTML = '<label>Check<select id="physical-check"><option value="fit">Fit</option><option value="latch">Latch</option><option value="strength">Strength</option><option value="visual">Appearance</option><option value="actual_device_access">Actual device and access</option></select></label><label>Result<select id="physical-result"><option value="not_run">Not run</option><option value="fail">Fail</option><option value="pass">Pass</option></select></label><label>Observed evidence<textarea id="physical-note" required placeholder="Record what you actually tested on this exact version."></textarea></label>'; $('dialog-ok').textContent = 'Save my observed result'; d.showModal(); d.addEventListener('close', () => { if (d.returnValue === 'ok')
    action({ action: 'feedback', project: state.id, version: state.head, test: $('physical-check').value, outcome: $('physical-result').value, note: $('physical-note').value, region: selection?.region, confirmed: true }).then(() => load(state.id)).catch(e => notice(e.message, true)); }, { once: true }); });
bind('promote', async () => { if (!state)
    return; if (!state.release_ready)
    throw Error('Final release is blocked: required physical tests have not passed for this exact version.'); if (await confirmText('Approve this final production version?', 'You are confirming the recorded physical results and approving this exact version for production. Previous proven versions remain preserved.')) {
    await action({ action: 'promote', project: state.id, version: state.head, note: 'Explicit final owner approval through the workspace', confirmed: true });
    await load(state.id);
    notice('Final version promoted. Previous production versions remain available.');
} });
listProjects().catch(e => notice(e.message, true));
async function showProposal(id) { proposal = await read('/api/proposal?id=' + id); $('summary').textContent = proposal.summary; $('review').hidden = false; draw(proposal.view); validation(proposal.report); notice('Saved proposal resumed. Review it before approval.'); }
function resumeDetails() {
    for (const [index, m] of (state.milestones ?? []).entries()) {
        const p = document.createElement('p');
        p.textContent = `Milestone ${index + 1}: ${m.label}`;
        $('history').prepend(p);
    }
    $('stage-label').textContent = 'Current stage: ' + state.stage.replaceAll('_', ' ');
    const pending = state.proposals.filter((p) => !p.decision && p.base_version === state.head);
    $('open-decisions').replaceChildren(...pending.map((p) => { const b = document.createElement('button'); b.className = 'secondary'; b.textContent = 'Review saved ' + (p.kind === 'fit_coupon' ? 'fit coupon' : 'change'); b.onclick = () => showProposal(p.id).catch(e => notice(e.message, true)); return b; }));
    const active = state.jobs.find((j) => ['queued', 'running'].includes(j.status));
    if (active && !job) {
        job = active.id;
        busy(true);
        poll();
    }
    const interrupted = state.jobs.some((j) => j.status === 'interrupted');
    if (interrupted) {
        const p = document.createElement('p');
        p.textContent = 'An earlier operation was interrupted. Accepted work is safe; request a new preview when ready.';
        $('open-decisions').append(p);
    }
    $('advance').hidden = state.stage !== 'interface_fit';
}
async function interfaceFeedback() {
    const stage = state.stages.find((s) => s.base_version === state.head);
    if (!stage)
        throw Error('Preview and approve the minimum interface coupon first.');
    const d = $('dialog');
    $('dialog-title').textContent = 'Minimum interface: observed fit';
    $('dialog-body').innerHTML = '<p>This result applies only to the approved coupon and exact design version. It does not pass full-mount tests.</p><label>Result<select id="interface-result"><option value="not_run">Not run</option><option value="fail">Fail</option><option value="pass">Pass</option></select></label><label>Actual device, measurement and observation<textarea id="interface-note" required></textarea></label>';
    $('dialog-ok').textContent = 'Save observed result';
    d.showModal();
    d.addEventListener('close', () => { if (d.returnValue === 'ok')
        action({ action: 'stage_feedback', project: state.id, stage: stage.id, outcome: $('interface-result').value, note: $('interface-note').value, confirmed: true }).then(() => load(state.id)).catch(e => notice(e.message, true)); }, { once: true });
}
bind('advance', async () => { if (state && await confirmText('Advance to full mount testing?', 'The current minimum-interface coupon must have an actual recorded pass. You control when the full mount becomes available for test export.')) {
    await action({ action: 'advance', project: state.id, confirmed: true });
    await load(state.id);
} });
bind('pin', async () => { if (state) {
    await action({ action: 'pin', project: state.id, version: state.head });
    notice('This exact version is retained permanently.');
} });
bind('suggest-fix', () => { if (!state || proposal)
    throw Error('Return to the saved model first.'); selection = { version: state.head, region }; $('target').textContent = 'Both complete upper retaining sections selected'; $('intent').value = 'Make the entire upper retaining sections 2 mm thicker outward.'; highlight(); notice('Known DCB115 upper-transition weakness: preview the proposed reinforcement. Physical strength and clearance still need testing.'); });
bind('production-export', async () => { if (!state)
    return; if (!state.promotions.some((p) => p.version_id === state.head))
    throw Error('Production export is blocked until this exact version is tested and explicitly promoted.'); const filename = $('export-name').value; if (await confirmText('Approve production STL export?', `Export the tested, promoted version as ${filename}?`)) {
    const r = await action({ action: 'export', project: state.id, version: state.head, filename, purpose: 'production', confirmed: true, request_id: crypto.randomUUID().replaceAll('-', '') });
    const a = $('download');
    a.href = r.download || '/download/' + r.id;
    a.textContent = 'Download ' + r.filename;
    a.hidden = false;
    notice('Approved production STL saved.');
} });
