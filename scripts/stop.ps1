<#
.SYNOPSIS
    Stops the Rika API, Celery workers and Docker infrastructure.

.DESCRIPTION
    Only targets the API listening on port 8000 and python processes whose
    command line runs celery, so nothing else on the machine is touched.

.PARAMETER KeepInfrastructure
    Leave PostgreSQL and Redis running.
#>
[CmdletBinding()]
param(
    [switch]$KeepInfrastructure
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# Get-NetTCPConnection returns nothing for this listener on some Windows setups,
# so fall back to matching the uvicorn command line. The process that actually
# serves is uvicorn's reload child, whose command line is only
# "-c from multiprocessing.spawn import spawn_main", so the matching parents'
# children have to go too or the port stays held.
$api = @()
$listeners = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($listeners) {
    $api += $listeners | Select-Object -ExpandProperty OwningProcess -Unique
}
$api += Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
    Where-Object {
        $_.CommandLine -and
        $_.CommandLine -match 'uvicorn' -and
        $_.CommandLine -match 'app\.main:app'
    } |
    Select-Object -ExpandProperty ProcessId

$processes = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
$tree = @($api | Where-Object { $_ })
$grew = $true
while ($grew) {
    $grew = $false
    foreach ($process in $processes) {
        if ($tree -contains $process.ParentProcessId -and $tree -notcontains $process.ProcessId) {
            $tree += $process.ProcessId
            $grew = $true
        }
    }
}
$tree = $tree | Where-Object { $_ -and $_ -ne $PID }
if ($tree) {
    foreach ($id in $tree) {
        Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
    }
    Write-Host "Stopped API process $($tree -join ', ')"
    Start-Sleep -Seconds 2
}
else {
    Write-Host "No Rika API process was running."
}

Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*celery*" } |
    ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped Celery worker $($_.ProcessId)"
    }

# start-rika.bat keeps its window open with /k so a startup error stays
# readable. That window and its children outlive the API they started, so close
# the whole tree here; a leftover window is what keeps port 8000 held.
Get-CimInstance Win32_Process -Filter "Name = 'cmd.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -match 'start-rika\.bat' } |
    ForEach-Object {
        & taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null
        Write-Host "Closed launcher window $($_.ProcessId)"
    }

if (-not $KeepInfrastructure) {
    if (Get-Command docker -ErrorAction SilentlyContinue) {
        & docker compose stop
        Write-Host "Infrastructure stopped (data volumes preserved)."
    }
    else {
        $stopped = $false
        if (Test-Path (Join-Path $root ".tools\llama\llama-server.exe")) {
            & (Join-Path $PSScriptRoot "llama-local.ps1") -Action stop
            $stopped = $true
        }
        if (Test-Path (Join-Path $root ".tools\redis\redis-server.exe")) {
            & (Join-Path $PSScriptRoot "redis-local.ps1") -Action stop
            $stopped = $true
        }
        if (Test-Path (Join-Path $root ".tools\pgdata\PG_VERSION")) {
            & (Join-Path $PSScriptRoot "postgres-local.ps1") -Action stop
            $stopped = $true
        }
        if ($stopped) {
            Write-Host "Local infrastructure stopped (data preserved in .tools)."
        }
    }
}
