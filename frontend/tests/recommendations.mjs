import {build} from "esbuild";
import assert from "node:assert/strict";
import {fileURLToPath} from "node:url";

const js = await build({
  entryPoints:[fileURLToPath(new URL("../src/lib/recommendations.ts", import.meta.url))],
  bundle:true, write:false, format:"esm", platform:"node"
});
const {personalize} = await import("data:text/javascript;base64," +
  Buffer.from(js.outputFiles[0].contents).toString("base64"));

const rows = [
  ["Research Fellow", "phd","Paris","No remote work"],
  ["Postdoctoral astrophysics", "job","London","Hybrid"],
  ["Quantum sensing PhD","phd","Berlin",""],
  ["Summer Intern, Engineer","summer_intern","Shanghai","Remote"],
  ["Data Engineer","job","Singapore","No remote work"],
  ["Photonic Quantum sensing","job","Tokyo",""],
].map(([title,category,location,mode],i)=>({id:i,title,source:"org"+i,
  opportunity:{category,location,employment:{work_mode:mode}}}));
const base={topics:[],words:"",place:"",learn:false,votes:{}};
const rank=(patch,mode="research",history=rows)=>personalize(rows,mode,{...base,...patch},history);
assert.deepEqual(rank({}).items,rows);
assert.equal(rank({topics:["博士"]}).items[0].id,2);
assert.equal(rank({words:"量子传感",place:"德国"}).items[0].id,2);
assert.equal(rank({topics:["远程"]},"employment").items[0].id,3);
assert.equal(rank({topics:["实习"],place:"上海"},"employment").items[0].id,3);
assert.equal(rank({votes:{org2:-1},words:"量子传感"}).items.at(-1).id,2);
assert.equal(rank({votes:{org4:1}},"employment").items[0].id,4);
rows[2].user_status="applied";
assert.equal(rank({learn:true}).items[0].id,5);
assert.equal(rank({learn:true}).reasons.get(2).length,0);
assert.deepEqual(rank({learn:false}).items,rows);
assert.equal(rank({learn:true},"employment",[rows[4]]).items[0].id,0);
rows[4].opportunity.deadline="2001-01-01";
assert.equal(rank({votes:{org4:1}},"employment").items.at(-1).id,4);
console.log("Recommendation checks passed");

const work = ["Product Manager","Product Engineer","Full Stack Engineer","Dubbing Specialist"].map(
  (title,id)=>({id,title,source:"org"+id,track:"employment",opportunity:{location:id===2?"London":"Paris"}}));
const suggest=words=>personalize(work,"employment",{...base,words});
assert.equal(suggest("偏产品的研发工程师").items[0].id,1);
assert.equal(suggest("想做配音方面的工作").items[0].id,3);
assert.equal(suggest("想找全栈程序员的工作").items[0].id,2);
assert.equal(suggest("全栈,不要伦敦").items.at(-1).id,2);
assert.equal(suggest("全栈,全栈").reasons.get(2).length,1);
assert.equal(suggest("巴黎的全栈工程师").reasons.get(2).length,0);
