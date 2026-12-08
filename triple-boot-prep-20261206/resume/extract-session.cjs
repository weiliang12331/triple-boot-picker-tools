const fs = require('node:fs');
const zlib = require('node:zlib');
const path = require('node:path');
const sessionId=process.argv[2] || 'session-b40760cf-8470-44e8-b31f-8a426de1d5f1';
const prefix=process.argv[3] || 'previous';
const source=path.join('C:\\Users\\Administrator\\.dsh\\sessions\\--D-Administrator-MyDocuments-deepseek-harness-default-workspace--',sessionId,'session.v4.jsonl.zstd');
const input=fs.readFileSync(source);
let pos=0, frames=0; const outputs=[];
while(pos<input.length){
 const begin=pos, magic=input.readUInt32LE(pos); pos+=4;
 if((magic & 0xfffffff0)===0x184d2a50){const size=input.readUInt32LE(pos);pos+=4+size;continue;}
 if(magic!==0xfd2fb528)throw Error('Unexpected zstd frame magic at '+begin);
 const desc=input[pos++], single=(desc>>5)&1, fcsFlag=desc>>6, checksum=(desc>>2)&1;
 if(!single)pos++;
 pos += [0,1,2,4][desc&3];
 pos += fcsFlag===0 ? (single?1:0) : [0,2,4,8][fcsFlag];
 let last=false;
 while(!last){const h=input.readUIntLE(pos,3);pos+=3;last=!!(h&1);const type=(h>>1)&3,size=h>>3;if(type===3)throw Error('Invalid block');pos+=(type===1?1:size);}
 if(checksum)pos+=4;
 if(pos>input.length)throw Error('Truncated frame');
 outputs.push(zlib.zstdDecompressSync(input.subarray(begin,pos))); frames++;
}
const plain=Buffer.concat(outputs).toString('utf8');
const rows = plain.split('\n').filter(Boolean).map(x => JSON.parse(x));
fs.writeFileSync(path.join(__dirname,prefix+'-session-decoded.jsonl'), plain);
const human=rows.filter(r=>r.type==='user/message' && r.data?.source?.kind==='user').map(r=>({seq:r.seq,time:new Date(r.time).toISOString(),text:r.data.content.filter(x=>x.type==='text').map(x=>x.text).join('\n')}));
fs.writeFileSync(path.join(__dirname,prefix+'-human-requests.json'),JSON.stringify(human,null,2));
const matches=[];
function walk(o, seq) {
 if (!o || typeof o !== 'object') return;
 if (o.role === 'user' || (o.role === 'assistant' && (o.channel === 'final' || o.channel === 'commentary'))) matches.push({seq,role:o.role,channel:o.channel,content:o.content});
 if (o.kind === 'summary' || o.type === 'summary') matches.push({seq,summary:o});
 for (const [k,v] of Object.entries(o)) if(k!=='content' && v && typeof v === 'object') { if(Array.isArray(v)) v.forEach(x=>walk(x,seq)); else walk(v,seq); }
}
for(const r of rows) walk(r,r.seq);
fs.writeFileSync(path.join(__dirname,prefix+'-session-messages.json'),JSON.stringify(matches,null,2));
console.log(JSON.stringify({rows:rows.length,firstKeys:Object.keys(rows[0]||{}),messageMatches:matches.length,lastRowKeys:Object.keys(rows.at(-1)||{})}));
