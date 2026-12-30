"use strict";
const vscode = require("vscode");
const {scan} = require("./scanner");

exports.activate = context => {
  const problems = vscode.languages.createDiagnosticCollection("AKUMA");
  context.subscriptions.push(problems,
    vscode.workspace.onDidChangeTextDocument(e => problems.delete(e.document.uri)),
    vscode.workspace.onDidCloseTextDocument(d => problems.delete(d.uri)),
    vscode.commands.registerCommand("akuma.review", async () => {
      const doc = vscode.window.activeTextEditor?.document;
      const warn = msg => { void vscode.window.showWarningMessage("AKUMA · " + msg); };
      if (!vscode.workspace.isTrusted || doc?.uri.scheme !== "file" || doc.isDirty)
        return warn("Save a tracked file in a trusted Git workspace first.");
      const version = doc.version;
      problems.delete(doc.uri);
      try {
        const git = await vscode.extensions.getExtension("vscode.git")?.activate();
        const repo = git?.getAPI(1).getRepository(doc.uri);
        if (!repo?.state.HEAD?.commit) return warn("Open a Git repository with a commit.");
        const base = repo.state.HEAD.commit;
        const patch = await repo.diffWithHEAD(doc.uri.fsPath);
        if (doc.isClosed || doc.version !== version || repo.state.HEAD?.commit !== base)
          return warn("File or revision changed. Retry the review.");
        if (!patch) return warn("No tracked changes against HEAD.");
        if (Buffer.byteLength(patch) > 500000) return warn("Patch exceeds 500 KB.");
        const {matches} = scan(patch);
        const rows = matches.slice(0,50).filter(m => m.line > 0 && m.line <= doc.lineCount).map(m => {
          const d = new vscode.Diagnostic(doc.lineAt(m.line-1).range,
            'Try ' + m.before.name + ' = ' + m.first.x + ' · ' + m.first.before + ' → ' + m.first.after +
            ' against ' + base.slice(0,8) + '. Is this intended?', vscode.DiagnosticSeverity.Information);
          d.source = "AKUMA";
          return d;
        });
        problems.set(doc.uri,rows);
        void vscode.window.showInformationMessage("AKUMA · " + rows.length +
          " integer flips shown (max 50). Check Problems. Other changes may still matter.");
        return rows.length;
      } catch {
        warn("Git review failed. Check the built-in Git extension and repository state.");
      }
    }));
};
