async function managerOpen(payload,test){
 const send=s=>chrome.webview.postMessage(s);
 try{
 const src=Uint8Array.from(atob(payload),c=>c.charCodeAt(0));
 function load(){tempFile=new MarcFile(src.length);tempFile.fileName='game_data.sav';tempFile._u8array.set(src);if(!SavegameEditor.checkValidSavegame())throw Error('不支持此存档格式');_tempFileLoadFunction();}
 load();
 SavegameEditor.save();
 const baseline=tempFile._u8array.slice();
 load();
 document.getElementById('span-version').onclick=null;
 document.getElementById('file-load').disabled=true;
 document.querySelector('[onclick="closeFile()"]').hidden=true;
 document.querySelector('[onclick="saveChanges()"]').textContent='提交修改…';
 window.addEventListener('drop',e=>{e.preventDefault();e.stopImmediatePropagation()},true);
 const opened=tempFile;
 window.saveChanges=()=>{
 try{
 if(tempFile!==opened)throw Error('编辑文件已切换');
 document.activeElement.blur();SavegameEditor.save();
 const bytes=tempFile._u8array;
 if(bytes.length!==src.length)throw Error('文件大小改变');
 const out=src.slice();
 for(let i=0;i<out.length;i+=4){
 if(bytes[i]!==baseline[i]||bytes[i+1]!==baseline[i+1]||bytes[i+2]!==baseline[i+2]||bytes[i+3]!==baseline[i+3])out.set(bytes.subarray(i,i+4),i);
 }
 let chunks=[];for(let i=0;i<out.length;i+=16384)chunks.push(String.fromCharCode(...out.subarray(i,i+16384)));
 send('save:'+btoa(chunks.join('')));
 }catch(e){send('error:'+e.stack)}
 };
 if(test){if(test==='edit'){let el=document.getElementById('number-rupees')||document.getElementById('rupees');el.value=String((Number(el.value)+1)%999999);}saveChanges();}
 }catch(e){send('error:'+e.stack)}
}
