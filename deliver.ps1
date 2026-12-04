param([string]$ValidationReport = '', [string]$UpdateName = 'AutoGuard 4.81: Remove 2-trade daily cap, previous-win 50% cap & GitHub auto-update', [switch]$TrackerUnchanged, [switch]$RepairSharedSessions)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$root = $PSScriptRoot
$buildDir = Join-Path $root 'build-output'
$stage = Join-Path $buildDir 'AutoGuard-staging.exe'
$previousEAHash = (Get-FileHash -LiteralPath (Join-Path $root 'AutoGuard.ex5')).Hash
if (!$ValidationReport) { $ValidationReport = Join-Path $buildDir 'manual-validation.json' }
$validation = $null
if (Test-Path -LiteralPath $ValidationReport) {
    $validation = Get-Content -LiteralPath $ValidationReport -Raw | ConvertFrom-Json
    if (!$validation.source_hashes -or @($validation.source_hashes).Count -eq 0) { throw 'Validation must identify the verified source files' }
    foreach ($record in $validation.source_hashes) {
        $checkedPath = [IO.Path]::GetFullPath((Join-Path $root $record.path))
        if (!$checkedPath.StartsWith($root + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Validation path outside project' }
        if ((Get-FileHash -LiteralPath $checkedPath).Hash -ne $record.sha256) { throw ('Validation is stale: ' + $record.path) }
    }
    if ($validation.required_checks) { foreach ($check in $validation.required_checks) { if (!$check.passed) { throw ('Recorded validation failed: '+$check.name) } } }
    elseif (!$validation.python.passed -or !$validation.dashboard.passed -or !$validation.commission.passed) { throw 'Recorded validation did not pass' }
}
if (!$validation) { throw 'A passing validation report is required before delivery' }
$evidencePaths = @([IO.Path]::GetFullPath($ValidationReport))
foreach ($relative in $validation.evidence_files) {
    $evidencePaths += [IO.Path]::GetFullPath((Join-Path $root $relative))
}
$evidencePaths = @($evidencePaths | Select-Object -Unique)
foreach ($evidencePath in $evidencePaths) {
    if (!$evidencePath.StartsWith($buildDir + '\', [StringComparison]::OrdinalIgnoreCase) -or
        !(Test-Path -LiteralPath $evidencePath -PathType Leaf)) {
        throw ('Invalid delivery evidence path: ' + $evidencePath)
    }
}
& (Join-Path $root 'build.ps1') -Output $stage

$sha = [Security.Cryptography.SHA256]::Create()
function StreamHash($stream) { [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','') }
$assembly = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes($stage))
$stream = $assembly.GetManifestResourceStream('AutoGuard.ex5')
if (!$stream) { throw 'Embedded EA missing' }
try { $embedded = StreamHash $stream } finally { $stream.Dispose() }
$eaHash = (Get-FileHash -LiteralPath (Join-Path $root 'src\ea\AutoGuard.ex5')).Hash
if ($embedded -ne $eaHash) { throw 'Embedded EA differs from compiled source binary' }
$srStream = $assembly.GetManifestResourceStream('AutoGuardMajorSR.ex5')
if (!$srStream) { throw 'Embedded Major S/R indicator missing' }
try { $embeddedSr = StreamHash $srStream } finally { $srStream.Dispose() }
$srHash = (Get-FileHash -LiteralPath (Join-Path $root 'src\ea\AutoGuardMajorSR.ex5')).Hash
if ($embeddedSr -ne $srHash) { throw 'Embedded Major S/R indicator differs from compiled source binary' }
if (!$assembly.GetManifestResourceNames().Contains('tracker.zip')) { throw 'Embedded tracker missing' }
foreach ($name in @('sidebar-reference.html','sidebar-live.js','sidebar-effects.js','sidebar-effects.css','toolbox-geography.json','ui-refresh.js','Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll','WebView2Loader.dll')) {
    $resource = $assembly.GetManifestResourceStream($name)
    if (!$resource) { throw ('Embedded exact-sidebar dependency missing: '+$name) }
    try { $hash = StreamHash $resource } finally { $resource.Dispose() }
    $folder = if ($name -like 'sidebar-*' -or $name -in @('toolbox-geography.json','ui-refresh.js')) {'src'} else {'third_party\webview2'}
    if ($hash -ne (Get-FileHash -LiteralPath (Join-Path $root ($folder+'\'+$name))).Hash) { throw ('Embedded exact-sidebar dependency differs: '+$name) }
}
foreach ($fontName in @('Inter-Regular.ttf','Inter-SemiBold.ttf','Inter-Bold.ttf')) {
    $fontStream = $assembly.GetManifestResourceStream($fontName)
    if (!$fontStream) { throw ('Embedded font missing: '+$fontName) }
    try { $fontHash = StreamHash $fontStream } finally { $fontStream.Dispose() }
    if ($fontHash -ne (Get-FileHash -LiteralPath (Join-Path $root ('third_party\inter\'+$fontName))).Hash) { throw ('Embedded font differs: '+$fontName) }
}
# Verify every embedded tracker entry against the current source before replacing anything.
$trackerStream = $assembly.GetManifestResourceStream('tracker.zip')
$trackerZip = New-Object IO.Compression.ZipArchive($trackerStream, [IO.Compression.ZipArchiveMode]::Read)
$verifiedEntries = 0
try {
    if (!$trackerZip.GetEntry('news_hierarchy.py')) { throw 'AI hierarchy is missing' }
    if ($trackerZip.GetEntry('calendar_provider.py') -or $trackerZip.GetEntry('dashboard/tradingview-calendar.html')) { throw 'Unwanted earlier integration included' }
    foreach ($entry in $trackerZip.Entries) {
        $source = Join-Path (Join-Path $root 'src\tracker') $entry.FullName.Replace('/', '\')
        $entryStream = $entry.Open()
        try { $hash = StreamHash $entryStream } finally { $entryStream.Dispose() }
        if ($hash -ne (Get-FileHash -LiteralPath $source).Hash) { throw ('Embedded tracker differs: '+$entry.FullName) }
        $verifiedEntries++
    }
} finally { $trackerZip.Dispose(); $trackerStream.Dispose() }
# Close only the configured terminal gracefully, then stop the old launcher without its
# Quit handler, which would stop the tracker. This is covered by AGENTS.md update authorization.
$trackerBefore = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('python.exe','pythonw.exe') -and $_.CommandLine -match 'tracker.py' } | ForEach-Object { $_.ProcessId })
$settingsFile = Join-Path $env:APPDATA 'AutoGuard\settings.ini'
$terminalSetting = Get-Content -LiteralPath $settingsFile | Where-Object { $_ -like 'Mt5Path=*' } | Select-Object -First 1
if (!$terminalSetting) { throw 'Cannot identify associated MT5 terminal' }
$terminalPath = $terminalSetting.Substring(8)
$accountTerminals = @($terminalPath)
$pendingProfile = Join-Path $env:APPDATA 'AutoGuard\pending-account.ini'
if(Test-Path -LiteralPath $pendingProfile) {
    $pendingRow=Get-Content -LiteralPath $pendingProfile | Where-Object {$_ -like 'Directory=*'} | Select-Object -First 1
    if($pendingRow) {
        $pendingDir=[IO.Path]::GetFullPath($pendingRow.Substring(10))
        $pendingRoot=[IO.Path]::GetFullPath((Join-Path $env:APPDATA 'AutoGuard\terminals'))+'\'
        if($pendingDir.StartsWith($pendingRoot,[StringComparison]::OrdinalIgnoreCase)) {$accountTerminals+=Join-Path $pendingDir 'terminal64.exe'}
    }
}
$copyProfiles = Join-Path $env:APPDATA 'AutoGuard\copy-accounts.ini'
if(Test-Path -LiteralPath $copyProfiles) {
    foreach($row in Get-Content -LiteralPath $copyProfiles) {
        $equals=$row.IndexOf('='); if($equals -le 0) { continue }
        $values=$row.Substring($equals+1).Split('|')
        if($values.Count -eq 4 -and $values[2]) { $accountTerminals += $values[2] }
    }
}
foreach ($terminal in Get-Process terminal64 -ErrorAction SilentlyContinue) {
    if ($terminal.Path -notin $accountTerminals) { continue }
    if (!$terminal.CloseMainWindow()) { throw 'Associated MT5 did not accept graceful close' }
    if (!$terminal.WaitForExit(15000)) { throw 'Associated MT5 is still running; launcher replacement aborted' }
}
foreach ($launcher in Get-Process AutoGuard -ErrorAction SilentlyContinue) {
    if ($launcher.Path -eq (Join-Path $root 'AutoGuard.exe')) {
        Stop-Process -Id $launcher.Id -Force -ErrorAction Stop
        if (!$launcher.WaitForExit(10000)) { throw 'Old launcher has not released its file' }
    }
}
$separatedAccounts=@()
if($RepairSharedSessions) {
    # Explicit repair requested for this delivery: prepare only inactive shared
    # registrations. No terminal is launched and no passwords/settings are cloned.
    $multiType=$assembly.GetType('AutoGuard.MultiAccount')
    $multiType.GetMethod('Load').Invoke($null,@()) | Out-Null
    $separate=$multiType.GetMethod('EnsureIndependentSession',[Reflection.BindingFlags]'Static,NonPublic')
    foreach($account in $multiType.GetMethod('Snapshot').Invoke($null,@())) {
        $beforeTerminal=$account.Terminal
        # Operate on the actual saved registration, not Snapshot's detached row.
        $items=$multiType.GetField('Items',[Reflection.BindingFlags]'Static,NonPublic').GetValue($null)
        $registered=@($items | Where-Object {$_.Id -eq $account.Id})[0]
        $separate.Invoke($null,[object[]]@($registered.PSObject.BaseObject)) | Out-Null
        if($registered.Terminal -ne $beforeTerminal) {
            $separatedAccounts+=@{login=$registered.Login;server=$registered.Server;terminal=$registered.Terminal;requires_mt5_login=$true}
            $accountTerminals+=$registered.Terminal
        }
    }
}
# Migrate every saved account's local accepted/pending authority only after MT5
# closure, before installing the new shared-state EA. Existing source files stay intact.
$multiType=$assembly.GetType('AutoGuard.MultiAccount')
$multiType.GetMethod('Load').Invoke($null,@()) | Out-Null
$prepare=$multiType.GetMethod('PrepareStopAuthority',[Reflection.BindingFlags]'Static,NonPublic')
$mt5Type=$assembly.GetType('AutoGuard.Mt5')
foreach($account in $multiType.GetMethod('Snapshot').Invoke($null,@())) {
    $data=$mt5Type.GetMethod('DataDir').Invoke($null,@([string]$account.Terminal))
    $prepare.Invoke($null,@([string]$account.Login,[string]$account.Server,[string]$data)) | Out-Null
}
# Actual connected identity still owns protection after membership removal.
# Migrate that identity independently of the saved copy roster/tombstones.
$accountsType=$assembly.GetType('AutoGuard.Accounts')
$currentIdentity=$accountsType.GetMethod('CurrentIdentity',[Reflection.BindingFlags]'Static,NonPublic')
foreach($associatedTerminal in $accountTerminals | Select-Object -Unique) {
    $data=$mt5Type.GetMethod('DataDir').Invoke($null,@([string]$associatedTerminal))
    if(!$data){continue}
    $identity=$currentIdentity.Invoke($null,@([string]$data))
    if($identity.ContainsKey('Login') -and $identity.ContainsKey('Server') -and $identity['Login'] -match '^[0-9]{4,12}$') {
        $prepare.Invoke($null,@([string]$identity['Login'],[string]$identity['Server'],[string]$data)) | Out-Null
    }
}
# A locked launcher throws here before altering the existing delivery archive.
Copy-Item -LiteralPath $stage -Destination (Join-Path $root 'AutoGuard.exe') -Force
if ((Get-FileHash -LiteralPath $stage).Hash -ne (Get-FileHash -LiteralPath (Join-Path $root 'AutoGuard.exe')).Hash) { throw 'Launcher hash mismatch' }
Copy-Item -LiteralPath (Join-Path $root 'src\ea\AutoGuard.ex5') -Destination (Join-Path $root 'AutoGuard.ex5') -Force
# Update the actual data folder of every associated session after graceful
# closure, including the ordinary installed MT5 (which uses APPDATA).
$installedExperts=@()
$mt5Type=$assembly.GetType('AutoGuard.Mt5')
foreach($accountTerminal in $accountTerminals | Select-Object -Unique) {
    $accountDir=$mt5Type.GetMethod('DataDir').Invoke($null,@([string]$accountTerminal))
    if($accountDir) {
        $expertDir=Join-Path $accountDir 'MQL5\Experts'
        New-Item -ItemType Directory -Path $expertDir -Force | Out-Null
        $installed=Join-Path $expertDir 'AutoGuard.ex5'
        Copy-Item -LiteralPath (Join-Path $root 'AutoGuard.ex5') -Destination $installed -Force
        if((Get-FileHash -LiteralPath $installed).Hash -ne $eaHash) {throw 'Installed EA hash mismatch'}
        $installedExperts+=$installed
        $indDir=Join-Path $accountDir 'MQL5\Indicators'
        New-Item -ItemType Directory -Path $indDir -Force | Out-Null
        $installedInd=Join-Path $indDir 'AutoGuardMajorSR.ex5'
        Copy-Item -LiteralPath (Join-Path $root 'src\ea\AutoGuardMajorSR.ex5') -Destination $installedInd -Force
        if((Get-FileHash -LiteralPath $installedInd).Hash -ne $srHash) {throw 'Installed Major S/R indicator hash mismatch'}
    }
}
$zipStage = Join-Path $buildDir 'AutoGuard-delivery.zip'
if (Test-Path -LiteralPath $zipStage) { Remove-Item -LiteralPath $zipStage }
$zip = [IO.Compression.ZipFile]::Open($zipStage,[IO.Compression.ZipArchiveMode]::Create)
try {
    foreach ($name in @('.ignore','.gitignore','AutoGuard.exe','AutoGuard.ex5','README.txt','OTHER_PC_SETUP.txt','RISK_MODEL.md','RULEBOOK.md','OPERATIONAL_TOOLS.md','NEWS_GUIDE.md','RESEARCH_GUIDE.md','SUPPORT_RESISTANCE_GUIDE.md','THIRD_PARTY_NOTICES.md','AGENTS.md','CLAUDE.md','AI_QUALITY.md','PROJECT_REVIEW.md','build.ps1','build.bat','deliver.ps1','publish-release.ps1','AI_HIERARCHY.md','CURRENT_UPDATE.md','MULTI_ACCOUNT_SETUP.md','icon.ico')) {
        if (Test-Path -LiteralPath (Join-Path $root $name)) {
            [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,(Join-Path $root $name),$name) | Out-Null
        }
    }
    foreach ($folder in @('src','tests','google_sheet','third_party')) {
        $path = Join-Path $root $folder
        if (!(Test-Path -LiteralPath $path)) { continue }
        foreach ($file in Get-ChildItem -LiteralPath $path -Recurse -File) {
            $relative = $file.FullName.Substring($root.Length+1).Replace('\','/')
        if ($relative -match '(^|/)(data|__pycache__)(/|$)' -or $file.Name -in @('config.json','tracker.log','python_missing.txt','.embedded') -or $file.Extension -in @('.pyc','.log')) { continue }
            [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,$file.FullName,$relative) | Out-Null
        }
    }
    # Package the evidence declared by this validation run, without release-specific
    # filename branches or unrelated historical logs.
    foreach ($evidencePath in $evidencePaths) {
        $relative = $evidencePath.Substring($root.Length+1).Replace('\','/')
        [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,$evidencePath,$relative) | Out-Null
    }
} finally { $zip.Dispose() }
Copy-Item -LiteralPath $zipStage -Destination (Join-Path $root 'AutoGuard.zip') -Force
$delivery = [IO.Compression.ZipFile]::OpenRead((Join-Path $root 'AutoGuard.zip'))
try {
    foreach ($name in @('AutoGuard.exe','AutoGuard.ex5')) {
        $entry = $delivery.GetEntry($name)
        if (!$entry) { throw ('Missing archive entry: '+$name) }
        $stream = $entry.Open()
        try { $hash = StreamHash $stream } finally { $stream.Dispose() }
        if ($hash -ne (Get-FileHash -LiteralPath (Join-Path $root $name)).Hash) { throw ('Archive mismatch: '+$name) }
    }
} finally { $delivery.Dispose(); $sha.Dispose() }
$zipChecksum=(Get-FileHash -LiteralPath (Join-Path $root 'AutoGuard.zip')).Hash.ToLowerInvariant()
[IO.File]::WriteAllText((Join-Path $root 'AutoGuard.zip.sha256'),($zipChecksum+'  AutoGuard.zip'+[Environment]::NewLine),(New-Object Text.UTF8Encoding($false)))
$exeChecksum=(Get-FileHash -LiteralPath (Join-Path $root 'AutoGuard.exe')).Hash.ToLowerInvariant()
[IO.File]::WriteAllText((Join-Path $root 'AutoGuard.exe.sha256'),($exeChecksum+'  AutoGuard.exe'+[Environment]::NewLine),(New-Object Text.UTF8Encoding($false)))
# Remove explicitly recognized obsolete launcher names only; preserve tests/dependencies.
$obsoleteLaunchers = @(Get-ChildItem -LiteralPath $root -Recurse -File | Where-Object {
    $_.Name -match '^AutoGuard(?:[-_. ](?:staging|before-.*|backup.*|old.*|[0-9].*)| \([0-9]+\))\.exe$'
})
$removedNames = @()
foreach ($obsolete in $obsoleteLaunchers) {
    $resolved = [IO.Path]::GetFullPath($obsolete.FullName)
    if (!$resolved.StartsWith($root + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Launcher cleanup outside project' }
    $removedNames += $obsolete.FullName.Substring($root.Length + 1)
    Remove-Item -LiteralPath $resolved -ErrorAction Stop
}
Remove-Item -LiteralPath $zipStage
$launchers = @(Get-ChildItem -LiteralPath $root -Recurse -File | Where-Object { $_.Name -match '^AutoGuard(?:[-_. ].*)?\.exe$' -and $_.Name -notmatch '(?i)test|dependency|runtime' })
if ($launchers.Count -ne 1 -or $launchers[0].FullName -ne (Join-Path $root 'AutoGuard.exe')) { throw 'Unexpected duplicate launcher remains' }
# Replacement stops the old watcher too. Restore the saved lifecycle integration now,
# without changing settings or launching a stopped MT5 terminal.
if (@(Get-Content -LiteralPath $settingsFile | Where-Object {$_ -eq 'StartWithWindows=1'}).Count -gt 0) {
    Start-Process -FilePath (Join-Path $root 'AutoGuard.exe') -ArgumentList '--watch-mt5' -WindowStyle Hidden
}
$trackerAfter = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('python.exe','pythonw.exe') -and $_.CommandLine -match 'tracker.py' } | ForEach-Object { $_.ProcessId })
foreach ($trackerId in $trackerBefore) { if ($trackerId -notin $trackerAfter) { throw ('Previously running tracker stopped: '+$trackerId) } }
$report = @{
    update=$UpdateName;
    launcher_sha256=(Get-FileHash -LiteralPath (Join-Path $root 'AutoGuard.exe')).Hash;
    ea_sha256=$eaHash; zip_sha256=(Get-FileHash -LiteralPath (Join-Path $root 'AutoGuard.zip')).Hash;
    embedded_ea_matches=$true; archive_matches=$true; duplicate_launchers=0;
    installed_experts=$installedExperts;
    separated_accounts=$separatedAccounts;
    removed_launcher_files=$removedNames; ea_unchanged=($previousEAHash -eq $eaHash);
    validation=$validation; validation_status=$(if ($null -eq $validation) {'unverified; no validation report supplied'} else {'passed recorded checks; source hashes match'});
    embedded_tracker_files_verified=$verifiedEntries;
    tracker_processes_before=$trackerBefore; tracker_processes_after=$trackerAfter;
    tracker_processes_preserved=$true; running_backend_restart_required=(!$TrackerUnchanged);
    live_hierarchy_api_check='See update-specific verification report'; backend_activation=$(if($TrackerUnchanged){'Tracker unchanged and preserved; no restart needed'}else{'Tracker preserved; use AutoGuard.exe tray menu > Restart tracker to activate Python changes'})
}
$report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $buildDir 'manual-package-verification.json')
$report | ConvertTo-Json -Depth 8





