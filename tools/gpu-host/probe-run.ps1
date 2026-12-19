if ($env:NANOPIPE_OFFLINE -eq "1") {
    [Console]::Error.WriteLine("NANOPIPE_OFFLINE=1: GPU probe requires uv, Python and ROCm packages")
    exit 2
}
$ProgressPreference = 'SilentlyContinue'
$ErrorActionPreference = 'Continue'
$base = "$env:LOCALAPPDATA\nanopipe-h1"
$log = "$base\h1.log"
New-Item -ItemType Directory -Force -Path $base | Out-Null
function L($m) { $s = "$(Get-Date -Format o) $m"; $s; Add-Content -Path $log -Value $s }
function Gate($tag) {
  $ev = @(Get-WinEvent -FilterHashtable @{LogName='System'; Id=41,6008,4101; StartTime=(Get-Date).AddHours(-2)} -ErrorAction SilentlyContinue)
  $dumps = @(Get-ChildItem 'C:\Windows\LiveKernelReports\WATCHDOG' -ErrorAction SilentlyContinue)
  L "GATE $tag events41/6008/4101(2h)=$($ev.Count) watchdog_dumps=$($dumps.Count) newest=$(($dumps | Sort-Object LastWriteTime | Select-Object -Last 1).Name)"
  return @{ev=$ev.Count; dumps=$dumps.Count}
}
$g0 = Gate "before"
if ($g0.ev -gt 0) { L "ABORT: recent GPU/driver events before start"; exit 5 }
$uv = "$env:USERPROFILE\.local\bin\uv.exe"
$venv = "$base\venv"
$py = "$venv\Scripts\python.exe"
$r = "https://repo.radeon.com/rocm/windows/rocm-rel-7.2"
if (-not (Test-Path $py)) {
  L "creating venv (python 3.12)"
  & $uv venv --python 3.12 $venv 2>&1 | ForEach-Object { L "uv: $_" }
}
& $py -c "import torch" 2>$null
if ($LASTEXITCODE -ne 0) {
  L "installing AMD ROCm SDK + torch wheels (no-deps), then torch's pure deps"
  & $uv pip install --python $py --no-deps "$r/rocm_sdk_core-7.2.0.dev0-py3-none-win_amd64.whl" "$r/rocm_sdk_libraries_custom-7.2.0.dev0-py3-none-win_amd64.whl" "$r/torch-2.9.1%2Brocmsdk20260116-cp312-cp312-win_amd64.whl" 2>&1 | ForEach-Object { L "uv: $_" }
  & $uv pip install --python $py numpy filelock typing-extensions "sympy>=1.13.3" networkx jinja2 fsspec setuptools 2>&1 | ForEach-Object { L "uv: $_" }
  & $py -c "import rocm_sdk" 2>$null
  if ($LASTEXITCODE -ne 0) {
    & $py -m ensurepip 2>&1 | Out-Null
    & $py -m pip install --no-deps "$r/rocm-7.2.0.dev0.tar.gz" 2>&1 | ForEach-Object { L "pip: $_" }
  }
}
L "import check"
& $py -c "import torch; print('TORCH', torch.__version__, 'GPU', torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else '')" 2>&1 | ForEach-Object { L "py: $_" }
$g1 = Gate "after-install"
if ($g1.ev -gt 0 -or $g1.dumps -gt $g0.dumps) { L "ABORT: GPU event after import"; exit 6 }
L "probe start"
$env:H1_STEPS = "200"; $env:H1_SEQ = "512"; $env:H1_BATCH = "8"; $env:H1_DEPTH = "4"; $env:H1_DIM = "256"
& $py "$base\h1_probe.py" 2>&1 | ForEach-Object { L "probe: $_" }
$rc = $LASTEXITCODE
L "probe exit=$rc"
$g2 = Gate "after-probe"
if ($g2.ev -gt 0 -or $g2.dumps -gt $g0.dumps) { L "GPU EVENT DURING PROBE: stop, do not retry"; exit 7 }
L "done"
exit $rc
