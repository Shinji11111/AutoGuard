$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$root = Split-Path -Parent $PSScriptRoot
$assembly = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Join-Path $root 'build-output\AutoGuard-staging.exe')))
$type = $assembly.GetType('AutoGuard.TrayApp')
$flags = [Reflection.BindingFlags]'Instance,Public,NonPublic'
# Exercise the real asynchronous launch coalescer without opening a terminal,
# changing user settings, or starting a Python backend.
$app = [Runtime.Serialization.FormatterServices]::GetUninitializedObject($type)
$type.GetField('trkLock',$flags).SetValue($app,(New-Object object))
$type.GetField('lastTrkLaunch',$flags).SetValue($app,[DateTime]::Now)
$start = $type.GetMethod('DoStartTracker',$flags,$null,[type[]]@([bool]),$null)
$pending = $type.GetField('trackerOpenPending',$flags)
$start.Invoke($app,@($true))
if (!$pending.GetValue($app)) { throw 'Explicit open was discarded during startup' }
$start.Invoke($app,@($true))
if (!$pending.GetValue($app)) { throw 'Repeated open lost the pending request' }
$type.GetField('dashboardGeneration',$flags).SetValue($app,1)
Start-Sleep -Seconds 6
if ($pending.GetValue($app)) { throw 'Pending open did not finish' }
if ($null -ne $type.GetField('TrackerState',$flags).GetValue($app)) { throw 'Stale request tried to start a backend after MT5 closure' }
Write-Output 'PASS explicit startup open is retained and coalesced; terminal closure cancels it'
