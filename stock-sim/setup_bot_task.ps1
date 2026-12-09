# 자동매매 봇을 윈도우 작업 스케줄러에 등록
#  - 국장: 평일 09:00부터 2시간 동안 1분마다
#  - 미장: 평일 22:30부터 3시간 동안 1분마다 (서머타임 22:30 / 평소 23:30 개장을 모두 덮음)
#  - 실제로 매매할지는 bot.py가 거래소 현지 시각으로 '장 시작 후 2시간'인지 다시 확인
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

function New-WindowTrigger($at, $hours) {
    $t = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At $at
    $rep = New-ScheduledTaskTrigger -Once -At $at -RepetitionInterval (New-TimeSpan -Minutes 1) `
        -RepetitionDuration (New-TimeSpan -Hours $hours)
    $t.Repetition = $rep.Repetition
    return $t
}
$triggers = @((New-WindowTrigger "09:00" 2), (New-WindowTrigger "22:30" 3))
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 2) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $name -Action $action -Trigger $triggers -Settings $settings `
    -Description "주식 모의투자 자동매매 봇 (claude-work/stock-sim) - 장 시작 후 2시간 동안 1분마다" -Force | Out-Null
"자동매매 예약 등록 완료: 국장 평일 09:00-11:00, 미장 평일 22:30-01:30 (1분마다) → $pyw $bot --once"
