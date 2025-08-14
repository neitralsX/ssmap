/* global L */
const map = L.map('map').setView([56.946, 24.105], 7);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 19,
  attribution: '&copy; OpenStreetMap contributors'
}).addTo(map);

const cluster = L.markerClusterGroup();
let data = [];
const els = {
  type: document.getElementById('type'),
  region: document.getElementById('region'),
  rooms: document.getElementById('rooms'),
  priceMin: document.getElementById('priceMin'),
  priceMax: document.getElementById('priceMax'),
  sizeMin: document.getElementById('sizeMin'),
  sizeMax: document.getElementById('sizeMax'),
  q: document.getElementById('q'),
  apply: document.getElementById('apply'),
  reset: document.getElementById('reset'),
  list: document.getElementById('list'),
  count: document.getElementById('count'),
  activeFilters: document.getElementById('activeFilters')
};
function normalizeNumber(v){ if(v==null) return null; const s=String(v).replace(/[\s€]/g,'').replace(',','.'); const n=parseFloat(s); return isNaN(n)?null:n; }
function textMatch(haystack, needle){ if(!needle) return true; return haystack.toLowerCase().includes(needle.toLowerCase()); }
function roomsMatch(value, filter){ if(!filter) return true; if(filter==='4+') return (Number(value)||0)>=4; return String(value)===filter; }
function buildActiveFilters(filters){ const badges=[]; Object.entries(filters).forEach(([k,v])=>{ if(v!=='' && v!==null && v!==undefined){ badges.push(`${k}: ${v}`); }}); return badges.length?'· '+badges.join(' · '):''; }
function gmapsLink(addr){ return 'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(addr+', Latvia'); }
function addMarker(item){
  if(Array.isArray(item.coords) && item.coords.length===2){
    const m=L.marker(item.coords);
    const html=`<strong>${item.title||'Объявление'}</strong><br/>
      <span>${item.address||''}</span><br/>
      <span>${item.price_eur?item.price_eur+' €':''}</span><br/>
      <a href="${item.url}" target="_blank" rel="noopener">SS.lv</a> ·
      <a href="${gmapsLink(item.address||'')}" target="_blank" rel="noopener">Открыть в картах</a>`;
    m.bindPopup(html); cluster.addLayer(m);
  }
}
function renderList(items){
  els.list.innerHTML='';
  items.forEach(item=>{
    const card=document.createElement('div'); card.className='card';
    const img = document.createElement('img'); img.className='thumb'; img.loading='lazy';
    img.src=item.thumb||'data:image/gif;base64,R0lGODlhAQABAAAAACw=';
    const right=document.createElement('div');
    right.innerHTML=`
      <h3><a href="${item.url}" target="_blank" rel="noopener">${item.title||'Объявление'}</a></h3>
      <div class="meta">
        <span>${item.type||'—'}</span>
        <span>${item.region||''}${item.city?', '+item.city:''}</span>
        <span class="price">${item.price_eur?item.price_eur+' €':'Цена не указана'}</span>
        <span>${item.size_m2?item.size_m2+' м²':''}</span>
        <span>${item.rooms?item.rooms+' комн.':''}</span>
      </div>
      <div class="meta">${item.address||''} · <a href="${gmapsLink(item.address||'')}" target="_blank">карта</a></div>`;
    card.appendChild(img); card.appendChild(right);
    els.list.appendChild(card);
  });
}
function applyFilters(){
  const filters={ type:els.type.value, region:els.region.value, rooms:els.rooms.value,
    price:[normalizeNumber(els.priceMin.value), normalizeNumber(els.priceMax.value)],
    size:[normalizeNumber(els.sizeMin.value), normalizeNumber(els.sizeMax.value)],
    q:els.q.value.trim() };
  cluster.clearLayers();
  const filtered=data.filter(d=>{
    if(filters.type && d.type!==filters.type) return false;
    if(filters.region && d.region!==filters.region) return false;
    if(!roomsMatch(d.rooms, filters.rooms)) return false;
    const price=normalizeNumber(d.price_eur);
    if(filters.price[0]!==null && (price===null || price<filters.price[0])) return false;
    if(filters.price[1]!==null && (price===null || price>filters.price[1])) return false;
    const size=normalizeNumber(d.size_m2);
    if(filters.size[0]!==null && (size===null || size<filters.size[0])) return false;
    if(filters.size[1]!==null && (size===null || size>filters.size[1])) return false;
    const text=[d.title,d.address,d.region,d.city,d.desc].filter(Boolean).join(' · ');
    if(!textMatch(text, filters.q)) return false;
    return true;
  });
  filtered.forEach(addMarker);
  renderList(filtered);
  map.addLayer(cluster); els.count.textContent=filtered.length;
  els.activeFilters.textContent=buildActiveFilters({
    Тип:filters.type||'', Регион:filters.region||'', Комнат:filters.rooms||'',
    Цена:[filters.price[0]||'',filters.price[1]||''].filter(v=>v!=='').join('–'),
    Площадь:[filters.size[0]||'',filters.size[1]||''].filter(v=>v!=='').join('–'),
    Текст:filters.q||'' });
  const all=cluster.getLayers(); if(all.length){ const g=L.featureGroup(all); map.fitBounds(g.getBounds().pad(0.2)); }
}
async function loadData(){ try{ const resp=await fetch('./data/listings.json',{cache:'no-cache'}); data=await resp.json(); }catch(e){ console.error('Не удалось загрузить data/listings.json', e); data=[]; } applyFilters(); }
document.getElementById('apply').addEventListener('click', applyFilters);
document.getElementById('reset').addEventListener('click',()=>{
  ['type','region','rooms','priceMin','priceMax','sizeMin','sizeMax','q'].forEach(id=>{
    const el=document.getElementById(id); if(el.tagName==='SELECT') el.value=''; else el.value=''; });
  applyFilters(); });
loadData();
