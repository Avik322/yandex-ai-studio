$ErrorActionPreference = 'Stop'
$previousPackages = $env:PYTHONPATH
$previousConfig = $env:MYAGENT_ENV_FILE
Push-Location $PSScriptRoot
try {
    if (Test-Path '.venv/Scripts/python.exe') {
        $python = '.venv/Scripts/python.exe'
    } elseif ((Test-Path '../../MyAgent/.venv-packages') -and (Test-Path '../../.venv/Scripts/python.exe')) {
        # Reuse the lab dependencies when running from the nested checkout.
        $python = '../../.venv/Scripts/python.exe'
        $env:PYTHONPATH = (@((Resolve-Path '../../MyAgent/.venv-packages').Path, $previousPackages) -ne '') -join ';'
    } elseif (Test-Path '../.venv/Scripts/python.exe') {
        $python = '../.venv/Scripts/python.exe'
        if (Test-Path '.venv-packages') {
            $env:PYTHONPATH = (@((Resolve-Path '.venv-packages').Path, $previousPackages) -ne '') -join ';'
        }
    } else {
        $python = 'python'
    }
    if (!$previousConfig -and !(Test-Path '.env')) {
        foreach ($config in '../Agent_Theatre/.env', '../../Agent_Theatre/.env') {
            if (Test-Path -LiteralPath $config) {
                $env:MYAGENT_ENV_FILE = (Resolve-Path -LiteralPath $config).Path
                break
            }
        }
    }
    & $python -m streamlit run app.py --server.address localhost --server.headless true
    $result = $LASTEXITCODE
} finally {
    Pop-Location
    $env:PYTHONPATH = $previousPackages
    $env:MYAGENT_ENV_FILE = $previousConfig
}
exit $result
