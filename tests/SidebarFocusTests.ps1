$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$assembly=[Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Join-Path $root 'build-output/AutoGuard-staging.exe')))
$type=$assembly.GetType('AutoGuard.SidebarForm')
$static=[Reflection.BindingFlags]'Static,NonPublic'
$instance=[Reflection.BindingFlags]'Instance,NonPublic'
function Check($ok,$name){if(!$ok){throw $name};Write-Output ('PASS '+$name)}
$select=$type.GetMethod('SelectTerminalId',$static)
function SelectTerminal([int[]]$ids,[int]$foreground,[int]$attached){$select.Invoke($null,[object[]]@($ids,$foreground,$attached))}
Check ((SelectTerminal @(101,202) 202 101) -eq 202) 'Deliberate foreground account switch follows the second MT5'
$stable=$true
for($poll=0;$poll -lt 40;$poll++){$owner=SelectTerminal @(101,202) 999 202;if($owner -ne 202){$stable=$false}}
Check $stable 'Forty external-app focus polls retain the second-account owner'
Check ((SelectTerminal @(101,202) 101 202) -eq 101) 'User switch back to primary is honored'
Check ((SelectTerminal @(101) 999 202) -eq 101) 'Closed attached terminal falls back to the remaining registered account'
Check ((SelectTerminal @() 999 202) -eq 0) 'No running terminal produces no docking target'
Check ((SelectTerminal @(101,202) 999 0) -eq 101) 'Initial background attachment uses configured account order'

Add-Type -ReferencedAssemblies System.Windows.Forms,System.Drawing -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;
public class DockLayoutFixture : Form {
 public int SizeMessages;
 protected override void WndProc(ref Message m){if(m.Msg==5)SizeMessages++;base.WndProc(ref m);}
 delegate IntPtr WindowProc(IntPtr h,uint m,IntPtr w,IntPtr l);
 static readonly WindowProc callback=DefWindowProc;
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct WNDCLASS {
  public uint style;public WindowProc proc;public int clsExtra,winExtra;public IntPtr instance,icon,cursor,background;public string menu,name;
 }
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern ushort RegisterClass(ref WNDCLASS c);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr CreateWindowEx(uint ex,string cls,string title,uint style,int x,int y,int w,int h,IntPtr parent,IntPtr menu,IntPtr instance,IntPtr param);
 [DllImport("user32.dll")] static extern IntPtr DefWindowProc(IntPtr h,uint m,IntPtr w,IntPtr l);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode)] static extern IntPtr GetModuleHandle(string name);
 public IntPtr Pane(){var c=new WNDCLASS {proc=callback,instance=GetModuleHandle(null),name="Afx:ControlBar:AutoGuardFocusFixture"};RegisterClass(ref c);return CreateWindowEx(0,c.name,"fixture",0x50000000,0,0,200,500,Handle,IntPtr.Zero,c.instance,IntPtr.Zero);}
}
'@
$hostForm=New-Object DockLayoutFixture
$sidebar=[Activator]::CreateInstance($type,[Reflection.BindingFlags]'Instance,Public,NonPublic',$null,[object[]]@($null),$null)
try {
 $hostForm.Location=New-Object Drawing.Point(-10000,-10000)
 $hostForm.ClientSize=New-Object Drawing.Size(1000,700)
 $hostForm.Show();[Windows.Forms.Application]::DoEvents()
 $pane=$hostForm.Pane();Check ($pane -ne [IntPtr]::Zero) 'Native dock-pane fixture is available'
 $origin=$hostForm.PointToScreen([Drawing.Point]::Empty)
 $rectType=$type.GetNestedType('Rect',[Reflection.BindingFlags]'NonPublic')
 $workspace=[Activator]::CreateInstance($rectType)
 foreach($pair in @{Left=($origin.X+306);Top=$origin.Y;Right=($origin.X+1000);Bottom=($origin.Y+600)}.GetEnumerator()){$rectType.GetField($pair.Key).SetValue($workspace,[int]$pair.Value)}
 $reserve=$type.GetMethod('ReserveColumn',$instance)
 Check ($reserve.Invoke($sidebar,[object[]]@($hostForm.Handle,$origin,$workspace,304))) 'Initial pane resize reserves the requested sidebar width'
 $sizeMessages=$hostForm.SizeMessages
 for($poll=0;$poll -lt 30;$poll++){[void]$reserve.Invoke($sidebar,[object[]]@($hostForm.Handle,$origin,$workspace,304))}
 Check ($hostForm.SizeMessages -eq $sizeMessages) 'Thirty steady polls with border offset send no repeated host resize messages'
} finally {$sidebar.Dispose();$hostForm.Dispose()}
$source=Get-Content (Join-Path $root 'src/Sidebar.cs') -Raw
$update=$source.Substring($source.IndexOf('        void UpdateDock()'))
$update=$update.Substring(0,$update.IndexOf('        void DockStatus('))
Check ($update -notmatch 'ActivateChart|SetForegroundWindow|\.Activate\(') 'Background docking has no automatic chart or foreground activation path'
Check ($update -match 'finally \{foreach\(var process in processes\)process.Dispose\(\);updatingDock=false;\}') 'Every docking pass releases terminal process handles and its reentrancy guard'
