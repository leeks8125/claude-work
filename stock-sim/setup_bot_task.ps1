# 자동매매 봇을 윈도우 작업 스케줄러에 등록 (30분마다 bot.py --once 실행)
# 사용: powershell -ExecutionPolicy Bypass -File setup_bot_task.ps1          등록
#       powershell -ExecutionPolicy Bypass -File setup_bot_task.ps1 -Remove  해제
param([switch]$Remove)
$name = "StockSimBot"
if ($Remove) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    "자동매매 예약 해제 완료"
    return
}
$py = (Get-Command python).Source
$pyw = Join-Path (Split-Path $py) "pythonw.exe"
if (-not (Test-Path $pyw)) { $pyw = $py }
$bot = Join-Path $PSScriptRoot "bot.py"
$action = New-ScheduledTaskAction -Execute $pyw -Argument "`"$bot`" --once" -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 30)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings `
    -Description "미국주식 모의투자 자동매매 봇 (claude-work/stock-sim)" -Force | Out-Null
"자동매매 예약 등록 완료: 30분마다 $pyw $bot --once"
