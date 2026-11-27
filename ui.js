"use strict";
(()=>{
 const titles={home:"Overview",explore:"Scholarship explorer",profile:"My profile",recommendations:"Recommendations",advisor:"Future & GPA advisor","gap-analyzer":"Scholarship Gap Analyzer",saved:"Saved scholarships",tracking:"Tracking & reminders",models:"Models & evaluation"};
 const aliases={top:"home",scholarships:"explore",academicAdvisor:"advisor",notifications:"tracking",gapAnalyzer:"gap-analyzer"};
 const sidebar=document.getElementById("appNav"),toggle=document.getElementById("menuToggle"),backdrop=document.getElementById("navBackdrop"),main=document.getElementById("mainContent"),mq=matchMedia("(max-width:800px)");
 let user=null,ready=false,active="home";

 // Theme & Accessibility Management
 function getInitialTheme() {
  const saved = localStorage.getItem("scholar_theme");
  if (saved === "dark" || saved === "light") return saved;
  return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
 }

 function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("scholar_theme", theme);
  const btn = document.getElementById("themeToggle");
  if (btn) {
   const isDark = theme === "dark";
   btn.textContent = isDark ? "☀️" : "🌙";
   btn.setAttribute("aria-label", isDark ? "Switch to light theme" : "Switch to dark theme");
   btn.setAttribute("title", isDark ? "Switch to light mode (Current: Dark)" : "Switch to dark mode (Current: Light)");
  }
  document.dispatchEvent(new CustomEvent("scholar:theme-change", { detail: { theme } }));
 }

 function initTheme() {
  const currentTheme = getInitialTheme();
  applyTheme(currentTheme);
  const btn = document.getElementById("themeToggle");
  if (btn) {
   btn.addEventListener("click", () => {
    const activeTheme = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    applyTheme(activeTheme);
   });
  }
  if (window.matchMedia) {
   window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (e) => {
    if (!localStorage.getItem("scholar_theme")) {
     applyTheme(e.matches ? "dark" : "light");
    }
   });
  }
 }

 const close=document.createElement("button");close.type="button";close.className="nav-close";close.textContent="Close menu ×";sidebar.prepend(close);
 function menu(open,returnFocus=false){sidebar.classList.toggle("is-open",open);document.body.classList.toggle("nav-open",open);backdrop.hidden=!open;toggle.setAttribute("aria-expanded",String(open));toggle.setAttribute("aria-label",open?"Close navigation":"Open navigation");sidebar.inert=mq.matches&&!open;main.inert=open&&mq.matches;if(open)close.focus();else if(returnFocus)toggle.focus();}
 toggle.addEventListener("click",()=>menu(!sidebar.classList.contains("is-open"),true));close.addEventListener("click",()=>menu(false,true));backdrop.addEventListener("click",()=>menu(false,true));mq.addEventListener("change",()=>menu(false));menu(false);
 document.addEventListener("keydown",event=>{if(!sidebar.classList.contains("is-open"))return;if(event.key==="Escape"){event.preventDefault();menu(false,true);}if(event.key==="Tab"){const nodes=[...sidebar.querySelectorAll("a[href],button")].filter(node=>node.getClientRects().length&&!node.closest("[hidden]"));const first=nodes[0],last=nodes[nodes.length-1];if(event.shiftKey&&(document.activeElement===first||!sidebar.contains(document.activeElement))){event.preventDefault();last.focus();}else if(!event.shiftKey&&(document.activeElement===last||!sidebar.contains(document.activeElement))){event.preventDefault();first.focus();}}});
 function alert(message,state="info"){const node=document.getElementById("appMessage");node.hidden=!message;node.textContent=message||"";node.dataset.state=state;node.setAttribute("role",state==="error"?"alert":"status");}
 function route(){
  let key;try{key=decodeURIComponent(location.hash.slice(1).split("?")[0]||"home");}catch{key="invalid";}if(key==="mainContent"){main.focus();return;}key=aliases[key]||key;
  document.querySelectorAll("[data-view]").forEach(node=>node.hidden=true);document.getElementById("accessGate").hidden=true;
  const view=document.querySelector(`[data-view="${Object.hasOwn(titles,key)?key:"home"}"]`),access=view?.dataset.access;
  if(!Object.hasOwn(titles,key)){document.getElementById("accessGate").hidden=false;document.getElementById("gateTitle").textContent="Page unavailable";document.getElementById("gateDescription").textContent="Choose a workspace page from the navigation.";document.getElementById("gateAuthLink").hidden=true;return;}
  if(access&&!ready){document.getElementById("accessGate").hidden=false;document.getElementById("gateTitle").textContent="Checking your session…";document.getElementById("gateDescription").textContent="Private information is loaded only after authentication.";document.getElementById("gateAuthLink").hidden=true;return;}
  if(access&&(!user||access==="admin"&&user.role!=="admin")){
   document.getElementById("accessGate").hidden=false;document.getElementById("gateTitle").textContent=user?"Administrator access required":"Sign in to your private workspace";document.getElementById("gateDescription").textContent=user?"This page contains administrator tools. Your student workspace remains available from the navigation.":"Your profile, saved list and tracking belong to your account. The verified catalogue stays public.";
   const link=document.getElementById("gateAuthLink");link.hidden=Boolean(user);link.href="/auth?next="+encodeURIComponent("/"+location.search+"#"+key);
  }else{view.hidden=false;active=key;document.dispatchEvent(new CustomEvent("scholar:view",{detail:{view:key,user}}));}
  document.getElementById("workspaceTitle").textContent=titles[key];document.title=titles[key]+" | ScholarPath";
  document.querySelectorAll("[data-nav]").forEach(link=>{if(link.dataset.nav===key)link.setAttribute("aria-current","page");else link.removeAttribute("aria-current");});menu(false);
  const visible=document.querySelector(".view:not([hidden])");const heading=visible?.querySelector("h1,h2");if(heading){heading.tabIndex=-1;heading.focus({preventScroll:true});}window.scrollTo({top:0,behavior:"auto"});
 }
 window.scholarUI={alert,navigate(key){if(location.hash==="#"+key)route();else location.hash=key;},get current(){return active;},setTheme:applyTheme,get theme(){return document.documentElement.getAttribute("data-theme")||"light";}};
 window.addEventListener("hashchange",route);document.addEventListener("click",event=>{const link=event.target.closest('a[href^="#"]');if(link&&link.hash===location.hash){event.preventDefault();route();}});
 document.addEventListener("scholar:auth",event=>{user=event.detail.user;ready=true;route();});
 initTheme();
 route();
})();
