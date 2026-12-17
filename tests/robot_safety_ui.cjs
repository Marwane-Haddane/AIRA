// Execute the app's actual approval functions with a small DOM stub; no robot or CDN required.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');
const html = fs.readFileSync(path.join(__dirname, '..', 'robogenius_dobot_magician_3d_digital_twin_studio.html'), 'utf8');

function app() {
  const elements = new Map();
  const checks = ['workspace', 'pen', 'clearance', 'stop'].map(id => element(`safety-${id}`));
  function element(id) {
    if (!elements.has(id)) elements.set(id, { value: '', checked: false, disabled: false, textContent: '',
      style: {}, classList: { add() {}, remove() {}, toggle() {} } });
    return elements.get(id);
  }
  Object.entries({ paperCenterXInput: '210', paperCenterYInput: '0', paperSizeInput: '130',
    penUpZInput: '14', penDownZInput: '0' }).forEach(([id, value]) => { element(id).value = value; });
  const state = { strokes: [[{x: -0.5, y: -0.5}, {x: 0.5, y: 0.5}]], flatQueue: [], approvalRevision: 0 };
  state.pendingPhotoStrokes = structuredClone(state.strokes);
  const calls = [];
  const context = vm.createContext({ console, Date, JSON, Number, plotterState: state,
    robotServiceStatus: { connected: true, job: {state: 'idle'} },
    document: { getElementById: element, querySelectorAll: selector => selector.endsWith(':checked') ? checks.filter(c => c.checked) : checks },
    robotApi: async (route, payload) => { calls.push({route, payload}); return { validationToken: 'receipt', expiresIn: 900 }; },
    resetPaperCanvasBackground() {}, buildMotionQueueFromStrokes() {}, clear3DToolpathLines() {},
    updatePlayPauseButtonUI() {}, openRobotDrawer() {}, refreshRobotStatus() {}, alert() {},
    ROBOT_SPECS: {}, updatePaperCalibrationGeometry() {},
  });
  for (const name of ['physicalJobFingerprint', 'invalidatePhysicalApproval', 'onPenCalibrationChanged',
    'refreshPhysicalDrawButton', 'calibrationNumber', 'physicalSettings', 'startPhysicalDrawing',
    'closePhysicalConfirm', 'sendPhysicalDrawing', 'validateGeneratedSvg', 'onPaperCalibrationChanged']) {
    const start = html.search(new RegExp(`    (?:async )?function ${name}\\(`));
    assert.ok(start >= 0, name);
    const end = html.indexOf('\n    }', start) + 6;
    vm.runInContext(html.slice(start, end), context);
  }
  async function approve() {
    await context.validateGeneratedSvg();
    checks.forEach(c => { c.checked = true; });
    context.refreshPhysicalDrawButton();
    assert.equal(element('realDrawButton').disabled, false);
  }
  return { context, state, calls, element, checks, approve };
}

test('all inline browser scripts parse', () => {
  for (const match of html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)) {
    new vm.Script(match[1]);
  }
});

test('paper and pen edits revoke approval, checks and open confirmation', async () => {
  for (const [id, change] of [['paperSizeInput', 'onPaperCalibrationChanged'], ['penUpZInput', 'onPenCalibrationChanged']]) {
    const a = app();
    await a.approve();
    a.context.startPhysicalDrawing();
    a.element(id).value = '40';
    a.context[change]();
    assert.equal(a.state.photoSvgValidated, false);
    assert.equal(a.state.validationToken, null);
    assert.equal(a.state.physicalConfirmation, null);
    assert.ok(a.checks.every(c => !c.checked));
    assert.equal(a.element('realDrawButton').disabled, true);
  }
});

test('preset selection explicitly revokes physical approval', () => {
  assert.match(html, /function loadPlotPreset\(presetKey\)\s*\{\s*invalidatePhysicalApproval\(/);
});

test('changed paths and expired receipts cannot use an open confirmation', async () => {
  for (const mutate of [a => { a.state.strokes[0][0].x += 0.01; }, a => { a.state.validationExpiresAt = Date.now() - 1; }]) {
    const a = app();
    await a.approve();
    a.context.startPhysicalDrawing();
    mutate(a);
    await a.context.sendPhysicalDrawing();
    assert.equal(a.calls.filter(c => c.route === 'draw').length, 0);
    assert.equal(a.element('realDrawButton').disabled, true);
  }
});

test('confirmation submits one immutable snapshot and consumes UI approval', async () => {
  const a = app();
  await a.approve();
  a.context.startPhysicalDrawing();
  const snapshot = a.state.physicalConfirmation;
  await a.context.sendPhysicalDrawing();
  await a.context.sendPhysicalDrawing();
  const draws = a.calls.filter(c => c.route === 'draw');
  assert.equal(draws.length, 1);
  assert.deepEqual(draws[0].payload.strokes, snapshot.strokes);
  assert.equal(draws[0].payload.validationToken, 'receipt');
  assert.equal(draws[0].payload.confirmed, true);
  assert.equal(a.state.validationToken, null);
});

test('late validation response cannot approve a newer drawing or calibration', async () => {
  const a = app();
  let resolve;
  a.context.robotApi = () => new Promise(done => { resolve = done; });
  const pending = a.context.validateGeneratedSvg();
  a.context.onPenCalibrationChanged();
  resolve({ validationToken: 'stale', expiresIn: 900 });
  await pending;
  assert.equal(a.state.validationToken, null);
  assert.equal(a.state.photoSvgValidated, false);
});

test('physical validation failure preserves digital twin preview but blocks drawing', async () => {
  const a = app();
  a.context.robotApi = async () => { throw Error('too many paths'); };
  await a.context.validateGeneratedSvg();
  assert.equal(a.state.photoSvgValidated, true);
  assert.equal(a.state.validationToken, null);
  assert.equal(a.element('realDrawButton').disabled, true);
  assert.match(a.element('validationMessage').textContent, /preview only.*too many paths/i);
});

test('empty calibration is not silently converted to zero', () => {
  const a = app();
  a.element('penDownZInput').value = '';
  assert.ok(Number.isNaN(a.context.physicalSettings().penDownZ));
});
