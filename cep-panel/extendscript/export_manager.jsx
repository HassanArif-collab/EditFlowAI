/*
 * export_manager.jsx - Export sequences via Adobe Media Encoder.
 */
exportManager = (function() {
    "use strict";

    function exportCurrentSequence(options) {
        options = options || {};
        function failure(message, extra) {
            var result = {success: false, queued: false, completed: false, error: message};
            if (extra) for (var key in extra) if (extra.hasOwnProperty(key)) result[key] = extra[key];
            return editflowUtils.safeStringify(result);
        }
        function normalized(value) { return String(value || "").replace(/\\/g, "/").replace(/\/+$/, "").toLowerCase(); }
        var seq = app.project.activeSequence;
        if (!seq) return failure("No active sequence");
        var expectedProject = options.expected_project_path || options.project_path;
        var expectedSequence = options.expected_sequence_id || options.sequence_id;
        if (expectedProject && normalized(app.project.path) !== normalized(expectedProject)) return failure("The open Premiere project changed.");
        if (expectedSequence && String(seq.sequenceID) !== String(expectedSequence)) return failure("The active sequence changed.");

        var outputPreset = editflowUtils.getParam(options, 'preset', 'presetPath') || "";
        var outputPath = editflowUtils.getParam(options, 'outputPath', 'path') || "";

        try {
            if (app.encoder) {
                var presetPath = outputPreset || findDefaultExportPreset();
                if (!presetPath || !/\.epr$/i.test(presetPath) || !(new File(presetPath)).exists) return failure("Choose an existing .epr export preset.");
                // Preserve the default filename, resolving it beside the saved project.
                if (!outputPath) {
                    if (!app.project.path) return failure("Save the project or supply an absolute outputPath.");
                    var exportName = String(seq.name).replace(/[<>:"|?*]/g, "_").split("/").join("_").split("\\").join("_");
                    outputPath = (new File(app.project.path)).parent.fsName + "/" + exportName + "_export.mp4";
                }
                var normalizedOutput = String(outputPath).replace(/\\/g, "/");
                var absoluteOutput = normalizedOutput.charAt(0) === "/" || /^[a-z]:\//i.test(normalizedOutput);
                if (!absoluteOutput || !/\.[a-z0-9]+$/i.test(outputPath)) return failure("outputPath must be an absolute path with a file extension.");
                var outputFile = new File(outputPath);
                if (!outputFile.parent || !outputFile.parent.exists || (new Folder(outputPath)).exists) return failure("The output directory must exist and outputPath must name a file.");
                app.encoder.launchEncoder();
                var jobId = app.encoder.encodeSequence(
                    seq,
                    outputPath,
                    presetPath,
                    0, // WorkAreaType
                    true // Remove on completion
                );
                // AME documents an opaque String job ID, or 0 on failure.
                // Preserve its exact value; do not impose an undocumented ID format.
                var id = (typeof jobId === "number" || typeof jobId === "string") ? String(jobId) : "";
                var trimmedId = id.replace(/^\s+|\s+$/g, "");
                var numericId = Number(trimmedId);
                var failureId = !trimmedId || /^(error|exception|false|true|undefined|null)(\b|[:_\s])/i.test(trimmedId) ||
                    /^0+(?:-0+)*$/.test(trimmedId) || (isFinite(numericId) && numericId <= 0) ||
                    (typeof jobId === "number" && !isFinite(jobId));
                if (failureId) {
                    return failure("Adobe Media Encoder did not return a valid nonzero job ID.", {encoder_result: String(jobId).substring(0, 200)});
                }
                var batchResult;
                try {
                    batchResult = app.encoder.startBatch();
                } catch (batchError) {
                    return failure("The job was queued but startBatch failed. Inspect AME before retrying.",
                        {queued: true, job_id: id, output_path: outputPath, preset_path: presetPath, batch_start_requested: true});
                }
                // startBatch return conventions vary by host. Report the result without
                // inferring completion or automatically queuing a second export.
                return editflowUtils.safeStringify({success: true, queued: true, completed: false,
                    job_id: id, output_path: outputPath, preset_path: presetPath,
                    sequence_id: seq.sequenceID, project_path: app.project.path,
                    batch_start_requested: true, batch_start_result: batchResult === undefined ? null : batchResult,
                    completion_status: "unknown", message: "Queued in AME. Verify encoder completion and the output file before reporting a completed export."});
            }
            return failure("Encoder not available");
        } catch (e) {
            return failure(e.toString());
        }
    }

    function findDefaultExportPreset() {
        // Try to find a suitable H.264 preset
        try {
            var appData = Folder.myDocuments.fsName;
            var presetDir = new Folder(appData + "/Adobe/Premiere Pro/Profile");
            if (presetDir.exists) {
                var files = presetDir.getFiles("*.epr");
                if (files.length > 0) return files[0].fsName;
            }
        } catch (e) {}
        return "";
    }

    return {
        exportCurrentSequence: exportCurrentSequence
    };
})();
