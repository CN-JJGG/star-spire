const body={version:1,mode:"expedition",preset:2,commander:"raynor",name:"x",player:"P",seed:""};
(async()=>{
 for (const port of [8770,8781]) {
  const r = await fetch("http://127.0.0.1:"+port+"/api/journeys",{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify(body)});
  const t = await r.text();
  console.log("port",port,"status",r.status,"body",JSON.stringify(t));
 }
})();