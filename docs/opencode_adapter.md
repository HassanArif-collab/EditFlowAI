# OpenCode adapter

The maintained entry point is `scripts/opencode_dispatch.py`. It uses the installed
authenticated `opencode-cli api` command with an argument array and UTF-8 JSON.
It does not contact a fixed HTTP port, replay requests, or fall back to another
transport. Installed skill entry points should delegate to this file.

Existing commands remain available:

```text
python scripts/opencode_dispatch.py status
python scripts/opencode_dispatch.py create-session --title TITLE --dir DIRECTORY [--model provider/model] [--provider PROVIDER] [--request-id ID]
python scripts/opencode_dispatch.py dispatch --session SESSION (--prompt TEXT | --prompt-file FILE) [--request-id ID]
python scripts/opencode_dispatch.py poll --session SESSION
python scripts/opencode_dispatch.py session-status --session SESSION
python scripts/opencode_dispatch.py wait --session SESSION [--seconds 10]
python scripts/opencode_dispatch.py doctor
```

Every command prints one compact JSON object; exit code is zero when its
`success` field is true. `status` reads live connectivity and returns a project
count. `poll` and `session-status` share the same compact session response:
`session_id`, normalized `model`, `outcome`, bounded `errors`, `progress` counts
and timestamps, and up to twenty explicit artifact paths. They never return
assistant text, reasoning, prompts, tool commands, or full message bodies.
Reported artifact paths come from explicit artifact fields, file blocks, and
write/edit tool paths; they are not claims that files were verified on disk.

`wait` performs read-only polling for at most thirty seconds in total. Each CLI
invocation has a maximum thirty-second timeout. It returns `wait_expired` when
the wait ends; `outcome` remains running/unknown unless the session reports a
terminal outcome. The model output is `{id, providerID, variant}`; creation
accepts a bare model or one matching provider prefix and rejects mismatched or
stacked prefixes before invoking the CLI.

`OpenCodeAdapter(cli=None, state_dir=None, timeout=10, runner=None)` exposes
`status()`, `create_session(title, directory='.', model=None, provider=None,
request_id=None)`, `dispatch(session_id, prompt, request_id=None)`,
`session_status(session_id, timeout=None)`, its `poll` alias, and
`wait(session_id, seconds=10, interval=1)`. Keyword-only parameters must be
passed by name. `AdapterError` carries `code`, `outcome`, and `as_dict()`.
The compatibility functions `find_cli_binary()` and
`call_api(method, path, payload=None)` remain importable; `call_api` performs
one CLI invocation and never retries. Use adapter mutation methods for durable
dispatch tracking.

Before invoking a mutation, the adapter writes and flushes a request record in
`data/opencode_requests` (override with `OPENCODE_STATE_DIR`). The record contains
a payload fingerprint, request/session IDs, model, outcome and bounded errors;
it never contains prompt text. Identical payloads reuse the record even if a
different request ID is supplied. An explicit request ID cannot be reused for a
different payload. Existing failed, unknown, corrupt or accepted records never
invoke the CLI again; the returned `status` is `existing_request` and `replayed`
is false. Keep the ledger when investigating an uncertain outcome. Timeouts,
non-JSON responses, malformed mutation responses and generic CLI failures leave
an unknown outcome; explicit authentication rejection is recorded as rejected.

`backend.services.agent_environment.doctor(refresh=False)` caches installation
facts only: resolved CLI path/version, Python runtime, normalized configured
defaults and adapter capabilities. It probes `--version`, never live project or
bridge state, and invalidates its cache when the binary or configured defaults
change. `clear_cache()` is available for tests. No subprocess runs at import.

CLI discovery checks `OPENCODE_CLI`, installed version directories (newest
first), the stable desktop resources path, then `PATH`. Defaults are controlled
by `OPENCODE_DEFAULT_PROVIDER` and `OPENCODE_DEFAULT_MODEL`; otherwise the adapter
uses `opencode/deepseek-v4.1-flash-free`.

The isolated regression suite is `tests/unit/test_opencode_dispatch.py`; it uses
fake transports and a local argument round-trip subprocess, with no generation.
