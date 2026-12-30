/* Integer predicates only. Never evaluate pasted source. */
"use strict";
const LIMIT = 1_000_000_000;
const ops = {
  "<":(x,n)=>x<n, "<=":(x,n)=>x<=n, ">":(x,n)=>x>n, ">=":(x,n)=>x>=n,
  "==":(x,n)=>x===n, "!=":(x,n)=>x!==n, "===":(x,n)=>x===n, "!==":(x,n)=>x!==n
};
function parse(text) {
  if(typeof text!=="string" || text.length>500) throw Error("Use up to 500 characters per expression.");
  const parts=text.trim().replace(/^return\s+/,"").replace(/;$/,"").split(/\s*(\|\||&&|\band\b|\bor\b)\s*/);
  if(parts.length>23) throw Error("Use at most 12 comparisons per expression.");
  const groups=[[]], atoms=[];
  for(let i=0;i<parts.length;i+=2) {
    const match=parts[i].match(/^([a-zA-Z_]\w{0,49})\s*(===|!==|==|!=|>=|<=|>|<)\s*(-?(?:0|[1-9]\d{0,9}))$/);
    if(!match||Math.abs(+match[3])>LIMIT) throw Error("Use comparisons like total >= 500. Join them with and / or. Constants must be integers within ±1 billion.");
    if(i && ["||","or"].includes(parts[i-1])) groups.push([]);
    const atom={name:match[1],op:match[2],n:+match[3]};
    groups.at(-1).push(atom);
    atoms.push(atom);
  }
  return {atoms,run:x=>groups.some(group=>group.every(a=>ops[a.op](x,a.n)))};
}
function analyze({rule,a,b,tests}) {
  const predicates=[rule,a,b].map(parse);
  const atoms=predicates.flatMap(p=>p.atoms);
  if(new Set(atoms.map(t=>t.name)).size!==1) throw Error("Use the same input name in both patches and the requirement.");
  if(typeof tests!=="string"||tests.length>500) throw Error("Check the sample inputs.");
  const raw=tests.trim().split(/[\s,]+/);
  if(raw.length>40 || raw.some(s=>! /^-?(?:0|[1-9]\d{0,9})$/.test(s)||Math.abs(+s)>LIMIT)) throw Error("Enter 1–40 sample integers within ±1 billion.");
  const samples=[...new Set(raw.map(Number))];
  const probes=[...new Set([0,...atoms.flatMap(({n})=>[n-1,n,n+1])])].sort((x,y)=>Math.abs(x)-Math.abs(y)||x-y);
  const row=x=>({x,expected:predicates[0].run(x),a:predicates[1].run(x),b:predicates[2].run(x)});
  const rows=probes.map(row);
  const errors=["a","b"].map(key=>rows.find(r=>r[key]!==r.expected));
  const verdict=errors[0]?(errors[1]?"Neither matches":"Patch B matches"):(errors[1]?"Patch A matches":"Both match");
  const witness=rows.find(r=>r.a!==r.b)||errors[0]||row(samples[0]);
  const points=[...new Set([...samples,...probes])].sort((x,y)=>x-y);
  return {name:atoms[0].name,verdict,witness,errors,samples:samples.map(row),cases:points.map(row),row};
}
if(typeof module!=="undefined") module.exports={analyze,parse};
