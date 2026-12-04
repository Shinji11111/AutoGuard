$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$root=Split-Path -Parent $PSScriptRoot
$assembly=[Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Join-Path $root 'build-output/AutoGuard-staging.exe')))
$type=$assembly.GetType('AutoGuard.MultiAccount')
$flags=[Reflection.BindingFlags]'Static,NonPublic'
$items=$type.GetField('Items',$flags).GetValue($null)
function Check($ok,$name){if(!$ok){throw $name};Write-Output ('PASS '+$name)}
function SaveWindow($form,$name){
 [Windows.Forms.Application]::DoEvents()
 $bmp=New-Object Drawing.Bitmap $form.Width,$form.Height
 try {$form.DrawToBitmap($bmp,(New-Object Drawing.Rectangle 0,0,$form.Width,$form.Height));$bmp.Save((Join-Path $root ('build-output/'+$name+'.png')))} finally {$bmp.Dispose()}
}
$type.GetMethod('ManageDialog').Invoke($null,[object[]]@($null)) | Out-Null
$form=$type.GetField('manager',$flags).GetValue($null)
try {
 SaveWindow $form 'accounts-design-empty'
 $actions=@($form.Controls | Where-Object {$_ -is [Windows.Forms.FlowLayoutPanel]})[0]
 $primary=$actions.Controls[0]
 $buttonType=$primary.GetType()
 $buttonType.GetMethod('OnMouseEnter',[Reflection.BindingFlags]'Instance,NonPublic').Invoke($primary,@([EventArgs]::Empty)) | Out-Null
 SaveWindow $form 'accounts-design-hover'
 $mouseEvent=New-Object Windows.Forms.MouseEventArgs ([Windows.Forms.MouseButtons]::Left),1,8,8,0
 $buttonType.GetMethod('OnMouseDown',[Reflection.BindingFlags]'Instance,NonPublic').Invoke($primary,[object[]]@($mouseEvent.PSObject.BaseObject)) | Out-Null
 SaveWindow $form 'accounts-design-pressed'
 Check ($buttonType.GetField('pressed',[Reflection.BindingFlags]'Instance,NonPublic').GetValue($primary)) 'Pressed state activates without submitting an action'
 $buttonType.GetMethod('OnMouseLeave',[Reflection.BindingFlags]'Instance,NonPublic').Invoke($primary,@([EventArgs]::Empty)) | Out-Null
 Check (!$buttonType.GetField('pressed',[Reflection.BindingFlags]'Instance,NonPublic').GetValue($primary)) 'Pressed state clears on pointer exit'
 $form.Size=New-Object Drawing.Size 760,740
 [Windows.Forms.Application]::DoEvents()
 foreach($button in $actions.Controls){Check ($button.Bottom -le $actions.ClientSize.Height -and $button.Right -le $actions.ClientSize.Width) ('Compact window fits '+$button.Text)}
 SaveWindow $form 'accounts-design-compact'
 $form.Size=New-Object Drawing.Size 1040,780
 $accountType=$assembly.GetType('AutoGuard.CopyAccount')
 foreach($entry in @(@('12345678','Example Broker-Demo'),@('87654321','Example Broker-Live'))){
  $account=[Activator]::CreateInstance($accountType,$true)
  $accountType.GetField('Id').SetValue($account,($entry[0]+'fixture'))
  $accountType.GetField('Login').SetValue($account,$entry[0])
  $accountType.GetField('Server').SetValue($account,$entry[1])
  $accountType.GetField('Enabled').SetValue($account,($entry[0] -eq '87654321'))
  $items.Add($account)
 }
 $deadline=[DateTime]::UtcNow.AddSeconds(3)
 while([DateTime]::UtcNow -lt $deadline){[Windows.Forms.Application]::DoEvents();Start-Sleep -Milliseconds 30}
 SaveWindow $form 'accounts-design-populated'
 $body=@($form.Controls | Where-Object {$_.Controls | Where-Object {$_ -is [Windows.Forms.ListView]}})[0]
 $list=@($body.Controls | Where-Object {$_ -is [Windows.Forms.ListView]})[0]
 Check ($list.Visible -and $list.Items.Count -eq 2) 'Directory renders registered account rows'
 Check ($list.Items[0].Text -eq 'OFF' -and $list.Items[1].Text -eq 'OFFLINE') 'Requested copying with no terminal is displayed OFFLINE rather than ON'
 Check ($list.Items[1].SubItems[3].Text.StartsWith('MT5 CLOSED')) 'Current closed-session reason is visible before the previous result'
 $list.Items[0].Selected=$true
 [Windows.Forms.Application]::DoEvents()
 Check (@($actions.Controls | Where-Object {!$_.Enabled}).Count -eq 0) 'Account selection enables contextual actions'
 SaveWindow $form 'accounts-design-selected'
 $appType=$assembly.GetType('AutoGuard.TrayApp')
 $app=[Runtime.Serialization.FormatterServices]::GetUninitializedObject($appType)
 $cfg=[Activator]::CreateInstance($assembly.GetType('AutoGuard.Settings'),$true)
 $appType.GetField('Cfg').SetValue($app,$cfg)
 $capture=New-Object Windows.Forms.Timer
 $capture.Interval=250
 $capture.add_Tick({
  $dialog=@([Windows.Forms.Application]::OpenForms | Where-Object {$_.Text -like '*Connect account'})[0]
  if($dialog){$capture.Stop();SaveWindow $dialog 'accounts-design-connect';$dialog.Close()}
 })
 try {$capture.Start();$type.GetMethod('AddDialog').Invoke($null,[object[]]@($app)) | Out-Null} finally {$capture.Dispose()}
} finally {$items.Clear();$form.Close();$form.Dispose()}
