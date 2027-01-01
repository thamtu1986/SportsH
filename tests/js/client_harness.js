const fs=require('fs'),vm=require('vm');
const html=fs.readFileSync(process.argv[2],'utf8');
const scripts=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
const code=scripts.reduce((a,b)=>a.length>=b.length?a:b);
const stub=()=>new Proxy(function(){}, {get:(t,k)=>k===Symbol.toPrimitive?()=>"":k==="length"?0:stub(),apply:()=>stub(),construct:()=>stub(),set:()=>true});
const ctx={console,setTimeout:()=>0,setInterval:()=>0,clearTimeout(){},clearInterval(){},requestAnimationFrame:()=>0,
 document:stub(),window:stub(),localStorage:{getItem:()=>null,setItem(){},removeItem(){}},sessionStorage:{getItem:()=>null,setItem(){},removeItem(){}},
 navigator:{userAgent:"node",language:"vi"},location:{href:"https://x/",search:"",hash:"",pathname:"/",origin:"https://x"},
 fetch:()=>Promise.reject(new Error("no net")),URL,URLSearchParams,AbortController,Intl,Promise,Map,Set,Date,JSON,Math,RegExp,Array,Object,String,Number,Error,
 performance:{now:()=>0},Hls:undefined,matchMedia:()=>({matches:false,addEventListener(){}}),history:stub(),addEventListener(){},screen:{},};
ctx.globalThis=ctx;vm.createContext(ctx);
try{vm.runInContext(code,ctx,{timeout:5000})}catch(e){console.error("init stopped:",String(e.message).slice(0,120))}
const run=vm.runInContext(process.argv[3],ctx);
console.log(JSON.stringify(run));
