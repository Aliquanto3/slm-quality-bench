param([string[]]$GpuModels, [string[]]$CpuModels, [int]$Rounds = 5)
# Essai des modèles de décision. Passe GPU sur l'Ollama du poste (11434, laissé tel quel) ;
# passe processeur seul sur un second serveur Ollama lancé ici (11435, carte masquée par
# CUDA_VISIBLE_DEVICES=-1) puis arrêté. Journal sous data/quality_bench/decision-20261215.
$ErrorActionPreference = "Continue"
$root = (Resolve-Path "$PSScriptRoot\..\..\..").Path
$d = "$root\data\quality_bench\decision-20261215"
$py = "$root\.venv\Scripts\python.exe"
$s = "$PSScriptRoot\essai_decision.py"
$log = "$d\essai-tour.log"
New-Item -ItemType Directory -Force $d | Out-Null
function Write-Log($m) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $m" | Add-Content $log }
function Invoke-Model($m, $label, $base) {
    $safe = ($m -replace '[:/]', '_')
    Write-Log "début $m ($label)"
    & $py -I $s --model $m --label $label --rounds $Rounds --base $base --out "$d\$label-$safe.json" *>> "$d\$label-$safe.log"
    try { Invoke-RestMethod -Method Post "$base/api/generate" -Body (@{model = $m; keep_alive = 0} | ConvertTo-Json) | Out-Null } catch {}
    Start-Sleep 5
    Write-Log "fin $m ($label)"
}
$GpuModels = @($GpuModels -split ",") | Where-Object { $_ }; $CpuModels = @($CpuModels -split ",") | Where-Object { $_ }
Write-Log "essai lancé"
foreach ($m in $GpuModels) { Invoke-Model $m "gpu" "http://127.0.0.1:11434" }
if ($CpuModels) {
    $busy = $true; try { Invoke-RestMethod http://127.0.0.1:11435/api/version | Out-Null } catch { $busy = $false }
    if ($busy) { Write-Log "port 11435 déjà pris : passe processeur annulée"; Write-Log "essai fini"; exit 1 }
    $env:CUDA_VISIBLE_DEVICES = "-1"; $env:OLLAMA_VULKAN = "false"; $env:GGML_VK_VISIBLE_DEVICES = "-1"; $env:OLLAMA_HOST = "127.0.0.1:11435"
    $srv = Start-Process -FilePath (Get-Command ollama).Source -ArgumentList serve -WindowStyle Hidden -RedirectStandardError "$d\ollama-cpu.err" -RedirectStandardOutput "$d\ollama-cpu.out" -PassThru
    for ($i = 0; $i -lt 30; $i++) { try { Invoke-RestMethod http://127.0.0.1:11435/api/version | Out-Null; break } catch { Start-Sleep 1 } }
    Write-Log "serveur processeur seul pid $($srv.Id)"
    foreach ($m in $CpuModels) { Invoke-Model $m "cpu" "http://127.0.0.1:11435" }
    Get-CimInstance Win32_Process -Filter "ParentProcessId = $($srv.Id)" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Stop-Process -Id $srv.Id -Force
    Write-Log "serveur processeur seul arrêté"
}
Write-Log "essai fini"
