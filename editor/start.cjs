const path = require("node:path");
require("@vscode/test-electron").runTests({
  extensionDevelopmentPath: __dirname,
  extensionTestsPath: path.join(__dirname,"smoke.cjs"),
  launchArgs: [process.env.SAMPLE, "--disable-workspace-trust", "--disable-gpu", "--no-sandbox"]
}).catch(e => {console.error(e);process.exitCode=1;});
