param([string]$Launcher='')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(!$Launcher){$Launcher=Join-Path $root 'build-output\AutoGuard-staging.exe'}
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class ScrollNative {
    [DllImport("uxtheme.dll")] public static extern IntPtr GetWindowTheme(IntPtr h);
    [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h,uint m,IntPtr w,IntPtr l);
}
'@
$assembly=[Reflection.Assembly]::Load([IO.File]::ReadAllBytes($Launcher))
$chrome=$assembly.GetType('AutoGuard.DarkScrollChrome')
$install=$chrome.GetMethod('Install')
$hostForm=New-Object Windows.Forms.Form
$hostForm.Bounds=New-Object Drawing.Rectangle(-10000,-10000,350,240)
$list=New-Object Windows.Forms.ListView
$list.View=[Windows.Forms.View]::Details
$list.Bounds=New-Object Drawing.Rectangle(0,0,300,100)
$list.Columns.Add('Symbol',260) | Out-Null
1..100 | ForEach-Object {$list.Items.Add('Symbol '+$_) | Out-Null}
$panel=New-Object Windows.Forms.Panel
$panel.AutoScroll=$true
$panel.Bounds=New-Object Drawing.Rectangle(0,105,140,90)
$panel.AutoScrollMinSize=New-Object Drawing.Size(250,500)
$text=New-Object Windows.Forms.TextBox
$text.Multiline=$true;$text.ScrollBars=[Windows.Forms.ScrollBars]::Vertical
$text.Bounds=New-Object Drawing.Rectangle(150,105,140,90)
$text.Text=(1..100 | ForEach-Object {'Line '+$_}) -join "`r`n"
$hostForm.Controls.AddRange([Windows.Forms.Control[]]@($list,$panel,$text))
try {
    foreach($control in @($list,$panel,$text)){$install.Invoke($null,@($control.psobject.BaseObject)) | Out-Null}
    $hostForm.Show();[Windows.Forms.Application]::DoEvents()
    foreach($control in @($list,$panel,$text)) {
        if([ScrollNative]::GetWindowTheme($control.Handle) -ne [IntPtr]::Zero){throw 'Native theme animation remains enabled'}
        foreach($message in @(0x00A0,0x02A2,0x0200,0x0215,0x0085,0x0113)) {
            [ScrollNative]::SendMessage($control.Handle,$message,[IntPtr]::Zero,[IntPtr]::Zero) | Out-Null
        }
        $control.GetType().GetMethod('RecreateHandle',[Reflection.BindingFlags]'Instance,NonPublic').Invoke($control,@()) | Out-Null
        if([ScrollNative]::GetWindowTheme($control.Handle) -ne [IntPtr]::Zero){throw 'Theme animation returned after handle recreation'}
        Write-Output ('PASS '+$control.GetType().Name+' disables themed hover animation across repaint and handle recreation')
    }
    [ScrollNative]::SendMessage($list.Handle,0x1014,[IntPtr]::Zero,[IntPtr]240) | Out-Null
    if([ScrollNative]::SendMessage($list.Handle,0x1027,[IntPtr]::Zero,[IntPtr]::Zero).ToInt32() -le 0){throw 'Native list scrolling failed'}
    Write-Output 'PASS Market Watch native scrollbar still changes the visible row'
} finally {$hostForm.Dispose()}
