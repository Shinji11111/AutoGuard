$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
# Delivery removes the staging launcher. Rebuild it from current sources before
# reflection fixtures so this suite also works from a clean delivered package.
& (Join-Path $root 'build.ps1')
$results=@()
foreach($name in @('EntryDisciplineTests','CommissionTests','ConfirmedExecutionTests','ManualProtectionTests','StopLockTests','TargetControlTests','AccountCopyTests','SpreadProfileTests','SidebarBridgeTests','ChartReviewTests','LiveReviewTests','RecommendedDraftTests','EntryPermissionTests','EntrySafetyTests','CopyIdentityTests','CopyReconnectTests','run-copy-toggle-tests','AccountRemovalTests','SidebarFocusTests','TrackerLifecycleTests')) {
    $log=Join-Path $root ('build-output/release-'+$name+'.log')
    $ErrorActionPreference='Continue'
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot ($name+'.ps1')) *> $log
    $passed=$LASTEXITCODE -eq 0
    $ErrorActionPreference='Stop'
    $results+=@{name=$name;passed=$passed;log='build-output/release-'+$name+'.log'}
    Write-Output ($name+': '+$passed)
    if(!$passed){Get-Content -LiteralPath $log -Tail 14}
}
$results | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 (Join-Path $root 'build-output/release-regression-results.json')
if(@($results | Where-Object {!$_.passed}).Count){exit 1}
