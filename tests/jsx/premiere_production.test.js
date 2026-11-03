'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// Exercise the exact self-contained ES3 expression sent through callModule.
const service = fs.readFileSync(path.join(__dirname, '../../backend/services/premiere_production.py'), 'utf8');
const moduleSource = service.match(/_NATIVE_MODULE = r'''([\s\S]*?)'''/)[1];

function host() {
    const calls = { save: 0, export: 0, capture: 0, launch: 0, batch: 0, queued: 0, read: 0 };
    const sequence = { sequenceID: '序列-1', exportAsMediaDirect() { calls.export++; return true; } };
    const app = { version: '25.6.4', project: { path: 'D:\\منظر – Project\\Final.prproj', activeSequence: sequence,
        save() { calls.save++; return 0; } }, encoder: {
        launchEncoder() { calls.launch++; }, encodeSequence() { calls.queued++; return 'opaque:1234'; },
        startBatch() { calls.batch++; }
    }};
    function File(filePath) {
        this.exists = /[.]epr$/i.test(filePath);
        this.parent = { exists: true };
        this.copy = () => true;
    }
    const module = vm.runInNewContext(moduleSource, { app, File,
        sequenceReader: { readCurrentSequence() { calls.read++; return JSON.stringify({ id: sequence.sequenceID, duration: 10 }); } },
        captionsManager: { captureSequenceFrame(options) { calls.capture++; return { success: true, time: options.time, method: 'sourceClip' }; } }
    });
    const args = { expected_project_path: 'D:/منظر – Project/Final.prproj', expected_sequence_id: '序列-1',
        preset_path: 'D:/Presets/اردو.epr', output_path: 'D:/Exports/منظر.mp4', output_dir: 'D:/QA',
        times: [0, 9.96], frame_keys: ['000000', '000001'] };
    return { calls, app, sequence, args, run(extra) { return module.run(Object.assign({}, args, extra)); } };
}

test('wrong exact project or active sequence performs no native work and never switches targets', () => {
    for (const action of ['snapshot', 'capture', 'save', 'capabilities', 'export']) {
        for (const wrong of [{ expected_project_path: 'D:/Other.prproj' }, { expected_sequence_id: 'other' }]) {
            const h = host();
            const before = h.app.project.activeSequence;
            const result = h.run(Object.assign({ action, route: 'direct' }, wrong));
            assert.equal(result.success, false);
            assert.equal(result.dispatched, false);
            assert.equal(h.app.project.activeSequence, before);
            assert.ok(Object.values(h.calls).every(value => value === 0));
        }
    }
});

test('save returns a structured zero result and invokes save exactly once', () => {
    const h = host();
    const result = h.run({ action: 'save' });
    assert.equal(result.success, true);
    assert.equal(result.status, 'saved');
    assert.equal(result.save_return_type, 'number');
    assert.equal(result.save_return_value, '0');
    assert.equal(h.calls.save, 1);
    assert.equal(JSON.parse(JSON.stringify(result)).status, 'saved');
});

test('direct export never approves a truthy Error string', () => {
    for (const text of ['Unknown Error', 'Error: file is locked', 'true', 'Unsupported preset']) {
        const h = host();
        h.sequence.exportAsMediaDirect = () => { h.calls.export++; return text; };
        const result = h.run({ action: 'export', route: 'direct' });
        assert.equal(result.success, false);
        assert.equal(result.status, 'failed');
        assert.equal(result.completed, false);
        assert.equal(result.native_return, text);
        assert.equal(h.calls.export, 1);
    }
});

test('direct native acceptance still cannot assert media completion', () => {
    const h = host();
    const result = h.run({ action: 'export', route: 'direct' });
    assert.equal(result.success, true);
    assert.equal(result.status, 'unknown');
    assert.equal(result.completed, false);
});

test('opaque AME job ID is queued and batch error cannot lose job identity', () => {
    const h = host();
    h.app.encoder.startBatch = () => { h.calls.batch++; throw new Error('AME busy'); };
    const result = h.run({ action: 'export', route: 'ame' });
    assert.equal(result.status, 'queued');
    assert.equal(result.completed, false);
    assert.equal(result.job_id, 'opaque:1234');
    assert.equal(h.calls.queued, 1);
    assert.equal(h.calls.batch, 1);
});

test('AME truthy error strings cannot become job identities', () => {
    for (const value of ['Unknown Error', 'Error: bad preset', 'failed', 0, '0', null]) {
        const h = host();
        h.app.encoder.encodeSequence = () => value;
        const result = h.run({ action: 'export', route: 'ame' });
        assert.equal(result.status, 'failed');
        assert.equal(h.calls.batch, 0);
    }
});

test('capability probe never launches AME, seeks, saves or captures', () => {
    const h = host();
    const result = h.run({ action: 'capabilities' });
    assert.equal(result.success, true);
    assert.equal(result.ame_api, true);
    assert.equal(result.native_png.verified_capture, false);
    assert.ok(Object.values(h.calls).every(value => value === 0));
});
