import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X, ArrowUpRight } from "lucide-react";
import { api } from "../api";

const repo="risingstarmier/opportunity-radar-oss";
const channelKey="or-update-channel";
const version=(s:string)=>/^v?(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+))?$/.exec(s);
function newer(candidate:string,current:string){
  const a=version(candidate), b=version(current);
  if(!a||!b)return false;
  for(let n=1;n<=4;n++){
    const left=Number(a[n]??Infinity),right=Number(b[n]??Infinity);
    if(left!==right)return left>right;
  }
  return false;
}

export function DesktopAbout(){
  const qc=useQueryClient();
  const dialog=useRef<HTMLDialogElement>(null);
  const [visible,setVisible]=useState(false);
  const [beta,setBeta]=useState(()=>localStorage.getItem(channelKey)==="beta");
  const [confirm,setConfirm]=useState(false);
  const [message,tell]=useState("");
  useEffect(()=>{
    const show=()=>{setVisible(true);dialog.current?.showModal()};
    window.addEventListener("or-about",show);
    return ()=>window.removeEventListener("or-about",show);
  },[]);
  const health=useQuery({queryKey:["or-runtime"],queryFn:async()=>{
    const r=await fetch("/api/v1/health",{cache:"no-store"});
    if(!r.ok)throw Error();
    return r.json() as Promise<{version:string;desktop:boolean;index:string;schema:string}>
  }});
  const info=health.data;
  const host=useQuery({queryKey:["host"],queryFn:()=>api.host(),enabled:!!info?.desktop&&visible,staleTime:0});
  const h=host.data;
  const configure=useMutation({mutationFn:api.host,onSuccess:(data,input)=>{
    qc.setQueryData(["host"],data);
    if(input?.copy_stable){setConfirm(false);tell("已导入。请检查看板和申请记录。");window.dispatchEvent(new Event('or-imported'));void qc.invalidateQueries()}
    else tell("设置已保存");
  },onError:(e:Error)=>tell(e.message)});
  const check=useMutation({mutationFn:async()=>{
    const response=await fetch("https://api.github.com/repos/"+repo+"/releases?per_page=30",{credentials:"omit",signal:AbortSignal.timeout(10000)});
    if(!response.ok)throw Error();
    const releases=await response.json() as {tag_name:string;draft:boolean;prerelease:boolean}[];
    const tag=releases.filter(r=>!r.draft&&(beta||!r.prerelease)).reduce((v,r)=>newer(r.tag_name,v)?r.tag_name:v,info!.version);
    return tag===info!.version?"":tag;
  }});
  return <dialog aria-label="关于机会雷达" ref={dialog} className="activity-panel host-panel" onClose={()=>{setVisible(false);setConfirm(false)}}>
    <header><strong>关于机会雷达</strong><button aria-label="关闭关于" onClick={()=>dialog.current?.close()}><X size={18}/></button></header>
    <section>
      <div className="host-brand"><img src="/icon-192.png" alt=""/><div><h2>机会雷达</h2>
        <p>{info?.desktop?"Windows 桌面版":"网页服务"} · {info?.version||"读取版本中"}</p></div></div>
      {h&&<>
        <label><input type="checkbox" checked={!h.close_exits} disabled={configure.isPending} onChange={e=>configure.mutate({close_exits:!e.target.checked})}/> 关闭窗口后在托盘继续运行</label>
        <p>从托盘可暂停采集或完全退出。{h.paused?"当前已暂停。":""}</p>
        <label>手机访问
          <select className="input" value={h.lan} disabled={configure.isPending} onChange={e=>configure.mutate({lan:e.target.value})}>
            <option value="">仅本机</option>{h.addresses.map(ip=><option key={ip}>{ip}</option>)}
          </select>
        </label>
        <p>{h.lan?"在同一网络打开 http://"+h.lan+":"+h.port:"先在手机访问设置中启用 PIN。仅在可信网络选择地址，退出后自动关闭。"}</p>
        {h.stable && <button className="btn sm" onClick={()=>setConfirm(true)}>从正式版导入资料</button>}
        {confirm && <article><p>只在空库中复制信源、机会、收藏与申请记录。不会改动正式版，不导入模型密钥和推送设置。同步前请核对信源。</p>
          <button className="btn primary" disabled={configure.isPending} onClick={()=>configure.mutate({copy_stable:true})}>复制资料</button>
          <button className="btn" onClick={()=>setConfirm(false)}>取消</button></article>}
        {message&&<p role="status">{message}</p>}
      </>}
      <h3>版本更新</h3>
      <div className="scope-tabs">{["稳定版","含测试版"].map((v,i)=><button key={v} disabled={check.isPending} aria-pressed={beta===!!i} onClick={()=>{localStorage.setItem(channelKey,i?"beta":"stable");setBeta(!!i);check.reset()}}>{v}</button>)}</div>
      <button className="btn" disabled={!info||check.isPending} onClick={()=>check.mutate()}>{check.isPending?"正在检查…":"检查 GitHub 更新"}</button>
      <p>{check.isError?"暂时无法检查，请稍后再试。":check.isSuccess?check.data?"新版本 "+check.data:"此频道暂无更高版本。":"只在点击时检查，可自行选择安装。"}</p>
      <a href={"https://github.com/"+repo+"/releases"+(check.data?"/tag/"+check.data:"")} target="_blank" rel="noopener noreferrer">查看发布记录 <ArrowUpRight size={14}/></a>
      <details><summary>诊断信息</summary><p>后端 {info?.version} · 数据结构 {info?.schema} · 索引 {info?.index}</p>
      {h&&<p>应用 {h.version} · 构建 {h.build} · 端口 {h.port}</p>}</details>
    </section>
  </dialog>
}
