$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Windows.Forms,System.Drawing -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;
public class NativeToolboxFixture : Form {
 public int DarkCommands;
 public bool IgnoreDark;
 bool dark;
 IntPtr rootMenu,viewMenu,themeMenu;
 [DllImport("user32.dll")] static extern IntPtr CreateMenu();
 [DllImport("user32.dll")] static extern IntPtr CreatePopupMenu();
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool AppendMenu(IntPtr menu,uint flags,UIntPtr id,string label);
 [DllImport("user32.dll")] static extern bool SetMenu(IntPtr window,IntPtr menu);
 [DllImport("user32.dll")] static extern uint CheckMenuItem(IntPtr menu,uint id,uint flags);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr CreateWindowEx(uint ex,string cls,string title,uint style,int x,int y,int w,int h,IntPtr parent,IntPtr menu,IntPtr instance,IntPtr param);
 [DllImport("user32.dll")] public static extern IntPtr GetParent(IntPtr window);
 [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr window);
 [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr window,uint message,IntPtr w,IntPtr l);
 public NativeToolboxFixture(){
  Location=new System.Drawing.Point(-10000,-10000);Size=new System.Drawing.Size(1000,700);
  rootMenu=CreateMenu();viewMenu=CreatePopupMenu();themeMenu=CreatePopupMenu();
  AppendMenu(themeMenu,0,new UIntPtr(41251),"&Dark");AppendMenu(viewMenu,0x10,(UIntPtr)(ulong)themeMenu.ToInt64(),"Color Themes");AppendMenu(rootMenu,0x10,(UIntPtr)(ulong)viewMenu.ToInt64(),"&View");SetMenu(Handle,rootMenu);
 }
 public IntPtr List(IntPtr parent){using(var init=new ListView()){var unused=init.Handle;}return CreateWindowEx(0,"SysListView32","fixture",0x50000001,0,0,500,160,parent,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero);}
 public void Light(){dark=false;}
 protected override void WndProc(ref Message m){if(m.Msg==0x111&&m.WParam.ToInt64()==41251){DarkCommands++;if(!IgnoreDark)dark=true;return;}if(m.Msg==0x117&&m.WParam==themeMenu){CheckMenuItem(themeMenu,0,dark?0x408u:0x400u);return;}base.WndProc(ref m);}
}
'@
$assembly=[Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Join-Path $root 'build-output\AutoGuard-staging.exe')))
$type=$assembly.GetType('AutoGuard.NativeToolboxStyle')
$style=[Activator]::CreateInstance($type,$true)
function InvokeStyle($name,[object[]]$arguments){$type.GetMethod($name).Invoke($style,$arguments)}
function Check($ok,$name){if(!$ok){throw $name};Write-Output ('PASS '+$name)}
function ColorMessage($window,$message,$color){[NativeToolboxFixture]::SendMessage($window,$message,[IntPtr]::Zero,[IntPtr]$color).ToInt64()}
$form=New-Object NativeToolboxFixture
$toolbox=New-Object Windows.Forms.Panel
$toolbox.Bounds=New-Object Drawing.Rectangle(0,300,800,230)
$form.Controls.Add($toolbox)
try {
 $inside=$form.List($toolbox.Handle);$outside=$form.List($form.Handle)
 foreach($window in @($inside,$outside)){
  [void](ColorMessage $window 0x1001 0xffffff);[void](ColorMessage $window 0x1024 0);[void](ColorMessage $window 0x1026 0xffffff)
 }
 Check (InvokeStyle 'EnsureDark' @($form.Handle)) 'Discovers the native Dark command by its menu labels and confirms acceptance'
 for($poll=0;$poll -lt 20;$poll++){[void](InvokeStyle 'EnsureDark' @($form.Handle))}
 Check ($form.DarkCommands -eq 1) 'Steady refresh never repeats the theme command'
 $header=[NativeToolboxFixture]::SendMessage($inside,0x101f,[IntPtr]::Zero,[IntPtr]::Zero)
 [void](InvokeStyle 'Apply' @($form.Handle,$toolbox.Handle))
 Check ((ColorMessage $inside 0x1000 0) -eq 0x231408) 'Toolbox blank area uses the actual sidebar navy palette'
 Check ((ColorMessage $inside 0x1023 0) -eq 0xfaf3ea) 'Default native table text uses readable sidebar text color'
 Check (((ColorMessage $inside 0x1025 0) -band 0xffffffffL) -eq 0xffffffffL) 'Native custom and selected row backgrounds remain available'
 Check ((ColorMessage $outside 0x1000 0) -eq 0xffffff) 'Tables outside the verified Toolbox remain untouched'
 Check ([NativeToolboxFixture]::GetParent($inside) -eq $toolbox.Handle -and [NativeToolboxFixture]::IsWindow($inside)) 'The original native list remains alive under its original parent'
 Check ([NativeToolboxFixture]::SendMessage($inside,0x101f,[IntPtr]::Zero,[IntPtr]::Zero) -eq $header) 'The original native column header remains intact'
 [void](InvokeStyle 'Restore' @())
 Check ((ColorMessage $inside 0x1000 0) -eq 0xffffff -and (ColorMessage $inside 0x1023 0) -eq 0 -and (ColorMessage $inside 0x1025 0) -eq 0xffffff) 'Detach restores all three original native table colors'
 $form.Light();[void](InvokeStyle 'EnsureDark' @($form.Handle));[void](InvokeStyle 'Apply' @($form.Handle,$toolbox.Handle))
 Check ($form.DarkCommands -eq 1 -and (ColorMessage $inside 0x1000 0) -eq 0xffffff) 'A later deliberate native Light selection keeps native colors and is not overridden'
} finally {[void](InvokeStyle 'Restore' @());$form.Dispose()}
$slow=New-Object NativeToolboxFixture
$style=[Activator]::CreateInstance($type,$true)
try {
 $slow.IgnoreDark=$true
 for($poll=0;$poll -lt 40;$poll++){[void](InvokeStyle 'EnsureDark' @($slow.Handle))}
 Check ($slow.DarkCommands -eq 1) 'Unconfirmed theme change is never retried on each poll and cannot flash the charts repeatedly'
}finally{$slow.Dispose()}
