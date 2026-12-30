"use strict";
// Paths only. Commands are fixed suggestions and never interpolated with user input.
const checks = [
  ["Docker",/^(Dockerfile(\..*)?|(?:docker-)?compose\.ya?ml)$/,"docker build --check ."],
  ["npm",/^package(-lock)?\.json$/,"npm test"],
  ["pip",/^requirements[^/]*\.txt$/,"python -m pip check"],
  ["Vite",/^vite\.config\.[cm]?[jt]s$/,"vite build"],
  ["Kubernetes",/^kustomization\.ya?ml$/i,"kubectl kustomize ."],
  ["uv",/^uv\.lock$/,"uv lock --check"],
  ["Make",/^(GNUmakefile|[Mm]akefile)$/,"make test"],
  ["pnpm",/^pnpm-(lock|workspace)\.yaml$/,"pnpm test"],
  ["NuGet",/^(NuGet\.Config|packages\.lock\.json|.+\.[cf]sproj)$/i,"dotnet test"],
  ["Yarn",/^yarn\.lock$/,"yarn test"],
  ["Cargo",/^Cargo\.toml$/,"cargo test --locked"],
  ["Maven",/^pom\.xml$/,"mvn test"],
  ["CMake",/^CMakeLists\.txt$/,"cmake -S . -B build"],
  ["Gradle",/^build\.gradle(\.kts)?$/,"gradle test"],
  ["Webpack",/^webpack\.config\.[cm]?[jt]s$/,"webpack --mode production"]
];
function plan(paths) {
  const groups = new Map();
  let seen=0;
  for (const path of paths) {
    if (++seen>100000) throw Error("Over 100,000 paths. Select one package at a time.");
    if (/(^|\/)(\.git|node_modules|\.venv|vendor|target|dist|build|__pycache__)\//.test(path)) continue;
    const split=path.lastIndexOf("/");
    const name=path.slice(split+1), dir=path.slice(0,split+1)||"./";
    for (const [tool,pattern,command] of checks) {
      if (!pattern.test(name)) continue;
      if (!groups.has(dir)) groups.set(dir,new Map());
      const group=groups.get(dir);
      group.set(tool,tool==="Docker" && name.endsWith("ml") ? "docker compose config --quiet" : command);
    }
  }
  const result=[];
  for(const [dir,tools] of groups) {
    if (tools.has("pnpm") || tools.has("Yarn")) tools.delete("npm");
    for(const [tool,command] of tools) result.push({dir,tool,command});
  }
  return result;
}
if(typeof module!=="undefined") module.exports={checks,plan};
else {
  const byId=id=>document.getElementById(id);
  const picker=byId("folder"), out=byId("plan"), save=byId("savePlan");
  let report="";
  function show(paths) {
    save.disabled=true;
    try {
      const rows=plan(paths);
      report=JSON.stringify(rows,null,2);
      out.textContent=rows.length ? rows.length+" suggested checks\n\n"+rows.slice(0,60)
        .map(r=>r.dir+"  ·  "+r.tool+"  →  "+r.command).join("\n")+
        (rows.length>60?"\nDownload JSON to see all.":"") : "No supported manifests found. Try the Git Diff Lens.";
      save.disabled=!rows.length;
    } catch(e) {out.textContent=e.message;}
  }
  byId("pick").onclick=()=>picker.click();
  picker.onchange=()=>{if(picker.files.length) show((function*(){
    for(const file of picker.files) yield file.webkitRelativePath.split("/").slice(1).join("/");
  })());picker.value="";};
  byId("samplePlan").onclick=()=>show(["ui/package.json","ui/pnpm-lock.yaml","api/uv.lock","api/Dockerfile","infra/kustomization.yaml"]);
  save.onclick=()=>{
    const link=document.createElement("a");
    link.href=URL.createObjectURL(new Blob([report],{type:"application/json"}));
    link.download="akuma-checks.json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  };
  byId("measure").onclick=()=>{
    let total=0,passed=0;
    const operators=["<","<=",">",">=","==","!=","===","!=="];
    const truth=[(x,n)=>x<n,(x,n)=>x<=n,(x,n)=>x>n,(x,n)=>x>=n,(x,n)=>x===n,(x,n)=>x!==n,(x,n)=>x===n,(x,n)=>x!==n];
    for(const [i,op] of operators.entries()) for(const [j,op2] of operators.entries())
      for(let a=-3;a<=3;a++) for(let b=-3;b<=3;b++){
        const rule="x "+op+" "+a+" or x == -4";
        const candidate="x "+op2+" "+b+" and x != 4";
        const expected=[0,-1,1,-2,2,-3,3,-4,4,-5,5].find(x=>
          (truth[i](x,a)||x===-4)!==(truth[j](x,b)&&x!==4));
        const result=analyze({rule,a:candidate,b:rule,tests:"0"});
        total++;
        if(result.errors[0]?.x===expected && !result.errors[1]) passed++;
      }
    byId("score").textContent=passed+" / "+total+" matched brute force. Synthetic integer rules only.";
  };
}
if(typeof document!=="undefined") document.getElementById("tour").onclick=()=>{
  document.getElementById("logicMode").click();
  document.querySelector('[data-index="0"]').click();
};
