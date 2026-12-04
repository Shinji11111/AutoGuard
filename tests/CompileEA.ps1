$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$compilerRoot=Join-Path $root 'build-output/compiler/MQL5'
$staging=Join-Path $compilerRoot 'Experts/AutoGuard'
New-Item -ItemType Directory -Path $staging -Force | Out-Null
if(!(Test-Path (Join-Path $compilerRoot 'Include/Trade/Trade.mqh'))) {
    $trade=Get-ChildItem -LiteralPath (Join-Path $env:APPDATA 'MetaQuotes/Terminal') -Filter Trade.mqh -Recurse | Select-Object -First 1
    if(!$trade){throw 'MT5 standard Include library unavailable'}
    Copy-Item -LiteralPath (Split-Path -Parent (Split-Path -Parent $trade.FullName)) -Destination $compilerRoot -Recurse -Force
}
Get-ChildItem (Join-Path $root 'src/ea') -File | Where-Object Extension -In '.mq5','.mqh','.ex5' | Copy-Item -Destination $staging -Force
$editor=Join-Path $root 'build-output/MetaEditor64.exe'
if(!(Test-Path -LiteralPath $editor)){$editor='C:\Program Files\MetaTrader 5\MetaEditor64.exe'}
if(!(Test-Path -LiteralPath $editor)){throw 'MetaEditor64.exe not found'}
function Compile-Mql($name,$destName) {
    $log=Join-Path $root ('build-output/release-'+$destName+'-compile.log')
    if(Test-Path -LiteralPath $log){Remove-Item -LiteralPath $log}
    $process=Start-Process -FilePath $editor -ArgumentList ('/compile:"'+(Join-Path $staging $name)+'" /inc:"'+$compilerRoot+'" /log:"'+$log+'"') -WindowStyle Hidden -PassThru
    if(!$process.WaitForExit(60000)){throw ($name+' compile timed out')}
    if(!(Test-Path -LiteralPath $log) -or (Get-Content -LiteralPath $log -Raw) -notmatch 'Result: 0 errors, 0 warnings') {
        if(Test-Path -LiteralPath $log){Get-Content -LiteralPath $log -Tail 20}
        throw ($name+' compile failed; previous root delivery preserved')
    }
    $outBin=Join-Path $staging ($destName+'.ex5')
    Copy-Item -LiteralPath $outBin -Destination (Join-Path $root ('src/ea/'+$destName+'.ex5')) -Force
    Get-Content -LiteralPath $log -Tail 2
}
Compile-Mql 'AutoGuardMajorSR.mq5' 'AutoGuardMajorSR'
Compile-Mql 'AutoGuard.mq5' 'AutoGuard'
