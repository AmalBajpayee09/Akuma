const {plan,checks}=require("./workspace.js");
const assert=require("node:assert/strict");
const files=["Dockerfile","package.json","requirements.txt","vite.config.ts","kustomization.yaml","uv.lock","Makefile","pnpm-lock.yaml","App.csproj","yarn.lock","Cargo.toml","pom.xml","CMakeLists.txt","build.gradle.kts","webpack.config.js"];
assert.deepEqual(plan(files.map((f,i)=>i+"/"+f)).map(r=>r.tool),checks.map(c=>c[0]));
assert.deepEqual(plan(["ui/package.json","ui/yarn.lock","vendor/package.json"]).map(r=>r.tool),["Yarn"]);
assert.equal(plan([...Array(99999).fill("src/x.ts"),"api/pom.xml"])[0].tool,"Maven");
assert.throws(()=>plan(Array(100001).fill("x")),/100,000/);
console.log("15 manifest profiles and 100,000 paths checked");
