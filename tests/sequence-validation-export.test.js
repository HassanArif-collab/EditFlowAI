const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const test = require('node:test');

const collection = (items, key) => Object.assign(items, {[key]: items.length});
const track = (clips, muted = false) => ({clips: collection(clips, 'numItems'), isMuted: () => muted});
function clip(name, start, end, options = {}) {
  const {media = `D:/media/${name}`, linked, ...extra} = options;
  const item = {name, start, end, inPoint: 0, outPoint: end - start, disabled: false,
    mediaType: 'Video', isAdjustmentLayer: () => false, isMGT: () => false,
    projectItem: {getMediaPath: () => media, isOffline: () => false}, ...extra};
  if (linked !== undefined) item.getLinkedItems = () => collection(linked, 'numItems');
  return item;
}
function native(video = [], audio = [], duration = 10) {
  const target = {sequenceID: 'target', name: 'Target', duration,
    videoTracks: collection(video, 'numTracks'), audioTracks: collection(audio, 'numTracks')};
  const original = {sequenceID: 'original', name: 'Original'};
  const files = new Set(['D:/presets/web.epr']);
  const missing = new Set();
  const calls = [];
  const encoder = {launchEncoder() {calls.push('launch');}, encodeSequence() {calls.push('encode'); return '42';}, startBatch() {calls.push('start'); return 1;}};
  const sandbox = {app: {project: {path: 'D:/brand/edit.prproj', activeSequence: original,
      sequences: collection([original, target], 'numSequences')}, encoder},
    editflowUtils: {ticksToSeconds: Number, getSequenceEnd: seq => seq.duration,
      safeStringify: JSON.stringify, getParam: (o, k, alias) => o[k] === undefined ? o[alias] : o[k]},
    File: function(value) {this.exists = files.has(value) || (!missing.has(value) && value.startsWith('D:/media/'));
      this.parent = {exists: true, fsName: 'D:/brand'};},
    Folder: function() {this.exists = false;}};
  for (const module of ['sequence_reader.jsx', 'export_manager.jsx']) {
    vm.runInNewContext(fs.readFileSync(path.resolve('cep-panel/extendscript', module), 'utf8'), sandbox);
  }
  return {sandbox, target, original, calls, missing,
    validate: (extra = {}) => JSON.parse(sandbox.sequenceReader.validateSequence({project_path: 'D:/brand/edit.prproj', sequence_id: 'target', ...extra})),
    export: (extra = {}) => JSON.parse(sandbox.exportManager.exportCurrentSequence({preset: 'D:/presets/web.epr', outputPath: 'D:/output/result.mp4', ...extra}))};
}

test('validator targets an inactive sequence by exact ID and checks project without selecting it', () => {
  const n = native([track([clip('still.png', 0, 10)])]);
  assert.equal(n.validate().sequence.id, 'target');
  assert.equal(n.sandbox.app.project.activeSequence, n.original);
  assert.equal(n.validate({project_path: 'D:/other/edit.prproj'}).success, false);
  assert.equal(n.validate({sequence_id: 'Target'}).success, false);
  assert.equal(n.validate({sequence_id: ''}).success, false);
});

test('visual coverage merges all video tracks and ignores disabled/muted/adjustment clips', () => {
  const n = native([track([clip('one.png', 0, 4), clip('two.png', 6, 10)]), track([clip('cover.png', 4, 6)])]);
  assert.equal(n.validate().counts.visual_gaps, 0);
  n.target.videoTracks[1] = track([clip('adjustment', 4, 6, {media: '', isAdjustmentLayer: () => true})]);
  assert.equal(n.validate().counts.visual_gaps, 1);
  n.target.videoTracks[1] = track([clip('cover.png', 4, 6)], true);
  assert.equal(n.validate().counts.visual_gaps, 1);
  n.target.videoTracks[1] = track([clip('cover.png', 4, 6, {disabled: true})]);
  assert.equal(n.validate().counts.visual_gaps, 1);
});

test('missing/offline counts stay exact with bounded output; generated items are not missing files', () => {
  const bad = Array.from({length: 30}, (_, i) => clip(`gone${i}.png`, 0, 10));
  const n = native([track([...bad,
    clip('MGT', 0, 10, {media: 'D:/nonexistent/template.mogrt', isMGT: () => true}),
    clip('adjustment', 0, 10, {media: 'D:/nonexistent/adjustment', isAdjustmentLayer: () => true}),
    clip('Title', 0, 10, {media: ''})])]);
  bad.forEach(item => n.missing.add(item.projectItem.getMediaPath()));
  bad[0].projectItem.isOffline = () => true;
  const result = n.validate({max_problems: 2});
  assert.equal(result.counts.missing_files, 30);
  assert.equal(result.counts.offline_clips, 1);
  assert.equal(result.counts.non_file_items, 2);
  assert.equal(result.problems.length, 2);
  assert.equal(result.problems_omitted, result.problem_count - 2);
  assert.equal(result.checks.media_files.status, 'failed');
  assert.equal(result.checks.rendered_black_frames.status, 'unknown');
  assert.equal(n.validate({max_problems: 0}).problems.length, 0);
});

test('camera audio requires an actual aligned link on A1; same media alone is insufficient', () => {
  const audio = clip('camera.mov', 0, 10, {mediaType: 'Audio', nodeId: 'a1'});
  const camera = clip('camera.mov', 0, 10, {linked: [audio]});
  const n = native([track([camera])], [track([audio])]);
  assert.equal(n.validate().counts.camera_audio_verified, 1);
  camera.getLinkedItems = () => collection([], 'numItems');
  assert.equal(n.validate().counts.camera_audio_problems, 1);
  delete camera.getLinkedItems;
  assert.equal(n.validate().checks.camera_v1_linked_audio.status, 'unknown');
  camera.getLinkedItems = () => collection([audio], 'numItems');
  audio.inPoint = 1;
  assert.equal(n.validate().counts.camera_audio_problems, 1);
});

test('export rejects invalid encoder job results without starting a batch', () => {
  for (const value of [0, '0', '000', '0.0', '', '  ', null, undefined, false, true, NaN, Infinity,
    'Error: failed', 'Error:UnknownError', 'Exception: unavailable', 'false', '-1', '-1.5',
    '00000000-0000-0000-0000-000000000000']) {
    const n = native();
    n.sandbox.app.encoder.encodeSequence = () => value;
    const result = n.export();
    assert.equal(result.success, false, String(value));
    assert.equal(result.queued, false, String(value));
    assert.equal(n.calls.includes('start'), false);
  }
});

test('export preserves an opaque Adobe job ID without imposing a numeric or UUID format', () => {
  const n = native();
  const opaqueId = 'Adobe:AME/job@render_42';
  n.sandbox.app.encoder.encodeSequence = () => opaqueId;
  const result = n.export();
  assert.equal(result.success, true);
  assert.equal(result.queued, true);
  assert.equal(result.job_id, opaqueId);
  assert.equal(result.completed, false);
  assert.equal(n.calls.includes('start'), true);
});

test('export checks supplied identities, preset and output before queueing', () => {
  const n = native();
  for (const options of [{expected_project_path: 'D:/other.prproj'}, {expected_sequence_id: 'target'},
    {preset: 'D:/missing.epr'}, {preset: 'D:/bad.txt'}, {outputPath: 'relative.mp4'}, {outputPath: 'D:/output/noextension'}]) {
    assert.equal(n.export(options).success, false);
  }
  assert.equal(n.calls.length, 0);
});

test('export returns a real job ID and requests batch start without claiming completion', () => {
  const n = native();
  const result = n.export({expected_sequence_id: 'original', expected_project_path: 'D:/brand/edit.prproj'});
  assert.equal(result.success, true);
  assert.equal(result.queued, true);
  assert.equal(result.job_id, '42');
  assert.equal(result.completed, false);
  assert.equal(result.completion_status, 'unknown');
  assert.deepEqual(n.calls, ['launch', 'encode', 'start']);
});

test('batch start failure preserves queued job identity and forbids a completion claim', () => {
  const n = native();
  n.sandbox.app.encoder.startBatch = () => {throw new Error('unavailable');};
  const result = n.export();
  assert.equal(result.success, false);
  assert.equal(result.queued, true);
  assert.equal(result.job_id, '42');
  assert.equal(result.completed, false);
});
