const assert = require("node:assert/strict");
const vscode = require("vscode");
exports.run = async () => {
  const git = (await vscode.extensions.getExtension("vscode.git").activate()).getAPI(1);
  const uri = vscode.Uri.joinPath(vscode.workspace.workspaceFolders[0].uri,"pricing.py");
  const doc = await vscode.workspace.openTextDocument(uri);
  await vscode.window.showTextDocument(doc);
  for(let i=0;i<100 && !git.getRepository(uri)?.state.HEAD?.commit;i++)
    await new Promise(resolve=>setTimeout(resolve,100));
  assert.equal(await vscode.commands.executeCommand("akuma.review"),1);
  const item = vscode.languages.getDiagnostics(uri).find(d=>d.source==="AKUMA");
  assert.match(item.message,/total = 500/);
  assert.equal(item.range.start.line,1);
  console.log("Verified AKUMA diagnostic at pricing.py:2");
};
