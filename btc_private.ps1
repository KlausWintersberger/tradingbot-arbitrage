# Private on-PC recorder for the pre-registered Nov 30–Dec 7 experiment.
[CmdletBinding()]
param(
    [Parameter(Position=0)]
    [ValidateSet('Start','Status','Stop')]
    [string]$Action = 'Status',
    [switch]$ConfirmedMemberOwnUse
)
$ErrorActionPreference = 'Stop'
$researchFolder = Join-Path $PSScriptRoot 'exports/btc-private'
$dbFile = Join-Path $researchFolder 'campaign.sqlite'
$stateFile = Join-Path $researchFolder 'process.json'
$stopFile = Join-Path $researchFolder 'STOP'
$pythonFile = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'

function Get-RecordedProcess {
    if (-not (Test-Path -LiteralPath $stateFile -PathType Leaf)) { return }
    $state = Get-Content -Raw -LiteralPath $stateFile | ConvertFrom-Json
    $proc = Get-Process -Id ([int]$state.process_id) -ErrorAction SilentlyContinue
    if ($proc -and $proc.StartTime.ToFileTimeUtc().ToString() -eq [string]$state.start_filetime_utc) {
        return $proc
    }
}

# The same physical checkout shares one launch lock, even for simultaneous invocations.
$hash = [Security.Cryptography.SHA256]::Create()
try {
    $encoded = [Text.Encoding]::UTF8.GetBytes($PSScriptRoot.ToUpperInvariant())
    $key = [BitConverter]::ToString($hash.ComputeHash($encoded)).Replace('-','')
} finally { $hash.Dispose() }
$launchMutex = [Threading.Mutex]::new($false, "Local\FourWeekResearchBTC_$key")
$locked = $false
try {
    try { $locked = $launchMutex.WaitOne(5000) } catch [Threading.AbandonedMutexException] { $locked = $true }
    if (-not $locked) { throw 'Another launcher is currently changing collector state.' }
    $proc = Get-RecordedProcess
    if ($Action -eq 'Status') {
        if ($proc) { Write-Output "Collector process $($proc.Id) is running." }
        else { Write-Output 'Collector is stopped.' }
        if (Test-Path -LiteralPath $dbFile -PathType Leaf) {
            & $pythonFile (Join-Path $PSScriptRoot 'btc_campaign.py') status --db $dbFile
            if ($LASTEXITCODE -ne 0) { throw 'Collector database status failed.' }
        }
        return
    }
    if ($Action -eq 'Stop') {
        if ($proc) {
            [IO.File]::WriteAllText($stopFile, [DateTime]::UtcNow.ToString('o'))
            Write-Output 'Graceful stop requested. Check Status after the current request finishes.'
        } else { Write-Output 'Collector is already stopped.' }
        return
    }
    if ($proc) { Write-Output "Already running as $($proc.Id)."; return }
    if (-not $ConfirmedMemberOwnUse) {
        throw 'Starting live capture requires existing Kalshi membership and authorized own-use API access. Use -ConfirmedMemberOwnUse only when these apply.'
    }
    $now = [DateTimeOffset]::UtcNow
    $startUtc = [DateTimeOffset]::Parse('2026-11-30T00:15:00Z')
    $endUtc = [DateTimeOffset]::Parse('2026-12-07T00:15:00Z')
    if ($now -lt $startUtc -or $now -ge $endUtc) { throw 'Outside the pre-registered campaign window.' }
    if (-not (Test-Path -LiteralPath $pythonFile -PathType Leaf)) { throw 'Create the repository .venv first with py -3 -m venv .venv.' }
    [IO.Directory]::CreateDirectory($researchFolder) | Out-Null
    if (Test-Path -LiteralPath $stopFile -PathType Leaf) { Remove-Item -LiteralPath $stopFile }
    $session = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ')
    $argsList = @('-u','btc_campaign.py','collect','--db','exports/btc-private/campaign.sqlite',
        '--max-mib','512','--minutes','10080','--stop-file','exports/btc-private/STOP','--confirmed-member-own-use')
    $proc = Start-Process -FilePath $pythonFile -ArgumentList $argsList -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $researchFolder "$session.out.log") -RedirectStandardError (Join-Path $researchFolder "$session.err.log")
    if ($proc.HasExited) { throw "Collector exited at launch. Read $researchFolder/$session.err.log." }
    $state = [ordered]@{ process_id = $proc.Id; start_filetime_utc = $proc.StartTime.ToFileTimeUtc().ToString(); log_prefix = $session }
    [IO.File]::WriteAllText($stateFile, ($state | ConvertTo-Json))
    Write-Output "Started process $($proc.Id). Status and Stop use this same script. Database: $dbFile"
} finally {
    if ($locked) { $launchMutex.ReleaseMutex() }
    $launchMutex.Dispose()
}
