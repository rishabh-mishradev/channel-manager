"use strict";
/* Corrupt localStorage config par Chotu default wapas aaye. */
const fs=require("fs"),path=require("path"),assert=require("assert");
const src=fs.readFileSync(path.join(__dirname,"..","app.js"),"utf8");
const a=src.indexOf("const CHOTU_BACKEND_DEFAULT=");
const b=src.indexOf("function validBackendUrl",a);
assert.ok(a>=0&&b>a,"aiBackendCfg mila");
const m=[src.slice(a,b)];
for(const raw of ['[1,2]','"hello"','42','null','true','{bad json']){
  const localStorage={getItem:()=>raw};
  const aiBackendCfg=eval(m[0]+";aiBackendCfg");
  assert.ok(aiBackendCfg().url.includes("workers.dev"),raw);
  console.log("PASS corrupt "+raw);
}
{ // opt-out barkarar
  const localStorage={getItem:()=>'{"url":"","optout":true}'};
  const aiBackendCfg=eval(m[0]+";aiBackendCfg");
  assert.strictEqual(aiBackendCfg().url,"");
  console.log("PASS optout barkarar");
}
console.log("SAB PASS");
