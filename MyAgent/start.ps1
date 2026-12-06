$ErrorActionPreference = 'Stop'
$previousPackages = $env:PYTHONPATH
$previousConfig = $env:MYAGENT_ENV_FILE
Push-Location $PSScriptRoot
try {
    if (Test-Path '.venv/Scripts/python.exe') {
        $python = '.venv/Scripts/python.exe'
    } elseif (Test-Path '../.venv/Scripts/python.exe') {
        $python = '../.venv/Scripts/python.exe'
        if (Test-Path '.venv-packages') {
            $env:PYTHONPATH = (@((Resolve-Path '.venv-packages').Path, $previousPackages) -ne '') -join ';'
        }
    } else {
        $python = 'python'
    }
    if (!$previousConfig -and !(Test-Path '.env') -and (Test-Path '../Agent_Theatre/.env')) {
        $env:MYAGENT_ENV_FILE = (Resolve-Path '../Agent_Theatre/.env').Path
    }
    & $python -m streamlit run app.py --server.address localhost --server.headless true
    $result = $LASTEXITCODE
} finally {
    Pop-Location
    $env:PYTHONPATH = $previousPackages
    $env:MYAGENT_ENV_FILE = $previousConfig
}
exit $result
