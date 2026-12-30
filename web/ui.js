"use strict";
const $=id=>document.getElementById(id);
const fields=["rule","a","b","tests"];
const presets=[
 ["total >= 500","total == 500","total >= 500","499, 500","pricing.ships_free"],
 ["n >= 1 and n <= 5","n >= 1 && n <= 5","n >= 1 && n < 5","0, 1, 3, 6","booking.book"],
 ["tries < 3","tries <= 3","tries < 3","0, 2, 4","retry.allowed"],
 ["x >= 10","x > 10","x >= 9","8, 11","limits.accept"]
];
let result,input,selected=0;
const presetsUI=[...document.querySelectorAll("[data-index]")];
function mark(i){presetsUI.forEach((el,j)=>el.setAttribute("aria-pressed",String(i===j)))}
function dirty(){
  result=null;mark(-1);$("error").textContent=$("msg").textContent="";
  $("proof").hidden=$("results").hidden=true;$("stale").hidden=false;
}
function part(parent,tag,text,cls=""){
 const item=document.createElement(tag);item.textContent=text;item.className=cls;parent.append(item);return item;
}
function move(x){
 if(!result)return;
 if(!Number.isSafeInteger(x)||Math.abs(x)>LIMIT+5){move(result.witness.x);$("readout").textContent="Outside the supported range. Showing the original input.";return}
 const area=$("chart");area.replaceChildren();
 const rows=[-2,-1,0,1,2].map(d=>result.row(x+d));
 part(area,"span","Input","row");
 for(const r of rows)part(area,"button",r.x,r.x===x?"focus":"").onclick=()=>move(r.x);
 for(const key of ["expected","a","b"]){
   part(area,"span",key==="expected"?"Rule":"Patch "+key.toUpperCase(),"row");
   for(const r of rows)part(area,"span",String(r[key]),"cell "+(r[key]!==r.expected?"fail":r[key]?"yes":"")+(r.x===x?" focus":""));
 }
 $("x").value=x;
 const r=result.row(x);
 $("readout").textContent="Expected "+r.expected+" · A "+r.a+" · B "+r.b;
}
function compare(){
 const active=presetsUI.findIndex(el=>el.getAttribute("aria-pressed")==="true");
 dirty();mark(active);
 input=Object.fromEntries(fields.map(id=>[id,$(id).value]));
 try{result=analyze(input)}catch(e){$("error").textContent=e.message;return}
 $("proof").hidden=$("results").hidden=false;$("stale").hidden=true;
 $("verdict").textContent=result.verdict;
 const w=result.witness,ok=result.samples.every(r=>r.a===r.expected&&r.b===r.expected);
 $("explain").textContent=(ok?"Both pass your samples. ":"")+(w.a!==w.b?"They disagree at "+result.name+" = "+w.x+".":result.errors[0]?"Both fail at "+w.x+".":"No counterexample for these predicates.");
 $("key").textContent=result.name;
 $("coverage").textContent=result.samples.length+" sample inputs · "+result.cases.length+" distinct checks including boundaries. Red cells differ from your rule.";
 $("breaks").replaceChildren();
 result.errors.forEach((err,i)=>{
   const key=i?"b":"a",row=part($("breaks"),"div","","result");
   part(row,"strong","Patch "+key.toUpperCase(),i?"b":"");
   part(row,"span",result.samples.filter(r=>r[key]===r.expected).length+"/"+result.samples.length+" samples passed");
   if(err)part(row,"button","Inspect failure at "+err.x).onclick=()=>move(err.x);
   else part(row,"span","Matches the integer rule");
 });
 $("pivot").textContent=result.errors.some(Boolean)?"Return to witness":"Return to sample";
 move(w.x);
}
function load(values,i){
 fields.forEach((id,k)=>$(id).value=values[k]);$("target").value=values[4]||"";
 mark(i);compare();
}
presetsUI.forEach((b,i)=>b.onclick=()=>{selected=i;load(presets[i],i)});
fields.forEach(id=>$(id).oninput=dirty);
$("reset").onclick=()=>load(presets[selected],selected);
$("run").onclick=()=>{compare();if(result&&innerWidth<831)$("results").scrollIntoView()};
$("prev").onclick=()=>move($("x").valueAsNumber-1);
$("next").onclick=()=>move($("x").valueAsNumber+1);
$("x").onchange=()=>move($("x").valueAsNumber);
$("pivot").onclick=()=>move(result.witness.x);
function save(name,text){
 const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"}));
 a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
$("share").onclick=()=>save("duel.json",JSON.stringify({format:"akuma-duel-1",...input},null,2));
$("open").onclick=()=>$("file").click();
$("file").onchange=async()=>{
 const f=$("file").files[0];if(!f)return;
 $("file").value="";
 try{
  if(f.size>12000)throw Error();
  const d=JSON.parse(await f.text());if(d.format!=="akuma-duel-1")throw Error();
  analyze(d);load(fields.map(id=>d[id]),-1);
 }catch{$("error").textContent="Cannot open this duel. Choose an AKUMA duel JSON export."}
};
$("note").onclick=()=>{
 const rows=result.cases.map(r=>"| "+[r.x,r.expected,r.a,r.b].join(" | ")+" |").join("\n");
 save("review.md",["### AKUMA · "+result.verdict,"Integer model only. No application code executed.","Rule `"+input.rule.trim()+"`","A `"+input.a.trim()+"`","B `"+input.b.trim()+"`","| Input | Expected | A | B |\n|---|---|---|---|\n"+rows].join("\n\n"));
};
function exportTest(py){
 const target=$("target").value.trim(),names=target.split("."),fn=names.pop();
 const reserved="False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield".split(" ");
 if(!names.length||[...names,fn].some(n=>! /^[A-Za-z_]\w*$/.test(n)||reserved.includes(n)||n.startsWith("__"))){
  $("msg").textContent="Enter a Python function like pricing.ships_free.";return;
 }
 $("msg").textContent="Use only with a one-integer function returning a boolean. Inspect before running.";
 const examples=result.cases.map(r=>[r.x,r.expected]);
 if(!py)save("akuma-rule.json",JSON.stringify({kind:"examples",target,examples},null,2));
 else save("test_duel.py","import pytest\nfrom "+names.join(".")+" import "+fn+" as subject\n\n@pytest.mark.parametrize('value,expected', [\n"+examples.map(([x,y])=>"    ("+x+", "+(y?"True":"False")+"),").join("\n")+"\n])\ndef test_duel(value, expected):\n    assert subject(value) is expected\n");
}
$("pytest").onclick=()=>exportTest(true);
$("ruleFile").onclick=()=>exportTest(false);
load(presets[0],0);
