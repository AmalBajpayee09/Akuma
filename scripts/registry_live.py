"""Exercise a disposable npm registry inside the image builder without external accounts."""

import os
import secrets
import subprocess
import tempfile
from pathlib import Path

from akuma.lab.workspace import verify

SERVER = r"""
const fs = require('fs'), http = require('http'), crypto = require('crypto');
const token = fs.readFileSync('/run/secrets/npm','utf8');
const archive = fs.readFileSync('/build/internal.tgz');
const origin = 'http://127.0.0.1:4873';
const server = http.createServer((req,res) => {
  if(req.headers.authorization !== 'Bearer '+token){res.writeHead(401);return res.end();}
  if(req.url==='/internal.tgz') return res.end(archive);
  if(req.url!=='/akuma-private'){res.writeHead(404);return res.end();}
  const dist = {tarball:origin+'/internal.tgz',integrity:'sha512-'+crypto.createHash('sha512').update(archive).digest('base64')};
  const version={name:'akuma-private',version:'1.0.0',dist};
  res.setHeader('Content-Type','application/json');
  res.end(JSON.stringify({name:version.name,versions:{'1.0.0':version},'dist-tags':{latest:version.version}}));
});
server.listen(4873,'127.0.0.1',async()=>{
  try{
    if((await fetch(origin+'/akuma-private')).status!==401)throw Error('missing auth gate');
    const npm=require('child_process').spawn('npm',['install','--ignore-scripts','--no-audit','--no-fund','--fetch-retries=0'],{
      cwd:'/opt/akuma',stdio:'inherit',env:{...process.env,NPM_TOKEN:token,NPM_CONFIG_USERCONFIG:'/build/npmrc'}
    });
    npm.once('exit',code=>{process.exitCode=code===0?0:1;server.close()});
  } catch(e){process.exitCode=1;server.close();}
});
"""
RECIPE = """FROM node:22-bookworm AS provision
WORKDIR /build
COPY . .
RUN tar -czf internal.tgz package
RUN mkdir -p /opt/akuma && cp package.json /opt/akuma/
RUN --network=none --mount=type=secret,id=npm,required=true node registry.cjs
FROM node:22-bookworm
COPY --from=provision /opt/akuma/node_modules /opt/akuma/node_modules
"""


def check(folder):
    build = folder / "build"
    package = build / "package"
    package.mkdir(parents=True)
    (package / "package.json").write_text('{"name":"akuma-private","version":"1.0.0"}')
    (package / "index.js").write_text("module.exports = n => n * 3")
    (build / "registry.cjs").write_text(SERVER)
    (build / "npmrc").write_text(
        "registry=http://127.0.0.1:4873/\n//127.0.0.1:4873/:_authToken=${NPM_TOKEN}\n"
    )
    (build / "package.json").write_text(
        '{"private":true,"dependencies":{"akuma-private":"1.0.0"}}'
    )
    secret = folder / "disposable"
    secret.write_text(secrets.token_hex(32))
    tag = "akuma-private:local"
    try:
        subprocess.run(
            [
                "docker",
                "build",
                "--secret",
                f"id=npm,src={secret}",
                "-f",
                "-",
                "-t",
                tag,
                str(build),
            ],
            input=RECIPE.encode(),
            env={**os.environ, "DOCKER_BUILDKIT": "1"},
            check=True,
            timeout=360,
        )
    finally:
        secret.unlink()
    root = folder / "source"
    pkg = root / "packages" / "shop"
    pkg.mkdir(parents=True)
    (root / "package.json").write_text('{"private":true,"workspaces":["packages/*"]}')
    (pkg / "package.json").write_text(
        '{"name":"shop","scripts":{"test":"node --test test.cjs"}}'
    )
    test = pkg / "test.cjs"
    for expected, verdict in [(6, "PASS"), (7, "FAIL")]:
        test.write_text(
            """const assert = require('node:assert/strict');
assert.equal(process.env.NPM_TOKEN,undefined);
assert.equal(require('node:fs').existsSync('/run/secrets/npm'),false);
assert.equal(require('akuma-private')(2),"""
            + str(expected)
            + ");"
        )
        outcome = verify(root, "node", tag)
        print("PRIVATE REGISTRY", outcome, flush=True)
        assert outcome["verdict"] == verdict


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
