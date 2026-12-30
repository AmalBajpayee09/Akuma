const {analyze,parse}=require("./duel.js");
const assert=require("node:assert/strict");
const ops=["<",">","<=",">=","==","!=","===","!=="];
const ordered=[0,-1,1,-2,2,-3,3,-4,4,-5,5];
let count=0;
for(const op of ops)for(const other of ops)for(let a=-3;a<=3;a++)for(let b=-3;b<=3;b++){
  const left="x "+op+" "+a+" or x == -4";
  const right="x "+other+" "+b+" and x != 4";
  const p=parse(left),q=parse(right);
  const model=analyze({rule:left,a:right,b:left,tests:"0, 1"});
  const expected=ordered.find(x=>p.run(x)!==q.run(x));
  assert.equal(model.errors[0]?.x,expected);
  assert.equal(model.errors[1],undefined);
  count++;
}
assert.equal(parse("x == 0 or x > 2 and x < 4").run(0),true);
assert.equal(parse("x == 0 or x > 2 and x < 4").run(4),false);
assert.equal(analyze({rule:"v >= -1000000000",a:"v > -1000000000",b:"v >= -1000000000",tests:"0"}).witness.x,-1000000000);
console.log(count+" compound witness comparisons passed");
