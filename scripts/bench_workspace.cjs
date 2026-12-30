// Read public path metadata only. Never check out or execute upstream sources.
const {execFileSync} = require("node:child_process");
const {plan} = require("../web/workspace.js");
const api = path=>JSON.parse(execFileSync("gh",["api",path],{maxBuffer:50_000_000,timeout:60000}));
for (const [repo,expected] of [["microsoft/vscode","npm"],["kubernetes/kubernetes","Make"]]) {
  const tree=api("repos/"+repo+"/git/trees/HEAD?recursive=1");
  const paths=tree.tree.filter(entry=>entry.type==="blob").map(entry=>entry.path);
  const started=performance.now();
  const rows=plan(paths);
  console.log(repo,tree.sha,paths.length,"paths",tree.truncated?"PARTIAL":"complete tree",
    rows.length,"suggestions",Array.from(new Set(rows.map(r=>r.tool))),Math.round(performance.now()-started),"ms");
  if(tree.truncated || !rows.some(r=>r.tool===expected)) throw Error("Check manifest coverage");
}
