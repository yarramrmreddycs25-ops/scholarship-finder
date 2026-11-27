'use strict';
const reviewEl = id => document.getElementById(id);
let reviewToken = null, selectedRecord = null, queuePage = 1, queueRequest = 0;
async function reviewApi(path, options = {}) {
  const headers = {...(options.headers || {})};
  if (options.method && options.method !== 'GET') {
    if (!reviewToken) reviewToken = (await (await fetch('/api/auth/csrf', {credentials:'same-origin'})).json()).csrf_token;
    headers['X-CSRFToken'] = reviewToken;
    headers['Content-Type'] = 'application/json';
  }
  const response = await fetch(path, {...options, headers, credentials:'same-origin'});
  const value = await response.json();
  if (response.status === 401) window.location.assign('/auth');
  if (!response.ok) throw new Error(value.error || `Request failed (${response.status})`);
  return value;
}
function safeReviewUrl(value) {
  try { const url = new URL(value); return ['http:', 'https:'].includes(url.protocol) ? url.href : ''; }
  catch { return ''; }
}
async function loadQueue() {
  const generation = ++queueRequest;
  const query = new URLSearchParams({page:String(queuePage),per_page:'20',q:reviewEl('queueSearch').value,sort:reviewEl('queueSort').value});
  if (reviewEl('queueStatus').value) query.set('status',reviewEl('queueStatus').value);
  if (reviewEl('queueActive').value) query.set('active',reviewEl('queueActive').value);
  const data = await reviewApi(`/api/admin/scholarships?${query}`);
  if(generation!==queueRequest)return;
  reviewEl('queueRows').replaceChildren();
  for (const item of data.items) {
    const row = document.createElement('tr');
    const award=item.award_amount||item.benefit||item.benefits||item.award_description||'Not documented';
    const source=safeReviewUrl(item.source_url);
    for (const value of [item.id,item.name||'Unnamed record',item.provider||'Not stated',award,item.deadline||'Unknown',source||'Not available',item.record_status||'Unknown',item.retrieved_at||item.status_changed_at||'Unknown']) {
      const cell = document.createElement('td');
      if(value===source&&source){const link=document.createElement('a');link.href=source;link.target='_blank';link.rel='noopener noreferrer';link.textContent=source;cell.append(link);}
      else cell.textContent = value;
      row.append(cell);
    }
    const cell = document.createElement('td'), button = document.createElement('button');
    button.className = 'quiet-button'; button.textContent = 'Inspect';
    button.addEventListener('click',()=>inspectRecord(item.id).catch(showReviewError)); cell.append(button); row.append(cell);
    reviewEl('queueRows').append(row);
  }
  if(!data.items.length){const row=document.createElement('tr'),cell=document.createElement('td');cell.colSpan=9;cell.textContent='No stored records match this review filter. Nothing is automatically verified or deleted.';row.append(cell);reviewEl('queueRows').append(row);}
  const [audit, counts] = await Promise.all([reviewApi('/api/admin/catalogue-audit'),reviewApi('/api/admin/scholarships/review-counts')]);
  if(generation!==queueRequest)return;
  reviewEl('countNeedsReview').textContent=counts.needs_review;
  reviewEl('countVerified').textContent=counts.verified;
  reviewEl('countRejected').textContent=counts.rejected;
  reviewEl('queueSummary').textContent = `${data.total} records in this view · ${audit.record_count} stored · ${audit.public_catalogue.scholarships_total} verified public records. No automatic verification.`;
  const controls = reviewEl('queuePagination'); controls.replaceChildren();
  for (const [label,step,disabled] of [['Previous',-1,queuePage<=1],['Next',1,queuePage>=data.pages]]) {
    const button = document.createElement('button'); button.textContent = label; button.disabled = disabled;
    button.addEventListener('click',()=>{queuePage+=step;loadQueue().catch(showReviewError);}); controls.append(button);
  }
}
function showReviewError(error) { reviewEl('reviewMessage').textContent = error.message; reviewEl('queueSummary').textContent = error.message; }
async function inspectRecord(id) {
  selectedRecord = await reviewApi(`/api/admin/scholarships/${id}`);
  reviewEl('reviewDetail').hidden = false;
  reviewEl('reviewName').textContent = `#${selectedRecord.id} · ${selectedRecord.name}`;
  const award = selectedRecord.award_amount || selectedRecord.benefit || selectedRecord.benefits || selectedRecord.award_description || 'Not documented';
  const categories = selectedRecord.eligible_categories?.length ? selectedRecord.eligible_categories.join(', ') : 'Not specified';
  reviewEl('reviewClassification').textContent = `Stored: ${selectedRecord.record_status}; publication: ${selectedRecord.active ? 'active' : 'inactive'}; application: ${selectedRecord.application_status || 'unknown'}. Award / benefit: ${award}. Category: ${categories}. Audit: ${selectedRecord.classification.reason}`;
  const blockers=reviewEl('publicationBlockers');blockers.replaceChildren();for(const reason of selectedRecord.publication_blockers||[]){const item=document.createElement('li');item.textContent=reason;blockers.append(item);}for(const reason of selectedRecord.unknown_information||[]){const item=document.createElement('li');item.textContent=`Unknown optional information: ${reason}`;item.dataset.kind='unknown';blockers.append(item);}if(!blockers.children.length){const item=document.createElement('li');item.textContent='No current publication blockers were returned; the normal independent approval flow still applies.';blockers.append(item);}
  const url = safeReviewUrl(selectedRecord.source_url);
  reviewEl('reviewSource').hidden = !url; reviewEl('reviewSource').href = url;
  reviewEl('reviewEvidenceUrl').value = selectedRecord.verification_evidence?.evidence_url || url;
  reviewEl('reviewEvidence').textContent = JSON.stringify(selectedRecord, (key,value)=>['audit_history','expected_hash'].includes(key)?undefined:value, 2);
  reviewEl('reviewHistory').textContent = JSON.stringify(selectedRecord.audit_history,null,2);
  reviewEl('contentCorrection').value = JSON.stringify(selectedRecord.content,null,2);
  reviewEl('contentCorrectionNote').value = '';
  loadLinkReviewField();
  try{reviewEl('linkHistory').textContent=JSON.stringify(await reviewApi(`/api/admin/scholarships/${id}/links/history`),null,2);}catch(error){reviewEl('linkHistory').textContent='Link history unavailable: '+error.message;}
  reviewEl('reviewNote').value = ''; reviewEl('sourceChecked').checked = false;
  reviewEl('reviewDetail').scrollIntoView({behavior:'smooth'});
  if(new URLSearchParams(location.search).get('focus')==='links'){reviewEl('linkReviewSection').open=true;reviewEl('linkReviewSection').scrollIntoView({behavior:'smooth'});}
}
reviewEl('queueFilters').addEventListener('submit',event=>{event.preventDefault();queuePage=1;loadQueue().catch(showReviewError);});
document.querySelectorAll('.status-tab').forEach(button=>button.addEventListener('click',()=>{
  reviewEl('queueStatus').value=button.dataset.status;queuePage=1;
  document.querySelectorAll('.status-tab').forEach(tab=>{tab.classList.toggle('button-primary',tab===button);tab.classList.toggle('button-outline',tab!==button);});
  loadQueue().catch(showReviewError);
}));
reviewEl('queueSort').addEventListener('change',()=>{queuePage=1;loadQueue().catch(showReviewError);});
reviewEl('reviewForm').addEventListener('submit',async event=>{
  event.preventDefault(); if (!selectedRecord) return;
  const action = event.submitter?.value;
  if(action==='reject'&&!window.confirm('Reject this scholarship? It will remain stored and hidden from students.'))return;
  if(action==='restore'&&selectedRecord.record_status==='verified'&&!window.confirm('Return this verified scholarship to Under Review? It will be deactivated from public listings.'))return;
  if(action==='restore'&&selectedRecord.record_status==='rejected'&&!window.confirm('Return this rejected scholarship to Under Review?'))return;
  if (action==='approve' && (!reviewEl('sourceChecked').checked || reviewEl('reviewNote').value.trim().length<20)) {
    showReviewError(new Error('Approval requires independent source confirmation and a note of at least 20 characters.')); return;
  }
  const buttons = [...event.currentTarget.querySelectorAll('button')]; buttons.forEach(button=>button.disabled=true);
  try {
    const result = await reviewApi(`/api/admin/scholarships/${selectedRecord.id}/review`, {method:'PATCH',body:JSON.stringify({action,expected_hash:selectedRecord.expected_hash,review_note:reviewEl('reviewNote').value,evidence_url:reviewEl('reviewEvidenceUrl').value,source_checked:reviewEl('sourceChecked').checked,education_eligibility_checked:reviewEl('educationEligibilityChecked').checked,reuse_rights_confirmed:reviewEl('reuseRightsConfirmed').checked})});
    reviewEl('reviewMessage').textContent = `Saved as ${result.record_status}; audit run ${result.audit_run_id}. Nothing was deleted.`;
    await inspectRecord(result.id); await loadQueue();
  } catch (error) { showReviewError(error); }
  finally { buttons.forEach(button=>button.disabled=false); }
});
loadQueue().then(()=>{const id=new URLSearchParams(window.location.search).get('scholarship_id');if(id&&/^\d+$/.test(id))return inspectRecord(id);}).catch(showReviewError);
window.addEventListener('pageshow',event=>{if(event.persisted)window.location.reload();});

function splitManualList(id){return reviewEl(id).value.split(/[,;\n]/).map(value=>value.trim()).filter(Boolean);}
function optionalManualNumber(id){const value=reviewEl(id).value.trim();return value===''?null:Number(value);}
async function submitManualImport(records,button,bulk=false){
  button.disabled=true;
  try{
    const officialUrl=reviewEl('manualSource').value||reviewEl('importOfficialUrl')?.value;
    const material={official_url:officialUrl,official_material:true,rights_confirmed:reviewEl('importRightsConfirmed').checked,note:reviewEl('importRightsNote').value};
    if(reviewEl('manualRightsUrl')?.value)material.rights_evidence_url=reviewEl('manualRightsUrl').value;
    const result=await reviewApi('/api/import',{method:'POST',body:JSON.stringify({records,reviewed_material:material})});
    reviewEl('importMessage').textContent=bulk?JSON.stringify(result):`Saved ${result.imported} new candidate(s), updated ${result.updated}, rejected ${result.rejected}. Imports stay unpublished.`;
    await loadQueue();return result;
  }catch(error){reviewEl('importMessage').textContent=error.message;throw error;}finally{button.disabled=false;}
}
reviewEl('manualImportForm').addEventListener('submit',async event=>{
  event.preventDefault();const button=event.submitter||event.currentTarget.querySelector('.button-primary');
  try{
    const sourceUrl=reviewEl('manualSource').value;
    const data={award_amount:reviewEl('manualAward').value.trim()||null,education_levels:splitManualList('manualEducation'),eligible_courses:splitManualList('manualCourses'),eligible_years:splitManualList('manualYears'),eligible_states:splitManualList('manualStates'),eligible_categories:splitManualList('manualCategories'),minimum_percentage:optionalManualNumber('manualPercentage'),minimum_cgpa:optionalManualNumber('manualCgpa'),cgpa_scale:optionalManualNumber('manualCgpaScale'),maximum_income:optionalManualNumber('manualIncome'),opening_date:reviewEl('manualOpening').value||null,deadline:reviewEl('manualDeadline').value||null,required_documents:splitManualList('manualDocuments'),details_url:reviewEl('manualDetails').value||null,application_url:reviewEl('manualApplication').value||null};
    const rawEvidence=JSON.parse(reviewEl('manualEvidence').value||'{}');if(!rawEvidence||typeof rawEvidence!=='object'||Array.isArray(rawEvidence))throw new Error('Field evidence must be a JSON object.');
    const fieldProvenance={};for(const [field,value] of Object.entries(rawEvidence)){fieldProvenance[field]=Array.isArray(value)?value:[{url:sourceUrl,evidence:String(value),locator:'administrator-entered excerpt',confidence:'review_required'}];}
    data.field_provenance=fieldProvenance;
    const missing=JSON.parse(reviewEl('manualMissing').value||'{}');if(!missing||typeof missing!=='object'||Array.isArray(missing))throw new Error('Missing-field reasons must be a JSON object.');
    for(const [field,value] of Object.entries(data))if(value===null||Array.isArray(value)&&!value.length)missing[field]=missing[field]||'needs_review';
    data.missing_information=missing;data.extraction_schema='source-detail-v2';
    const record={name:reviewEl('manualName').value.trim(),provider:reviewEl('manualProvider').value.trim(),description:reviewEl('manualDescription').value.trim(),source_url:sourceUrl,data};
    await submitManualImport([record],button);
  }catch(error){reviewEl('importMessage').textContent=error.message;}
});
reviewEl('bulkImportButton').addEventListener('click',async event=>{
  try{const records=JSON.parse(reviewEl('importRecords').value);if(!Array.isArray(records))throw new Error('Bulk records must be a JSON array.');await submitManualImport(records,event.currentTarget,true);}
  catch(error){reviewEl('importMessage').textContent=error.message;}
});
reviewEl('contentCorrectionForm').addEventListener('submit',async event=>{
  event.preventDefault();if(!selectedRecord)return;const button=event.currentTarget.querySelector('button');button.disabled=true;
  try{
    const result=await reviewApi(`/api/admin/scholarships/${selectedRecord.id}/content`,{method:'PATCH',body:JSON.stringify({expected_hash:selectedRecord.expected_hash,content:JSON.parse(reviewEl('contentCorrection').value),note:reviewEl('contentCorrectionNote').value})});
    reviewEl('reviewMessage').textContent=`Correction saved; status ${result.record_status}; audit run ${result.run_id}. Independent approval is still required.`;
    await inspectRecord(selectedRecord.id);await loadQueue();
  }catch(error){showReviewError(error);}finally{button.disabled=false;}
});

function loadLinkReviewField(){
  if(!selectedRecord)return;
  const field=reviewEl('linkField').value,prior=(selectedRecord.link_reviews||[]).find(row=>row.field===field);
  reviewEl('linkPublishedUrl').value=selectedRecord[field]||'';
  reviewEl('linkKind').value=prior?.destination_kind||'scholarship_specific';
  reviewEl('linkStatus').value='needs_review';
  reviewEl('linkDomains').value=(prior?.evidence?.authorized_domains||[]).join(', ');
  reviewEl('linkDomainEvidence').value=prior?.evidence?.domain_evidence_url||'';
  reviewEl('linkPublicationEvidence').value=prior?.evidence?.publication_evidence_url||'';
  reviewEl('linkQuote').value=prior?.evidence?.publication_quote||'';
  reviewEl('linkRedirects').value=(prior?.evidence?.redirect_chain||[]).join('\n');
  reviewEl('linkNote').value='';reviewEl('linkConfirmed').checked=false;
}
reviewEl('linkField').addEventListener('change',loadLinkReviewField);
reviewEl('queueRefresh').addEventListener('click',()=>loadQueue().catch(showReviewError));
reviewEl('reviewFocusNote').hidden=new URLSearchParams(location.search).get('focus')!=='links';
reviewEl('linkRecheckBtn').addEventListener('click',async event=>{if(!selectedRecord)return;const button=event.currentTarget;button.disabled=true;try{const result=await reviewApi(`/api/admin/scholarships/${selectedRecord.id}/links/recheck`,{method:'POST',body:'{}'});reviewEl('linkCheckResult').textContent=JSON.stringify(result,null,2);await inspectRecord(selectedRecord.id);await loadQueue();}catch(error){reviewEl('linkCheckResult').textContent=error.message;}finally{button.disabled=false;}});
reviewEl('officialLinkForm').addEventListener('submit',async event=>{
  event.preventDefault();if(!selectedRecord)return;
  const confirmed=reviewEl('linkConfirmed').checked,kind=reviewEl('linkKind').value;
  const item={published_url:reviewEl('linkPublishedUrl').value||null,status:reviewEl('linkStatus').value,destination_kind:kind,
    authorized_domains:reviewEl('linkDomains').value.split(',').map(s=>s.trim()).filter(Boolean),domain_evidence_url:reviewEl('linkDomainEvidence').value,
    publication_evidence_url:reviewEl('linkPublicationEvidence').value,publication_quote:reviewEl('linkQuote').value,
    redirect_chain:reviewEl('linkRedirects').value.split(/\r?\n/).map(s=>s.trim()).filter(Boolean),note:reviewEl('linkNote').value,
    source_checked:confirmed,published_link_confirmed:confirmed,reachable:confirmed,redirects_checked:confirmed,
    scholarship_identity_confirmed:confirmed&&kind==='scholarship_specific',general_portal_confirmed:confirmed&&kind==='official_portal'};
  try{await reviewApi(`/api/admin/scholarships/${selectedRecord.id}/links`,{method:'PATCH',body:JSON.stringify({expected_hash:selectedRecord.expected_hash,expected_links_hash:selectedRecord.expected_links_hash,links:{[reviewEl('linkField').value]:item}})});
    reviewEl('reviewMessage').textContent='Destination decision saved with audit history. Corrected or broken destinations return the scholarship to review.';
    await inspectRecord(selectedRecord.id);await loadQueue();
  }catch(error){showReviewError(error);}
});
