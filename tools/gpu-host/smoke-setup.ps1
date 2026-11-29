$ProgressPreference = 'SilentlyContinue'
$ErrorActionPreference = 'Continue'
$base = "$env:LOCALAPPDATA\nanopipe-s13"
$repo = "$base\nanopipe"
$log = "$base\setup.log"
New-Item -ItemType Directory -Force -Path $base, "$base\llama", "$base\models", "$base\sandbox" | Out-Null
function L($m) { $s = "$(Get-Date -Format o) $m"; $s; Add-Content -Path $log -Value $s }
$uv = "$env:USERPROFILE\.local\bin\uv.exe"
$r = "https://repo.radeon.com/rocm/windows/rocm-rel-7.2"

L "== repo"
if (Test-Path "$repo\.git") { Push-Location $repo; & bashy git pull 2>&1 | ForEach-Object { L "git: $_" }; Pop-Location }
else { & bashy git clone https://github.com/dhnt/nanopipe $repo 2>&1 | ForEach-Object { L "git: $_" } }
Push-Location $repo
& bashy git log --oneline -1 2>&1 | ForEach-Object { L "head: $_" }

L "== venv"
$py = "$repo\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { & $uv venv --python 3.12 .venv 2>&1 | ForEach-Object { L "uv: $_" } }
& $uv pip install --python $py filelock kernels numpy psutil pyarrow requests rustbpe tiktoken wandb pytest typing-extensions "sympy>=1.13.3" networkx jinja2 fsspec setuptools 2>&1 | Select-Object -Last 3 | ForEach-Object { L "uv: $_" }
& $uv pip install --python $py --no-deps --reinstall "$r/rocm_sdk_core-7.2.0.dev0-py3-none-win_amd64.whl" "$r/rocm_sdk_libraries_custom-7.2.0.dev0-py3-none-win_amd64.whl" "$r/torch-2.9.1%2Brocmsdk20260116-cp312-cp312-win_amd64.whl" 2>&1 | Select-Object -Last 3 | ForEach-Object { L "uv: $_" }
& $py -c "import rocm_sdk" 2>$null
if ($LASTEXITCODE -ne 0) { & $py -m ensurepip 2>&1 | Out-Null; & $py -m pip install -q --no-deps "$r/rocm-7.2.0.dev0.tar.gz" 2>&1 | Select-Object -Last 2 | ForEach-Object { L "pip: $_" } }
& $uv pip install --python $py --no-deps -e . 2>&1 | Select-Object -Last 2 | ForEach-Object { L "uv: $_" }
& $py -c "import torch, nanopipe; print('TORCH', torch.__version__, torch.cuda.is_available())" 2>&1 | ForEach-Object { L "py: $_" }

L "== nanochat source"
& bashy nanopipe source 2>&1 | Select-Object -Last 3 | ForEach-Object { L "src: $_" }

L "== teacher (llama.cpp CPU build + Qwen2.5-Coder-1.5B-Instruct Q4_K_M)"
$zip = "$base\llama\llama-win-cpu-x64.zip"
if (-not (Test-Path "$base\llama\llama-server.exe")) {
  Invoke-WebRequest -Uri "https://github.com/ggml-org/llama.cpp/releases/download/b12843/llama-b12843-bin-win-cpu-x64.zip" -OutFile $zip
  Expand-Archive -Path $zip -DestinationPath "$base\llama" -Force
}
L "llama-server: $(Test-Path "$base\llama\llama-server.exe")"
$gguf = "$base\models\qwen2.5-coder-1.5b-instruct-q4_k_m.gguf"
if (-not (Test-Path $gguf)) {
  Invoke-WebRequest -Uri "https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/resolve/main/qwen2.5-coder-1.5b-instruct-q4_k_m.gguf" -OutFile $gguf
}
L "gguf bytes: $((Get-Item $gguf).Length)"

L "== sandbox bashy binary (static scratch build for the image)"
$sb = "$base\sandbox\bashy"
if (-not (Test-Path $sb)) {
  Invoke-WebRequest -Uri "https://github.com/qiangli/bashy/releases/download/v1.0.0-rc.41/bashy-scratch-linux-amd64" -OutFile $sb
}
Copy-Item "$repo\data\trajectories\Containerfile" "$base\sandbox\Containerfile" -Force
L "sandbox bashy bytes: $((Get-Item $sb).Length)"
L "free C: $([math]::Round((Get-PSDrive C).Free/1GB,1)) GB"
Pop-Location
L "setup done"
