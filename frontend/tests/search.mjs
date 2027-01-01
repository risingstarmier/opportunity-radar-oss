import {build} from "esbuild";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";

const data = JSON.parse(readFileSync(new URL("../../tests/search_cases.json", import.meta.url), "utf8"));
const js = await build({
  entryPoints:[fileURLToPath(new URL("../src/lib/smartSearch.ts", import.meta.url))],
  bundle:true, write:false, format:"esm", platform:"node"
});
const {smartFilterAndRankArticles,cleanSpokenSearchInput} = await import("data:text/javascript;base64," +
  Buffer.from(js.outputFiles[0].contents).toString("base64"));
const items = data.items.map(([title,location,funding,deadline,category,funding_tier,work_mode], index) =>
  ({id:index+1,title,opportunity:{location,funding,deadline,category,funding_tier,employment:{work_mode}}}));
let failed = 0;
for(const [q, expected] of data.cases) {
  const actual = smartFilterAndRankArticles(items,q).items.map(x=>x.id).sort((a,b)=>a-b);
  try {
    assert.deepEqual(actual,expected);
    const spoken = cleanSpokenSearchInput("呃，帮我找一下" + q);
    assert.deepEqual(smartFilterAndRankArticles(items,spoken).items.map(x=>x.id).sort((a,b)=>a-b),expected);
  }
  catch { console.error(q,{actual,expected}); failed++; }
}
console.log(data.cases.length,"queries,",failed,"failures");
process.exitCode = failed ? 1 : 0;
