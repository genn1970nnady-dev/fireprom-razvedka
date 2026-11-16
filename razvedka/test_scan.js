const fs=require("fs"); const {JSDOM}=require("jsdom");
const BASE="http://127.0.0.1:8000"; const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
  let html=fs.readFileSync("web/index.html","utf8").replace('<script src="app.js"></script>',"");
  const dom=new JSDOM(html,{url:BASE+"/",runScripts:"outside-only",pretendToBeVisual:true});
  const {window}=dom; const errors=[];
  window.addEventListener("error",e=>errors.push(e.message));
  window.fetch=(ū,c)=>fetch(ū.startsWith("http")?ū:BASE+ū,c);
  window.scrollTo=()=>{}; window.confirm=()=>true;
  window.eval(fs.readFileSync("web/app.js","utf8"));
  await sleep(2200);
  const $=s=>window.document.querySelector(s);
  const T=s=>($(s)?$(s).textContent.trim():"<none>");
  console.log("до запуска:", T("#syncTime"), "|", T("#lastRun").slice(0,50));
  window.document.querySelector("[data-open-scan]").click();
  for(let i=0;i<40;i++){
    await sleep(1000);
    if(i%5===0) console.log("  прогресс:", T("#scanPct"), "|", T("#scanLabel"), "|", T("#scanSteps .sstep.act"));
    if($("#scanDone").textContent.trim()) break;
  }
  console.log("итог:", T("#scanDone"), "| шагов завершено:", window.document.querySelectorAll("#scanSteps .sstep.done").length);
  console.log("лог (последние 3):");
  Array.from(window.document.querySelectorAll("#scanLog div")).slice(-3).forEach(d=>console.log("   ", d.textContent.trim().slice(0,110)));
  await sleep(1500);
  console.log("после: syncTime =", T("#syncTime"), "| индекс =", T("#kIndex"), "| позиций =", T("#kPositions"));
  console.log("ошибки JS:", errors.length?errors:"нет");
  process.exit(0);
})().catch(e=>{console.error("FAIL",e);process.exit(1);});
