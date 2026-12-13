# PaddleOCR 云 API 批量识别包装（参数风格对齐 tools/ocr_win.ps1）
# 用法：
#   powershell -File tools/ocr/ocr_paddle.ps1 -InDir <页图目录> -OutDir <ocr目录>
#   powershell -File tools/ocr/ocr_paddle.ps1 -Pdf 卷.pdf -OutDir <ocr目录>
#   powershell -File tools/ocr/ocr_paddle.ps1 -Check
#   powershell -File tools/ocr/ocr_paddle.ps1 -CheckLive
#   powershell -File tools/ocr/ocr_paddle.ps1 -InDir <目录> -OutDir <目录> -NoCache
param(
    [string]$InDir = "",
    [string]$OutDir = "",
    [string]$Pdf = "",
    [int]$Dpi = 0,
    [switch]$Check,
    [switch]$CheckLive,
    [switch]$NoCache
)
$ErrorActionPreference = 'Stop'
$ScriptDir = $PSScriptRoot

# 优先使用本目录 .venv 里的 Python（若以后建了独立虚拟环境）
$Py = "python"
$VenvPy = Join-Path $ScriptDir ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $VenvPy) { $Py = $VenvPy }

$PyArgs = @((Join-Path $ScriptDir "ocr_paddle.py"))
if ($InDir)  { $PyArgs += @("-InDir", $InDir) }
if ($OutDir) { $PyArgs += @("-OutDir", $OutDir) }
if ($Pdf)    { $PyArgs += @("--pdf", $Pdf) }
if ($Dpi -gt 0) { $PyArgs += @("--dpi", $Dpi) }
if ($Check)     { $PyArgs += "--check" }
if ($CheckLive) { $PyArgs += "--check-live" }
if ($NoCache)   { $PyArgs += "--no-cache" }

& $Py @PyArgs
exit $LASTEXITCODE
