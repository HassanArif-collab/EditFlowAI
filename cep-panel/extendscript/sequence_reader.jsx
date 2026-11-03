/*
 * sequence_reader.jsx - Read sequence state from the active Premiere Pro sequence.
 * Provides full state: name, dimensions, fps, tracks, all clips with timing.
 */
sequenceReader = (function() {
    "use strict";

    var LABEL_COLORS = {
        0: "Violet", 1: "Iris", 2: "Carnation", 3: "Lavender",
        4: "Columbine", 5: "Daffodil", 6: "Forest", 7: "Rose",
        8: "Slate", 9: "Fern", 10: "Caribbean", 11: "Lemon",
        12: "Sand", 13: "Mocha", 14: "Tangerine", 15: "Turquoise"
    };

    function readCurrentSequence() {
        var seq = app.project.activeSequence;
        if (!seq) {
            return JSON.stringify({ error: "No active sequence" });
        }

        var result = {
            name: seq.name,
            id: seq.sequenceID,
            width: seq.frameSizeHorizontal,
            height: seq.frameSizeVertical,
            fps: seq.timebase ? (1 / editflowUtils.ticksToSeconds(seq.timebase)) : 0,
            duration: editflowUtils.getSequenceEnd(seq),
            videoTracks: [],
            audioTracks: []
        };

        // Read video tracks
        for (var vt = 0; vt < seq.videoTracks.numTracks; vt++) {
            var track = seq.videoTracks[vt];
            var trackData = {
                index: vt,
                name: track.name || ("Video " + (vt + 1)),
                muted: track.isMuted(),
                clips: []
            };

            for (var c = 0; c < track.clips.numItems; c++) {
                var clip = track.clips[c];
                trackData.clips.push(readClip(clip, vt, "video"));
            }
            result.videoTracks.push(trackData);
        }

        // Read audio tracks
        for (var at = 0; at < seq.audioTracks.numTracks; at++) {
            var track = seq.audioTracks[at];
            var trackData = {
                index: at,
                name: track.name || ("Audio " + (at + 1)),
                muted: track.isMuted(),
                clips: []
            };

            for (var c = 0; c < track.clips.numItems; c++) {
                var clip = track.clips[c];
                trackData.clips.push(readClip(clip, at, "audio"));
            }
            result.audioTracks.push(trackData);
        }

        return JSON.stringify(result);
    }

    function readClip(clip, trackIndex, trackType) {
        var startTime = editflowUtils.ticksToSeconds(clip.start);
        var endTime = editflowUtils.ticksToSeconds(clip.end);
        var inPoint = editflowUtils.ticksToSeconds(clip.inPoint);
        var outPoint = editflowUtils.ticksToSeconds(clip.outPoint);

        var mediaPath = "";
        try {
            if (clip.projectItem && clip.projectItem.getMediaPath) {
                mediaPath = clip.projectItem.getMediaPath();
            }
        } catch (e) {}

        var speed = 1.0;
        try {
            if (clip.getSpeed) speed = clip.getSpeed();
        } catch (e) {}

        return {
            name: clip.name,
            trackIndex: trackIndex,
            trackType: trackType,
            startTime: startTime,
            endTime: endTime,
            duration: endTime - startTime,
            inPoint: inPoint,
            outPoint: outPoint,
            mediaPath: mediaPath,
            label: getClipLabelName(clip),
            speed: speed
        };
    }

    function getClipLabelName(clip) {
        try {
            // getColorLabel is a ProjectItem method, not TrackItem.
            // Must access via clip.projectItem.getColorLabel().
            if (clip.projectItem && clip.projectItem.getColorLabel) {
                var labelIndex = clip.projectItem.getColorLabel();
                return LABEL_COLORS[labelIndex] || "Default";
            }
        } catch (e) {}
        return "Default";
    }

    function getSeqDuration(seq) {
        if (!seq) return 0;
        var maxEnd = 0;
        for (var vt = 0; vt < seq.videoTracks.numTracks; vt++) {
            var track = seq.videoTracks[vt];
            if (track.clips.numItems > 0) {
                var lastClip = track.clips[track.clips.numItems - 1];
                var end = editflowUtils.ticksToSeconds(lastClip.end);
                if (end > maxEnd) maxEnd = end;
            }
        }
        return maxEnd;
    }

    function isTimeRangeFree(seq, trackIndex, trackType, startTime, endTime) {
        var tracks = (trackType === "video") ? seq.videoTracks : seq.audioTracks;
        if (trackIndex >= tracks.numTracks) return true;

        var track = tracks[trackIndex];
        for (var c = 0; c < track.clips.numItems; c++) {
            var clip = track.clips[c];
            var clipStart = editflowUtils.ticksToSeconds(clip.start);
            var clipEnd = editflowUtils.ticksToSeconds(clip.end);
            if (startTime < clipEnd && endTime > clipStart) {
                return false; // Overlap found
            }
        }
        return true;
    }

    function getSelectedClips() {
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({ clips: [] });

        var selected = [];
        // Check video tracks
        for (var vt = 0; vt < seq.videoTracks.numTracks; vt++) {
            var track = seq.videoTracks[vt];
            for (var c = 0; c < track.clips.numItems; c++) {
                var clip = track.clips[c];
                try {
                    if (clip.isSelected && clip.isSelected()) {
                        selected.push(readClip(clip, vt, "video"));
                    }
                } catch (e) {}
            }
        }
        // Check audio tracks
        for (var at = 0; at < seq.audioTracks.numTracks; at++) {
            var track = seq.audioTracks[at];
            for (var c = 0; c < track.clips.numItems; c++) {
                var clip = track.clips[c];
                try {
                    if (clip.isSelected && clip.isSelected()) {
                        selected.push(readClip(clip, at, "audio"));
                    }
                } catch (e) {}
            }
        }

        return JSON.stringify({ clips: selected });
    }

    function verifyTimelineChange(options) {
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({ verified: false, error: "No active sequence" });

        var expectedCount = editflowUtils.getParam(options, 'expectedClipCount', 'clipCount');
        var actualCount = 0;

        for (var vt = 0; vt < seq.videoTracks.numTracks; vt++) {
            actualCount += seq.videoTracks[vt].clips.numItems;
        }
        for (var at = 0; at < seq.audioTracks.numTracks; at++) {
            actualCount += seq.audioTracks[at].clips.numItems;
        }

        return JSON.stringify({
            verified: expectedCount === undefined || actualCount === expectedCount,
            expectedCount: expectedCount,
            actualCount: actualCount
        });
    }

    function validateSequence(options) {
        options = options || {};
        function normalized(value) { return String(value || "").replace(/\\/g, "/").replace(/\/+$/, "").toLowerCase(); }
        function fail(message) { return JSON.stringify({success: false, error: message}); }
        if (!options.project_path || !options.sequence_id) return fail("Exact project_path and sequence_id are required.");
        if (normalized(app.project.path) !== normalized(options.project_path)) return fail("The open Premiere project changed.");
        var seq = null;
        for (var s = 0; s < app.project.sequences.numSequences; s++) {
            if (String(app.project.sequences[s].sequenceID) === String(options.sequence_id)) seq = app.project.sequences[s];
        }
        if (!seq) return fail("The exact target sequence ID was not found in the open project.");
        var limit = options.max_problems === undefined ? 20 : Number(options.max_problems);
        if (!isFinite(limit)) return fail("max_problems must be a finite integer.");
        limit = Math.min(100, Math.max(0, Math.floor(limit)));
        var problems = [], problemCount = 0, intervals = [];
        var counts = {video_clips: 0, audio_clips: 0, file_backed_clips: 0, missing_files: 0,
            offline_clips: 0, media_unknown: 0, offline_unknown: 0, non_file_items: 0,
            camera_v1_clips: 0, camera_audio_verified: 0, camera_audio_problems: 0, camera_audio_unknown: 0,
            visual_gaps: 0, visual_state_unknown: 0};
        function problem(code, clip, track, detail) {
            problemCount++;
            if (problems.length < limit) {
                var row = {code: code, track: track};
                if (clip) { row.name = String(clip.name || ""); row.start = editflowUtils.ticksToSeconds(clip.start); }
                if (detail) { for (var key in detail) if (detail.hasOwnProperty(key)) row[key] = detail[key]; }
                problems.push(row);
            }
        }
        function methodBool(object, method) {
            try {
                if (object && typeof object[method] === "function") {
                    var value = object[method]();
                    if (value === true || value === 1) return true;
                    if (value === false || value === 0) return false;
                }
            } catch (ignore) {}
            return null;
        }
        function mediaPath(clip) {
            try { return String(clip.projectItem.getMediaPath() || ""); } catch (ignore) { return ""; }
        }
        function disabled(clip) {
            try {
                if (clip.disabled === true || clip.disabled === 1) return true;
                if (clip.disabled === false || clip.disabled === 0) return false;
            } catch (ignore) {}
            return null;
        }
        var a1 = seq.audioTracks.numTracks > 0 ? seq.audioTracks[0] : null;
        function sameItem(a, b) {
            if (a === b) return true;
            try { return !!a.nodeId && !!b.nodeId && String(a.nodeId) === String(b.nodeId); } catch (ignore) { return false; }
        }
        function cameraAudio(clip, path, trackName) {
            counts.camera_v1_clips++;
            // Matching filenames/timings alone do not prove a native link.
            if (typeof clip.getLinkedItems !== "function") { counts.camera_audio_unknown++; return; }
            try {
                var linked = clip.getLinkedItems();
                var size = linked && (typeof linked.numItems === "number" ? linked.numItems : linked.length);
                if (typeof size !== "number") { counts.camera_audio_unknown++; return; }
                var found = false, unknown = false;
                for (var li = 0; li < size; li++) {
                    var item = linked[li];
                    if (!item || item.mediaType !== "Audio") continue;
                    for (var ai = 0; a1 && ai < a1.clips.numItems; ai++) {
                        var audio = a1.clips[ai];
                        if (!sameItem(item, audio)) continue;
                        var aligned = true;
                        var fields = ["start", "end", "inPoint", "outPoint"];
                        for (var f = 0; f < fields.length; f++) {
                            var delta = Math.abs(editflowUtils.ticksToSeconds(clip[fields[f]]) - editflowUtils.ticksToSeconds(audio[fields[f]]));
                            if (!isFinite(delta)) unknown = true;
                            else if (delta > 0.05) aligned = false;
                        }
                        var muted = methodBool(a1, "isMuted"), off = disabled(audio);
                        if (aligned && normalized(mediaPath(audio)) === normalized(path) && muted === false && off === false) found = true;
                        else if (muted === null || off === null) unknown = true;
                    }
                }
                if (found) counts.camera_audio_verified++;
                else if (unknown) counts.camera_audio_unknown++;
                else { counts.camera_audio_problems++; problem("camera_v1_linked_a1_audio", clip, trackName, {reason: "No enabled, source-aligned native linked audio on unmuted A1."}); }
            } catch (ignore) { counts.camera_audio_unknown++; }
        }
        function inspect(track, index, type) {
            var trackName = (type === "video" ? "V" : "A") + (index + 1);
            var muted = methodBool(track, "isMuted");
            for (var c = 0; c < track.clips.numItems; c++) {
                var clip = track.clips[c], path = mediaPath(clip);
                counts[type === "video" ? "video_clips" : "audio_clips"]++;
                var adjustment = methodBool(clip, "isAdjustmentLayer");
                var graphic = methodBool(clip, "isMGT");
                var nonFile = adjustment === true || graphic === true;
                var offline = null, exists = null;
                if (nonFile) counts.non_file_items++;
                else if (path) {
                    counts.file_backed_clips++;
                    offline = methodBool(clip.projectItem, "isOffline");
                    if (offline === true) { counts.offline_clips++; problem("offline_media", clip, trackName, {path: path}); }
                    else if (offline === null) counts.offline_unknown++;
                    try { exists = new File(path).exists; } catch (ignore) {}
                    if (exists === false) { counts.missing_files++; problem("missing_file", clip, trackName, {path: path}); }
                    else if (exists !== true) counts.media_unknown++;
                } else {
                    // Generated graphics, titles, nests and synthetic items can have no file.
                    // An empty path is not evidence of missing media.
                    counts.media_unknown++;
                }
                if (type === "video") {
                    var off = disabled(clip);
                    if (muted === null || off === null || adjustment === null) counts.visual_state_unknown++;
                    if (muted !== true && off !== true && adjustment !== true && offline !== true && exists !== false) {
                        var start = editflowUtils.ticksToSeconds(clip.start), end = editflowUtils.ticksToSeconds(clip.end);
                        if (isFinite(start) && isFinite(end) && end > start) intervals.push([Math.max(0, start), end]);
                        else counts.visual_state_unknown++;
                    }
                    if (index === 0 && !nonFile && /\.(mp4|mov|mxf|mkv|avi|webm|m4v|mts|m2ts)$/i.test(path)) cameraAudio(clip, path, trackName);
                }
            }
        }
        for (var v = 0; v < seq.videoTracks.numTracks; v++) inspect(seq.videoTracks[v], v, "video");
        for (var a = 0; a < seq.audioTracks.numTracks; a++) inspect(seq.audioTracks[a], a, "audio");
        var duration = editflowUtils.getSequenceEnd(seq);
        if (!isFinite(duration) || duration < 0 || (duration === 0 && counts.video_clips + counts.audio_clips > 0)) {
            counts.visual_state_unknown++;
            duration = 0;
            for (var d = 0; d < intervals.length; d++) duration = Math.max(duration, intervals[d][1]);
        }
        intervals.sort(function(left, right) { return left[0] - right[0]; });
        var cursor = 0, epsilon = 0.001;
        function gap(start, end) {
            counts.visual_gaps++;
            problem("timeline_visual_gap", null, "all_video", {start: start, end: end});
        }
        for (var i = 0; i < intervals.length; i++) {
            if (intervals[i][0] > cursor + epsilon && cursor < duration) gap(cursor, Math.min(duration, intervals[i][0]));
            cursor = Math.max(cursor, intervals[i][1]);
        }
        if (duration > cursor + epsilon) gap(cursor, duration);
        function status(failed, unknown) { return failed ? "failed" : (unknown ? "unknown" : "passed"); }
        return JSON.stringify({success: true, read_only: true,
            validation_status: status(counts.missing_files + counts.offline_clips + counts.camera_audio_problems + counts.visual_gaps,
                counts.media_unknown + counts.offline_unknown + counts.camera_audio_unknown + counts.visual_state_unknown),
            project_path: app.project.path,
            sequence: {id: seq.sequenceID, name: seq.name, duration_seconds: duration}, counts: counts,
            checks: {
                media_files: {status: status(counts.missing_files + counts.offline_clips, counts.media_unknown + counts.offline_unknown)},
                camera_v1_linked_audio: {status: status(counts.camera_audio_problems, counts.camera_audio_unknown), scope: "File-backed footage on V1, linked source-aligned audio on A1."},
                temporal_visual_coverage: {status: status(counts.visual_gaps, counts.visual_state_unknown), scope: "Union of enabled, unmuted video clips across all tracks; adjustment layers excluded."},
                rendered_black_frames: {status: "unknown", reason: "Temporal occupancy cannot verify transparency, opacity, crops, effects, nested content or rendered pixels."},
                audible_audio: {status: "unknown", reason: "Native links do not verify gain, source silence or rendered sound."}
            }, problem_count: problemCount, problems: problems, problems_omitted: problemCount - problems.length});
    }

    return {
        readCurrentSequence: readCurrentSequence,
        readClip: readClip,
        getSeqDuration: getSeqDuration,
        getClipLabelName: getClipLabelName,
        isTimeRangeFree: isTimeRangeFree,
        getSelectedClips: getSelectedClips,
        verifyTimelineChange: verifyTimelineChange,
        validateSequence: validateSequence
    };
})();
