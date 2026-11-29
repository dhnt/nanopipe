$ProgressPreference = 'SilentlyContinue'
$ErrorActionPreference = 'Continue'
$base = "$env:LOCALAPPDATA\nanopipe-s13"
$repo = "$base\nanopipe"
$log = "$base\run.log"
$home_ = "$base\home"
New-Item -ItemType Directory -Force -Path $home_, "$base\logs" | Out-Null
function L($m) { $s = "$(Get-Date -Format o) $m"; $s; Add-Content -Path $log -Value $s }
function Gate($tag) {
  $ev = @(Get-WinEvent -FilterHashtable @{LogName='System'; Id=41,6008,4101; StartTime=(Get-Date).AddHours(-3)} -ErrorAction SilentlyContinue)
  $dumps = @(Get-ChildItem 'C:\Windows\LiveKernelReports\WATCHDOG' -ErrorAction SilentlyContinue)
  L "GATE $tag events=$($ev.Count) dumps=$($dumps.Count)"
  return @{ev=$ev.Count; dumps=$dumps.Count}
}
$g0 = Gate "start"
if ($g0.ev -gt 0) { L "ABORT: GPU/driver events in the last 3h"; exit 5 }
$py = "$repo\.venv\Scripts\python.exe"
$alias = "qwen2.5-coder-1.5b-instruct"

# --- teacher on the CPU ---
$srv = Start-Process -PassThru -WindowStyle Hidden -FilePath "$base\llama\llama-server.exe" `
  -ArgumentList "-m `"$base\models\qwen2.5-coder-1.5b-instruct-q4_k_m.gguf`" --host 127.0.0.1 --port 8080 --alias $alias -t 8 -c 8192 -ngl 0" `
  -RedirectStandardOutput "$base\logs\llama.out" -RedirectStandardError "$base\logs\llama.err"
$ok = $false
for ($i = 0; $i -lt 60; $i++) { Start-Sleep 2; try { if ((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 3).StatusCode -eq 200) { $ok = $true; break } } catch {} }
L "teacher pid=$($srv.Id) healthy=$ok"

# --- sandbox: the gate machine only ---
$env:CONTAINER_CONNECTION = "gate-root"   # rootful on the separate gate machine: cgroup limits (memory, pids) work there
& bashy oci machine start gate 2>&1 | Select-Object -Last 3 | ForEach-Object { L "machine: $_" }
# Proof of target: a marker volume created through CONTAINER_CONNECTION must exist there and be
# absent from both connections of the default machine (which runs the live service).
& bashy oci volume create nanopipe-target-proof 2>&1 | Out-Null
& bashy oci volume exists nanopipe-target-proof; $here = $LASTEXITCODE
& bashy oci --connection podman-machine-default-root volume exists nanopipe-target-proof; $d1 = $LASTEXITCODE
& bashy oci --connection podman-machine-default volume exists nanopipe-target-proof; $d2 = $LASTEXITCODE
& bashy oci volume rm nanopipe-target-proof 2>&1 | Out-Null
L "oci target proof: here=$here default-root=$d1 default=$d2 (want 0,1,1)"
$sandbox = "oci"
if ($here -ne 0 -or $d1 -eq 0 -or $d2 -eq 0) { L "WARNING: cannot prove oci targets the gate machine; sandboxed stages disabled"; $sandbox = "none" }
else {
  & bashy oci build -t localhost/nanopipe-sandbox:latest -f "$base\sandbox\Containerfile" "$base\sandbox" 2>&1 | Select-Object -Last 4 | ForEach-Object { L "build: $_" }
  & bashy oci run --rm --network none localhost/nanopipe-sandbox:latest bashy --version 2>&1 | Select-Object -Last 1 | ForEach-Object { L "image: $_" }
}

# --- run environment ---
$env:NANOPIPE_HOME = $home_
$env:PROFILE = "smoke"
$env:BASHPP_PYTHON = $py
$env:VIRTUAL_ENV = "$repo\.venv"
$env:TRAJ_TEACHER = $alias
$env:TRAJ_TEACHER_SERVED_MODEL = $alias
$env:TRAJ_TEACHER_URL = "http://127.0.0.1:8080/v1"
$env:TRAJ_DOMAINS = "bash,bashsharp"          # todo/sprint off (bashy issue 47152899)
$env:TRAJ_SANDBOX = $sandbox
$env:AGENT_RL_SANDBOX = $sandbox
$env:AGENT_RL_IMAGE = "localhost/nanopipe-sandbox:latest"
$dig = (& bashy oci image inspect --format '{{.Digest}}' localhost/nanopipe-sandbox:latest 2>&1 | Select-Object -Last 1)
$env:RLVR_SANDBOX_IMAGE = "localhost/nanopipe-sandbox@$dig"   # RLVR requires a digest-pinned image
L "rlvr image: $env:RLVR_SANDBOX_IMAGE"
$env:RLVR_CONTAINER_CMD = "bashy oci"          # no podman.exe on this host
$env:AGENT_RL_MAX_LEVEL = "2"                 # level 3 = todo/sprint store tasks (off)
$env:RM_JUDGE_BACKEND = "local"
$env:RM_JUDGE_URL = "http://127.0.0.1:8080"
$env:RM_JUDGE_MODEL = $alias

$stages = @("data","tokenizer","pretrain","midtrain","longctx","trajectories","sft","rm","dpo","rlvr","agent-rl","distill","release")
$budget = [TimeSpan]::FromMinutes(60)
$t0 = Get-Date
$result = @()
$skip = @(); if ($env:S13_SKIP) { $skip = $env:S13_SKIP -split ',' }
foreach ($s in $stages) {
  if ($skip -contains $s) { L "SKIP ${s} (already done in this home; S13_SKIP)"; $result += "$s skipped"; continue }
  if (((Get-Date) - $t0) -gt $budget) { L "STOP: 60-minute budget used before ${s}"; break }
  $st = Get-Date
  $p = Start-Process -PassThru -NoNewWindow -WorkingDirectory $repo -FilePath "bashy" `
       -ArgumentList "nanopipe run $s --profile smoke" `
       -RedirectStandardOutput "$base\logs\$s.out" -RedirectStandardError "$base\logs\$s.err"
  $null = $p.Handle   # PowerShell needs the handle cached to report ExitCode later
  if (-not $p.WaitForExit(15 * 60 * 1000)) { Stop-Process -Id $p.Id -Force; L "STOP: ${s} exceeded 15 min"; $result += "$s TIMEOUT"; break }
  $p.WaitForExit(); $rc = $p.ExitCode
  $dt = [math]::Round(((Get-Date) - $st).TotalSeconds, 1)
  L "STAGE ${s} exit=${rc} wall=${dt}s"
  $result += "$s exit=$rc wall=${dt}s"
  $g = Gate "after-$s"
  if ($g.ev -gt $g0.ev -or $g.dumps -gt $g0.dumps) { L "GPU EVENT after ${s}: stop, no retry"; break }
  if ($rc -ne 0) { L "stage ${s} failed; see logs\${s}.err"; break }
}
L "SUMMARY $($result -join '; ') total=$([math]::Round(((Get-Date) - $t0).TotalMinutes,1))min"

# --- teardown ---
Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue
& bashy oci machine stop gate 2>&1 | Select-Object -Last 1 | ForEach-Object { L "machine: $_" }
Remove-Item Env:CONTAINER_CONNECTION
L "done"
