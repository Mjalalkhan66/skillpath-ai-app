// Connects the page to the backend (AI proxy, PDF/Word export) and saves progress in this browser (no accounts).
async function api(path,method,body){let r;try{r=await fetch("/api/"+path,{method,headers:{"Content-Type":"application/json"},body:body?JSON.stringify(body):undefined})}catch(e){throw new Error("Cannot reach the server. Is uvicorn running, and are you on http://localhost:8000 ?")}
 const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(typeof d.detail=="string"?d.detail:"Request failed ("+r.status+")");return d}
const mk=()=>{const f=async(input)=>({text:(await api("ai","POST",{messages:typeof input=="string"?[{role:"user",content:input}]:input})).text});
 f.json=async p=>(await api("ai","POST",{messages:[{role:"user",content:p}],json_mode:true})).json;return f};
function pushState(S){try{localStorage.setItem("sp1",JSON.stringify(S))}catch(e){}}
function resetAll(){if(confirm("Delete all saved progress in this browser and start over?")){try{localStorage.removeItem("sp1")}catch(e){}location.reload()}}
async function downloadPack(S){let r;
 try{r=await fetch("/api/export/"+S.pk.fmt,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({include:S.pk.inc,state:{profile:S.profile,career:S.career,careers:S.careers,rm:S.rm,proj:S.proj,pf:S.pf,done:S.done}})})}
 catch(e){throw new Error("Cannot reach the server. Is uvicorn running, and are you on http://localhost:8000 ?")}
 if(!r.ok){const d=await r.json().catch(()=>({}));throw new Error(typeof d.detail=="string"?d.detail:"Download failed ("+r.status+")")}
 const blob=await r.blob(),u=URL.createObjectURL(blob),a=document.createElement("a");a.href=u;a.download="SkillPath-Learning-Pack."+(S.pk.fmt=="pdf"?"pdf":"docx");
 document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),5000)}
async function boot(){
 try{const r=await fetch("resources.json");if(!r.ok)throw 0;RES=await r.json()}catch(e){RES={courses:[],videos:[],subjects:{}};error="Could not load the course database (resources.json)."}
 try{const o=JSON.parse(localStorage.getItem("sp1")||"{}");if(o&&typeof o=="object")Object.assign(S,o);S.pk=Object.assign({fmt:"pdf",inc:{}},S.pk);S.pk.inc=Object.assign({roadmap:true,courses:true,videos:true,projects:true,portfolio:true},S.pk.inc);if(!R[S.view])S.view="dashboard"}catch(e){}
 sample=mk();
 go()}
