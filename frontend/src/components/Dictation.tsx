import { useEffect, useRef, useState } from "react";
import { Mic, MicOff } from "lucide-react";
import { api } from "../api";
import type { VoiceSettingsPublic } from "../types";

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => resolve(String(reader.result || ""));
    reader.onerror = reject;
    reader.readAsDataURL(blob);
  });
}


type Recognition = {
  lang:string; interimResults:boolean; start:()=>void; stop:()=>void; abort:()=>void;
  onresult:(e:{results:ArrayLike<ArrayLike<{transcript:string}>>})=>void;
  onerror:()=>void; onend:()=>void;
};

export function Dictation({voice, onText, onToast, label, beforeStart}: {
  voice?: VoiceSettingsPublic; onText:(text:string)=>void; onToast:(s:string)=>void;
  label:string; beforeStart?:()=>void;
}) {
  const cloud = voice?.has_cloud_voice && voice.provider !== "browser";
  const [state,setState] = useState<"idle"|"listening"|"busy">("idle");
  const end = useRef<((cancel:boolean)=>void)|null>(null);
  const seq = useRef(0);
  useEffect(()=>()=>{seq.current++;end.current?.(true);},[]);
  const toggle = async () => {
    if (end.current) {end.current(false);return;}
    beforeStart?.();
    const id = ++seq.current;
    const valid = ()=>seq.current===id;
    const done = () => {if(valid()){setState("idle");end.current=null;}};
    const result = (raw:string) => {
      if(!valid())return;
      const text = raw.trim().replace(/[。！？]+$/,"");
      if(text)onText(text);else onToast("没有听清，请重试。");
    };
    let stream:MediaStream|undefined;
    const release = ()=>stream?.getTracks().forEach(track=>track.stop());
    try {
      if(cloud){
        setState("busy");
        stream = await navigator.mediaDevices.getUserMedia({audio:true});
        if(!valid()){release();return;}
        const rec = new MediaRecorder(stream);
        const chunks:Blob[]=[];
        rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
        rec.onstop=async()=>{
          release();
          if(!valid())return;
          end.current=null;
          setState("busy");
          try {
            const blob=new Blob(chunks,{type:rec.mimeType||"audio/webm"});
            if(blob.size<200){result("");return;}
            const data=await blobToBase64(blob);
            if(!valid())return;
            const ext = blob.type.includes("mp4")?"mp4":blob.type.includes("ogg")?"ogg":"webm";
            const reply=await api.transcribeASR({audio_base64:data,filename:"voice."+ext,mime_type:blob.type});
            result(reply.text);
          } catch {if(valid())onToast("听写失败，请检查语音设置或改用键盘。");}
          finally {done();}
        };
        end.current=cancel=>{if(cancel)rec.onstop=null;if(rec.state!=="inactive")rec.stop();release();};
        rec.start();
        onToast("正在录音。再点一次停止，录音会发给所选语音服务。");
      } else {
        const w=window as unknown as {SpeechRecognition?:new()=>Recognition;webkitSpeechRecognition?:new()=>Recognition};
        const SR=w.SpeechRecognition || w.webkitSpeechRecognition;
        if(!SR){onToast("浏览器不支持听写，请用键盘输入或在语音设置中选择云端识别。");return;}
        const rec=new SR();
        rec.lang="zh-CN";rec.interimResults=false;
        rec.onresult=e=>result(e.results[0]?.[0]?.transcript||"");
        rec.onend=done;
        rec.onerror=()=>{if(valid())onToast("听写失败，请检查麦克风权限和网络。");done();};
        end.current=cancel=>cancel?rec.abort():rec.stop();
        rec.start();
        onToast("正在听写，说完后自动填入。");
      }
      setState("listening");
    } catch {release();done();if(valid())onToast("无法启用麦克风，请检查权限。");}
  };
  return <button type="button" className={"btn sm "+(state==="listening"?"danger":"")}
    aria-label={state==="listening"?"停止听写":label} disabled={state==="busy"}
    title={label+(cloud?" · 录音将发送至所选语音服务":" · 浏览器听写可能联网")}
    onClick={()=>void toggle()}>{state==="busy"?"…":state==="listening"?<MicOff size={15}/>:<Mic size={15}/>}</button>;
}
