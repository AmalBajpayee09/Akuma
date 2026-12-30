const fs = require("node:fs");
const path = require("node:path");
const html = fs.readFileSync(path.join(__dirname,"../src/akuma/interfaces/lens.html"),"utf8");
const start = html.indexOf("const ops=");
const end = html.indexOf("let changes=",start);
if (start < 0 || end < 0) throw Error("Missing standalone lens scanner");
fs.writeFileSync(path.join(__dirname,"scanner.js"),'"use strict";\n'+html.slice(start,end)+'module.exports={scan};\n');
fs.copyFileSync(path.join(__dirname,"../LICENSE"),path.join(__dirname,"LICENSE"));
