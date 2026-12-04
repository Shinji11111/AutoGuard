param([string]$Launcher='', [string]$Snapshot='')
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(!$Launcher){$Launcher=Join-Path $root 'build-output\AutoGuard-staging.exe'}
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$assembly=[Reflection.Assembly]::Load([IO.File]::ReadAllBytes($Launcher))
$type=$assembly.GetType('AutoGuard.SidebarForm')
$flags=[Reflection.BindingFlags]'Instance,NonPublic'
$form=[Activator]::CreateInstance($type,[Reflection.BindingFlags]'Instance,Public,NonPublic',$null,[object[]]@($null),$null)
function Field($name){$type.GetField($name,$flags).GetValue($form)}
function Check($value,$name){if(!$value){throw $name};Write-Output ('PASS '+$name)}
function Render{ $type.GetMethod('Render',$flags).Invoke($form,@()) | Out-Null }
try {
    $staticFlags=[Reflection.BindingFlags]'Static,NonPublic'
    $column=$type.GetMethod('SidebarColumn',$staticFlags)
    Check ($column.Invoke($null,@(1920,'35'))-4 -eq 672) 'Default panel occupies 35 percent of a 1920 pixel terminal'
    Check ($column.Invoke($null,@(1280,'35'))-4 -eq 448) 'Panel follows terminal resize at 35 percent'
    Check ($column.Invoke($null,@(1920,'50'))-4 -eq 960) 'Configured 50 percent gives equal panel and chart space'
    Check ($column.Invoke($null,@(1920,'20'))-4 -eq 384) 'Configured 20 percent makes a narrower panel'
    Check ($column.Invoke($null,@(1920,'invalid'))-4 -eq 672) 'Invalid saved width falls back to 35 percent'
    Check ($column.Invoke($null,@(600,'50')) -eq 304) 'Small windows preserve a usable panel'
    Check ($column.Invoke($null,@(500,'35')) -eq 0) 'Too narrow windows do not force a chart overlap'
    Check ((Field 'widthMenu').Items.Count -eq 7 -and (Field 'widthButton').AccessibleName -eq 'AutoGuard panel width') 'Header exposes seven discoverable width choices'
    $form.Bounds=New-Object Drawing.Rectangle(-10000,-10000,350,760)
    $values=New-Object 'System.Collections.Generic.Dictionary[string,string]'
    if($Snapshot){foreach($line in (Get-Content -LiteralPath $Snapshot)){ $at=$line.IndexOf('=');if($at -gt 0){$values[$line.Substring(0,$at)]=$line.Substring($at+1)}}}
    else {foreach($pair in @{symbol='XAUUSD';timeframe='H1';account='DEMO';bid='4120.26';ask='4120.56';history='2000 / 2000 closed candles';support='4100.80 - 4137.33';resistance='4149.06 - 4155.43';sessions='LONDON';sell_size='0.00 lots | 1.0% risk';buy_size='0.00 lots | 1.0% risk';sell_plan='SL 4166.36 | TP 4095.24';buy_plan='SL 4089.87 | TP 4149.06';message='Instrument occupied: review blocked';watch_count='1';watch_0="XAUUSD`t4120.26`t4120.56"}.GetEnumerator()){$values[$pair.Key]=$pair.Value}}
    $type.GetField('state',$flags).SetValue($form,$values)
    if(!$Snapshot){foreach($pair in @{quote_valid='1';quote_time='1000';spread_points='30.0';risk_percent='1.0';risk_regime='NORMAL';currency='USD';balance='10000.00';equity='10020.00';risk_budget='100.00';sell_size='0.10000000 lots | 1.0% risk';buy_size='0.12500000 lots | 1.0% risk';sell_distance='SL 4610.0 pts | TP 2502.0 pts';buy_distance='SL 3069.0 pts | TP 2845.0 pts';zone_count='2';zone_0='Support 4100.80 - 4137.33 | SWING | 2026.09.15';zone_1='Resistance 4149.06 - 4155.43 | OB | 2026.10.07';watch_0="XAUUSD`t4120.26`t4120.56`t30.0`t-0.12%"}.GetEnumerator()){$values[$pair.Key]=$pair.Value}}
    $type.GetField('fresh',$flags).SetValue($form,$true)
    if(!$Snapshot){for($tick=0;$tick -lt 45;$tick++){$values['quote_time']=(1000+$tick).ToString();$price=4120.26+[Math]::Sin($tick/3.0)*0.7+$tick*0.015;$values['bid']=$price.ToString('F2',[Globalization.CultureInfo]::InvariantCulture);$values['ask']=($price+0.30).ToString('F2',[Globalization.CultureInfo]::InvariantCulture);Render};$values['bid']='4120.26';$values['ask']='4120.56'}
    Render;$type.GetMethod('UpdateWatch',$flags).Invoke($form,@()) | Out-Null
    if(!$Snapshot){
        $status=Field 'sessionStatus'
        Check ($status.EntryStatus -eq 'BLOCKED' -and $status.AccessibleName -match 'Quotes: live') 'Live quotes do not imply manual entry readiness'
        $values['buy_ready']='1'; Render
        Check ($status.EntryStatus -eq 'READY') 'One eligible side enables review readiness'
        $values['confirm']='1'; Render
        Check ($status.EntryStatus -eq 'REVIEW') 'Pending manual acknowledgement shows REVIEW'
        $values['confirm']='0';$values['buy_ready']='0';$values['quote_valid']='0'; Render
        Check ($status.AccessibleName -match 'Entry status: WAITING') 'Invalid quotes cannot show READY'
        $values['quote_valid']='1'; Render
    }
    $form.Show();[Windows.Forms.Application]::DoEvents()
    $upper=Field 'upper';$watch=Field 'watch'
    foreach($width in @(390,675,960,350)) {
        $form.Width=$width;[Windows.Forms.Application]::DoEvents()
        $columns=($watch.Columns | Measure-Object -Property Width -Sum).Sum
        Check ($columns -eq $watch.ClientSize.Width) 'Market Watch columns fill the resized sidebar without blank header space'
    }
    Check ($upper.Top -eq (Field 'header').Height+(Field 'sessionStatus').Height+(Field 'tabs').Height) 'Controls start under the combined OpenDesign header and status strip'
    Check ($watch.Top -eq $upper.Bottom+(Field 'splitter').Height+(Field 'marketBar').Height -and $watch.Bottom -eq $form.ClientSize.Height) 'Market Watch fills the lower sidebar without covering controls'
    Check ((Field 'sell').Visible -and (Field 'buy').Visible -and $watch.Items.Count -gt 0) 'Manual review buttons and quotes are visible'
    $search=(Field 'marketBar').Controls[0];$allRows=$watch.Items.Count;$originalSymbol=$values['symbol']
    $search.Text=$watch.Items[0].Text.ToLowerInvariant();[Windows.Forms.Application]::DoEvents()
    Check ($watch.Items.Count -ge 1 -and $values['symbol'] -eq $originalSymbol) 'Search is case insensitive and does not switch the chart'
    $search.Text='__no_broker_symbol__';[Windows.Forms.Application]::DoEvents()
    Check ($watch.Items.Count -eq 0 -and $values['symbol'] -eq $originalSymbol) 'Unmatched search filters display only'
    $search.Text='';[Windows.Forms.Application]::DoEvents()
    Check ($watch.Items.Count -eq $allRows) 'Clearing search restores all broker rows'
    $commandDir=Join-Path $root ('build-output\sidebar-switch-fixture-'+[guid]::NewGuid().ToString('N'))
    [IO.Directory]::CreateDirectory($commandDir) | Out-Null
    try {
        $type.GetField('dataDir',$flags).SetValue($form,$commandDir)
        $values['session']='fixture-session';$values['chart']='42';$values['snapshot']='10000'
        $row=$watch.Items[0].GetBounds([Windows.Forms.ItemBoundsPortion]::Entire)
        $mouse=New-Object Windows.Forms.MouseEventArgs([Windows.Forms.MouseButtons]::Left,2,10,($row.Top+5),0)
        [Windows.Forms.Control].GetMethod('OnMouseDoubleClick',$flags).Invoke($watch,[object[]]@($mouse.PSObject.BaseObject)) | Out-Null
        $command=@(Get-ChildItem -LiteralPath $commandDir -Filter '*.txt')
        Check ($command.Count -eq 1) 'Market Watch double-click emits one command'
        $lines=Get-Content -LiteralPath $command[0].FullName
        Check ($lines[0] -eq 'switch_symbol' -and $lines[1] -eq 'fixture-session' -and $lines[4] -eq $watch.Items[0].Text) 'Double-click carries the selected broker symbol and chart session'
        [Windows.Forms.Control].GetMethod('OnMouseDoubleClick',$flags).Invoke($watch,[object[]]@($mouse.PSObject.BaseObject)) | Out-Null
        Check (@(Get-ChildItem -LiteralPath $commandDir -Filter '*.txt').Count -eq 1) 'Stale sidebar cannot queue another switch'
    } finally {
        $type.GetField('dataDir',$flags).SetValue($form,$null)
        $type.GetField('fresh',$flags).SetValue($form,$true)
        foreach($file in Get-ChildItem -LiteralPath $commandDir -File){Remove-Item -LiteralPath $file.FullName}
        Remove-Item -LiteralPath $commandDir
        Render
    }
    $params=$type.GetProperty('CreateParams',$flags).GetValue($form,$null)
    Check (($params.ExStyle -band 0x08000000) -eq 0) 'Deliberate button clicks can activate the sidebar'
    (Field 'sell').Capture=$true
    Check ($type.GetMethod('MouseCaptured',[Reflection.BindingFlags]'Static,NonPublic').Invoke($null,@($form))) 'Refresh detects a button held across a timer tick'
    (Field 'sell').Capture=$false
    Check (!$type.GetMethod('MouseCaptured',[Reflection.BindingFlags]'Static,NonPublic').Invoke($null,@($form))) 'Refresh resumes after button release'
    $mdi=New-Object Windows.Forms.Form
    $child=New-Object Windows.Forms.Form
    $chart=New-Object Windows.Forms.Panel
    try {
        $mdi.IsMdiContainer=$true;$child.MdiParent=$mdi;$child.Controls.Add($chart)
        $mdi.Location=New-Object Drawing.Point(-10000,-10000);$mdi.Show();$child.Show()
        $anchor=$type.GetMethod('ChartWorkspace',[Reflection.BindingFlags]'Static,NonPublic')
        $workspace=$anchor.Invoke($null,@($chart.Handle))
        $client=@($mdi.Controls | Where-Object {$_ -is [Windows.Forms.MdiClient]})[0]
        Check ($workspace -eq $client.Handle) 'Dock anchor is the MDI workspace rather than inner chart'
        $otherChart=New-Object Windows.Forms.Form
        try {
            $otherChart.MdiParent=$mdi;$otherChart.Show();$otherChart.Activate()
            [Windows.Forms.Application]::DoEvents()
            $active=$type.GetMethod('ActiveChart',$staticFlags)
            Check (!$active.Invoke($null,@($chart.Handle))) 'Selecting a chart without the EA reproduces the paused binding'
            for($poll=0;$poll -lt 20;$poll++){[void]$active.Invoke($null,@($chart.Handle))}
            Check ($mdi.ActiveMdiChild -eq $otherChart) 'Repeated chart polling leaves the user-selected non-EA tab active'
            Check ($null -eq $type.GetMethod('ActivateChart',$staticFlags)) 'No automatic chart-activation helper remains'
            $child.WindowState=[Windows.Forms.FormWindowState]::Maximized
            $otherChart.Activate();[Windows.Forms.Application]::DoEvents()
            for($poll=0;$poll -lt 20;$poll++){[void]$active.Invoke($null,@($chart.Handle))}
            Check ($mdi.ActiveMdiChild -eq $otherChart) 'Polling maximized charts does not force the EA tab forward'
            $child.Activate();[Windows.Forms.Application]::DoEvents()
            Check ($active.Invoke($null,@($chart.Handle))) 'Manual chart selection restores the active EA binding'
        } finally {$otherChart.Dispose()}
        $terminalRoot=$type.GetMethod('GetAncestor',[Reflection.BindingFlags]'Static,NonPublic').Invoke($null,@($chart.Handle,[uint32]2))
        Check ($terminalRoot -eq $mdi.Handle) 'Terminal root resolves from chart independently of tooltips or dialogs'
        $chart.Left=-900;$child.Left=-300
        Check ($anchor.Invoke($null,@($chart.Handle)) -eq $workspace) 'Scrolling or moving inner chart leaves the dock anchor unchanged'
    } finally {$chart.Dispose();$child.Dispose();$mdi.Dispose()}
    Check ((Field 'sell').Bottom -lt (Field 'stats').Top -and (Field 'stats').Bottom -le (Field 'details').Top) 'Quote cards, sizing and unified plan disclosure do not overlap'
    Check ((Field 'stats').Width -eq (Field 'details').Width) 'Stat strip aligns with entry checks'
    $divider=Field 'splitter';$originalWatchFraction=$type.GetField('watchFraction',$flags).GetValue($form)
    $key=New-Object Windows.Forms.KeyEventArgs([Windows.Forms.Keys]::Up)
    $divider.GetType().GetMethod('OnKeyDown',$flags).Invoke($divider,[object[]]@($key.PSObject.BaseObject)) | Out-Null
    Check ($key.Handled -and $type.GetField('watchFraction',$flags).GetValue($form) -gt $originalWatchFraction) 'Keyboard splitter enlarges Market Watch without changing the selected trade'
    Check ((Field 'stats').SlDistance -notmatch 'pts pts' -and (Field 'stats').TpDistance -notmatch 'pts pts') 'Broker distance units are rendered once'
    Check ((Field 'message').Top -lt (Field 'structure').Top) 'Current execution explanation precedes secondary structure details'
    $tabControl=Field 'tabs';$tabType=$tabControl.GetType();$keyHandler=$tabType.GetMethod('OnKeyDown',$flags)
    Check ($tabControl.TabStop -and $tabControl.AccessibleRole -eq [Windows.Forms.AccessibleRole]::PageTabList) 'Sidebar tabs are keyboard focusable and expose a tab-list role'
    foreach($case in @(@([Windows.Forms.Keys]::Right,1),@([Windows.Forms.Keys]::End,3),@([Windows.Forms.Keys]::Right,0),@([Windows.Forms.Keys]::Left,3),@([Windows.Forms.Keys]::Home,0))) {
        $key=New-Object Windows.Forms.KeyEventArgs($case[0]);$keyHandler.Invoke($tabControl,[object[]]@($key.PSObject.BaseObject)) | Out-Null
        Check ($tabControl.Active -eq $case[1] -and $key.Handled -and $key.SuppressKeyPress) 'Arrow and boundary keys select a tab without activating a trade'
    }
    $values['confirm']='1';Render
    $key=New-Object Windows.Forms.KeyEventArgs([Windows.Forms.Keys]::Right)
    $keyHandler.Invoke($tabControl,[object[]]@($key.PSObject.BaseObject)) | Out-Null
    Check ($tabControl.Active -eq 0 -and !$tabControl.Enabled) 'Pending acknowledgement prevents keyboard tab changes'
    $values['confirm']='0';Render
    Check ((Field 'yes').Text -eq 'Accept risk & submit') 'Confirmation action explicitly names submission'
    if(!$Snapshot){
        Check ((Field 'stats').AccessibleName.Contains('1.0%') -and (Field 'stats').AccessibleName.Contains('100.00 USD')) 'Normal risk shows current EA percentage and account currency budget'
        (Field 'buy').Focus() | Out-Null;Render;Check ((Field 'stats').Lot -eq '0.125') 'Keyboard focus selects the matching side with precise broker volume';(Field 'sell').Focus() | Out-Null;Render;Check ((Field 'buy').AccessibleName.Contains('0.12500000 lots')) 'Fractional broker volume is preserved without rounding to two decimals'
        Check ((Field 'stats').AccessibleName.Contains('SL 4166.36') -and (Field 'stats').AccessibleName.Contains('4610.0 pts')) 'Stop price and broker point distance have distinct labels'
        $values['sell_reason']='NO_TRADE / INSUFFICIENT_REWARD_SPACE';$values['sell_size']='0.00000000 lots | 1.0% risk';Render
        Check ((Field 'stats').Lot -eq '--' -and (Field 'stats').AccessibleName.Contains('Lot size unavailable') -and (Field 'stats').AccessibleName.Contains('INSUFFICIENT_REWARD_SPACE')) 'Early planning failure shows unavailable volume with the EA reason'
        Check (!(Field 'sell').AccessibleName.Contains('0.00000000 lots') -and !(Field 'checks').Text.Contains('0.00000000 lots') -and (Field 'checks').Text.Contains('Lot size unavailable')) 'Accessible quote and expanded checks do not report the zero sentinel as a calculated size'
        $lotPreview=New-Object Drawing.Bitmap(350,760)
        try{$form.DrawToBitmap($lotPreview,(New-Object Drawing.Rectangle(0,0,350,760)));$lotPreview.Save((Join-Path $root 'build-output\sidebar-lot-unavailable.png'))}finally{$lotPreview.Dispose()}
        foreach($invalidSize in @('', 'not-a-number lots', '-0.01 lots', 'NaN lots', 'Infinity lots')){
            $values['sell_size']=$invalidSize;Render;Check ((Field 'stats').Lot -eq '--') ('Invalid size stays unavailable: '+$invalidSize)
        }
        $values['sell_size']='0.00000001 lots';Render
        Check ((Field 'stats').Lot -eq '0.00000001') 'Small positive broker volumes retain precision'
        (Field 'buy').Focus() | Out-Null;Render
        Check ((Field 'stats').Lot -eq '0.125') 'Unavailable sell plan does not hide a valid buy volume'
        $values['buy_size']='0.00000000 lots';$values['buy_reason']='NO_TRADE / INSUFFICIENT_MARGIN';Render
        Check ((Field 'stats').Lot -eq '--' -and (Field 'stats').AccessibleName.Contains('INSUFFICIENT_MARGIN')) 'Margin failure also shows unavailable volume on the selected buy side'
        $values['sell_size']='0.10000000 lots | 1.0% risk';$values['buy_size']='0.12500000 lots | 1.0% risk';$values['sell_reason']='';$values['buy_reason']='';(Field 'sell').Focus() | Out-Null
        $values['quote_valid']='0';Render
        Check ((Field 'stats').Lot -eq '--' -and (Field 'stats').AccessibleName.Contains('Waiting for a fresh broker quote')) 'Stale quote hides previously calculated volume'
        $values['quote_valid']='1';$type.GetField('fresh',$flags).SetValue($form,$false);Render
        Check ((Field 'stats').Lot -eq '--') 'Stale chart snapshot hides previously calculated volume'
        $type.GetField('fresh',$flags).SetValue($form,$true);Render
        Check ((Field 'stats').Lot -eq '0.10') 'Fresh plan restores its positive calculated volume'
        Check ($watch.Items[0].SubItems[3].Text -eq '30.0' -and $watch.Items[0].SubItems[4].Text -eq '-0.12%') 'Market Watch receives broker spread and session change'
        $values['risk_percent']='0.8';$values['risk_regime']='REDUCED';$values['risk_budget']='80.00';$values['sell_size']='0.08000000 lots | 0.8% risk';$values['buy_size']='0.10000000 lots | 0.8% risk';Render
        Check ((Field 'stats').AccessibleName.Contains('0.8%') -and (Field 'stats').AccessibleName.Contains('80.00 USD') -and (Field 'stats').Lot -eq '0.08') 'Reduced risk refreshes budget and volume from the EA snapshot'
        $tabs=Field 'tabs';$tabs.Set(1);Render
        Check ((Field 'section').Visible -and (Field 'section').Text.Contains('2026.09.15') -and !(Field 'sell').Visible) 'Zones tab exposes older active merged chart structure'
        $tabs.Set(2);Render;Check ((Field 'checks').Visible -and (Field 'checks').Text.StartsWith('Sell')) 'Checks tab opens side specific EA checks'
        $tabs.Set(3);Render;Check ((Field 'section').Text.Contains('1% of balance. TP = 2R.') -and (Field 'section').Text.Contains('10000.00 USD')) 'Info tab explains fixed manual risk and reward contract'
        $tabs.Set(0);Render;$values['quote_valid']='0';$values['confirm']='1';Render
        Check (!(Field 'yes').Enabled -and (Field 'cancel').Enabled -and !(Field 'symbolBar').Live) 'Fresh publication with stale broker quote cannot acknowledge entry'
        $values['confirm']='0';$values['quote_valid']='1';Render
        $form.Bounds=New-Object Drawing.Rectangle(-10000,-10000,520,1100);Render
        $full=New-Object Drawing.Bitmap(520,1100)
        try{$form.DrawToBitmap($full,(New-Object Drawing.Rectangle(0,0,520,1100)));$full.Save((Join-Path $root 'build-output\sidebar-reference-preview.png'))}finally{$full.Dispose()}
        $form.Bounds=New-Object Drawing.Rectangle(-10000,-10000,350,760);Render
    }
    $bitmap=New-Object Drawing.Bitmap(350,760)
    try {$form.DrawToBitmap($bitmap,(New-Object Drawing.Rectangle(0,0,350,760)));$bitmap.Save((Join-Path $root 'build-output\sidebar-preview.png'))}finally{$bitmap.Dispose()}
    $type.GetField('expanded',$flags).SetValue($form,$true);Render
    Check ((Field 'checks').Visible -and (Field 'checks').Bottom -le (Field 'content').Height) 'Expanded checks remain reachable within scroll content'
    $values['sell_ready']='1';$values['buy_ready']='1';Render
    Check ((Field 'sell').Enabled -and (Field 'buy').Enabled) 'Fresh ready quotes enable manual review'
    Render
    $script:refreshLayouts=0;$script:refreshTextChanges=0
    $content=Field 'content';$checksControl=Field 'checks'
    $content.add_Layout({$script:refreshLayouts++})
    $checksControl.add_TextChanged({$script:refreshTextChanges++})
    $firstWatchRow=$watch.Items[0]
    for($iteration=0;$iteration -lt 100;$iteration++){Render;$type.GetMethod('UpdateWatch',$flags).Invoke($form,@()) | Out-Null}
    Check ($script:refreshLayouts -eq 0 -and $script:refreshTextChanges -eq 0) '100 unchanged refreshes avoid layout and checks text replacement'
    Check ([object]::ReferenceEquals($firstWatchRow,$watch.Items[0])) 'Refresh retains existing Market Watch rows'
    $values['confirm']='1';$values['confirm_title']='BUY XAUUSD - review before entry';$values['confirm_plan']='Entry 4120.56 | SL 4089.87 | TP 4149.06 | 0.10 lots | 1.0% risk';$values['confirm_warning']='I acknowledge this plan and its risk.'
    Render
    Check (!(Field 'sell').Enabled -and (Field 'yes').Visible -and (Field 'review').Visible -and !(Field 'stats').Visible) 'Pending review disables new entries and exposes acknowledgement'
    Check ((Field 'reviewLayer').Visible -and !(Field 'yes').Enabled -and !(Field 'riskAck').Checked) 'Review opens as a modal sheet with a fresh unchecked risk acknowledgement'
    (Field 'riskAck').Checked=$true;Render
    Check ((Field 'yes').Enabled) 'Acknowledgement enables submission only while the broker quote remains fresh'
    $values['review']='second-review';Render
    Check (!(Field 'riskAck').Checked -and !(Field 'yes').Enabled) 'A different reviewed trade always requires a new acknowledgement'
    (Field 'riskAck').Checked=$true;$values['quote_valid']='0';Render
    Check (!(Field 'yes').Enabled) 'Acknowledgement cannot bypass stale quote protection'
    $values['quote_valid']='1';Render
    $type.GetField('fresh',$flags).SetValue($form,$false);Render
    Check (!(Field 'yes').Enabled -and !(Field 'buy').Enabled) 'Stale chart disables review and acknowledgement'
    $form.Bounds=New-Object Drawing.Rectangle(-10000,-10000,280,300);Render
    Check ($watch.Height -ge 90 -and $upper.AutoScroll) 'Short sidebar preserves Market Watch and scrolls review controls'
    $form.Bounds=New-Object Drawing.Rectangle(-10000,-10000,260,300);Render
    Check ((Field 'buy').Right -le $form.ClientSize.Width-14 -and (Field 'cancel').Right -le $form.ClientSize.Width-14) 'Minimum dock width keeps quote and confirmation controls inside sidebar'
    $hostForm=New-Object Windows.Forms.Form
    $otherForm=New-Object Windows.Forms.Form
    try {
        $hostForm.Bounds=New-Object Drawing.Rectangle(-8000,-8000,900,800);$hostForm.Show()
        $nativeFlags=[Reflection.BindingFlags]'Static,NonPublic'
        $dock=$type.GetMethod('DockBounds',$nativeFlags)
        foreach($origin in @((New-Object Drawing.Point(100,150)),(New-Object Drawing.Point(-1700,-900)))) {
            $workspace=New-Object Drawing.Rectangle(($origin.X+354),($origin.Y+90),540,750)
            $bounds=$dock.Invoke($null,@($origin,$workspace))
            Check ($bounds.X -eq 2 -and $bounds.Y -eq 90 -and $bounds.Width -eq 350 -and $bounds.Bottom -eq 840) 'Sidebar fills left column through Toolbox bottom on positive and negative screen coordinates'
            $native=New-Object Drawing.Rectangle(($origin.X+2),($origin.Y+590),892,250)
            $toolBounds=$type.GetMethod('ToolboxBounds',$nativeFlags).Invoke($null,@($origin,$native,($origin.X+354)))
            Check ($toolBounds.X -eq 354 -and $toolBounds.Y -eq 590 -and $toolBounds.Right -eq 894 -and $toolBounds.Bottom -eq 840) 'White Toolbox starts at chart edge and preserves its height and right edge'
        }
        $attach=$type.GetMethod('AttachToTerminal',$flags)
        $attach.Invoke($form,@($hostForm.Handle)) | Out-Null
        $form.Bounds=New-Object Drawing.Rectangle(2,90,350,500);$form.Show()
        [Windows.Forms.Application]::DoEvents()
        Check (!$form.TopLevel -and $type.GetMethod('GetParent',$nativeFlags).Invoke($null,@($form.Handle)) -eq $hostForm.Handle) 'Sidebar is an actual native child of terminal'
        Check ($type.GetMethod('GetAncestor',$nativeFlags).Invoke($null,@($form.Handle,[uint32]2)) -eq $hostForm.Handle) 'MT5 and sidebar share one Alt Tab root'
        $before=$form.PointToScreen([Drawing.Point]::Empty)
        $hostForm.Left+=77;$hostForm.Top+=31
        $after=$form.PointToScreen([Drawing.Point]::Empty)
        Check ($after.X-$before.X -eq 77 -and $after.Y-$before.Y -eq 31) 'Moving terminal moves sidebar immediately without timer'
        $visible=$type.GetMethod('IsWindowVisible',$nativeFlags)
        $hostForm.Hide()
        Check (!$visible.Invoke($null,@($form.Handle))) 'Hiding terminal hides its embedded sidebar'
        $hostForm.Show();$otherForm.Location=New-Object Drawing.Point(-6000,-6000);$otherForm.Show();$otherForm.Activate()
        [Windows.Forms.Application]::DoEvents()
        Check ($visible.Invoke($null,@($form.Handle))) 'Switching applications leaves child attached and ready on return'
        $handle=$form.Handle;$attach.Invoke($form,@($hostForm.Handle)) | Out-Null
        Check ($form.Handle -eq $handle -and $form.Visible) 'Repeated attachment preserves controls and visibility'
        $prefer=$type.GetMethod('PreferChart',$nativeFlags)
        Check ($prefer.Invoke($null,@($false,$false,$false))) 'A nonactive EA chart remains available for display after tiling'
        Check (!$prefer.Invoke($null,@($true,$false,$false))) 'Another inactive chart does not replace the displayed EA binding'
        Check ($prefer.Invoke($null,@($true,$false,$true))) 'Existing EA binding is preferred when a chart without AutoGuard is active'
        Check ($prefer.Invoke($null,@($true,$true,$false))) 'Active AutoGuard chart takes priority over fallback snapshots'
        $script:symbolOpens=0
        $symbolsItem=New-Object Windows.Forms.MenuItem('&Symbols...')
        $symbolsItem.Shortcut=[Windows.Forms.Shortcut]::CtrlU
        $symbolsItem.add_Click({$script:symbolOpens++})
        $nativeMenu=New-Object Windows.Forms.MainMenu
        [void]$nativeMenu.MenuItems.Add($symbolsItem)
        $hostForm.Menu=$nativeMenu
        $params=$type.GetProperty('CreateParams',$flags).GetValue($form,$null)
        Check (($params.ExStyle -band 0x02000000) -eq 0) 'Embedded sidebar avoids cross-process native chrome compositing'
        $hostMenuHandle=$type.GetMethod('GetMenu',$nativeFlags).Invoke($null,@($hostForm.Handle))
        $send=$type.GetMethod('SendMessageTimeout',$nativeFlags)
        $rectMemory=[Runtime.InteropServices.Marshal]::AllocHGlobal(16)
        try {
            [Runtime.InteropServices.Marshal]::Copy([int[]]@(0,0,350,500),0,$rectMemory,4)
            $sendArgs=[object[]]@($form.Handle,[uint32]0x0083,[IntPtr]::Zero,$rectMemory,[uint32]0,[uint32]200,[IntPtr]::Zero)
            $send.Invoke($null,$sendArgs) | Out-Null
            $clientRect=New-Object int[] 4
            [Runtime.InteropServices.Marshal]::Copy($rectMemory,$clientRect,0,4)
            Check (($clientRect -join ',') -eq '0,0,350,500') 'Native non-client calculation cannot reserve a duplicate menu row'
            $paintArgs=[object[]]@($form.Handle,[uint32]0x0085,[IntPtr]1,[IntPtr]::Zero,[uint32]0,[uint32]200,[IntPtr]::Zero)
            $send.Invoke($null,$paintArgs) | Out-Null
            $paintResult=$paintArgs[6]
            Check ($paintResult -eq [IntPtr]::Zero) 'Embedded panel consumes native menu/frame painting'
        } finally {[Runtime.InteropServices.Marshal]::FreeHGlobal($rectMemory)}
        Check ($type.GetMethod('GetMenu',$nativeFlags).Invoke($null,@($hostForm.Handle)) -eq $hostMenuHandle -and $hostMenuHandle -ne [IntPtr]::Zero) 'MT5 host menu remains intact after sidebar chrome messages'
        $bar=Field 'marketBar'
        $plus=New-Object Windows.Forms.MouseEventArgs([Windows.Forms.MouseButtons]::Left,1,($bar.Width-16),16,0)
        $bar.GetType().GetMethod('OnMouseDown',$flags).Invoke($bar,@($plus.psobject.BaseObject)) | Out-Null
        [Windows.Forms.Application]::DoEvents()
        Check ($script:symbolOpens -eq 1 -and $form.Visible) 'Market Watch plus opens native Symbols command and keeps AutoGuard visible'
        $type.GetField('fresh',$flags).SetValue($form,$false);Render
        Check ($form.Visible -and !(Field 'buy').Enabled -and !(Field 'yes').Enabled) 'Display fallback stays visible with manual entry and confirmation disabled'
        $attach.Invoke($form,@($otherForm.Handle)) | Out-Null;$form.Show()
        Check ($type.GetMethod('GetParent',$nativeFlags).Invoke($null,@($form.Handle)) -eq $otherForm.Handle) 'Sidebar can rebind to a replacement terminal root'
        $form.Hide()
    } finally {$hostForm.Dispose();$otherForm.Dispose()}
} finally {$form.Close();$form.Dispose()}






