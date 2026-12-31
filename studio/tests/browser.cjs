const fs=require('node:fs'), vm=require('node:vm'),assert=require('node:assert');
const js=fs.readFileSync('app/static/studio.js','utf8');
const ctx={document:{addEventListener:(_,fn)=>ctx.submit=fn}};
vm.runInNewContext(js.slice(js.indexOf("document.addEventListener('submit'"),js.indexOf("\n});",js.indexOf("document.addEventListener('submit'"))+4),ctx);
ctx.submit({target:{method:'get',hasAttribute:()=>true},preventDefault(){throw Error("intercepted GET")}});
vm.runInNewContext(js.slice(js.indexOf("function transferLabel"),js.indexOf("const samples")),ctx);
assert.match(ctx.transferLabel({bytes_downloaded:1024,total_bytes:2048,retries:1},{time:0,bytes:0},1000),/50.0%.*1.0 KiB.*1 s remaining/);
