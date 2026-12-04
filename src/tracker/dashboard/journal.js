/* Journal annotations remain separate from broker-deal records. */
const journalDrafts=new Map(), journalExpanded=new Set(), journalSeen=new Set();
window.renderJournal = function(data, login, host, cent) {
  let section=host.querySelector(':scope > .journal-section');
  if(!section || section.dataset.login!==String(login)) {
    section=document.createElement('section');section.className='journal-section';section.dataset.login=String(login);
    const title=document.createElement('h2');title.textContent='Trade explanations & next steps';section.append(title,document.createElement('p'));
    host.replaceChildren(section);
  }
  const stats=section.children[1], previous=new Map(Array.from(section.querySelectorAll(':scope > .journal-card')).map(card=>[card.dataset.key,card]));
  stats.textContent=(data.setups||[]).map(s=>`${s.setup}: n=${s.n}, expectancy ${s.expectancy_r==null?'unknown':s.expectancy_r.toFixed(2)} R (${s.r_samples} risk records), wins ${s.win_rate.toFixed(1)}%, adherence ${s.adherence_percent==null?'unknown':s.adherence_percent.toFixed(1)+'%'} (${s.adherence_samples} reviewed)`).join(' · ');
  let position=stats.nextSibling;
  for(const t of data.trades||[]) {
    const key=`${login}.${t.id}`,draft=journalDrafts.get(key)||t;
    const signature=JSON.stringify([Boolean(cent),t]),old=previous.get(key);
    previous.delete(key);
    const focused=document.activeElement;
    if(old&&(old._trade===signature||(['INPUT','SELECT','TEXTAREA'].includes(focused?.tagName)&&old.contains(focused)))) {
      if(old!==position)section.insertBefore(old,position);
      position=old.nextSibling;continue;
    }
    const details=document.createElement('details'), summary=document.createElement('summary');
    const money=v=>cent&&typeof v==='number'?v/100:v;
    summary.textContent=`#${t.id} ${t.symbol} ${(t.side||'').toUpperCase()} · ${t.net>0?'Win':t.net<0?'Loss':'Flat'} ${money(Number(t.net)).toFixed(2)}${t.setup&&t.setup!=='Unclassified'?' · '+t.setup:''} · ${t.exit_reason||t.reason||'Exit unrecorded'}`;
    details.className='journal-card';
    details.dataset.key=key;details._trade=signature;
    details.append(summary);
    if(!journalSeen.has(key)) {journalSeen.add(key);if((data.trades||[]).indexOf(t)===0)journalExpanded.add(key);}
    details.open=journalExpanded.has(key);
    details.ontoggle=()=>details.open?journalExpanded.add(key):journalExpanded.delete(key);
    const review=t.review;
    if(review) {
      const intro=document.createElement('p');intro.className='journal-overview';intro.textContent=review.overview;details.append(intro);
      const narrative=document.createElement('div');narrative.className='journal-narrative';
      for(const [heading,lines] of [[review.outcome==='win'?'Why it won & what worked':review.outcome==='loss'?'Why it lost & what to review':'What happened',review.explanation],['Next move to improve',review.next_steps]]) {
        const block=document.createElement('div'),h=document.createElement('h3');h.textContent=heading;block.append(h);
        const list=document.createElement('ul');for(const line of lines||[]){const li=document.createElement('li');li.textContent=line;list.append(li);}block.append(list);narrative.append(block);
      }
      details.append(narrative);
      const caveat=document.createElement('p');caveat.className='journal-limits';caveat.textContent=(review.limitations||[]).join(' ');details.append(caveat);
    }
    const technical=document.createElement('details');technical.className='journal-technical';
    const technicalTitle=document.createElement('summary');technicalTitle.textContent='Execution data & original plan';technical.append(technicalTitle);
    const fmt=v=>typeof v==='number'&&Number.isFinite(v)?v.toLocaleString(undefined,{maximumFractionDigits:5}):v??'not recorded';
    const plan=document.createElement('p');
    plan.textContent=`Original entry ${fmt(t.original_entry)}, SL ${fmt(t.original_stop)}, TP ${fmt(t.original_target)}, risk ${fmt(money(t.initial_risk??t.risk))}, distance ${fmt(t.risk_distance)}. Spread ${fmt(t.entry_spread)} price units; round-trip commission ${fmt(money(t.commission_per_lot))} account currency/lot. Source: ${t.plan_source||'legacy unknown'}. MAE/MFE: price ${fmt(t.mae_price)} / ${fmt(t.mfe_price)}, money ${fmt(money(t.mae_money))} / ${fmt(money(t.mfe_money))}, initial R ${fmt(t.mae_r)} / ${fmt(t.mfe_r)}. Ticks ${t.excursion_tick_count??'—'}, observed span ${t.excursion_coverage==null?'—':(100*t.excursion_coverage).toFixed(1)+'%'}, maximum observed gap ${t.excursion_max_gap_ms??'—'} ms. ${t.excursion_source||'Excursions unavailable'}`;
    technical.append(plan);details.append(technical);
    const form=document.createElement('div');form.className='journal-review-form';
    const setup=document.createElement('input');setup.className='in';setup.value=draft.setup||'Unclassified';setup.maxLength=80;setup.setAttribute('aria-label','Setup type');
    const confidence=document.createElement('select');confidence.setAttribute('aria-label','Confidence');
    for(let i=0;i<=5;i++)confidence.add(new Option(i?`Confidence ${i}/5`:'Confidence unknown',String(i)));
    confidence.value=String(draft.confidence||0);
    const adherence=document.createElement('select');adherence.setAttribute('aria-label','Plan adherence');
    for(const [label,value] of [['Adherence unknown','unknown'],['Followed plan','yes'],['Did not follow plan','no']])adherence.add(new Option(label,value));
    adherence.value=draft.followed_plan==null?'unknown':draft.followed_plan?'yes':'no';
    const remember=()=>journalDrafts.set(key,{setup:setup.value,confidence:Number(confidence.value),followed_plan:adherence.value==='unknown'?null:adherence.value==='yes'});
    setup.oninput=remember;confidence.onchange=remember;adherence.onchange=remember;
    const button=document.createElement('button');button.className='btn';button.textContent='Save review';
    button.onclick=async()=>{
      button.disabled=true;
      try {
        const response=await fetch('/api/journal',{method:'POST',headers:{'Content-Type':'application/json','X-AutoGuard':'1'},body:JSON.stringify({account_id:login,id:t.id,setup:setup.value,confidence:Number(confidence.value),followed_plan:adherence.value==='unknown'?null:adherence.value==='yes'})});
        const result=await response.json();if(!response.ok)throw Error(result.error || 'Save failed');
        journalDrafts.delete(key);
        button.textContent='Saved';
      } catch(e) {button.textContent=e.message;} finally {button.disabled=false;}
    };
    for(const [label,control] of [['Setup',setup],['Confidence',confidence],['Plan adherence',adherence]]) {const field=document.createElement('label');field.textContent=label;field.append(control);form.append(field);}
    form.append(button);details.append(form);
    if(old){if(old===position)position=old.nextSibling;old.remove();}
    section.insertBefore(details,position);position=details.nextSibling;
  }
  previous.forEach(card=>card.remove());
  let empty=section.querySelector('.journal-empty');
  if(!(data.trades||[]).length){if(!empty){empty=document.createElement('p');empty.className='journal-empty';empty.textContent='Trade explanations will appear after your first closed trade.';section.append(empty);}}else if(empty)empty.remove();
};
