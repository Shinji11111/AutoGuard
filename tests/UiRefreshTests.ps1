$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Add-Type -AssemblyName System.Windows.Forms
$assembly=[Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Join-Path $root 'build-output/AutoGuard-staging.exe')))
$list=New-Object Windows.Forms.ListView
$list.View='Details';$list.Columns.Add('Account') | Out-Null;$list.Columns.Add('State') | Out-Null
$list.CreateControl()
$apply=$assembly.GetType('AutoGuard.ListRefresh').GetMethod('Apply')
function UpdateRows($entries) {
    $rows=New-Object 'System.Collections.Generic.List[System.Windows.Forms.ListViewItem]'
    foreach($entry in $entries){$row=New-Object Windows.Forms.ListViewItem(,[string[]]$entry);$row.Tag=$entry[0];$rows.Add($row)}
    $apply.Invoke($null,[object[]]@($list.PSObject.BaseObject,$rows.PSObject.BaseObject)) | Out-Null
}
function Check($ok,$name){if(!$ok){throw $name};Write-Output ('PASS '+$name)}
try {
    UpdateRows @(@('A','OFF'),@('B','WAITING'),@('C','READY'))
    $a=$list.Items[0];$b=$list.Items[1];$b.Selected=$true;$b.Focused=$true
    1..30 | ForEach-Object {UpdateRows @(@('A','OFF'),@('B','WAITING'),@('C','READY'))}
    Check ([Object]::ReferenceEquals($a,$list.Items[0]) -and [Object]::ReferenceEquals($b,$list.Items[1])) 'Native no-op polling retains account row objects'
    UpdateRows @(@('A','OFF'),@('B','READY'),@('C','READY'))
    Check ([Object]::ReferenceEquals($b,$list.Items[1]) -and $b.SubItems[1].Text -eq 'READY') 'Readiness updates the existing native row'
    Check ($b.Selected -and $b.Focused) 'Readiness refresh preserves native selection and focus'
    UpdateRows @(@('B','READY'),@('C','OFF'))
    Check ($list.Items.Count -eq 2 -and [Object]::ReferenceEquals($b,$list.Items[0]) -and $b.Selected) 'Removal retires only missing accounts and preserves surviving selection'
    UpdateRows @()
    Check ($list.Items.Count -eq 0) 'Confirmed empty account list clears native rows'
} finally {$list.Dispose()}
