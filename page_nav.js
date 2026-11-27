"use strict";
(async()=>{
 const root=document.querySelector("[data-page-account]");if(!root)return;
 try{const response=await fetch('/api/auth/me',{credentials:'same-origin',cache:'no-store'});if(!response.ok)throw new Error('Session status unavailable');const state=await response.json();
  for(const link of document.querySelectorAll('[data-page-admin]'))link.hidden=state.user?.role!=='admin';
  if(state.user){const button=document.createElement('button');button.className='quiet-button';button.textContent='Sign out';button.addEventListener('click',async()=>{button.disabled=true;try{const token=await(await fetch('/api/auth/csrf',{credentials:'same-origin',cache:'no-store'})).json();const result=await fetch('/api/auth/logout',{method:'POST',credentials:'same-origin',headers:{'X-CSRFToken':token.csrf_token}});if(!result.ok)throw new Error('Could not sign out');location.assign('/');}catch(error){root.textContent=error.message;root.append(button);button.disabled=false;}});root.replaceChildren(button);}
 }catch(error){root.append(document.createTextNode(' · '+error.message));}
})();
