# SPDX-License-Identifier: MIT
# Check and (with consent) install the external dependencies of busca-exata on Windows.
[CmdletBinding()]
param(
    [switch]$Check,
    [switch]$Install,
    [switch]$Yes,
    [switch]$Help
)

$ErrorActionPreference = "Stop"
$AnyfetchMin = [version]"0.8"
$InstallUrl = "https://aliasmode.github.io/anyfetch/install.ps1"

function Show-Usage {
    @"
Uso: scripts/setup-deps.ps1 [-Check | -Install] [-Yes]

  -Check    Verifica Python 3.8+, anyfetch >= 0.8 e Lightpanda >= 1.0 (padrão).
  -Install  Mostra o que será feito, pede confirmação e instala o anyfetch
            pelo instalador oficial. Requer -Yes para rodar sem prompt.
  -Yes      Não pergunta (use só depois de o usuário autorizar).
  -Help     Mostra esta ajuda.
"@
}

if ($Help) {
    Show-Usage
    exit 0
}

if ($Check -and $Install) {
    Write-Host "Use -Check ou -Install, não os dois." -ForegroundColor Red
    exit 64
}

$script:PythonExe = $null
$script:PythonArgs = @()

function Find-Python {
    foreach ($name in @("python3", "python")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd) {
            & $cmd.Source -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) {
                $script:PythonExe = $cmd.Source
                $script:PythonArgs = @()
                return $true
            }
        }
    }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        & $py.Source -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) {
            $script:PythonExe = $py.Source
            $script:PythonArgs = @("-3")
            return $true
        }
    }
    return $false
}

function Invoke-Python {
    param([string[]]$Arguments)
    & $script:PythonExe @script:PythonArgs @Arguments
}

function Check-Python {
    if (-not (Find-Python)) {
        Write-Host "ERRO: Python 3.8+ não encontrado. Instale Python 3.8 ou superior." -ForegroundColor Red
        return $false
    }
    $version = (Invoke-Python @("-c", "import platform; print(platform.python_version())")).Trim()
    Write-Host "OK: Python $version"
    return $true
}

function Find-Anyfetch {
    $cmd = Get-Command anyfetch -ErrorAction SilentlyContinue
    if ($cmd) {
        return $cmd.Source
    }
    foreach ($path in @(
            (Join-Path $HOME ".local\bin\anyfetch.exe"),
            (Join-Path $HOME ".local\bin\anyfetch")
        )) {
        if (Test-Path $path) {
            return $path
        }
    }
    return $null
}

function Get-AnyfetchVersion {
    param([string]$Binary)
    $line = & $Binary --version 2>$null | Select-Object -First 1
    if (-not $line) {
        return $null
    }
    $token = ($line -replace '^anyfetch\s+', '').Trim().Split(" ")[0]
    try {
        return [version]$token
    } catch {
        return $null
    }
}

function Check-Anyfetch {
    $binary = Find-Anyfetch
    if (-not $binary) {
        Write-Host "FALTA: anyfetch não está no PATH nem em $HOME\.local\bin."
        return $false
    }
    $version = Get-AnyfetchVersion $binary
    if (-not $version) {
        Write-Host "ERRO: não consegui ler a versão de $binary." -ForegroundColor Red
        return $false
    }
    if ($version -lt $AnyfetchMin) {
        Write-Host "ERRO: anyfetch $version encontrado; é preciso >= $AnyfetchMin." -ForegroundColor Red
        return $false
    }
    Write-Host "OK: anyfetch $version ($binary)"
    return $true
}

function Check-Lightpanda {
    $cmd = Get-Command lightpanda -ErrorAction SilentlyContinue
    if (-not $cmd) {
        Write-Host "AVISO: Lightpanda ausente; a cobertura completa depende dele ou de um navegador com DevTools."
        Write-Host "  Windows: use WSL (https://github.com/lightpanda-io/browser) ou Brave/Playwright."
        return $false
    }
    $line = & $cmd.Source version 2>$null | Select-Object -First 1
    $version = ($line -split '\s+')[0]
    if (-not $version) {
        Write-Host "AVISO: não consegui ler a versão do Lightpanda." -ForegroundColor Yellow
        return $false
    }
    Write-Host "OK: Lightpanda $version ($($cmd.Source))"
    return $true
}

function Install-Anyfetch {
    Write-Host "Anyfetch é uma dependência externa (Apache-2.0), de github.com/aliasmode/anyfetch."
    Write-Host "Ela não faz parte deste repositório. O instalador oficial vai baixar o binário"
    Write-Host "para $HOME\.local\bin e também conectá-lo aos harnesses detectados (anyfetch setup)."
    Write-Host ""
    Write-Host "Comando que será executado:"
    Write-Host "  irm $InstallUrl | iex"
    Write-Host ""
    if (-not $Yes) {
        $answer = Read-Host "Continuar? [y/N]"
        if ($answer -notmatch '^(y|yes|s|sim)$') {
            Write-Host "Instalação cancelada."
            return $false
        }
    }
    try {
        Invoke-Expression (Invoke-RestMethod -Uri $InstallUrl)
    } catch {
        Write-Host "ERRO: o instalador falhou. Baixe manualmente em https://github.com/aliasmode/anyfetch/releases" -ForegroundColor Red
        return $false
    }
    $env:Path = "$HOME\.local\bin;$env:Path"
    Write-Host "Reinicie o terminal para o PATH valer nas próximas sessões."
    return (Check-Anyfetch)
}

Write-Host "== busca-exata: dependências =="
$pythonOk = Check-Python
$anyfetchOk = Check-Anyfetch
$lightpandaOk = Check-Lightpanda

if (-not $pythonOk) {
    exit 1
}

if ($anyfetchOk) {
    if (-not $lightpandaOk) {
        Write-Host "AVISO: sem Lightpanda, a skill roda em cobertura parcial."
    }
    exit 0
}

if ($Install) {
    if (Install-Anyfetch) {
        if (-not $lightpandaOk) {
            Write-Host "AVISO: Lightpanda ainda falta; a cobertura completa depende dele ou de um navegador com DevTools."
        }
        Write-Host "Dependências básicas prontas."
        exit 0
    }
    exit 1
}

Write-Host ""
Write-Host "Instale as dependências com:"
Write-Host "  scripts/setup-deps.ps1 -Install"
Write-Host "ou manualmente:"
Write-Host "  irm $InstallUrl | iex"
Write-Host "  Lightpanda no Windows: use WSL ou um navegador com DevTools."
exit 1
