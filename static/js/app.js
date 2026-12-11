(function(){
  const navToggle=document.querySelector('.nav-toggle');
  const navLinks=document.getElementById('navLinks');
  if(navToggle&&navLinks){navToggle.addEventListener('click',()=>{const open=navLinks.classList.toggle('open');navToggle.setAttribute('aria-expanded',open?'true':'false')});}

  const canvas=document.getElementById('particle-canvas');
  if(canvas&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
    const ctx=canvas.getContext('2d');let particles=[];
    const resize=()=>{canvas.width=innerWidth*devicePixelRatio;canvas.height=innerHeight*devicePixelRatio;ctx.setTransform(devicePixelRatio,0,0,devicePixelRatio,0,0)};
    resize();addEventListener('resize',resize);
    for(let i=0;i<35;i++)particles.push({x:Math.random()*innerWidth,y:Math.random()*innerHeight,r:Math.random()*1.2+.2,v:Math.random()*.12+.02});
    function draw(){ctx.clearRect(0,0,innerWidth,innerHeight);ctx.fillStyle='rgba(99,230,181,.28)';for(const p of particles){p.y-=p.v;if(p.y<0)p.y=innerHeight;ctx.beginPath();ctx.arc(p.x,p.y,p.r,0,Math.PI*2);ctx.fill()}requestAnimationFrame(draw)}draw();
  }

  async function refreshCycle(){
    try{const r=await fetch('/api/cycle');const d=await r.json();document.querySelectorAll('[data-cycle-id]').forEach(el=>el.textContent=d.cycle_id);document.querySelectorAll('[data-countdown]').forEach(el=>{el.dataset.remaining=d.remaining})}catch(e){}
  }
  document.querySelectorAll('[data-countdown]').forEach(el=>{
    let remaining=Number(el.dataset.remaining||420);
    const timer=setInterval(()=>{remaining--;if(remaining<0){clearInterval(timer);refreshCycle();return}el.textContent=String(remaining).padStart(3,'0')+'s'},1000)
  });

  const terminalForm=document.getElementById('terminalForm');
  if(terminalForm){terminalForm.addEventListener('submit',async e=>{e.preventDefault();const input=document.getElementById('terminalInput');const out=document.getElementById('terminalOutput');out.textContent+='\\n> '+input.value;const r=await fetch('/api/terminal',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({command:input.value})});const d=await r.json();out.textContent+='\\n'+d.output;input.value=''})}

  const searchForm=document.getElementById('searchForm');
  if(searchForm){searchForm.addEventListener('submit',async e=>{e.preventDefault();const status=document.getElementById('scanStatus');status.textContent='SCANNING...';await new Promise(r=>setTimeout(r,500));const q=document.getElementById('searchInput').value;const r=await fetch('/api/search?q='+encodeURIComponent(q));const records=await r.json();status.textContent=records.length+' RECORDS INDEXED';document.getElementById('searchResults').innerHTML=records.map(x=>'<article class=\"search-record\"><span>'+x.id+'</span><h3>'+x.title+'</h3><p>'+x.preview+'</p></article>').join('')})}

  const verifyForm=document.getElementById('verifyForm');
  if(verifyForm){let attempts=0;verifyForm.addEventListener('submit',async e=>{e.preventDefault();attempts++;document.getElementById('attemptCount').textContent=attempts;const msg=document.getElementById('verifyMessage');msg.textContent='VERifying authorization...';const flag=document.getElementById('flagInput').value;const r=await fetch('/api/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({flag})});const d=await r.json();if(d.ok){location.href='/success'}else if(d.reason==='limited'){msg.textContent='Submission limit reached. Wait briefly and retry.'}else if(d.reason==='expired'){msg.textContent='The cycle expired. Read the new archive evidence.'}else if(d.reason==='decoy'){msg.textContent='Invalid: this is a documented gate decoy.'}else{msg.textContent='Invalid authorization. Re-evaluate the relationships.'}})}

  const openPuzzle=document.getElementById('openArchivePuzzle');
  if(openPuzzle){openPuzzle.addEventListener('click',()=>{const panel=document.getElementById('archivePuzzle');panel.hidden=false;document.getElementById('termsPassword').focus()})}
  const termsSubmit=document.getElementById('termsSubmit');
  if(termsSubmit){termsSubmit.addEventListener('click',async()=>{const password=document.getElementById('termsPassword').value;const r=await fetch('/api/terms-puzzle',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password})});const d=await r.json();document.getElementById('termsResult').textContent=d.hint})}

  const certificateForm=document.getElementById('certificateForm');
  if(certificateForm){certificateForm.addEventListener('submit',async e=>{e.preventDefault();const name=document.getElementById('certificateName').value.trim();const r=await fetch('/api/certificate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name})});const d=await r.json();if(d.ok){document.getElementById('certificateNamePreview').textContent=name;document.getElementById('certificateIdPreview').textContent='CERTIFICATE ID: '+d.certificate_id;document.getElementById('certificateActions').hidden=false}})}
  const download=document.getElementById('downloadCertificate');
  if(download){download.addEventListener('click',()=>{const paper=document.getElementById('certificatePaper');const scale=2;const canvas=document.createElement('canvas');canvas.width=paper.offsetWidth*scale;canvas.height=paper.offsetHeight*scale;const ctx=canvas.getContext('2d');ctx.scale(scale,scale);ctx.fillStyle='#080d12';ctx.fillRect(0,0,paper.offsetWidth,paper.offsetHeight);ctx.strokeStyle='#cbb66d';ctx.lineWidth=8;ctx.strokeRect(12,12,paper.offsetWidth-24,paper.offsetHeight-24);ctx.fillStyle='#efe8cd';ctx.textAlign='center';ctx.font='18px monospace';ctx.fillText('PRESENTED BY BILLORAX',paper.offsetWidth/2,70);ctx.font='bold 38px serif';ctx.fillText('CERTIFICATE OF ACHIEVEMENT',paper.offsetWidth/2,130);ctx.font='30px serif';ctx.fillText(document.getElementById('certificateNamePreview').textContent,paper.offsetWidth/2,220);ctx.font='16px sans-serif';ctx.fillText('The Seventh Paradox',paper.offsetWidth/2,275);ctx.font='12px monospace';ctx.fillText(document.getElementById('certificateIdPreview').textContent,paper.offsetWidth/2,paper.offsetHeight-50);const a=document.createElement('a');a.download='seventh-paradox-certificate.png';a.href=canvas.toDataURL('image/png');a.click()})}
  const printButton=document.getElementById('printCertificate');
  if(printButton){printButton.addEventListener('click',()=>print())}

  const certVerifyForm=document.getElementById('certificateVerifyForm');
  if(certVerifyForm){certVerifyForm.addEventListener('submit',async e=>{e.preventDefault();const id=document.getElementById('certificateVerifyInput').value.trim();const r=await fetch('/api/certificate/verify?id='+encodeURIComponent(id));const d=await r.json();const el=document.getElementById('certificateVerifyResult');if(d.valid){el.classList.add('valid');el.innerHTML='<span>VALID CERTIFICATE</span><strong>'+d.completion.participant_name+'</strong><p>'+d.completion.completion_reference+' // '+d.completion.completed_at.slice(0,10)+'</p>'}else{el.classList.remove('valid');el.innerHTML='<span>UNKNOWN CERTIFICATE ID</span>'}})}

  const claim=document.getElementById('claimReward');
  if(claim){claim.addEventListener('click',async()=>{const r=await fetch('/api/reward/claim',{method:'POST'});const d=await r.json();if(!d.ok){claim.textContent='Certificate required';return}const reference=document.querySelector('[data-completion-reference]')?.textContent||'';const subject='The Seventh Paradox — Reward Claim';const body='Participant name: '+(document.querySelector('#certificateNamePreview')?.textContent||'Please add preferred certificate name')+'\\nCompletion reference: '+reference+'\\nCertificate ID: '+(document.querySelector('[data-certificate-id]')?.textContent||'Please attach certificate')+'\\nCompletion date: '+(document.querySelector('.achievement-panel div:nth-child(4) strong')?.textContent||'')+'\\nRequest for reward verification\\n\\nPlease attach a screenshot of the successful completion screen.';location.href='mailto:info@billorax.live?subject='+encodeURIComponent(subject)+'&body='+encodeURIComponent(body);claim.textContent=d.duplicate?'Claim already recorded':'Claim recorded'})}
})();
