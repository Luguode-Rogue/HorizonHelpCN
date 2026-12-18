param(
    [switch] $Install,
    [string] $ProfileName = $env:MO2_PROFILE,
    [string] $GameData = $env:FO4_DATA,
    [string] $Python = "$env:USERPROFILE\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe",
    [string] $Xmake = "$PSScriptRoot\..\..\_tps_dev\xmake\xmake\xmake.exe"
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Push-Location $PSScriptRoot
try {
    $env:HELP_PROFILE = $ProfileName
    $env:HELP_DATA = (Resolve-Path -LiteralPath $GameData).Path
    $env:HELP_PYTHON = (Resolve-Path -LiteralPath $Python).Path
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    & $Xmake -y -r HorizonHelpCN
    if ($LASTEXITCODE) { throw "xmake failed ($LASTEXITCODE)" }
    if ($Install) {
        $running = (Get-Process).ProcessName
        if ($running -contains 'Fallout4') { throw "请先退出 Fallout 4，再安装翻译补丁。" }
        $mode = if ($running -contains 'ModOrganizer') { 'update-only' } else { 'install' }
        & $Python -B patch.py $mode
        if ($LASTEXITCODE) { throw "Install failed ($LASTEXITCODE)" }
    }
} finally { Pop-Location }
