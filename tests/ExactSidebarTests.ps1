param([switch]$FreshProfile)
$ErrorActionPreference='Stop'
$env:AUTOGUARD_WEBVIEW_PREVIEW='1'
$env:AUTOGUARD_WEBVIEW_DATA=Join-Path (Split-Path -Parent $PSScriptRoot) 'build-output\exact-webview-profile'
if($FreshProfile){$env:AUTOGUARD_WEBVIEW_DATA+='-'+[guid]::NewGuid().ToString('N')}
$root=Split-Path -Parent $PSScriptRoot
$evidence=Join-Path $root 'build-output'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$assembly=[Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Join-Path $root 'build-output\AutoGuard-staging.exe')))
$type=$assembly.GetType('AutoGuard.SidebarForm');$flags=[Reflection.BindingFlags]'Instance,NonPublic'
$form=[Activator]::CreateInstance($type,[Reflection.BindingFlags]'Instance,Public,NonPublic',$null,[object[]]@($null),$null)
$values=New-Object 'System.Collections.Generic.Dictionary[string,string]'
$fixture=@{symbol='EURUSD';timeframe='M15';account='DEMO';bid='1.08472';ask='1.08480';quote_valid='1';connected='1';quote_age='0.3';quote_time='1000';history='2000 / 2000 closed candles';support='1.08261 - 1.08304';resistance='1.08512 - 1.08548';sessions='LONDON';sell_ready='1';buy_ready='1';sell_size='0.18 lots | 1.0% risk';buy_size='0.18 lots | 1.0% risk';sell_plan='SL 1.08641 | TP 1.08134';buy_plan='SL 1.08168 | TP 1.09104';sell_distance='SL 169 pts | TP 338 pts';buy_distance='SL 312 pts | TP 624 pts';sell_checks='OK: Fresh broker quote | OK: Supporting resistance and completed-candle ATR | OK: Sizing, margin and broker limits | OK: Occupancy, loss streak and duplicate safeguards';buy_checks='OK: Fresh broker quote | OK: Supporting zone and completed-candle ATR | OK: Sizing, margin and broker limits';spread_points='8';risk_percent='1.0';risk_regime='NORMAL';currency='USD';balance='25000.00';equity='25041.00';risk_budget='250.00';watch_count='6';watch_0="EURUSD`t1.08472`t1.08480`t8`t-0.06%";watch_1="GBPUSD`t1.26714`t1.26725`t11`t+0.12%";watch_2="USDJPY`t149.324`t149.337`t13`t+0.18%";watch_3="XAUUSD`t2318.42`t2318.71`t29`t-0.21%";watch_4="US500`t5347.6`t5348.1`t5`t+0.31%";watch_5="BTCUSD`t67842`t67861`t19`t+0.44%";zone_count='4';zone_0='Resistance 1.08512 - 1.08548 | SWING | 2026.10.09 16:30';zone_1='Resistance 1.08702 - 1.08731 | OB | 2026.10.08 02:30';zone_2='Support 1.08261 - 1.08304 | SWING | 2026.10.08 17:30';zone_3='Support 1.07988 - 1.08042 | SWING | 2026.09.20 13:00'}
foreach($pair in $fixture.GetEnumerator()){$values[$pair.Key]=$pair.Value}
$protection=$assembly.GetType('AutoGuard.Protection')
$values['protocol']=[string]$protection.GetField('Protocol').GetRawConstantValue()
$values['rules']=[string]$protection.GetField('Rules').GetRawConstantValue()
$type.GetField('state',$flags).SetValue($form,$values);$type.GetField('fresh',$flags).SetValue($form,$true)
function Render {$type.GetMethod('Render',$flags).Invoke($form,@()) | Out-Null;$type.GetMethod('UpdateWatch',$flags).Invoke($form,@()) | Out-Null}

function WaitTask($task) {
    $limit=[DateTime]::UtcNow.AddSeconds(25)
    while(!$task.IsCompleted -and [DateTime]::UtcNow -lt $limit){[Windows.Forms.Application]::DoEvents();Start-Sleep -Milliseconds 30}
    if(!$task.IsCompleted){throw 'WebView task timed out'}
    if($task.IsFaulted){throw $task.Exception}
}
try {
    $form.Bounds=New-Object Drawing.Rectangle(20,20,610,884)
    $type.GetField('refresh',$flags).GetValue($form).Stop()
    $form.Show();Render
    $web=$type.GetField('webSurface',$flags).GetValue($form)
    $webType=$web.GetType();$browser=$webType.GetField('browser',$flags).GetValue($web)
    if(!$webType.GetField('ready',$flags).GetValue($web) -and $web.Visible){throw 'Loading browser covered the native fallback'}
    $limit=[DateTime]::UtcNow.AddSeconds(25)
    while(!$webType.GetField('ready',$flags).GetValue($web) -and [DateTime]::UtcNow -lt $limit){[Windows.Forms.Application]::DoEvents();Start-Sleep -Milliseconds 50}
    if(!$webType.GetField('ready',$flags).GetValue($web)){throw 'Exact WebView failed to initialize'}
    if(!$web.Visible){throw 'Ready browser did not replace the native fallback'}
    Write-Output 'PASS Browser startup preserves fallback until the page is ready'
    function JS($script){$task=$browser.CoreWebView2.ExecuteScriptAsync($script);WaitTask $task;return $task.Result}
    function CheckJS($script,$name){$result=JS $script;if($result -ne 'true'){throw ($name+': '+$result)};Write-Output ('PASS '+$name)}
    function WaitUI($milliseconds){$until=[DateTime]::UtcNow.AddMilliseconds($milliseconds);while([DateTime]::UtcNow -lt $until){[Windows.Forms.Application]::DoEvents();Start-Sleep -Milliseconds 10}}
    function Capture($name){$stream=[IO.File]::Create((Join-Path $evidence $name));try{$task=$webType.GetMethod('CaptureImage').Invoke($web,@($stream));WaitTask $task}finally{$stream.Dispose()}}
    Render;JS 'new Promise(r=>setTimeout(r,200))' | Out-Null
    CheckJS "document.querySelector('.price').textContent==='1.08472' && document.querySelector('.instrument strong').textContent==='EURUSD'" 'Real quote snapshot reaches reference DOM'
    CheckJS "getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()==='#101113' && getComputedStyle(document.querySelector('.tabs')).height==='38px'" 'Console palette and usable tab height applied'
    CheckJS "(()=>{const c=document.querySelector('#globe');return c && c.width>0 && c.height>0 && c.getAttribute('aria-hidden')==='true' && getComputedStyle(c).pointerEvents==='none' && !!document.querySelector('#motionToggle')})()" 'Decorative globe renders without intercepting trading controls'
    if($FreshProfile){
        CheckJS "document.querySelector('#motionToggle').getAttribute('aria-pressed')==='true' && document.querySelector('#console').classList.contains('effects-paused')" 'New installation defaults to stationary graphics'
        JS "window.idleGlobe=document.querySelector('#globe').toDataURL();window.idleWatch=document.querySelector('#watchAtmosphere').toDataURL()" | Out-Null
        WaitUI 500
        CheckJS "document.querySelector('#globe').toDataURL()===window.idleGlobe && document.querySelector('#watchAtmosphere').toDataURL()===window.idleWatch" 'Both decorative canvases remain pixel-stable while idle by default'
    }
    JS "(()=>{const b=document.querySelector('#motionToggle');if(b.getAttribute('aria-pressed')==='true'&&!b.disabled)b.click();window.globeBefore=document.querySelector('#globe').toDataURL()})()" | Out-Null
    WaitUI 450
    CheckJS "document.querySelector('#globe').toDataURL()!==window.globeBefore" 'Optional globe animates when enabled'
    JS "document.querySelector('#motionToggle').click();window.pausedGlobe=document.querySelector('#globe').toDataURL()" | Out-Null
    WaitUI 450
    CheckJS "document.querySelector('#globe').toDataURL()===window.pausedGlobe && document.querySelector('#motionToggle').getAttribute('aria-label').includes('Resume')" 'Pause freezes actual canvas pixels and exposes keyboard resume control'
    JS "document.querySelector('#motionToggle').click()" | Out-Null
    $motionTask=$browser.CoreWebView2.CallDevToolsProtocolMethodAsync('Emulation.setEmulatedMedia','{"features":[{"name":"prefers-reduced-motion","value":"reduce"}]}');WaitTask $motionTask;WaitUI 100
    JS "window.reducedGlobe=document.querySelector('#globe').toDataURL()" | Out-Null
    WaitUI 400
    CheckJS "document.querySelector('#globe').toDataURL()===window.reducedGlobe && document.querySelector('#motionToggle').disabled" 'System reduced motion freezes globe and disables continuous effects'
    $motionTask=$browser.CoreWebView2.CallDevToolsProtocolMethodAsync('Emulation.setEmulatedMedia','{"features":[]}');WaitTask $motionTask;WaitUI 100
    CheckJS "document.querySelector('.instrument .asset-icon').naturalWidth===48 && document.querySelectorAll('.watch-row .asset-icon').length===6 && Array.from(document.querySelectorAll('.watch-row .asset-icon')).every(i=>i.naturalWidth===48)" 'Original instrument icons render in header and every Market Watch row'
    JS "document.querySelector('#marketSearch').value='  xauusd  ';document.querySelector('#marketSearch').dispatchEvent(new Event('input'))" | Out-Null
    CheckJS "Array.from(document.querySelectorAll('.watch-row')).filter(r=>r.getClientRects().length).map(r=>r.dataset.symbol).join(',')==='XAUUSD' && Array.from(document.querySelectorAll('.watch-row[hidden]')).every(r=>getComputedStyle(r).display==='none')" 'Lowercase trimmed search hides unrelated symbols in rendered layout'
    $values['watch_3']="XAUUSD`t2318.43`t2318.72`t29`t-0.20%";Render;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    CheckJS "Array.from(document.querySelectorAll('.watch-row')).filter(r=>r.getClientRects().length).map(r=>r.dataset.symbol).join(',')==='XAUUSD' && document.querySelector('[data-symbol=XAUUSD]').children[1].textContent==='2318.43'" 'Live broker refresh retains filtering and updates matching quote'
    JS "document.querySelector('#marketSearch').value='zz-no-match';document.querySelector('#marketSearch').dispatchEvent(new Event('input'))" | Out-Null
    CheckJS "Array.from(document.querySelectorAll('.watch-row')).every(r=>!r.getClientRects().length)" 'Unmatched search leaves no unrelated rows visible or clickable'
    JS "document.querySelector('#marketSearch').value='';document.querySelector('#marketSearch').dispatchEvent(new Event('input'))" | Out-Null
    CheckJS "Array.from(document.querySelectorAll('.watch-row')).filter(r=>r.getClientRects().length).length===6" 'Clearing search restores all broker symbols'
    CheckJS "document.querySelector('.sell .trace').getAttribute('d')==='M0 21 L220 21' && document.querySelector('.sell .sample-state').textContent.includes('waiting for ticks')" 'First broker quote immediately draws a labelled price-level line'
    for($tick=1;$tick -le 18;$tick++) {
        $values['quote_time']=(1000+$tick).ToString();$price=1.08472+[Math]::Sin($tick*0.7)*0.00006
        $values['bid']=$price.ToString('F5',[Globalization.CultureInfo]::InvariantCulture);$values['ask']=($price+0.00008).ToString('F5',[Globalization.CultureInfo]::InvariantCulture);Render
    }
    $values['bid']='1.08472';$values['ask']='1.08480';Render;JS 'new Promise(r=>setTimeout(r,150))' | Out-Null
    CheckJS "document.querySelector('.sell .trace').getAttribute('d').split('L').length===19 && document.querySelector('.buy .trace').getAttribute('d').split('L').length===19" 'Both quote cards draw the observed broker samples'
    $before=@($type.GetField('bidHist',$flags).GetValue($form)).Count;Render
    if(@($type.GetField('bidHist',$flags).GetValue($form)).Count -ne $before){throw 'Repeated render invented quote samples'}
    Write-Output 'PASS Same quote timestamp does not invent another sample'
    JS "window.sparkWrites=0;window.sparkObserver=new MutationObserver(records=>window.sparkWrites+=records.length);document.querySelectorAll('.micro .trace').forEach(p=>window.sparkObserver.observe(p,{attributes:true,attributeFilter:['d']}))" | Out-Null
    for($poll=0;$poll -lt 30;$poll++){Render;WaitUI 10}
    CheckJS "window.sparkWrites===0" 'Thirty unchanged snapshots do not rewrite graph paths or clear the graphs'
    JS 'window.sparkObserver.disconnect()' | Out-Null
    $values['quote_valid']='0';Render;JS 'new Promise(r=>setTimeout(r,150))' | Out-Null
    CheckJS "document.querySelector('.sell .trace').getAttribute('d').split('L').length===19 && document.querySelector('.sell .sample-state').textContent.includes('Last available') && document.querySelector('[data-review=sell]').disabled" 'Stale quote keeps labelled real chart history while entry remains disabled'
    $values['quote_valid']='1';Render;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    foreach($width in @(350,540,610,720)) {
        $form.Width=$width;[Windows.Forms.Application]::DoEvents()
        JS 'new Promise(r=>setTimeout(r,150))' | Out-Null
        JS "document.querySelector('[data-tab=trade]').click()" | Out-Null
        CheckJS "(()=>{const b=document.querySelector('#accountsLogin'),r=b.getBoundingClientRect();return b.textContent==='Accounts'&&getComputedStyle(b).display!=='none'&&r.left>=0&&r.right<=innerWidth&&r.height>=36})()" 'Accounts remains reachable at every dock width'
        CheckJS "(()=>{const v=document.querySelector('.quote-board');return v.scrollWidth<=v.clientWidth+1 && !document.querySelector('.manual-fields')})()" 'Quoteboard stays aligned without upfront inputs or horizontal overflow'
        foreach($tab in @('trade','zones','checks','info')) {
            JS ("document.querySelector('[data-tab="+ $tab +"]').click()") | Out-Null
            Capture ('sidebar-exact-'+$tab+'-'+$width+'.png')
        }
        JS "document.querySelector('[data-tab=trade]').click()" | Out-Null
        CheckJS "(()=>{const sell=document.querySelector('.sell .price').getBoundingClientRect(),buy=document.querySelector('.buy .price').getBoundingClientRect(),spread=document.querySelector('.spread-axis').getBoundingClientRect();return sell.top===buy.top&&sell.right<=buy.left&&spread.top>sell.bottom&&spread.width>0&&getComputedStyle(document.querySelector('.watch-head span:last-child')).display!=='none'})()" 'Bid, ask, spread and price change remain visible at this dock width'
    }
    CheckJS "document.querySelectorAll('#view-zones .zone-row').length===4" 'All active merged zones displayed'
    CheckJS "!document.querySelector('.research').textContent.includes('Quota reached') && !document.querySelector('.research').textContent.includes('18 min')" 'Prototype research states excluded'
    $values['symbol']='GBPUSD';Render;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    CheckJS "document.querySelector('.sell .trace').getAttribute('d')==='M0 21 L220 21' && document.querySelector('.instrument strong').textContent==='GBPUSD'" 'Symbol change clears the previous instrument chart samples'
    $values['quote_time']='1020';Render;$values['timeframe']='H1';Render;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    CheckJS "document.querySelector('.sell .trace').getAttribute('d')==='M0 21 L220 21'" 'Timeframe change resets quote charts'
    $values['symbol']='EURUSD';$values['timeframe']='M15';Render
    $form.Width=610
    $values['confirm']='1';$values['session']='synthetic';$values['review']='preview-only';$values['confirm_title']='BUY EURUSD - review before entry';$values['confirm_plan']='Entry 1.08480 | SL 1.08168 | TP 1.09104 | 0.18 lots | 1.0% risk';$values['confirm_warning']='Slippage, gaps and costs can exceed planned loss.';Render
    JS 'new Promise(r=>setTimeout(r,150))' | Out-Null
    CheckJS "document.querySelector('#reviewModal').classList.contains('open') && !document.querySelector('#riskAck').checked && document.querySelector('#confirmTrade').disabled" 'New review opens with fresh unchecked acknowledgement'
    CheckJS "document.querySelector('#reviewSl').textContent==='1.08168' && document.querySelectorAll('.review-data b')[3].textContent==='0.18 lots'" 'Reviewed broker SL and volume preserved in modal'
    JS "document.querySelector('#riskAck').click()" | Out-Null
    JS 'new Promise(r=>setTimeout(r,150))' | Out-Null
    CheckJS "document.querySelector('#riskAck').checked && !document.querySelector('#confirmTrade').disabled" 'Acknowledgement enables existing host confirmation gate'
    Capture 'sidebar-exact-review-610.png'
    $values['review']='preview-new';Render;JS 'new Promise(r=>setTimeout(r,150))' | Out-Null
    CheckJS "!document.querySelector('#riskAck').checked && document.querySelector('#confirmTrade').disabled" 'Replacement review resets acknowledgement'
    $type.GetField('fresh',$flags).SetValue($form,$false);Render;JS 'new Promise(r=>setTimeout(r,150))' | Out-Null
    CheckJS "document.querySelector('#riskAck').disabled && document.querySelector('#confirmTrade').disabled" 'Stale snapshot disables manual confirmation'
    $commands=Join-Path $evidence 'exact-command-fixture';[IO.Directory]::CreateDirectory($commands) | Out-Null
    foreach($oldCommand in Get-ChildItem -LiteralPath $commands -Filter 'cmd-*.txt' -File) {Remove-Item -LiteralPath $oldCommand.FullName}
    $type.GetField('dataDir',$flags).SetValue($form,$commands);$values['chart']='42';$values['snapshot']='snapshot-preview'
    $type.GetField('fresh',$flags).SetValue($form,$true);Render;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    JS "window.chrome.webview.postMessage({action:'confirm',value:'',key:'synthetic|preview-new'})" | Out-Null;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    if(@(Get-ChildItem $commands -Filter 'cmd-*.txt').Count){throw 'Unacknowledged bridge command was accepted'}
    Write-Output 'PASS Direct bridge confirmation cannot bypass acknowledgement'
    JS "document.querySelector('#riskAck').click()" | Out-Null;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    JS "document.querySelector('#confirmTrade').click();window.chrome.webview.postMessage({action:'confirm',value:'',key:'synthetic|preview-new'})" | Out-Null;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    $files=@(Get-ChildItem $commands -Filter 'cmd-*.txt')
    if($files.Count -ne 1){throw ('Expected exactly one guarded command, got '+$files.Count)}
    $lines=Get-Content $files[0].FullName
    if($lines[0] -ne 'confirm' -or $lines[1] -ne 'synthetic' -or $lines[2] -ne 'preview-new' -or $lines[3] -ne 'snapshot-preview'){throw 'Existing execution command contract changed'}
    Remove-Item -LiteralPath $files[0].FullName
    Write-Output 'PASS Acknowledged confirmation uses original session/review/snapshot command and rejects duplicate'
    $values['review']='edit-start';$values['buy_sl_input']='1.08168';$values['sell_sl_input']='1.08641';$values['risk_percent']='1.0'
    $values['buy_sl_recommendation']='1.08150';$values['sell_sl_recommendation']='1.08660';$values['confirm_sl_recommendation']='1.08150';$values['confirm_sl_recommendation_reason']='Nearest support - completed ATR'
    $type.GetField('fresh',$flags).SetValue($form,$true);Render;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    CheckJS "document.querySelector('#buyStopBaseline').textContent.includes('1.08150') && document.querySelector('#sellStopBaseline').textContent.includes('1.08660') && document.querySelector('#reviewBaseline').textContent.includes('1.08150') && document.querySelector('#reviewSl').textContent==='1.08168'" 'Recommendations visible for each side and reviewed trade without overwriting user SL'
    CheckJS "!document.querySelector('#useReviewBaseline') && !document.querySelector('#usebuyBaseline') && !document.querySelector('#usesellBaseline') && document.querySelector('#reviewStopInput').value==='1.08168'" 'Recommendations are display-only and have no input adoption controls'
    $values['buy_sl_recommendation']='1.08000';$values['confirm_sl_recommendation']='1.08000';Render;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    CheckJS "!document.querySelector('#buyStopInput') && !document.querySelector('#sellStopInput') && document.querySelector('#reviewStopInput').value==='1.08168' && document.querySelector('#reviewSl').textContent==='1.08168'" 'Changing recommendation never edits user inputs or reviewed SL'
    if(@(Get-ChildItem $commands -Filter 'cmd-*.txt').Count){throw 'Recommendation update sent an execution command'}
    JS "document.querySelector('#reviewStopInput').value='1.08200';document.querySelector('#reviewStopInput').dispatchEvent(new Event('input'))" | Out-Null
    JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    CheckJS "!document.querySelector('#riskAck').checked && document.querySelector('#riskAck').disabled && document.querySelector('#confirmTrade').disabled" 'Typing a stop edit invalidates old acknowledgement immediately'
    JS "document.querySelector('#applyReviewStop').click()" | Out-Null;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    $files=@(Get-ChildItem $commands -Filter 'cmd-*.txt');if($files.Count -ne 1){throw 'Stop edit command missing'}
    $lines=Get-Content $files[0].FullName
    if($lines[0] -ne 'parameters' -or $lines[4] -ne '1.08200|1.08641|1'){throw 'Entered stop text was changed during transport'}
    Remove-Item -LiteralPath $files[0].FullName
    $values['review']='edited-stop';$values['buy_sl_input']='1.08200';$values['confirm_plan']='Entry 1.08480 | SL 1.08200 | TP 1.09040 | 0.20 lots | 1.0% risk'
    $type.GetField('fresh',$flags).SetValue($form,$true);Render;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    CheckJS "document.querySelector('#reviewSl').textContent==='1.08200' && document.querySelector('#reviewTp').textContent==='1.09040' && !document.querySelector('#riskAck').checked && !document.querySelector('#riskAck').disabled && document.querySelector('#confirmTrade').disabled" 'Recalculated stop and 2R target require a fresh acknowledgement'
    JS "document.querySelector('#reviewStopInput').value='1.0820000001';document.querySelector('#reviewStopInput').dispatchEvent(new Event('input'));document.querySelector('#applyReviewStop').click()" | Out-Null
    JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    $files=@(Get-ChildItem $commands -Filter 'cmd-*.txt');if($files.Count -ne 1){throw 'Precise stop edit command missing'}
    if((Get-Content $files[0].FullName)[4] -ne '1.0820000001|1.08641|1'){throw 'Tiny fractional tick was changed by sidebar transport'}
    Remove-Item -LiteralPath $files[0].FullName
    Write-Output 'PASS Tiny fractional tick retains original price text for EA rejection'
    $values['confirm']='0';$values['buy_sl_input']='';$values['buy_ready']='0';$type.GetField('fresh',$flags).SetValue($form,$true);Render
    JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    JS "document.querySelector('[data-review=buy]').click()" | Out-Null
    JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    $files=@(Get-ChildItem $commands -Filter 'cmd-*.txt');if($files.Count -ne 1 -or (Get-Content $files[0].FullName)[0] -ne 'draft_buy'){throw 'BUY without stop did not request recommended draft'}
    Remove-Item -LiteralPath $files[0].FullName
    Write-Output 'PASS BUY without an entered stop requests an editable recommended draft'
    $type.GetField('fresh',$flags).SetValue($form,$true)
    $values['buy_sl_recommendation']='';$values['sell_sl_recommendation']='';Render;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    JS "document.querySelector('[data-review=sell]').click()" | Out-Null
    JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    $files=@(Get-ChildItem $commands -Filter 'cmd-*.txt');if($files.Count -ne 1 -or (Get-Content $files[0].FullName)[0] -ne 'draft_sell'){throw 'SELL did not request recommended chart draft'}
    Remove-Item -LiteralPath $files[0].FullName
    CheckJS "!document.querySelector('#buyStopInput') && !document.querySelector('#sellStopInput') && !document.querySelector('#applyParameters') && document.querySelector('#buyStopBaseline').textContent.includes('unavailable') && document.querySelector('.quote-guide').textContent.includes('2R')" 'Quoteboard has one-click plotting without upfront stop inputs; missing recommendations remain editable in review'
    JS 'document.activeElement.blur()' | Out-Null
    $values['buy_reason']='Invalid SL: BUY stop must be below entry; SELL stop above entry';$values['sell_ready']='0';$values['sell_reason']='NO_TRADE / POSITION_TOO_SMALL | SELL';$type.GetField('fresh',$flags).SetValue($form,$true);Render;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    CheckJS "!document.querySelector('#buyEntryReason').hidden && document.querySelector('#buyEntryReason').textContent.includes('below entry') && document.querySelector('#sellEntryReason').textContent.includes('minimum lot')" 'Actual entry blockers visible beside entry buttons'
    Write-Output 'PASS Both quote actions request recommended drafts, never confirmation or market orders'
    foreach($command in Get-ChildItem -LiteralPath $commands -Filter 'cmd-*.txt' -File){Remove-Item -LiteralPath $command.FullName}
    $values['confirm']='1';$values['review']='invalid-draft';$values['confirm_valid']='0';$values['confirm_reason']='NO_TRADE / POSITION_TOO_SMALL';$values['confirm_plan']='Entry 1.08480 | SL 1.08150 | TP 1.09140 | 0.00 lots | 1.0% risk';$values['buy_sl_input']='1.08150';$type.GetField('fresh',$flags).SetValue($form,$true);Render;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    CheckJS "document.querySelector('#reviewModal').classList.contains('open') && document.querySelector('#reviewStopInput').value==='1.08150' && document.querySelector('#confirmTrade').disabled && document.querySelector('#riskAck').disabled && document.querySelector('#reviewEditStatus').textContent.includes('POSITION_TOO_SMALL')" 'Invalid recommended size stays editable with submission disabled'
    JS "document.querySelector('#reviewStopInput').value='1.08250';document.querySelector('#reviewStopInput').dispatchEvent(new Event('input'))" | Out-Null
    WaitUI 100
    if(@(Get-ChildItem -LiteralPath $commands -Filter 'cmd-*.txt').Count){throw 'Typing SL sent an unconfirmed parameter command before Recalculate/Enter'}
    JS "document.querySelector('#reviewStopInput').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}))" | Out-Null
    WaitUI 150
    $files=@(Get-ChildItem $commands -Filter 'cmd-*.txt');if($files.Count -ne 1 -or (Get-Content $files[0].FullName)[0] -ne 'parameters' -or (Get-Content $files[0].FullName)[4] -ne '1.08250|1.08641|1'){throw 'Draft SL did not recalculate exact stop on Enter'}
    Remove-Item -LiteralPath $files[0].FullName
    $values['confirm_valid']='1';$values['review']='valid-draft';$values['buy_sl_input']='1.08250';$values['confirm_plan']='Entry 1.08480 | SL 1.08250 | TP 1.08940 | 0.21 lots | 1.0% risk';$type.GetField('fresh',$flags).SetValue($form,$true);Render;JS 'new Promise(r=>setTimeout(r,100))' | Out-Null
    CheckJS "document.querySelector('#reviewTp').textContent==='1.08940' && !document.querySelector('#riskAck').disabled && !document.querySelector('#riskAck').checked && document.querySelector('#confirmTrade').disabled" 'Recalculated draft shows new 2R TP and requires fresh acknowledgement'
    JS "document.querySelector('#reviewRiskInput').value='0.5';document.querySelector('#reviewRiskInput').dispatchEvent(new Event('input'))" | Out-Null;WaitUI 100
    if(@(Get-ChildItem -LiteralPath $commands -Filter 'cmd-*.txt').Count){throw 'Typing risk sent an unconfirmed parameter command before Recalculate/Enter'}
    JS "document.querySelector('#applyReviewStop').click()" | Out-Null;WaitUI 150
    $files=@(Get-ChildItem $commands -Filter 'cmd-*.txt');if($files.Count -ne 1 -or (Get-Content $files[0].FullName)[4] -ne '1.08250|1.08641|0.5'){throw 'Draft risk edit did not recalculate on Recalculate click'}
    foreach($command in $files){Remove-Item -LiteralPath $command.FullName}
    Write-Output 'PASS Draft SL and risk edits recalculate on Enter/Recalculate through guarded EA parameter commands'
    # Complete the risk-edit round trip before testing a subsequent chart gesture.
    # Without this broker response the bridge correctly preserves unfinished typing.
    $values['risk_input']='0.5';$values['review']='risk-edit-response';$values['confirm_plan']='Entry 1.08480 | SL 1.08250 | TP 1.08940 | 0.10 lots | 0.5% risk';Render;WaitUI 150
    $values['review']='chart-drag-buy';$values['buy_sl_input']='1.08220';$values['risk_input']='0.5';$values['confirm_plan']='Entry 1.08480 | SL 1.08220 | TP 1.09000 | 0.10 lots | 0.5% risk';Render;WaitUI 150
    CheckJS "document.querySelector('#reviewStopInput').value==='1.08220' && document.querySelector('#reviewSl').textContent==='1.08220' && document.querySelector('#reviewTp').textContent==='1.09000' && document.querySelector('#reviewRiskInput').value==='0.5' && !document.querySelector('#riskAck').checked && document.querySelector('#confirmTrade').disabled" 'Chart drag synchronizes SL input, SL summary, recalculated TP and risk; fresh acknowledgement required'
    $values['confirm_plan']='Entry 1.08480 | SL 1.08210 | TP 1.09020 | 0.09 lots | 0.5% risk';Render;WaitUI 150
    CheckJS "document.querySelector('#reviewStopInput').value==='1.08210'" 'Unedited SL field follows current reviewed chart price on refresh'
    JS "document.querySelector('#reviewStopInput').value='1.082123';document.querySelector('#reviewStopInput').dispatchEvent(new Event('input'))" | Out-Null
    Render;WaitUI 100
    CheckJS "document.querySelector('#reviewStopInput').value==='1.082123' && document.querySelector('#confirmTrade').disabled" 'Snapshot refresh preserves unfinished exact stop typing and keeps submission disabled'
    $values['review']='chart-drag-sell';$values['confirm_title']='SELL EURUSD - review before entry';$values['sell_sl_input']='1.08620';$values['confirm_plan']='Entry 1.08472 | SL 1.08620 | TP 1.08176 | 0.12 lots | 0.5% risk';Render;WaitUI 150
    CheckJS "document.querySelector('#reviewStopInput').value==='1.08620' && document.querySelector('#reviewTp').textContent==='1.08176' && !document.querySelector('#riskAck').checked && document.querySelector('#confirmTrade').disabled" 'SELL chart edit supersedes unfinished BUY typing and clears pending recalculation'
    WaitUI 600
    if(@(Get-ChildItem $commands -Filter 'cmd-*.txt').Count){throw 'Chart synchronization sent an unnecessary parameter or execution command'}
    Write-Output 'PASS Chart synchronization sends no parameter command or order'
    $values['review']='off-tick-chart-drag';$values['confirm_valid']='0';$values['confirm_reason']='Invalid SL: enter a price on the broker tick grid; AutoGuard will not move it';$values['sell_sl_input']='1.08620123';$values['confirm_plan']='Entry 1.08472 | SL 1.08620123 | TP 0.00000 | 0.00 lots | 0.5% risk';Render;WaitUI 150
    CheckJS "document.querySelector('#reviewModal').classList.contains('open') && document.querySelector('#reviewStopInput').value==='1.08620123' && document.querySelector('#reviewEditStatus').textContent.includes('broker tick grid') && document.querySelector('#confirmTrade').disabled && document.querySelector('#riskAck').disabled" 'Off-tick chart drag keeps exact SL review editable and explains correction while submission stays blocked'
    $values['review']='risk-display-screenshot';$values['confirm_valid']='1';$values['confirm_reason']='READY';$values['risk_percent']='1';$values['risk_input']='1';$values['risk_budget']='50.98';$values['balance']='5097.63';$values['currency']='USD'
    $values['confirm_plan']='Entry 4147.65 | SL 4166.78 | TP 4109.39 | 0.02 lots | 0.7505% risk | 1% cap';$values['confirm_actual_risk']='0.7505';$values['confirm_actual_loss']='38.26';$type.GetField('fresh',$flags).SetValue($form,$true);Render;WaitUI 150
    CheckJS "document.querySelectorAll('.review-data b')[4].textContent.includes('0.7505%') && document.querySelectorAll('.review-data b')[4].textContent.includes('38.26 USD') && document.querySelector('#formulaText').textContent.includes('1% of balance') && document.querySelector('#formulaText').textContent.includes('review budget (50.98 USD)') && document.querySelector('#formulaText').textContent.includes('below the cap') && document.querySelector('#reviewRiskInput').value==='1'" 'Review separates actual rounded cash and percent risk from editable one percent cap'
    $values['review']='risk-display-invalid';$values['confirm_valid']='0';Render;WaitUI 150
    CheckJS "document.querySelectorAll('.review-data b')[4].textContent==='--'" 'Invalid review cannot show stale actual risk'
    $values['draft']='live-draft';$values['review']='live-quote-1';$values['confirm_valid']='1';$values['confirm_title']='BUY XAUUSD - review before entry';$values['confirm_plan']='Entry 100.00 | SL 96.00 | TP 108.00 | 0.25 lots | 1.0000% risk | 1% cap';$values['confirm_actual_risk']='1.0000';$values['confirm_actual_loss']='100.00';$values['risk_budget']='100.00';$values['buy_sl_input']='96.00';$type.GetField('fresh',$flags).SetValue($form,$true);Render;WaitUI 150
    JS "document.querySelector('#riskAck').click()" | Out-Null;WaitUI 100
    CheckJS "document.querySelector('#riskAck').checked" 'Live draft can acknowledge its current market revision'
    JS "window.ackClears=0;window.ackDescriptor=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'checked');Object.defineProperty(document.querySelector('#riskAck'),'checked',{get(){return window.ackDescriptor.get.call(this)},set(v){if(this.checked&&!v)window.ackClears++;window.ackDescriptor.set.call(this,v)}})" | Out-Null
    $values['review']='live-quote-2';$values['confirm_plan']='Entry 99.00 | SL 96.00 | TP 105.00 | 0.33 lots | 0.9900% risk | 1% cap';$values['confirm_actual_risk']='0.9900';$values['confirm_actual_loss']='99.00';Render;WaitUI 150
    CheckJS "document.querySelector('#reviewEntry').textContent==='99.00' && document.querySelector('#reviewSl').textContent==='96.00' && document.querySelector('#reviewTp').textContent==='105.00' && parseFloat(document.querySelectorAll('.review-data b')[3].textContent)===0.33 && document.querySelector('#riskAck').checked && !document.querySelector('#confirmTrade').disabled" 'Live quote revision updates entry, increased lots and 2R TP while retaining chosen SL and acknowledgement with original lot ceiling'
    for($refreshIndex=0;$refreshIndex -lt 12;$refreshIndex++){$values['review']='live-refresh-'+$refreshIndex;Render;WaitUI 20}
    CheckJS "window.ackClears===0 && document.querySelector('#riskAck').checked" 'Repeated quote refreshes never transiently uncheck or blink acknowledgement'
    if($type.GetField('acknowledgedLots',$flags).GetValue($form) -ne .25){throw 'Quote refresh increased acknowledged volume ceiling'}
    if($type.GetField('reviewLayer',$flags).GetValue($form).Visible -or $form.Controls.GetChildIndex($web) -ne 0){throw 'Fallback panel overlays WebView during refresh'}
    Write-Output 'PASS Original acknowledged lot ceiling retained and fallback never overlays WebView'
    JS "document.querySelector('#reviewStopInput').value='96.123';document.querySelector('#reviewStopInput').dispatchEvent(new Event('input'))" | Out-Null
    $values['review']='live-quote-3';Render;WaitUI 100
    CheckJS "document.querySelector('#reviewStopInput').value==='96.123' && document.querySelector('#confirmTrade').disabled" 'Market refresh retains unfinished exact stop typing'
    JS "document.querySelector('#applyReviewStop').click()" | Out-Null;WaitUI 100
    $editCommands=@(Get-ChildItem -LiteralPath $commands -Filter 'cmd-*.txt' -File)
    if($editCommands.Count -ne 1 -or (Get-Content -LiteralPath $editCommands[0].FullName)[2] -ne 'live-draft'){throw 'Dynamic price updates discarded stable draft edit identity'}
    Remove-Item -LiteralPath $editCommands[0].FullName
    Write-Output 'PASS Exact typed edits use stable draft token despite market revision changes'
    $webType.GetMethod('Initialize',$flags).Invoke($web,@()) | Out-Null
    $webType.GetMethod('Initialize',$flags).Invoke($web,@()) | Out-Null
    WaitUI 150
    CheckJS "document.querySelector('#reviewModal').classList.contains('open')" 'Repeated handle initialization retains existing WebView page and environment'
    $hosts=@((New-Object Windows.Forms.Form),(New-Object Windows.Forms.Form))
    try {
        foreach($hostForm in $hosts){
            $hostForm.Location=New-Object Drawing.Point(-10000,-10000)
            $hostForm.ClientSize=New-Object Drawing.Size(1000,900);$hostForm.Show()
            $type.GetMethod('AttachToTerminal',$flags).Invoke($form,@($hostForm.Handle)) | Out-Null
            $form.Bounds=New-Object Drawing.Rectangle(2,2,610,880);$form.Show();WaitUI 150
            CheckJS "document.querySelector('#reviewModal').classList.contains('open') && document.querySelector('#reviewStopInput').value==='96.123'" 'Reparenting to a different terminal preserves browser content and exact draft input'
        }
        for($poll=0;$poll -lt 20;$poll++){$type.GetMethod('PauseDock',$flags).Invoke($form,@('Waiting for chart snapshot',[int]$PID)) | Out-Null}
        WaitUI 100
        if(!$form.Visible -or !$web.Visible){throw 'Missing snapshot hid the browser sidebar'}
        CheckJS "document.querySelector('#confirmTrade').disabled" 'Visible browser fallback disables confirmation during repeated missing snapshots'
    } finally {$form.Dispose();foreach($hostForm in $hosts){$hostForm.Dispose()}}
    Write-Output 'PASS Exact sidebar visual and bridge checks complete'
} finally {$form.Dispose()}





