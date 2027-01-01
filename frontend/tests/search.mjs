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

const geo = await build({
  entryPoints: [fileURLToPath(new URL("../src/lib/chinaMap.ts", import.meta.url))],
  bundle: true, write: false, format: "esm", platform: "node",
});
const { CHINA_PROVINCES, resolveChinaProvinces } = await import("data:text/javascript;base64," +
  Buffer.from(geo.outputFiles[0].contents).toString("base64"));
assert.equal(new Set(CHINA_PROVINCES.map(p => p.adcode)).size, 34);
for (const [place, label] of [["Hong Kong", "香港"], ["澳門", "澳门"], ["Macao", "澳门"],
  ["臺北", "台湾"], ["Taipei", "台湾"], ["Xi’an", "陕西"], ["HK", "香港"]]) {
  assert.deepEqual(resolveChinaProvinces(place), [label]);
}
assert.equal(resolveChinaProvinces("香港、深圳、台北、新竹、澳门").length, 4);
