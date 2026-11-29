# Stage adapters

These Bash# entry points own external sandbox processes and HTTP transport. Python
is embedded only in Bash# fences, keeping its native process-group, timeout and
Windows process behavior. Python stages use `nanopipe.adapters.call`; they never
launch an OCI client or issue an HTTP request themselves.

Invoke with `bashy --bashsharp adapters/NAME.bsh REQUEST.json RESPONSE.json`.
Both arguments are file paths. Requests and responses are UTF-8 JSON. Callers
create private temporary directories; credentials, generated programs and the
caller environment are passed in the request file, never on the command line.
The Python bridge removes both files on success or failure.

Every request has `version: 1` and `host_env` (the caller's environment). The
adapter restores that environment because Bash# fences start with a reduced
environment. A response is either `{"result": ...}` or
`{"error": {"type": "...", "message": "..."}}`. Transport success exits zero;
malformed invocation, missing files or failure to write a response exits nonzero.
Unknown versions and operations fail closed.

- `sandbox`: `operation=run` takes `argv` (array, never shell-expanded), `timeout`
  (seconds), optional `cwd`, `env` (exact child environment), `cut` (byte limit per
  stream), `text` (universal newline conversion), and `discard`. Returns `exit_code`, `stdout`, `stderr`, `timed_out`,
  `wall_s`. Exit 124 alone does not imply timeout. `trajectory_argv` and
  `agent_argv` produce the original container arguments, including all original
  isolation flags and volume mounts. `reward` owns RLVR invocation and unconditional
  container removal. OCI runs receive a unique name when none was supplied;
  timeouts kill the client and remove the container. Local runs remain explicitly
  unsafe test backends. Windows agent-RL keeps per-episode named work/home volumes.
- `teacher`: `method` GET or POST, `url`, `timeout`, optional `headers` and `body`.
  Returns decoded JSON after checking HTTP status. The teacher stage retains its
  three-attempt retry policy, licence/loopback checks and response validation.
- `judge`: `url`, `timeout`, optional `body` (POST; otherwise GET), and optional
  `status_only`. Returns decoded JSON, or a status object for release health
  probes. Judge ranking/prompt logic stays in the stage.

The timeout budget starts when the sandbox child starts, excluding adapter
startup. Trajectory commands retain the runtime timeout plus outer 30 seconds;
agent-RL retains command timeout plus 5 seconds; RLVR retains 10 seconds per
command and cleanup; eval retains its existing 10/20/60-second budgets. Container
cleanup has a separate 10-second cap. Native Windows and real OCI/GPU execution
must be checked by the conductor on the target host; portable fake-runtime and
loopback HTTP tests do not claim that evidence.
