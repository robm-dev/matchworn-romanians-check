const app = document.querySelector('#app');
const groups = ['Români', 'U19', 'U21', 'U23'];
const selected = new Set();
const initialGroup = new URLSearchParams(location.search).get('group');
let state, items, group = ({romanian: 'Români', u19: 'U19', u21: 'U21', u23: 'U23'})[initialGroup] ?? 'Toate', query = '', sort = 'end';
const esc = x => String(x ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = new Intl.NumberFormat('ro-RO', {style:'currency',currency:'EUR',maximumFractionDigits:0});
const money = n => n == null ? '—' : fmt.format(n);
const centsFmt = new Intl.NumberFormat('ro-RO',{style:'currency',currency:'EUR'});
const cents = n => n == null ? 'Necunoscut' : centsFmt.format(n/100);
const date = s => s ? new Date(s).toLocaleString('ro-RO',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Bucharest'}) : '—';
const title = (label, header, sub) => '<div class="intro"><div class="eyebrow">'+label+'</div><h1>'+header+'</h1><p class="muted">'+sub+'</p></div>';
const link = (href,label,primary=false) => '<a class="button '+(primary?'primary':'')+'" href="'+href+'">'+label+'</a>';
const detail = i => '#detail/'+encodeURIComponent(i.slug);
const https = value => typeof value === 'string' && value.startsWith('https://') ? value : '';
const tags = i => '<div class="tags">'+i.groups.map(g=>'<span class="tag">'+g+'</span>').join('')+'</div>';
const image = (i,cls='') => i.image ? '<img class="'+cls+'" src="'+esc(i.image)+'" alt="Tricou '+esc(i.player_name)+'" loading="lazy">' : '<span class="thumb" aria-label="Imagine indisponibilă"></span>';
const compareButton = i => '<button data-pick="'+esc(i.slug)+'" aria-pressed="'+selected.has(i.slug)+'">'+(selected.has(i.slug)?'✓ Selectat':'+ Compară')+'</button>';
const sorted = () => [...items].sort((a,b)=>String(a.end_date_utc).localeCompare(String(b.end_date_utc)));
const table = rows => rows.length ? '<div class="table"><table><thead><tr><th>Jucător / club</th><th>Liste</th><th>Ofertă observată</th><th>Închidere</th><th>Compară</th></tr></thead><tbody>'+rows.map(i=>'<tr><td><div class="person">'+image(i)+'<div><a href="'+detail(i)+'">'+esc(i.player_name)+'</a><br><small>'+esc(i.transfermarkt_team)+'</small></div></div></td><td>'+tags(i)+'</td><td class="money">'+money(i.current_bid_eur)+'</td><td>'+date(i.end_date_utc)+'</td><td>'+compareButton(i)+'</td></tr>').join('')+'</tbody></table></div>' : '<div class="table empty">Nicio licitație în această selecție.</div>';
function today(){
  const first=sorted().find(i=>i.groups.includes('Români')) || sorted()[0];
  const updated = state.reports.map(r=>r.checked_at).filter(Boolean).sort().at(-1);
  return title('MatchWorn Monitor','Astăzi','Ultimul raport MWS · '+date(updated))+
    '<div class="bento">'+(first?'<article class="tile hero"><div><small class="muted">Din rapoartele MWS</small><h2>'+esc(first.player_name)+'</h2><p class="muted">'+esc(first.event_name)+'</p><p>'+money(first.current_bid_eur)+'</p>'+link(detail(first),'Vezi tricoul',true)+'</div>'+image(first)+'</article>':'')+
    [['Licitații unice',items.length],['Tricouri ale românilor',items.filter(i=>i.groups.includes('Români')).length],['Liste monitorizate',state.lists.length],['Jucători în liste',state.lists.reduce((n,l)=>n+l.count,0)]].map(([label,value])=>'<article class="tile"><p class="muted">'+label+'</p><div class="number">'+value+'</div></article>').join('')+'</div>'+
    '<div class="section-head"><h2>Primele la închidere</h2><div class="actions"><button data-refresh>Actualizează</button>'+link('#live','Toate licitațiile')+'</div></div>'+table(sorted().slice(0,6));
}
function liveRows(){
  const q=query.trim().toLocaleLowerCase('ro');
  return sorted().filter(i=>(group==='Toate'||i.groups.includes(group))&&[i.player_name,i.transfermarkt_team,i.event_name].join(' ').toLocaleLowerCase('ro').includes(q))
    .sort((a,b)=>sort==='price'?(a.current_bid_eur??Infinity)-(b.current_bid_eur??Infinity):0);
}
function live(){
  return title('MatchWornShirt','Licitații','Rapoarte salvate · Un rând pentru fiecare tricou')+
    '<div class="tabs">'+['Toate',...groups].map(g=>'<button data-group="'+g+'" aria-pressed="'+(group===g)+'">'+g+'</button>').join('')+'</div>'+
    '<div class="toolbar"><input id="search" type="search" aria-label="Caută licitații" placeholder="Caută jucător, club sau meci" value="'+esc(query)+'"><select id="sort" aria-label="Sortare"><option value="end">Închidere</option><option value="price" '+(sort==='price'?'selected':'')+'>Preț crescător</option></select>'+link('#compare','Deschide comparația')+'</div><div id="results">'+table(liveRows())+'</div>';
}
const trackedAuction = slug => state.watchlist.find(row=>row.slug===slug);
function alerts(){
  return title('Prime Intel','Alerte','Tricouri urmărite care se închid în următoarele 24 de ore')+
    '<div class="toolbar"><button data-refresh>Actualizează</button>'+link('#watchlist','Vezi watchlist-ul')+'</div>'+
    (state.closing_alerts.length?'<div class="stack">'+state.closing_alerts.map(alert=>{
      const item=items.find(row=>row.slug===alert.slug);
      return '<article class="tile"><h2>'+esc(alert.player_name)+'</h2>'+
        '<p>Se închide: <strong>'+date(alert.end_date_utc)+'</strong></p>'+
        '<p>Preț observat: <strong>'+money(alert.price_eur)+'</strong> · Plafon: '+money(alert.limit_eur)+'</p>'+
        '<p>Cost total estimat: <strong>'+cents(alert.total_cents)+'</strong></p>'+
        '<p class="muted">Preț verificat: '+date(alert.observed_at)+'</p>'+
        (item?link(detail(item),'Vezi licitația'):'')+'</article>';
    }).join('')+'</div>':'<div class="tile empty">Nicio licitație urmărită nu îndeplinește acum criteriile.</div>');
}
function estimate(item){
  const e=item?.cost_estimate;
  return e ? '<p>Cost total estimat: <strong>'+cents(e.total_cents)+'</strong></p>'+
    '<p class="muted">Comision: '+cents(e.fee_cents)+' · Livrare: '+cents(e.shipping_cents)+' · Alte costuri: '+cents(e.extras_cents)+'</p>'
    : '<p class="muted">Cost total indisponibil.</p>';
}
function costSettings(){
  const current=state.cost_settings;
  return title('Prime Intel','Estimare cost','Estimări personale pentru calculele în EUR')+
    '<form class="toolbar" data-prime-form="cost-settings">'+
    [['fee_bps','Comision (%)',100],['shipping_cents','Livrare (EUR)',1000000],['extras_cents','Alte costuri (EUR)',1000000]].map(([key,label,max])=>
      '<label>'+label+' <input name="'+key+'" type="number" min="0" max="'+max+'" step="0.01" placeholder="Necunoscut" value="'+esc(current[key]==null?'':current[key]/100)+'"></label>').join('')+
    '<button type="submit">Salvează</button><small role="status"></small></form>';
}
function daily(){
  return title('Prime Intel','Rezumatul zilei','Ultimul raport MWS · '+date(state.reports.map(r=>r.checked_at).filter(Boolean).sort().at(-1)))+
    '<div class="toolbar"><button data-refresh>Actualizează</button>'+link('#alerts','Alerte')+link('#costs','Setări cost')+'</div>'+
    '<div class="grid"><article class="tile"><h2>Urmărite</h2><div class="number">'+state.watchlist.length+'</div></article>'+
    '<article class="tile"><h2>Se închid în bugetul urmărit</h2><div class="number">'+state.opportunities.length+'</div></article>'+
    '<article class="tile"><h2>Alerte cu costuri necunoscute</h2><div class="number">'+(state.closing_alerts.length-state.opportunities.length)+'</div></article></div>'+
    '<section class="comparables"><h2>Oportunități urmărite</h2>'+
    (state.opportunities.length?'<div class="stack">'+state.opportunities.map((row,n)=>{
      const item=items.find(i=>i.slug===row.slug);
      return '<article class="tile"><h3>'+(n+1)+'. '+esc(row.player_name)+'</h3><p>Cost estimat '+cents(row.total_cents)+' · '+cents(row.headroom_cents)+' sub plafon</p>'+
        '<p class="muted">Închidere: '+date(row.end_date_utc)+'</p>'+(item?link(detail(item),'Vezi licitația'):'')+'</article>';
    }).join('')+'</div>':'<p class="muted">Nu există oportunități cu un cost complet estimat.</p>')+'</section>';
}
function collection(){
  return title('Prime Intel','Colecția mea','Inventarul local al tricourilor')+
    '<form class="toolbar" data-prime-form="collection"><input name="player" aria-label="Jucător" placeholder="Jucător" required maxlength="200">'+
    '<input name="shirt" aria-label="Tricou" placeholder="Tricou sau meci" required maxlength="240">'+
    '<label>Plătit (EUR) <input name="paid_cents" type="number" min="0" max="1000000" step="0.01"></label>'+
    '<input name="notes" aria-label="Notițe" placeholder="Notițe" maxlength="4000"><button type="submit">Adaugă tricoul</button><small role="status"></small></form>'+
    '<div class="grid">'+state.collection.map(row=>'<article class="tile"><h2>'+esc(row.player)+'</h2><p>'+esc(row.shirt)+'</p><p>'+cents(row.paid_cents)+'</p><p>'+esc(row.notes)+'</p><button data-remove-item="'+row.id+'">Elimină</button></article>').join('')+'</div>'+
    (state.collection.length?'':'<p class="muted">Colecția este goală.</p>');
}
function watchForm(slug, watched){
  return '<form class="toolbar" data-watch-form="'+esc(slug)+'"><label>Plafon EUR <input name="limit" type="number" min="0" max="1000000" step="1" placeholder="Opțional" value="'+esc(watched?.limit_eur)+'"></label>'+
    '<button type="submit">'+(watched?'Salvează plafonul':'Urmărește tricoul')+'</button>'+
    (watched?'<button type="button" data-unwatch="'+esc(slug)+'">Elimină din watchlist</button>':'')+
    '<small role="status"></small></form>';
}
function limitStatus(price, limit){
  if(price==null || limit==null)return '';
  const delta = Math.round((price-limit)*100);
  return delta > 0 ? 'Peste plafon cu '+cents(delta)
    : delta === 0 ? 'La plafon' : 'Sub plafon cu '+cents(-delta);
}
function watchlist(){
  return title('Prime Intel','Watchlist','Tricouri urmărite și plafoane personale în EUR')+
    (state.watchlist.length?'<div class="stack">'+state.watchlist.map(row=>{
      const live=items.find(i=>i.slug===row.slug);
      const price=live?.current_bid_eur;
      return '<article class="tile"><h2>'+esc(live?.player_name||row.player_name)+'</h2>'+
        '<p>'+ (live?'Ofertă observată: '+money(price):'Licitația nu apare în rapoartele recente.') +'</p>'+
        estimate(live)+'<p class="muted">'+esc(limitStatus(live?.cost_estimate?.total_cents==null?null:live.cost_estimate.total_cents/100,row.limit_eur))+'</p>'+
        '<p>Închidere: '+date(live?.end_date_utc||row.end_date_utc)+'</p>'+
        watchForm(row.slug,row)+(live?link(detail(live),'Vezi licitația'):'')+'</article>';
    }).join('')+'</div>':'<div class="tile empty">Nu urmărești încă niciun tricou. '+link('#live','Vezi licitațiile')+'</div>');
}
function product(slug){
  const i=items.find(i=>i.slug===slug);
  if(!i)return '<p>Licitația nu apare în raport.</p>'+link('#live','Înapoi la licitații');
  return '<a class="back" href="#live">← Licitații</a>'+title('Detaliu licitație',esc(i.player_name),esc(i.event_name))+
    '<div class="detail"><div class="gallery">'+(i.image?image(i):'<p class="muted">Imagine indisponibilă în preview</p>')+'</div><div>'+tags(i)+
    '<div class="facts">'+[['Ofertă observată',money(i.current_bid_eur)],['Închidere',date(i.end_date_utc)],['Club',esc(i.transfermarkt_team)],['Proveniență MWS',esc(i.labels)||'—']].map(([label,v])=>'<div class="tile"><small>'+label+'</small><h3>'+v+'</h3></div>').join('')+'</div>'+
    '<div class="actions">'+compareButton(i)+(https(i.url)?link(esc(i.url),'Deschide pe MWS ↗',true):'')+'</div>'+
    '<div class="comparables">'+watchForm(i.slug,trackedAuction(i.slug))+
    estimate(i)+'<p class="muted">'+esc(limitStatus(i.cost_estimate?.total_cents==null?null:i.cost_estimate.total_cents/100,trackedAuction(i.slug)?.limit_eur))+'</p>'+link('#costs','Setări cost')+'</div></div></div>'+
    '<section class="comparables"><div class="section-head"><h2>Vânzări comparabile</h2>'+link('/prime?view=archive&q='+encodeURIComponent(i.player_name),'Deschide arhiva')+'</div><div id="comparable-sales" aria-live="polite">Se încarcă vânzările confirmate…</div></section>';
}
function compare(){
  const rows=[...selected].map(s=>items.find(i=>i.slug===s)).filter(Boolean);
  return title('Licitații','Compară tricouri',rows.length+' din 3 selectate')+
    (rows.length?'<div class="grid compare">'+rows.map(i=>'<article class="tile">'+image(i)+'<h2><a href="'+detail(i)+'">'+esc(i.player_name)+'</a></h2><p>'+esc(i.event_name)+'</p>'+tags(i)+'<p class="number">'+money(i.current_bid_eur)+'</p><p>'+date(i.end_date_utc)+'</p><p>'+esc(i.labels)+'</p><button data-pick="'+esc(i.slug)+'">Elimină</button></article>').join('')+'</div>':'<div class="tile empty">Nu ai selectat niciun tricou.</div>')+'<p style="margin-top:16px">'+link('#live','Alege din licitații')+'</p>';
}
const requestedImages = new Map();
const comparableFilters = new Map();
function loadComparables(item){
  const target = document.querySelector('#comparable-sales');
  const filters = comparableFilters.get(item.slug) || {club:'',label:''};
  const params = new URLSearchParams({player:item.player_name,exclude:item.slug,...filters});
  fetch('/prime/comparables?'+params)
    .then(r=>{if(!r.ok)throw Error(r.status);return r.json();})
    .then(data=>{
      if(!target.isConnected)return;
      const select = (key, label, values) => values.length
        ? '<label>'+label+' <select data-filter="'+key+'"><option value="">Toate</option>'+
          values.map(value=>'<option '+(filters[key]===value?'selected ':'')+'value="'+esc(value)+'">'+esc(value)+'</option>').join('')+
          '</select></label>'
        : '';
      const controls = select('club','Clubul tricoului',data.clubs)+select('label','Proveniență',data.labels);
      const range = data.from_utc
        ? '<p class="muted">Perioadă: '+date(data.from_utc)+(data.from_utc===data.to_utc?'':' – '+date(data.to_utc))+
          (data.dated_sample_size<data.sample_size?' · '+data.dated_sample_size+' vânzări cu dată':'')+'</p>'
        : '';
      const stats = data.sample_size
        ? '<p>Mediană EUR: <strong>'+money(data.median_eur)+'</strong> · '+data.sample_size+' prețuri confirmate</p>'
        : '<p>Mediana în EUR este indisponibilă.</p>';
      target.innerHTML=(controls?'<div class="toolbar">'+controls+'</div>':'')+(data.sales.length
        ? stats+range+'<div class="table"><table><thead><tr><th>Meci</th><th>Club și proveniență</th><th>Închidere</th><th>Preț final EUR</th></tr></thead><tbody>'+
          data.sales.map(sale=>'<tr><td><a href="https://mws.com/us/product/'+encodeURIComponent(sale.slug)+'">'+esc(sale.event_name||sale.slug)+'</a></td><td>'+esc(sale.shirt_team||'—')+'<br><small>'+esc((sale.labels||[]).join(', '))+'</small></td><td>'+date(sale.end_date_utc)+'</td><td class="money">'+money(sale.prices.EUR)+'</td></tr>').join('')+'</tbody></table></div>'
        : '<p class="muted">Nu există vânzări confirmate pentru această selecție.</p>');
      target.querySelectorAll('[data-filter]').forEach(control=>control.addEventListener('change',()=>{
        comparableFilters.set(item.slug,{...filters,[control.dataset.filter]:control.value});
        target.querySelectorAll('[data-filter]').forEach(input=>input.disabled=true);
        loadComparables(item);
      }));
    })
    .catch(()=>{if(target.isConnected)target.textContent='Vânzările comparabile nu au putut fi încărcate.';});
}
function loadImage(item) {
  if (!item || item.image) return;
  if (!requestedImages.has(item.slug)) {
    requestedImages.set(item.slug, fetch('/prime/image/'+encodeURIComponent(item.slug))
      .then(r=>r.ok?r.json():null).then(data=>https(data?.image)).catch(()=>''));
  }
  requestedImages.get(item.slug).then(url=>{
    if (!url || !items.includes(item) || item.image) return;
    item.image=url;
    render();
  });
}
function render(){
  if(!items)return;
  const [page,slug]=(location.hash.slice(1)||'today').split('/');
  const focused=page==='detail'?items.find(i=>encodeURIComponent(i.slug)===slug):null;
  const pages={today,live,compare,watchlist,alerts,daily,collection,costs:costSettings,detail:()=>product(focused?.slug)};
  app.innerHTML=(pages[page]||today)();
  document.querySelector('#counter').textContent=selected.size||'';
  document.querySelector('#alert-count').textContent=state.closing_alerts.length||'';
  document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('active',a.hash==='#'+(page==='detail'?'live':page)));
  if(page==='today') loadImage(sorted().find(i=>i.groups.includes('Români')) || sorted()[0]);
  if(focused){loadImage(focused);loadComparables(focused);}
}
app.addEventListener('click',e=>{
  const pick=e.target.closest('[data-pick]'), filter=e.target.closest('[data-group]');
  if(e.target.closest('[data-refresh]')) refresh();
  const remove=e.target.closest('[data-remove-item]');
  if(remove && confirm('Elimini tricoul din colecție?')){
    fetch('/prime/collection/'+remove.dataset.removeItem,{method:'DELETE'})
      .then(r=>{if(!r.ok)throw Error(r.status);return refresh();})
      .catch(()=>alert('Tricoul nu a putut fi eliminat.'));
  }
  const unwatch=e.target.closest('[data-unwatch]');
  if(unwatch) changeWatchlist(unwatch.form,'DELETE');
  if(pick){
    if(selected.has(pick.dataset.pick)) selected.delete(pick.dataset.pick);
    else if(selected.size<3) selected.add(pick.dataset.pick);
    else {alert('Poți compara maximum trei tricouri.');return;}
    render();
  }
  if(filter){group=filter.dataset.group;render();}
});
app.addEventListener('submit',e=>{
  if(e.target.matches('[data-prime-form]')){
    e.preventDefault();
    savePrimeForm(e.target);
    return;
  }
  if(!e.target.matches('[data-watch-form]'))return;
  e.preventDefault();
  changeWatchlist(e.target,'PUT');
});
async function savePrimeForm(form){
  const resource=form.dataset.primeForm;
  const body=Object.fromEntries(new FormData(form));
  for(const field of ['fee_bps','shipping_cents','extras_cents','paid_cents']){
    if(field in body)body[field]=body[field]===''?null:Math.round(Number(body[field])*100);
  }
  const status=form.querySelector('[role="status"]');
  const submit=form.querySelector('button[type="submit"]');
  submit.disabled=true;
  status.textContent='Se salvează…';
  try{
    const request=await fetch('/prime/'+resource,{method:resource==='collection'?'POST':'PUT',
      headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(!request.ok)throw Error(request.status);
    await refresh();
  }catch{
    status.textContent='Datele nu au putut fi salvate.';
    submit.disabled=false;
  }
}
async function changeWatchlist(form,method){
  const status=form.querySelector('[role="status"]');
  const value=form.elements.limit.value;
  const options={method};
  if(method==='PUT'){
    options.headers={'Content-Type':'application/json'};
    options.body=JSON.stringify({limit_eur:value===''?null:Number(value)});
  }
  form.querySelectorAll('button').forEach(button=>button.disabled=true);
  status.textContent='Se salvează…';
  try{
    const response=await fetch('/prime/watchlist/'+encodeURIComponent(form.dataset.watchForm),options);
    if(!response.ok)throw Error(response.status);
    await refresh();
  }catch{
    status.textContent='Modificarea nu a putut fi confirmată.';
    form.querySelectorAll('button').forEach(button=>button.disabled=false);
  }
}
app.addEventListener('input',e=>{if(e.target.id==='search'){query=e.target.value;document.querySelector('#results').innerHTML=table(liveRows());}});
app.addEventListener('change',e=>{if(e.target.id==='sort'){sort=e.target.value;document.querySelector('#results').innerHTML=table(liveRows());}});
addEventListener('hashchange',()=>{render();scrollTo(0,0);});
function refresh(){return fetch('/prime/data',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error(r.status);return r.json();}).then(data=>{
  state=data;
  const bySlug=new Map();
  state.reports.forEach((r,n)=>r.matches.forEach(i=>{
    if(!i.slug)return;
    const previous=bySlug.get(i.slug);
    if(!previous || String(i.checked_at||r.checked_at||'') > previous.observedAt){
      bySlug.set(i.slug,{...i,image:https(i.image_url),groups:previous?.groups||[],observedAt:String(i.checked_at||r.checked_at||'')});
    }
    const item=bySlug.get(i.slug);
    if(!item.groups.includes(groups[n]))item.groups.push(groups[n]);
  }));
  items=[...bySlug.values()];
  for(const slug of selected)if(!bySlug.has(slug))selected.delete(slug);
  render();
}).catch(()=>{app.textContent='Rapoartele nu au putut fi încărcate.';});}
refresh();
