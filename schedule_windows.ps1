# Jalankan dari PowerShell. Tanpa -Test, buat tugas harian nonaktif.
param(
    [ValidatePattern('^([01]\d|2[0-3]):[0-5]\d$')]
    [string]$At = '01:00',
    [switch]$Test
)
$ErrorActionPreference = 'Stop'
$batch = Join-Path $PSScriptRoot 'run_etl.bat'
if (-not (Test-Path -LiteralPath $batch -PathType Leaf)) { throw 'run_etl.bat tidak ditemukan' }
$name = 'ETL Outstanding H-1'
$arguments = '/d /s /c ""{0}""' -f $batch
if ($Test) {
    $name = 'ETL-Test-' + [guid]::NewGuid().ToString('N')
    $arguments = '/d /s /c ""{0}" --simulate"' -f $batch
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(15)
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $log = Join-Path $PSScriptRoot ('logs\etl_{0:yyyyMMdd}.log' -f (Get-Date))
    function Get-SimulationCount {
        if (Test-Path -LiteralPath $log) {
            return @(Select-String -LiteralPath $log -SimpleMatch 'SIMULASI H-1=').Count
        }
        return 0
    }
    $before = Get-SimulationCount
} else {
    $trigger = New-ScheduledTaskTrigger -Daily -At ([datetime]::ParseExact($At,'HH:mm',$null))
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -Disable
}
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\cmd.exe" -Argument $arguments -WorkingDirectory $PSScriptRoot
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings | Out-Null
if (-not $Test) {
    Get-ScheduledTask -TaskName $name | Select-Object TaskName, State
    return
}
try {
    $deadline = (Get-Date).AddSeconds(60)
    while ((Get-SimulationCount) -eq $before -and (Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 400
    }
    $task = Get-ScheduledTask -TaskName $name
    if ($task.State -ne 'Running' -or $task.Settings.MultipleInstances -ne 'IgnoreNew') {
        throw 'Pemicu simulasi atau pengaturan IgnoreNew gagal. Periksa Task Scheduler.'
    }
    Start-ScheduledTask -TaskName $name
    Start-Sleep -Seconds 8
    $result = Get-ScheduledTaskInfo -TaskName $name
    if ($result.LastTaskResult -ne 0 -or (Get-SimulationCount) -ne ($before + 1)) {
        throw "Simulasi gagal. LastTaskResult=$($result.LastTaskResult)"
    }
    Write-Output 'PASS pemicu otomatis, IgnoreNew, satu simulasi, LastTaskResult=0'
} finally {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
}
