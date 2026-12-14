if(managed)(async()=>{
 const box=document.createElement('section');
 box.id='trip';
 box.innerHTML='<button id="itOpen">标记与路线</button><div hidden id="itBody"><div id="itTools"><button>＋ 选点</button><button>当前位置</button><button>清路线</button></div><div id="itMsg"></div><div id="itList"></div><small id="itNote"></small></div>';
 map.getContainer().append(box);
 L.DomEvent.disableClickPropagation(box);L.DomEvent.disableScrollPropagation(box);
 box.addEventListener('keydown',e=>e.stopPropagation());
 const el=id=>box.querySelector('#it'+id),group=L.layerGroup().addTo(map);
 let points,armed=false,version=0,pending=Promise.resolve();
 const notice=t=>el('Note').textContent=t;
 const endpoint='/api/itinerary';
 function save(){
   const body=JSON.stringify(points),id=++version;
   notice('保存中…');
   pending=pending.then(async()=>{
    const r=await fetch(endpoint,{method:'POST',headers:{'X-BotW-Progress':'1','Content-Type':'application/json'},body,keepalive:true});
    if(!r.ok||!(await r.json()).ok)throw Error();
    if(version===id)notice('已保存 · 可拖动标记调整位置');
   }).catch(()=>{if(version===id)notice('保存失败，点击此处重试');});
 }
 function arm(v){
  armed=v;box.querySelector('#itTools button').textContent=v?'取消选点':'＋ 选点';
  map.getContainer().style.cursor=v?'crosshair':'';
  notice(v?'点击地图添加途经点':'勾选标记连线 · 可拖动调整位置');
 }
 function coords(p){return {x:Math.round((p.lng-SIZE/2)*8),z:Math.round((-p.lat-SIZE/2)*8)}}
 function add(p){
  if(points.length>=150)return notice('最多 150 个标记');
  if(!p)return notice('暂时没有可用位置');
  const x=Math.round(p.x),z=Math.round(p.z);
  if(!(Math.abs(x)<=6000&&Math.abs(z)<=6000))return notice('位置超出地图');
  points.push({x,z,on:true,name:'标记 '+(points.length+1)});
  arm(false);draw(true);el('List').lastChild.querySelector('input[type=text]').select();
 }
 function draw(write){
  group.clearLayers();el('List').replaceChildren();
  let last=null,d=0,n=0;
  const line=[];
  points.forEach((p,i)=>{
   if(p.on){n++;line.push(toLatLng(p));if(last)d+=Math.hypot(p.x-last.x,p.z-last.z);last=p;}
   const row=document.createElement('div');
   row.innerHTML='<input type="checkbox" title="加入路线"><input type="text" maxlength="32" aria-label="名称"><button title="定位">◎</button><button title="上移">↑</button><button title="下移">↓</button><button title="删除">×</button>';
   const [check,name,go,up,down,del]=row.children;
   check.checked=p.on;check.onchange=()=>{p.on=check.checked;draw(true)};
   const label=document.createElement('span');label.textContent=p.name;
   name.value=p.name;name.title=p.x+' / '+p.z;
   name.oninput=()=>{label.textContent=p.name=name.value.trim()||'未命名';save()};
   name.onblur=()=>name.value=p.name;
   go.onclick=()=>{setFollow(false);map.setView(toLatLng(p),Math.max(1,map.getZoom()))};
   function move(j){points.splice(j,0,points.splice(i,1)[0]);draw(true)}
   up.disabled=!i;down.disabled=i===points.length-1;up.onclick=()=>move(i-1);down.onclick=()=>move(i+1);
   del.onclick=()=>{if(confirm('删除「'+p.name+'」？')){points.splice(i,1);draw(true)}};
   el('List').append(row);
   const marker=L.marker(toLatLng(p),{draggable:true,zIndexOffset:1500,icon:L.divIcon({className:'tripDot',html:p.on?String(n):'◆',iconSize:[24,24]})}).bindTooltip(label,{direction:'top',offset:[0,-12]}).addTo(group);
   marker.on('dragend',()=>{const pos=coords(marker.getLatLng());if(Math.max(Math.abs(pos.x),Math.abs(pos.z))<=6000){Object.assign(p,pos);draw(true)}else draw(false)});
   marker.on('click',()=>{el('Body').hidden=false;name.select()});
  });
  if(n>1)L.polyline(line,{color:'#ffe194',weight:4,dashArray:'7 6',interactive:false}).addTo(group);
  el('Msg').textContent=n+' 个途经点   ·   直线约 '+Math.round(d)+' 米';
  if(write)save();
 }
 function badge(){el('Open').textContent=(state.live?'● 实时':playerPos()?'存档位置':'等待读档')+'  |  标记与路线';}
 badge();setInterval(badge,900);
 el('Open').onclick=()=>{el('Body').hidden=!el('Body').hidden;if(el('Body').hidden)arm(false)};
 try{const r=await fetch(endpoint);if(!r.ok)throw Error();points=await r.json();draw(false)}
 catch{el('Tools').hidden=true;notice('标记读取失败，原文件已保留');return}
 const [pick,here,clear]=el('Tools').children;
 pick.onclick=()=>arm(!armed);here.onclick=()=>add(playerPos());clear.onclick=()=>{points.forEach(p=>p.on=false);draw(true)};
 el('Note').onclick=save;
 map.getContainer().addEventListener('click',e=>{if(armed&&!e.target.closest('#trip,.leaflet-control,.leaflet-popup')){e.stopPropagation();add(coords(map.mouseEventToLatLng(e)))}},true);
 arm(false);
})();
