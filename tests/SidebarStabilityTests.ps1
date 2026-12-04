param([string]$Launcher='')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(!$Launcher){$Launcher=Join-Path $root 'build-output\AutoGuard-staging.exe'}
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$assembly=[Reflection.Assembly]::Load([IO.File]::ReadAllBytes($Launcher))
$type=$assembly.GetType('AutoGuard.SidebarForm')
$instance=[Reflection.BindingFlags]'Instance,NonPublic'
function Check($ok,$name){if(!$ok){throw $name};Write-Output ('PASS '+$name)}
Add-Type -ReferencedAssemblies System.Windows.Forms,System.Drawing -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;
public class StableDockFixture : Form {
 public int Toggles,Resizes;
 protected override bool ShowWithoutActivation {get{return true;}}
 protected override void WndProc(ref Message m){if(m.Msg==0x111&&m.WParam.ToInt64()==7001)Toggles++;if(m.Msg==5)Resizes++;base.WndProc(ref m);}
 delegate IntPtr WindowProc(IntPtr h,uint m,IntPtr w,IntPtr l);
 static readonly WindowProc callback=DefWindowProc;
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct WNDCLASS {
  public uint style;public WindowProc proc;public int clsExtra,winExtra;public IntPtr instance,icon,cursor,background;public string menu,name;
 }
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern ushort RegisterClass(ref WNDCLASS c);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr CreateWindowEx(uint ex,string cls,string title,uint style,int x,int y,int w,int h,IntPtr parent,IntPtr menu,IntPtr instance,IntPtr param);
 [DllImport("user32.dll")] static extern IntPtr DefWindowProc(IntPtr h,uint m,IntPtr w,IntPtr l);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode)] static extern IntPtr GetModuleHandle(string name);
 [DllImport("user32.dll")] static extern IntPtr CreateMenu();
 [DllImport("user32.dll")] static extern IntPtr CreatePopupMenu();
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool AppendMenu(IntPtr menu,uint flags,IntPtr id,string text);
 [DllImport("user32.dll")] static extern bool SetMenu(IntPtr h,IntPtr menu);
 [DllImport("user32.dll")] static extern uint CheckMenuItem(IntPtr menu,uint id,uint flags);
 public IntPtr ItemMenu;
 public void InstallMenu(uint flags){var menu=CreateMenu();ItemMenu=CreatePopupMenu();AppendMenu(ItemMenu,flags,new IntPtr(7001),"Market Watch\tCtrl+M");AppendMenu(menu,16,ItemMenu,"View");SetMenu(Handle,menu);}
 public void Checked(bool value){CheckMenuItem(ItemMenu,7001,value?8u:0u);}
 public IntPtr Pane(int x,int y){var c=new WNDCLASS {proc=callback,instance=GetModuleHandle(null),name="Afx:ControlBar:AutoGuardStableFixture"};RegisterClass(ref c);return CreateWindowEx(0,c.name,"fixture",0x50000000,x,y,200,500,Handle,IntPtr.Zero,c.instance,IntPtr.Zero);}
}
'@
function NewSidebar{[Activator]::CreateInstance($type,[Reflection.BindingFlags]'Instance,Public,NonPublic',$null,[object[]]@($null),$null)}
foreach($menuFlags in @(0,8,1)) {
 $hostForm=New-Object StableDockFixture
 $sidebar=NewSidebar
 try {
  $hostForm.Location=New-Object Drawing.Point(-10000,-10000)
  $hostForm.ClientSize=New-Object Drawing.Size(1000,700)
  $hostForm.InstallMenu([uint32]$menuFlags);$hostForm.Show()
  $request=$type.GetMethod('RequestDockAnchor',$instance)
  for($poll=0;$poll -lt 40;$poll++){[void]$request.Invoke($sidebar,@($hostForm.Handle))}
  [Windows.Forms.Application]::DoEvents()
  $expected=if($menuFlags -eq 0){1}else{0}
  Check ($hostForm.Toggles -eq $expected) ('Forty polls queue '+$expected+' toggle(s) for menu state '+$menuFlags)
  if($menuFlags -eq 0){
   for($poll=0;$poll -lt 40;$poll++){[void]$request.Invoke($sidebar,@($hostForm.Handle));[Windows.Forms.Application]::DoEvents()}
   Check ($hostForm.Toggles -eq 1) 'Slow host never receives another toggle before the anchor is observed'
  }
 }finally{$sidebar.Dispose();$hostForm.Dispose()}
}
$hostForm=New-Object StableDockFixture
$sidebar=NewSidebar
try {
 $hostForm.Location=New-Object Drawing.Point(-10000,-10000)
 $hostForm.ClientSize=New-Object Drawing.Size(1000,700);$hostForm.Show()
 $pane=$hostForm.Pane(2,0)
 $origin=$hostForm.PointToScreen([Drawing.Point]::Empty)
 $rectType=$type.GetNestedType('Rect',[Reflection.BindingFlags]'NonPublic')
 $workspace=[Activator]::CreateInstance($rectType)
 foreach($pair in @{Left=($origin.X+306);Top=($origin.Y+2);Right=($origin.X+1000);Bottom=($origin.Y+600)}.GetEnumerator()){$rectType.GetField($pair.Key).SetValue($workspace,[int]$pair.Value)}
 $reserve=$type.GetMethod('ReserveColumn',$instance)
 Check ($reserve.Invoke($sidebar,[object[]]@($hostForm.Handle,$origin,$workspace,304))) 'Border-offset native pane is recognized and resized'
 $resizes=$hostForm.Resizes
 for($poll=0;$poll -lt 40;$poll++){[void]$reserve.Invoke($sidebar,[object[]]@($hostForm.Handle,$origin,$workspace,304))}
 Check ($hostForm.Resizes -eq $resizes) 'Steady border-offset layout sends no further resize messages'
 $type.GetMethod('AttachToTerminal',$instance).Invoke($sidebar,@($hostForm.Handle))
 $sidebar.Bounds=New-Object Drawing.Rectangle(2,2,300,600);$sidebar.Show()
 $values=New-Object 'System.Collections.Generic.Dictionary[string,string]'
 foreach($pair in @{symbol='EURUSD';quote_valid='1';buy_ready='1';sell_ready='1';session='fixture'}.GetEnumerator()){$values[$pair.Key]=$pair.Value}
 $type.GetField('state',$instance).SetValue($sidebar,$values)
 $type.GetField('fresh',$instance).SetValue($sidebar,$true)
 $type.GetMethod('Render',$instance).Invoke($sidebar,@())
 Check ($type.GetField('buy',$instance).GetValue($sidebar).Enabled) 'Fixture starts with an enabled review action'
 $pause=$type.GetMethod('PauseDock',$instance)
 for($poll=0;$poll -lt 40;$poll++){[void]$pause.Invoke($sidebar,@('Waiting for chart snapshot',[int]$PID))}
 Check ($sidebar.Visible) 'Forty missing snapshots keep the attached sidebar visible'
 Check (!$type.GetField('fresh',$instance).GetValue($sidebar) -and !$type.GetField('buy',$instance).GetValue($sidebar).Enabled -and !$type.GetField('sell',$instance).GetValue($sidebar).Enabled) 'Missing snapshots disable entries immediately'
 Check ($values['symbol'] -eq 'EURUSD' -and $sidebar.Width -eq 300) 'Missing data retains the last display and layout'
 [void]$pause.Invoke($sidebar,@('Different terminal',[int]($PID+1)))
 Check (!$sidebar.Visible) 'An account switch cannot leave the previous account panel visible'
 $sidebar.Show();[void]$pause.Invoke($sidebar,@('Terminal closed',0))
 Check (!$sidebar.Visible) 'Confirmed unavailable terminal hides the sidebar'
}finally{$sidebar.Dispose();$hostForm.Dispose()}
