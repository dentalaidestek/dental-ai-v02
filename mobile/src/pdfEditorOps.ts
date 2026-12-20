// PDF editörü blok işlemleri: bileşenden bağımsız, birim test edilebilir saf
// fonksiyonlar. Bölme davranışı Acrobat ilkesidir: kullanıcı imleci koyduysa
// TAM oradan ayrılır; imleç yoksa orta noktaya en yakın cümle sonu seçilir —
// kelimenin ortasından asla rastgele kesilmez.
import {PdfBlock} from './academicApi';

export function computeSplitIndex(text:string,caret:number|null):number{
 const len=text.length;
 if(caret!==null&&caret!==undefined&&Number.isFinite(caret)&&caret>=1&&caret<len)return Math.floor(caret);
 if(len<2)return 0;
 const mid=Math.floor(len/2);
 // Cümle sonu: . ! ? … işareti + boşluk. Kesme noktası boşluğun sonrası.
 let best=-1,bestDist=Infinity;
 for(let i=0;i<len-1;i++){
  const ch=text[i];
  const punct=ch==='.'||ch==='!'||ch==='?'||ch==='…';
  if(!punct||!/\s/.test(text[i+1]))continue;
  const cut=i+2,dist=Math.abs(cut-mid);
  if(dist<bestDist){bestDist=dist;best=cut}
 }
 if(best>=1&&best<len)return best;
 // Cümle sonu bulunamazsa kelime sınırı: boşluk sonrası. Ne cümle ne kelime
 // sınırı yoksa bölme reddedilir (0) — kelimenin ortasından rastgele kesilmez;
 // kullanıcı imleci koyarsa yine TAM dokunduğu yerden bölünür.
 bestDist=Infinity;
 for(let i=0;i<len-1;i++){
  if(!/\s/.test(text[i])||!/\S/.test(text[i+1]))continue;
  const cut=i+1,dist=Math.abs(cut-mid);
  if(dist<bestDist){bestDist=dist;best=cut}
 }
 return best>=1&&best<len?best:0;
}

export function splitBlocks(blocks:PdfBlock[],index:number,caret:number|null):PdfBlock[]|null{
 const block=blocks[index];
 if(!block||block.kind==='image')return null;
 const text=block.text||'';
 const at=computeSplitIndex(text,caret);
 const head=text.slice(0,at).trimEnd(),tail=text.slice(at).trimStart();
 if(!head||!tail)return null;
 const next=[...blocks];
 next.splice(index,1,{...block,text:head},{...block,text:tail});
 return next;
}

export function mergeWithNextBlocks(blocks:PdfBlock[],index:number):PdfBlock[]|null{
 const current=blocks[index],next=blocks[index+1];
 if(!current||!next||current.kind==='image'||next.kind==='image')return null;
 const merged={...current,text:((current.text||'').trimEnd()+'\n'+(next.text||'')).trim()};
 const out=[...blocks];
 out.splice(index,2,merged);
 return out;
}

export function moveBlocks(blocks:PdfBlock[],index:number,direction:-1|1):PdfBlock[]|null{
 const target=index+direction;
 if(target<0||target>=blocks.length)return null;
 const out=[...blocks];
 const moved=out.splice(index,1)[0];
 out.splice(target,0,moved);
 return out;
}
