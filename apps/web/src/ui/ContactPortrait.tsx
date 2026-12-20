import { useEffect, useRef } from "react";
import { useDisplay } from "../screens/settings/display";
import { pub } from "./paths";

const base = "commander-stage/v1/contacts/";
export function ContactPortrait({id, avatar=false}:{id:string; avatar?:boolean}) {
  const ref=useRef<HTMLCanvasElement>(null);
  const {effects}=useDisplay();
  useEffect(()=>{
    const canvas=ref.current;
    if(!canvas || !effects) return;
    const stop=new AbortController();
    const motion=matchMedia("(prefers-reduced-motion: reduce)");
    const start=async()=>{
      try {
        const path=new URL(pub(base+"player.js"),document.baseURI).href;
        const player=await import(/* @vite-ignore */ path);
        if(!stop.signal.aborted) await player.play(canvas,id,stop.signal);
      } catch(error) {
        if(!stop.signal.aborted) console.warn("肖像加载失败",id,error);
        stop.abort();
      }
    };
    if(!motion.matches) void start();
    return ()=>{stop.abort();delete canvas.dataset.clip;};
  },[id,effects,avatar]);
  const still=<img src={pub(base+id+".webp")} width={avatar?46:384} height={avatar?46:384} alt=""/>;
  return avatar?still:<div className="ry-transmission">
    {still}
    <canvas key={id} ref={ref} aria-hidden="true"/>
  </div>;
}
