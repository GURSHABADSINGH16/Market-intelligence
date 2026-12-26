param(
    [Parameter(Mandatory=$true)][string]$ProjectDirectory,
    [string]$PythonExe = "py",
    [string]$MarketDatabasePath = "C:\MarketIntelligenceData\market_intelligence.db",
    [string]$TaskName = "MarketIntelligenceWeatherSync"
)
$ErrorActionPreference = "Stop"
$ProjectDirectory = (Resolve-Path $ProjectDirectory).Path
$MarketDatabasePath = [System.IO.Path]::GetFullPath($MarketDatabasePath)
$Command = "Set-Location -LiteralPath '$ProjectDirectory'; & '$PythonExe' -3 -m market_engine.cli --db '$MarketDatabasePath' sync-weather"
$Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -Command `"$Command`"" -WorkingDirectory $ProjectDirectory
$Trigger = New-ScheduledTaskTrigger -Daily -At 6:30AM
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description "Refresh Market Intelligence NASA POWER weather observations in the separate Market Intelligence database" -Force | Out-Null
Write-Host "Scheduled task '$TaskName' created for 6:30 AM daily."
Write-Host "Market database: $MarketDatabasePath"
Write-Host "This task only syncs registered weather points; it does not touch any shop database."
