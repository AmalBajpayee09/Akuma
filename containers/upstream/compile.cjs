const fs = require('node:fs'), path = require('node:path');
const ts = require('/opt/akuma/node_modules/typescript');
const options = {target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext,
  experimentalDecorators:true,useDefineForClassFields:false,esModuleInterop:true};
// Node tests need only the pinned runtime version. Never copy registry settings.
fs.mkdirSync('remote',{recursive:true});
fs.writeFileSync('remote/.npmrc','target="20.18.1"\n',{flag:'wx'});
let count = 0;
function visit(dir) {
  for (const name of fs.readdirSync(dir)) {
    const input = path.join(dir,name), out=path.join('out',path.relative('src',input));
    const stat=fs.lstatSync(input);
    if(stat.isDirectory()){fs.mkdirSync(out,{recursive:true});visit(input);continue;}
    if(!stat.isFile() || name.endsWith('.d.ts'))continue;
    if(!name.endsWith('.ts')){fs.copyFileSync(input,out);continue;}
    const code=ts.transpileModule(fs.readFileSync(input,'utf8'),{fileName:input,compilerOptions:options});
    fs.writeFileSync(out.slice(0,-3)+'.js',code.outputText);
    count++;
  }
}
fs.mkdirSync('out',{recursive:true});visit('src');console.log(count+' transpiled');
