'use strict';
const fs=require('node:fs'),zlib=require('node:zlib'),path=require('node:path');
const root='C:/Users/Administrator/.dsh/sessions/--D-Administrator-MyDocuments-deepseek-harness-default-workspace--';
const ids=['session-a754ea36-96a0-48fd-8605-d8623a474c24','session-17ffb717-76f1-4310-9103-2be141e1ca9b'];
for(const id of ids){
 const source=path.join(root,id,'session.v4.jsonl.zstd');
 const bytes=fs.readFileSync(source),magic=Buffer.from([0x28,0xb5,0x2f,0xfd]),frames=[];
 let cursor=0;
 while(cursor<bytes.length){
  if(!bytes.subarray(cursor,cursor+4).equals(magic))throw Error('Invalid frame boundary '+cursor);
  const next=bytes.indexOf(magic,cursor+4),end=next<0?bytes.length:next;
  frames.push(zlib.zstdDecompressSync(bytes.subarray(cursor,end)));cursor=end;
 }
 const rows=Buffer.concat(frames).toString('utf8').trimEnd().split('\n').map(JSON.parse);
 const textOf=r=>{const c=r.data?.message?.content??r.data?.content??[];return typeof c==='string'?c:Array.isArray(c)?c.filter(b=>b.type==='text').map(b=>b.text).join('\n'):JSON.stringify(c);};
 const relevant=rows.filter(r=>r.type==='user/message'||r.type==='assistant/message'&& !r.data?.message?.tool_calls&&!r.data?.toolCalls);
 const selected=relevant.filter(r=>r.type==='user/message'||/final|commentary/.test(r.data?.message?.channel||r.data?.channel||'')||textOf(r)).map(r=>({seq:r.seq,type:r.type,time:r.time,channel:r.data?.message?.channel??r.data?.channel,text:textOf(r)}));
 const users=selected.filter(r=>r.type==='user/message');
 const tail=selected.filter(r=>r.type==='assistant/message'&&r.text).slice(-14);
 const report={id,source,rowCount:rows.length,lastSeq:rows.at(-1).seq,users,tail,lastEvents:rows.slice(-6)};
 fs.writeFileSync(path.join(__dirname,id+'-recovery.json'),JSON.stringify(report,null,2),{flag:'wx'});
 console.log(JSON.stringify({id,rows:rows.length,users:users.map(r=>({seq:r.seq,text:r.text})),tail:tail.map(r=>({seq:r.seq,channel:r.channel,text:r.text.slice(0,2200)}))},null,2));
}
