'use strict';
const $=id=>document.getElementById(id);
let csrf='',path='',view='all',files=[],grid=true,action=null,epoch=0,uploading=false;
const types={photos:/\.(jpe?g|png|gif|webp|avif|heic)$/i,videos:/\.(mp4|mov|webm|mkv|avi)$/i,documents:/\.(pdf|txt|docx?|xlsx?|pptx?|csv|md|rtf)$/i};
const names={all:'All files',photos:'Photos',videos:'Videos',documents:'Documents',trash:'Trash'};
const make=(tag,text,cls)=>{const a=document.createElement(tag);if(text!==undefined)a.textContent=text;if(cls)a.className=cls;return a};
const fileUrl=(p,inline=false)=>'/api/file?'+new URLSearchParams({path:p,inline:inline?'1':'0'});
const join=(a,b)=>a?a+'/'+b:b;
const fmt=n=>{if(!Number.isFinite(n)||n<0)return '—';let i=0;while(n>=1024&&i<4){n/=1024;i++}return n.toFixed(i?1:0)+' '+['B','KB','MB','GB','TB'][i]};
function notice(msg='',error=false){$('notice').textContent=msg;$('notice').className=error?'error':''}
async function api(route,body,extra={}){
 const opts=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Cloud-CSRF':csrf,...extra},body:JSON.stringify(body)};
 const r=await fetch('/api/'+route,opts);const d=await r.json();
 if(r.status===401&&route!=='login'){showLogin();throw Error('Please sign in again.')}
 if(!r.ok)throw Error(d.error||'Request failed');return d;
}
function showLogin(){csrf='';$('app').hidden=true;$('login').hidden=false;$('password').focus()}
function showApp(){ $('login').hidden=true;$('app').hidden=false;path='';view='all';selectView('all');quota()}
$('loginForm').addEventListener('submit',async e=>{e.preventDefault();$('loginError').textContent='';const b=e.submitter;b.disabled=true;
 try{let d=await api('login',{password:$('password').value},{'X-Cloud-Login':'1'});csrf=d.csrf;$('password').value='';showApp()}
 catch(e){$('loginError').textContent=e.message}finally{b.disabled=false}});
$('logout').onclick=async()=>{if(uploading)return notice('Wait for the upload to finish.');try{await api('logout',{});showLogin()}catch(e){notice(e.message,true)}};
function selectView(v){if(uploading)return notice('Wait for the upload to finish.');view=v;path=v==='trash'?'_Trash':'';$('search').value='';document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b.dataset.view===v));$('heading').textContent=names[v];load()}
document.querySelectorAll('.nav').forEach(b=>b.onclick=()=>selectView(b.dataset.view));
function go(p){if(uploading)return notice('Wait for the upload to finish.');path=p;$('search').value='';load()}
function crumbs(){const c=$('crumbs');c.replaceChildren();const b=make('button',view==='trash'?'Trash':'My cloud');b.onclick=()=>go(view==='trash'?'_Trash':'');c.append(b);
 const parts=path.split('/').filter(Boolean);let p='';parts.forEach((n,i)=>{p=join(p,n);if(view==='trash'&&i===0)return;const current=p;c.append(make('span','/'));const b=make('button',n);b.onclick=()=>go(current);c.append(b)})}
async function load(){let id=++epoch;crumbs();notice('Loading…');$('files').replaceChildren();$('empty').hidden=true;
 try{let d=await api('list?'+new URLSearchParams({path}));if(id!==epoch)return;files=d.files;notice();render()}
 catch(e){if(id!==epoch)return;files=[];notice(view==='trash'&&path==='_Trash'?'Trash is empty, or storage is temporarily unavailable.':e.message,true);$('count').textContent=''}}
async function quota(){try{let d=await api('quota');if(d.total>0&&Number.isFinite(d.free)){let used=Math.max(0,d.total-d.free);$('quotaText').textContent=fmt(d.free)+' free';$('quotaBar').style.width=Math.min(100,100*used/d.total)+'%';$('quotaNote').textContent=fmt(used)+' used of '+fmt(d.total)+' · provider quota'}else{$('quotaText').textContent='Quota unavailable';$('quotaNote').textContent='Check your storage provider.'}}catch(e){$('quotaText').textContent='Offline'}}
function render(){const search=$('search').value.toLocaleLowerCase();const shown=files.filter(f=>(view==='trash'||path!==''
 ||f.name!=='_Trash')&&(f.dir||!types[view]||types[view].test(f.name))&&f.name.toLocaleLowerCase().includes(search)).sort((a,b)=>Number(b.dir)-Number(a.dir)||a.name.localeCompare(b.name));
 const c=$('files');c.replaceChildren();c.className='filegrid'+(grid?'':' list');$('empty').hidden=!!shown.length;$('count').textContent=shown.length+' item'+(shown.length===1?'':'s');for(const f of shown){const p=join(path,f.name);const card=make('article',undefined,'file');const open=make('button',undefined,'openfile');const ico=make('span',f.dir?'📁':types.photos.test(f.name)?'🖼':types.videos.test(f.name)?'▶':types.documents.test(f.name)?'▤':'▱','fileicon');const info=make('div');info.append(make('strong',f.name),make('span',f.dir?'Folder':fmt(f.size),'meta'));open.append(ico,info);open.onclick=()=>f.dir?go(p):preview(f,p);card.append(open);
 const actions=make('div',undefined,'file-actions');if(!f.dir){const a=make('a','Download','button');a.href=fileUrl(p);actions.append(a)}
 if(view==='trash'&&path.split('/').length===2){const b=make('button','Restore to root');b.onclick=()=>dialog('restore',p,f.name);actions.append(b)}if(view!=='trash'){let b=make('button','Rename');b.onclick=()=>dialog('rename',p,f.name);actions.append(b);if(f.name!=='_Trash'){b=make('button','Trash','trash');b.onclick=()=>dialog('trash',p,f.name);actions.append(b)}}card.append(actions);c.append(card)}
 $('newFolder').disabled=view==='trash'||uploading;$('uploadButton').disabled=view==='trash'||uploading}
function preview(f,p){let box=$('previewContent');box.replaceChildren();$('previewTitle').textContent=f.name;$('previewDownload').href=fileUrl(p);
 let m=f.name.toLowerCase();let src=fileUrl(p,true);let el;if(/\.(jpg|jpeg|png|gif|webp|avif)$/.test(m)){el=make('img');el.alt=f.name;el.src=src}else if(/\.(mp4|webm|mov)$/.test(m)){el=make('video');el.controls=true;el.src=src}else if(/\.(mp3|wav|ogg|m4a)$/.test(m)){el=make('audio');el.controls=true;el.src=src}else if(/\.(pdf|txt)$/.test(m)){el=make('a','Open preview in a new tab','button');el.href=src;el.target='_blank';el.rel='noopener noreferrer'}else el=make('p','Preview unavailable for this format. Download the original file.');box.append(el);$('preview').showModal()}
$('closePreview').onclick=()=>$('preview').close();$('preview').addEventListener('close',()=>$('previewContent').replaceChildren());
$('search').oninput=render;$('toggle').onclick=()=>{grid=!grid;render()};$('refresh').onclick=()=>{load();quota()};
function dialog(kind,p,n=''){if(uploading)return notice('Wait for upload to finish.');action={kind,path:p};$('actionTitle').textContent={mkdir:'New folder',rename:'Rename item',trash:'Move to Trash?',restore:'Restore item?'}[kind];$('actionDescription').textContent=kind==='trash'?'“'+n+'” will be moved to your cloud Trash, not permanently deleted.':kind==='restore'?'“'+n+'” will be restored to the root of your cloud.':'';$('actionName').hidden=kind==='trash'||kind==='restore';$('actionName').required=kind!=='trash'&&kind!=='restore';$('actionName').value=kind==='rename'?n:'';$('actionError').textContent='';$('actionConfirm').textContent=kind==='trash'?'Move to Trash':kind==='restore'?'Restore':'Save';$('actionDialog').showModal()}
$('newFolder').onclick=()=>dialog('mkdir',path);$('cancelAction').onclick=()=>$('actionDialog').close();
$('actionForm').onsubmit=async e=>{e.preventDefault();$('actionConfirm').disabled=true;$('actionError').textContent='';try{await api(action.kind,{path:action.path,name:$('actionName').value});$('actionDialog').close();load();quota()}catch(e){$('actionError').textContent=e.message}finally{$('actionConfirm').disabled=false}};
$('uploadButton').onclick=()=>$('uploadInput').click();$('uploadInput').onchange=()=>{upload(Array.from($('uploadInput').files));$('uploadInput').value=''};
function send(file,p,index,total){return new Promise((resolve,reject)=>{let x=new XMLHttpRequest();x.open('POST','/api/upload?'+new URLSearchParams({path:p,name:file.name}));x.setRequestHeader('X-Cloud-CSRF',csrf);x.upload.onprogress=e=>{let val=e.lengthComputable?100*e.loaded/e.total:0;$('uploadProgress').value=val;$('transferText').textContent=index+'/'+total+' · '+file.name+' · '+Math.round(val)+'% to Mac'};x.upload.onload=()=>{$('uploadProgress').removeAttribute('value');$('transferText').textContent='Saving '+file.name+' to online storage…'};x.onerror=()=>reject(Error('Network error'));x.onload=()=>{let d;try{d=JSON.parse(x.responseText)}catch{d={}}if(x.status>=200&&x.status<300)resolve();else reject(Error(d.error||'Upload failed'))};x.send(file)})}
async function upload(list){if(!list.length||uploading||view==='trash')return;uploading=true;const p=path;$('progress').hidden=false;render();const errors=[];for(let i=0;i<list.length;i++){const f=list[i];if(f.size>2*1024**3){errors.push(f.name+': over 2 GiB limit');continue}try{await send(f,p,i+1,list.length)}catch(e){errors.push(f.name+': '+e.message)}}uploading=false;$('progress').hidden=true;$('uploadProgress').value=0;await load();quota();notice(errors.length?errors.join(' • '):'Upload complete.',!!errors.length)}
$('files').addEventListener('dragover',e=>{e.preventDefault()});$('files').addEventListener('drop',e=>{e.preventDefault();upload(Array.from(e.dataTransfer.files))});
(async()=>{try{let d=await api('session');if(d.authenticated){csrf=d.csrf;showApp()}else showLogin()}catch(e){showLogin();$('loginError').textContent='Could not reach the server.'}})();
