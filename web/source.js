"use strict";
function setMode(full){
  $("logicPane").hidden=full;
  $("sourcePane").hidden=!full;
  $("logicMode").setAttribute("aria-pressed",String(!full));
  $("sourceMode").setAttribute("aria-pressed",String(full));
}
$("sourceMode").onclick=()=>setMode(true);
$("logicMode").onclick=()=>setMode(false);
const sourceFields=["sourcePath","expectation","sourceA","sourceB"];
function invalidate(){
  $("sourceStatus").textContent="Contains your code. Keep it private.";
  $("reportResult").replaceChildren();
}
sourceFields.forEach(id=>$(id).oninput=invalidate);
$("restoreSource").onclick=()=>{
  sourceFields.forEach(id=>$(id).value=$(id).defaultValue);
  invalidate();
};
$("bundle").onclick=()=>{
  const [path,requirement,...candidates]=sourceFields.map(id=>$(id).value);
  const status=$("sourceStatus");
  if(!/^(?:[\w.-]+\/)*[\w.-]+\.py$/.test(path)||path.split("/").some(p=>p===".."||p===".")||path.length>240){
    status.textContent="Enter a relative Python source path.";return;
  }
  if(!requirement.trim()||requirement.length>40000||candidates.some(s=>!s.trim()||new Blob([s]).size>128000)){
    status.textContent="Provide an expectation and two files up to 128 KB each.";return;
  }
  const data=JSON.stringify({format:"akuma-source-1",path,requirement,candidates},null,2);
  if(new Blob([data]).size>300000){status.textContent="Bundle too large. Keep it under 300 KB.";return}
  save("source-duel.json",data);
  status.textContent="Prepared locally. Run the bundle in AKUMA to get results.";
};
$("reportOpen").onclick=()=>$("reportFile").click();
$("reportFile").onchange=async event=>{
  const file=event.target.files[0];
  if(!file)return;
  event.target.value="";
  const area=$("reportResult");
  area.replaceChildren();
  try{
    if(file.size>5000000)throw Error();
    const d=JSON.parse(await file.text());
    if(d.feature!=="source-duel"||!Array.isArray(d.candidates)||d.candidates.length<2||d.candidates.length>8)throw Error();
    part(area,"h3","Imported run · "+d.target+" · "+d.outcome);
    for(const row of [d.baseline,...d.candidates]){
      const line=part(area,"div","","result");
      part(line,"strong",row.label);
      part(line,"span",row.verdict);
      if(row.score)part(line,"span",row.score.tests+"/"+d.tests+" tests · "+row.score.probes+"/"+d.probes+" rule checks");
      if(row.counterexample)part(line,"span","Failed input "+JSON.stringify(row.counterexample.smallest.input));
    }
  }catch{area.textContent="Choose a Code Duel JSON report under 5 MB."}
};
