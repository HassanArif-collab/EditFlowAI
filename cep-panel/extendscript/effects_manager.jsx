/*
 * effects_manager.jsx - Apply effects and transitions in Premiere Pro.
 * Uses QE DOM for effects that aren't accessible via the standard API.
 */
effectsManager = (function() {
    "use strict";

    function applyTransition(seq, trackIndex, transitionName, duration) {
        try {
            if (typeof qe === 'undefined') return { success: false, error: "QE DOM not available" };

            var qeSeq = qe.project.getActiveSequence();
            if (!qeSeq) return { success: false, error: "No active QE sequence" };

            var track = qeSeq.getVideoTrackAt(trackIndex);
            if (!track) return { success: false, error: "Track not found" };

            var transition = findTransition(transitionName);
            if (!transition) return { success: false, error: "Transition not found: " + transitionName };

            // Apply transition to all cuts on the track
            var transitions = track.transitions;
            if (transitions && transitions.numItems > 0) {
                for (var i = 0; i < transitions.numItems; i++) {
                    var t = transitions[i];
                    // Set duration if specified
                    if (duration) {
                        // setDuration expects a tick STRING, not a raw number
                        try { t.setDuration(editflowUtils.secondsToTicksString(duration)); } catch (e) {}
                    }
                }
            }

            return { success: true };

        } catch (e) {
            return { success: false, error: e.toString() };
        }
    }

    function findTransition(name) {
        try {
            if (typeof qe === 'undefined') return null;
            var transitions = qe.project.getVideoTransitions();
            for (var i = 0; i < transitions.numItems; i++) {
                if (transitions[i].name.indexOf(name) >= 0) {
                    return transitions[i];
                }
            }
        } catch (e) {}
        return null;
    }

    function getClipEffects(clip) {
        var effects = [];
        try {
            var components = clip.components;
            for (var i = 0; i < components.numItems; i++) {
                var comp = components[i];
                var effect = {
                    name: comp.displayName,
                    properties: []
                };
                for (var p = 0; p < comp.properties.numItems; p++) {
                    var prop = comp.properties[p];
                    effect.properties.push({
                        name: prop.displayName,
                        value: prop.getValue ? prop.getValue() : null
                    });
                }
                effects.push(effect);
            }
        } catch (e) {}
        return effects;
    }

    function applyEffectToClip(options) {
        var seq = app.project.activeSequence;
        if (!seq) return editflowUtils.safeStringify({ success: false, error: "No active sequence" });

        try {
            if (typeof qe === 'undefined') {
                return editflowUtils.safeStringify({ success: false, error: "QE DOM not available" });
            }

            var trackIndex = editflowUtils.getParam(options, 'trackIndex', 'track') || 0;
            var clipIndex = editflowUtils.getParam(options, 'clipIndex', 'index') || 0;
            var effectName = editflowUtils.getParam(options, 'effectName', 'effect') || "";

            var track = seq.videoTracks[trackIndex];
            if (!track || clipIndex >= track.clips.numItems) {
                return editflowUtils.safeStringify({ success: false, error: "Clip not found" });
            }

            var qeSeq = qe.project.getActiveSequence();
            var qeTrack = qeSeq.getVideoTrackAt(trackIndex);
            var qeClip = qeTrack.getItemAt(clipIndex);

            // Apply effect via QE DOM
            qeClip.addVideoEffect(qe.project.getVideoEffectByName(effectName));

            return editflowUtils.safeStringify({ success: true });

        } catch (e) {
            return editflowUtils.safeStringify({ success: false, error: e.toString() });
        }
    }

    function applyTransitionToAll(options) {
        var seq = app.project.activeSequence;
        if (!seq) return editflowUtils.safeStringify({ success: false, error: "No active sequence" });

        var transitionName = editflowUtils.getParam(options, 'transitionName', 'name') || "Cross Dissolve";
        var duration = editflowUtils.getParam(options, 'duration') || 0.5;

        var results = [];
        for (var vt = 0; vt < seq.videoTracks.numTracks; vt++) {
            var result = applyTransition(seq, vt, transitionName, duration);
            results.push(result);
        }

        return editflowUtils.safeStringify({ success: true, trackResults: results });
    }

    function _findVideoEffect(candidates) {
        if (typeof qe === 'undefined' || !qe.project) return null;
        for (var i = 0; i < candidates.length; i++) {
            try {
                var fx = qe.project.getVideoEffectByName(candidates[i]);
                if (fx && fx.name) return fx;
            } catch (e) {}
        }
        return null;
    }

    function _findTransitionExact(candidates, isAudio) {
        if (typeof qe === 'undefined' || !qe.project) return null;
        for (var c = 0; c < candidates.length; c++) {
            try {
                var t = isAudio
                    ? (typeof qe.project.getAudioTransitionByName === 'function' ? qe.project.getAudioTransitionByName(candidates[c]) : null)
                    : (typeof qe.project.getVideoTransitionByName === 'function' ? qe.project.getVideoTransitionByName(candidates[c]) : null);
                if (t) return t;
            } catch (e) {}
        }
        try {
            var list = isAudio
                ? (typeof qe.project.getAudioTransitionList === 'function' ? qe.project.getAudioTransitionList() : null)
                : (typeof qe.project.getVideoTransitionList === 'function' ? qe.project.getVideoTransitionList() : null);
            if (list && list.numItems) {
                for (var c2 = 0; c2 < candidates.length; c2++) {
                    var q = String(candidates[c2] || "").toLowerCase();
                    for (var i = 0; i < list.numItems; i++) {
                        try {
                            if (String(list[i].name || list[i] || "").toLowerCase().indexOf(q) >= 0) {
                                return isAudio
                                    ? qe.project.getAudioTransitionByName(String(list[i].name || list[i]))
                                    : qe.project.getVideoTransitionByName(String(list[i].name || list[i]));
                            }
                        } catch (e2) {}
                    }
                }
            }
        } catch (e3) {}
        return null;
    }

    function _findProjectItemByName(rootBin, targetName) {
        if (!rootBin || !rootBin.children) return null;
        for (var i = 0; i < rootBin.children.numItems; i++) {
            var it = rootBin.children[i];
            if (String(it.name || "") === targetName && it.type !== 2) return it;
            if (it.type === 2) {
                var sub = _findProjectItemByName(it, targetName);
                if (sub) return sub;
            }
        }
        return null;
    }

    function _findQeClipAt(qeTrack, targetStartSec) {
        if (!qeTrack) return null;
        for (var qi = 0; qi < qeTrack.numItems; qi++) {
            var cand = qeTrack.getItemAt(qi);
            if (!cand || cand.type !== "Clip") continue;
            var qStart = cand.start ? cand.start.secs : -1;
            if (Math.abs(qStart - targetStartSec) < 0.25) return cand;
        }
        return null;
    }

    function _applyLumetriGrade(qeClip, clip, lumetriFx, g, errors) {
        if (!qeClip || !clip || !lumetriFx || !g) return false;
        qeClip.addVideoEffect(lumetriFx);
        var lComp = _findComponentExact(clip, ["AE.ADBE Lumetri"], ["Lumetri Color"]);
        if (!lComp) {
            errors.push("Lumetri comp not found on " + clip.name);
            return false;
        }
        var keys = ["Temperature", "Tint", "Saturation", "Exposure", "Contrast", "Highlights", "Shadows", "Whites", "Blacks", "Intensity"];
        var setCount = 0;
        for (var k = 0; k < keys.length; k++) {
            var kn = keys[k];
            if (g[kn] !== undefined && _setComponentProp(lComp, [kn], g[kn])) setCount++;
        }
        if (setCount > 0) return true;
        errors.push("Lumetri 0 props set on " + clip.name);
        return false;
    }

    function _findComponentExact(clip, matchNames, displayNames) {
        if (!clip || !clip.components) return null;
        for (var i = clip.components.numItems - 1; i >= 0; i--) {
            var c = clip.components[i];
            var mn = String(c.matchName || "");
            var dn = String(c.displayName || "");
            for (var m = 0; m < matchNames.length; m++) {
                if (mn === matchNames[m]) return c;
            }
            for (var d = 0; d < displayNames.length; d++) {
                if (dn === displayNames[d]) return c;
            }
        }
        return null;
    }

    function _setComponentProp(comp, propNames, val) {
        if (!comp || !comp.properties) return false;
        for (var p = 0; p < comp.properties.numItems; p++) {
            var prop = comp.properties[p];
            var dn = String(prop.displayName || "");
            for (var n = 0; n < propNames.length; n++) {
                if (dn === propNames[n]) {
                    try {
                        prop.setValue(val, true);
                        return true;
                    } catch (e) {}
                }
            }
        }
        return false;
    }

    function _keyframeComponentProp(comp, propName, tStartSec, valStart, tEndSec, valEnd) {
        if (!comp || !comp.properties) return false;
        for (var p = 0; p < comp.properties.numItems; p++) {
            var prop = comp.properties[p];
            if (String(prop.displayName || "") === propName) {
                try {
                    prop.setTimeVarying(true);
                    var t0 = editflowUtils.secondsToTicksString(tStartSec);
                    var t1 = editflowUtils.secondsToTicksString(tEndSec);
                    try { prop.addKey(t0); } catch (e0) {}
                    try { prop.addKey(t1); } catch (e1) {}
                    try { prop.setValueAtKey(t0, valStart, true); } catch (e2) { prop.setValue(valStart, true); }
                    try { prop.setValueAtKey(t1, valEnd, true); } catch (e3) {}
                    try {
                        if (typeof prop.setInterpolationTypeAtKey === "function") {
                            prop.setInterpolationTypeAtKey(t0, 5, true);
                            prop.setInterpolationTypeAtKey(t1, 5, true);
                        }
                    } catch (e4) {}
                    return true;
                } catch (e) {
                    return false;
                }
            }
        }
        return false;
    }

    function _findMatchingClipIdx(track, clipRefStart) {
        var bestIdx = -1;
        var bestDiff = 999.0;
        for (var i = 0; i < track.clips.numItems; i++) {
            var c = track.clips[i];
            if (!c) continue;
            var cs = c.start ? c.start.seconds : 0;
            var diff = Math.abs(cs - clipRefStart);
            if (diff < bestDiff) {
                bestDiff = diff;
                bestIdx = i;
            }
        }
        return (bestDiff < 0.25) ? bestIdx : -1;
    }

    /**
     * Batch-polish the active sequence:
     * 1) Transform zoom in/out (Shutter Angle=360, Scale Height keyframes) on every clip
     * 2) Lumetri Color grading per clip preset (Skokie Sony S-Log or balanced match)
     * 3) Smooth Cross Dissolve (video) & Constant Power (audio) transitions
     */
    function polishSequence(options) {
        var seq = app.project ? app.project.activeSequence : null;
        if (!seq) return editflowUtils.safeStringify({ success: false, error: "No active sequence" });

        try { if (typeof app.enableQE === 'function') app.enableQE(); } catch (e0) {}
        var qeSeq = (typeof qe !== 'undefined' && qe.project) ? qe.project.getActiveSequence() : null;
        if (!qeSeq) return editflowUtils.safeStringify({ success: false, error: "No active QE sequence" });

        var zoomFx = _findVideoEffect(["Transform", "AE.ADBE Geometry2"]);
        var lumetriFx = _findVideoEffect(["Lumetri Color", "AE.ADBE Lumetri"]);
        var vTrans = _findTransitionExact(["Cross Dissolve"], false);
        var aTrans = _findTransitionExact(["Constant Power", "Exponential Fade"], true);

        var items = options.clips || [];
        var styled = 0;
        var zoomed = 0;
        var dissolved = 0;
        var errors = [];

        for (var idx = 0; idx < items.length; idx++) {
            var spec = items[idx];
            var vt = parseInt(spec.video_track_index || 0, 10);
            var track = seq.videoTracks[vt];
            var qeTrack = qeSeq.getVideoTrackAt(vt);
            if (!track || !qeTrack) continue;

            var cIdx = _findMatchingClipIdx(track, parseFloat(spec.startTime || 0));
            if (cIdx < 0) {
                errors.push("No clip at V" + (vt + 1) + " t=" + spec.startTime);
                continue;
            }
            var clip = track.clips[cIdx];
            var inSec = clip.inPoint ? clip.inPoint.seconds : 0;
            var outSec = clip.outPoint ? clip.outPoint.seconds : (inSec + 2.0);
            var clipDur = Math.max(0.2, outSec - inSec);

            // Match QE clip by start ticks/seconds (track.getItemAt skips/includes gaps so search all items)
            var qeClip = null;
            try {
                for (var qi = 0; qi < qeTrack.numItems; qi++) {
                    var cand = qeTrack.getItemAt(qi);
                    if (!cand || cand.type !== "Clip") continue;
                    var qStart = cand.start ? cand.start.secs : -1;
                    if (Math.abs(qStart - parseFloat(spec.startTime || 0)) < 0.25) {
                        qeClip = cand;
                        break;
                    }
                }
            } catch (eQ) {}

            // 0. Optional keyframed Motion.Position tracking (keeps moving speakers dead center)
            if (spec.position_start && spec.position_end) {
                try {
                    var mComp = _findComponentExact(clip, ["AE.ADBE Motion"], ["Motion"]);
                    if (mComp) {
                        _keyframeComponentProp(mComp, "Position", inSec, spec.position_start, outSec, spec.position_end);
                    }
                } catch (eP) { errors.push("Pos track err: " + eP.toString()); }
            }

            // 1. Add Transform Zoom In / Zoom Out (across full clip duration for continuous smooth motion)
            if (qeClip && spec.zoom_mode && zoomFx) {
                try {
                    qeClip.addVideoEffect(zoomFx);
                    var zComp = _findComponentExact(clip, ["AE.ADBE Geometry", "AE.ADBE Geometry2"], ["Transform"]);
                    if (zComp) {
                        _setComponentProp(zComp, ["Uniform Scale"], true);
                        _setComponentProp(zComp, ["Shutter Angle"], 360);
                        var zFrom = (spec.zoom_mode === "out") ? (spec.zoom_max || 115) : 100;
                        var zTo   = (spec.zoom_mode === "out") ? 100 : (spec.zoom_max || 115);
                        if (_keyframeComponentProp(zComp, "Scale Height", inSec, zFrom, inSec + clipDur, zTo)) {
                            zoomed++;
                        }
                    } else {
                        errors.push("Transform comp not found on " + clip.name);
                    }
                } catch (eZ) { errors.push("Zoom err: " + eZ.toString()); }
            }

            // 2. Add Lumetri Color Grade (only when explicitly requested on this clip)
            if (qeClip && spec.grade && lumetriFx) {
                try {
                    if (_applyLumetriGrade(qeClip, clip, lumetriFx, spec.grade, errors)) styled++;
                } catch (eL) { errors.push("Lumetri err: " + eL.toString()); }
            }

            // 3. Smooth Cross Dissolve on B-Roll ins/outs (non-blocking)
            if (qeClip && spec.dissolve && vTrans) {
                try {
                    var durTicks = editflowUtils.secondsToTicksString(parseFloat(spec.dissolve_dur || 0.25));
                    if (spec.dissolve === "both" || spec.dissolve === "in") {
                        try { qeClip.addTransition(vTrans, true, durTicks); dissolved++; } catch (eTi) {}
                    }
                    if (spec.dissolve === "both" || spec.dissolve === "out") {
                        try { qeClip.addTransition(vTrans, false, durTicks); dissolved++; } catch (eTo) {}
                    }
                } catch (eTr) {}
            }
        }

        // 3b. Place V3 Adjustment Layers over Event People B-Roll ranges & apply Skokie Lumetri
        var adjPlaced = 0;
        var adjList = options.adj_layers || [];
        if (adjList.length > 0) {
            var adjItem = _findProjectItemByName(app.project.rootItem, "Adjustment Layer");
            if (!adjItem) {
                errors.push("Adjustment Layer ProjectItem not found in Project panel");
            } else {
                for (var aj = 0; aj < adjList.length; aj++) {
                    var aspec = adjList[aj];
                    var avt = parseInt(aspec.video_track_index !== undefined ? aspec.video_track_index : 2, 10);
                    var aSt = parseFloat(aspec.startTime || 0);
                    var aEn = parseFloat(aspec.endTime || (aSt + 2.0));
                    var aDur = Math.max(0.1, aEn - aSt);
                    try {
                        seq.overwriteClip(adjItem, aSt, avt, -1);
                        var adjTrack = seq.videoTracks[avt];
                        var adjQeTrack = qeSeq.getVideoTrackAt(avt);
                        var acIdx = _findMatchingClipIdx(adjTrack, aSt);
                        if (acIdx >= 0) {
                            var aClip = adjTrack.clips[acIdx];
                            try { aClip.outPoint = (aClip.inPoint ? aClip.inPoint.seconds : 0) + aDur; } catch (eAo) {}
                            try { aClip.end = aEn; } catch (eAe) {}
                            var aQeClip = _findQeClipAt(adjQeTrack, aSt);
                            if (aQeClip && aspec.grade && lumetriFx) {
                                if (_applyLumetriGrade(aQeClip, aClip, lumetriFx, aspec.grade, errors)) styled++;
                            }
                            adjPlaced++;
                        } else {
                            errors.push("Placed Adjustment Layer not found at V" + (avt + 1) + " t=" + aSt);
                        }
                    } catch (eAdj) { errors.push("AdjLayer err: " + eAdj.toString()); }
                }
            }
        }

        // 4. Audio Constant Power crossfades between A1 clips to eliminate abrupt clicks
        if (options.smooth_audio && aTrans && qeSeq.numAudioTracks > 0) {
            try {
                var qAudio = qeSeq.getAudioTrackAt(0);
                var aDurTicks = editflowUtils.secondsToTicksString(0.10);
                for (var ai = 0; ai < qAudio.numItems; ai++) {
                    var aCand = qAudio.getItemAt(ai);
                    if (aCand && aCand.type === "Clip") {
                        try { aCand.addTransition(aTrans, true, aDurTicks); } catch (eAi) {}
                    }
                }
            } catch (eAu) {}
        }

        return editflowUtils.safeStringify({
            success: true,
            zoomFx: zoomFx ? zoomFx.name : null,
            lumetriFx: lumetriFx ? lumetriFx.name : null,
            vTrans: vTrans ? vTrans.name : null,
            styled: styled,
            adjPlaced: adjPlaced,
            zoomed: zoomed,
            dissolved: dissolved,
            errors: errors
        });
    }

    return {
        applyTransition: applyTransition,
        applyEffectToClip: applyEffectToClip,
        applyTransitionToAll: applyTransitionToAll,
        getClipEffects: getClipEffects,
        findTransition: findTransition,
        polishSequence: polishSequence
    };
})();
