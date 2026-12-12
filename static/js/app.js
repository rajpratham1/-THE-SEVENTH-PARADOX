(function(){
  if('serviceWorker' in navigator){
    navigator.serviceWorker.register('/static/js/archive-worker.js').catch(error=>{
      console.error('Archive cache registration failed:',error);
    });
  }

  const navToggle=document.querySelector('.nav-toggle');
  const navLinks=document.getElementById('navLinks');
  if(navToggle&&navLinks){
    const closeNavigation=()=>{
      navLinks.classList.remove('open');
      navToggle.setAttribute('aria-expanded','false');
    };
    navToggle.addEventListener('click',()=>{
      const open=navLinks.classList.toggle('open');
      navToggle.setAttribute('aria-expanded',open?'true':'false');
    });
    navLinks.addEventListener('click',event=>{
      if(event.target.closest('a'))closeNavigation();
    });
    document.addEventListener('keydown',event=>{
      if(event.key==='Escape')closeNavigation();
    });
  }

  const canvas=document.getElementById('particle-canvas');
  if(canvas&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
    const ctx=canvas.getContext('2d');
    let particles=[];
    let frame=0;
    let lastFrame=0;
    let width=0;
    let height=0;
    const resize=()=>{
      if(frame)cancelAnimationFrame(frame);
      frame=0;
      lastFrame=0;
      const ratio=Math.min(devicePixelRatio||1,1.5);
      width=innerWidth;
      height=innerHeight;
      canvas.width=Math.round(width*ratio);
      canvas.height=Math.round(height*ratio);
      ctx.setTransform(ratio,0,0,ratio,0,0);
      const count=Math.max(8,Math.min(24,Math.round(width*height/55000)));
      particles=Array.from({length:count},()=>({x:Math.random()*width,y:Math.random()*height,r:Math.random()*1.2+.2,v:Math.random()*.12+.02}));
      resume();
    };
    const draw=timestamp=>{
      frame=0;
      if(document.hidden)return;
      const delta=lastFrame?Math.min((timestamp-lastFrame)/16.67,2):1;
      lastFrame=timestamp;
      ctx.clearRect(0,0,width,height);
      ctx.beginPath();
      for(const particle of particles){
        particle.y-=particle.v*delta;
        if(particle.y<0)particle.y=height;
        ctx.moveTo(particle.x+particle.r,particle.y);
        ctx.arc(particle.x,particle.y,particle.r,0,Math.PI*2);
      }
      ctx.fillStyle='rgba(99,230,181,.28)';
      ctx.fill();
      frame=requestAnimationFrame(draw);
    };
    const pause=()=>{
      if(frame)cancelAnimationFrame(frame);
      frame=0;
      lastFrame=0;
    };
    const resume=()=>{
      if(!document.hidden&&!frame)frame=requestAnimationFrame(draw);
    };
    addEventListener('resize',resize,{passive:true});
    document.addEventListener('visibilitychange',()=>document.hidden?pause():resume());
    resize();
  }

  const countdownTimers=new WeakMap();
  let cycleRefreshInFlight=false;
  function startCountdown(element,initialRemaining){
    const previousTimer=countdownTimers.get(element);
    if(previousTimer)clearInterval(previousTimer);
    let remaining=Math.max(0,Number(initialRemaining)||0);
    element.textContent=String(remaining).padStart(3,'0')+'s';
    const timer=setInterval(()=>{
      if(remaining<=1){
        remaining=0;
        element.textContent='000s';
        clearInterval(timer);
        countdownTimers.delete(element);
        refreshCycle();
        return;
      }
      remaining--;
      element.textContent=String(remaining).padStart(3,'0')+'s';
    },1000);
    countdownTimers.set(element,timer);
  }
  async function refreshCycle(){
    if(cycleRefreshInFlight)return;
    cycleRefreshInFlight=true;
    try{
      const response=await fetch('/api/cycle');
      if(!response.ok)throw new Error('Cycle endpoint returned '+response.status);
      const cycle=await response.json();
      document.querySelectorAll('[data-cycle-id]').forEach(element=>element.textContent=cycle.cycle_id);
      document.querySelectorAll('[data-countdown]').forEach(element=>{
        element.dataset.remaining=cycle.remaining;
        startCountdown(element,cycle.remaining);
      });
    }catch(error){
      console.error('Cycle refresh failed:',error);
      document.querySelectorAll('[data-countdown]').forEach(element=>element.textContent='SYNC ERROR');
    }finally{
      cycleRefreshInFlight=false;
    }
  }
  document.querySelectorAll('[data-countdown]').forEach(element=>startCountdown(element,element.dataset.remaining||420));

  const terminalForm=document.getElementById('terminalForm');
  if(terminalForm){
    terminalForm.addEventListener('submit',async event=>{
      event.preventDefault();
      const input=document.getElementById('terminalInput');
      const output=document.getElementById('terminalOutput');
      const submit=terminalForm.querySelector('button[type="submit"]');
      const command=input.value.trim();
      if(!command)return;
      output.textContent+='\n> '+command;
      if(submit)submit.disabled=true;
      try{
        const response=await fetch('/api/terminal',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({command})});
        if(!response.ok)throw new Error('Terminal returned '+response.status);
        const data=await response.json();
        output.textContent+='\n'+data.output;
        input.value='';
      }catch(error){
        console.error('Terminal request failed:',error);
        output.textContent+='\nCONNECTION ERROR // retry when the archive is reachable';
      }finally{
        if(submit)submit.disabled=false;
        output.scrollTop=output.scrollHeight;
        input.focus();
      }
    });
  }

  const searchForm=document.getElementById('searchForm');
  if(searchForm){
    const status=document.getElementById('scanStatus');
    const results=document.getElementById('searchResults');
    const scanButton=searchForm.querySelector('button[type="submit"]');
    searchForm.addEventListener('submit',async event=>{
      event.preventDefault();
      status.textContent='SCANNING ARCHIVE...';
      status.dataset.state='scanning';
      if(scanButton)scanButton.disabled=true;
      try{
        const query=document.getElementById('searchInput').value.trim();
        const response=await fetch('/api/search?q='+encodeURIComponent(query));
        if(!response.ok)throw new Error('Archive index returned '+response.status);
        const records=await response.json();
        results.replaceChildren();
        records.forEach(record=>{
          const article=document.createElement('article');
          article.className='search-record';
          const marker=document.createElement('span');
          marker.textContent=record.id+' // '+record.reliability.toUpperCase();
          const title=document.createElement('h3');
          title.textContent=record.title;
          const preview=document.createElement('p');
          preview.textContent=record.preview;
          article.append(marker,title,preview);
          results.append(article);
        });
        status.textContent=records.length+' RECORDS INDEXED // REVIEW SOURCE AND AUTHORITY';
        status.dataset.state='ready';
      }catch(error){
        console.error('Archive search failed:',error);
        status.textContent='INDEX UNAVAILABLE // CHECK THE CONNECTION AND RETRY';
        status.dataset.state='error';
      }finally{
        if(scanButton)scanButton.disabled=false;
      }
    });
    searchForm.addEventListener('reset',()=>{
      results.replaceChildren();
      status.textContent='INDEX READY // ENTER A SEARCH TERM OR SCAN ALL RECORDS';
      status.dataset.state='ready';
    });
  }

  const verifyForm=document.getElementById('verifyForm');
  if(verifyForm){
    let attempts=0;
    verifyForm.addEventListener('submit',async e=>{
      e.preventDefault();
      attempts++;
      document.getElementById('attemptCount').textContent=attempts;
      const msg=document.getElementById('verifyMessage');
      const flag=document.getElementById('flagInput').value;
      msg.textContent='Verifying authorization...';
      msg.dataset.state='checking';
      const r=await fetch('/api/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({flag})});
      const d=await r.json();
      if(d.ok){
        location.href='/success';
      }else if(d.reason==='limited'){
        msg.textContent='Submission limit reached. Wait briefly and retry.';
        msg.dataset.state='notice';
      }else if(d.reason==='expired'){
        msg.textContent='This trail once looked promising, but it belongs to an old cycle. Recheck the active evidence.';
        msg.dataset.state='dead-end';
      }else if(d.reason==='decoy'){
        msg.textContent='Nice try, Investigator. This branch was planted to lead nowhere. Check its source, authority, and cycle before following another trail.';
        msg.dataset.state='dead-end';
      }else if(d.reason==='stages_locked'){
        msg.textContent='Complete the authorization and evidence-clearance stages in Terms before submitting.';
        msg.dataset.state='notice';
      }else{
        msg.textContent='No door opened on this route. Cross-check the independent evidence and find the path that survives.';
        msg.dataset.state='dead-end';
      }
    });
  }

  const requestReview=document.getElementById('requestReview');
  if(requestReview){
    requestReview.addEventListener('click',async()=>{
      const status=document.getElementById('reviewStatus');
      requestReview.disabled=true;
      status.textContent='Creating a session-bound review code...';
      try{
        const response=await fetch('/api/facilitator-review',{method:'POST'});
        const data=await response.json();
        if(!response.ok)throw new Error(data.reason||'Review request failed');
        location.reload();
      }catch(error){
        console.error('Facilitator review request failed:',error);
        status.textContent='Could not request a review code. Complete both earlier stages and retry.';
        requestReview.disabled=false;
      }
    });
  }
  const checkReviewStatus=document.getElementById('checkReviewStatus');
  if(checkReviewStatus){
    checkReviewStatus.addEventListener('click',async()=>{
      const status=document.getElementById('reviewStatus');
      checkReviewStatus.disabled=true;
      status.textContent='Checking facilitator approval...';
      try{
        const response=await fetch('/api/facilitator-review');
        const data=await response.json();
        if(!response.ok)throw new Error(data.reason||'Review status check failed');
        if(data.status==='approved'){
          location.reload();
          return;
        }
        status.textContent='Review status: PENDING // show your code to the facilitator in person.';
      }catch(error){
        console.error('Facilitator review status check failed:',error);
        status.textContent='Could not check the review status. Retry when connected.';
      }finally{
        checkReviewStatus.disabled=false;
      }
    });
  }

  const openPuzzle=document.getElementById('openArchivePuzzle');
  if(openPuzzle){openPuzzle.addEventListener('click',()=>{const panel=document.getElementById('archivePuzzle');panel.hidden=false;document.getElementById('termsPassword').focus()})}
  const termsSubmit=document.getElementById('termsSubmit');
  if(termsSubmit){termsSubmit.addEventListener('click',async()=>{const password=document.getElementById('termsPassword').value;const r=await fetch('/api/terms-puzzle',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password})});const d=await r.json();document.getElementById('termsResult').textContent=d.hint;if(d.ok)document.getElementById('evidencePuzzle').hidden=false})}
  const evidenceSubmit=document.getElementById('evidenceSubmit');
  if(evidenceSubmit){evidenceSubmit.addEventListener('click',async()=>{const answers={origins:document.getElementById('originCount').value,mirror_status:document.getElementById('mirrorStatus').value,signature_scope:document.getElementById('signatureScope').value};const r=await fetch('/api/evidence-puzzle',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(answers)});const d=await r.json();document.getElementById('evidenceResult').textContent=d.hint;if(d.ok)evidenceSubmit.disabled=true})}

  const certificateForm=document.getElementById('certificateForm');
  if(certificateForm){certificateForm.addEventListener('submit',async e=>{e.preventDefault();const name=document.getElementById('certificateName').value.trim();const r=await fetch('/api/certificate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name})});const d=await r.json();if(d.ok){document.getElementById('certificateNamePreview').textContent=name;document.getElementById('certificateIdPreview').textContent='CERTIFICATE ID: '+d.certificate_id;document.getElementById('certificateActions').hidden=false}})}
  const download=document.getElementById('downloadCertificate');
  if(download){download.addEventListener('click',()=>{
    const paper=document.getElementById('certificatePaper');
    const width=paper.offsetWidth, height=paper.offsetHeight, scale=2;
    const canvas=document.createElement('canvas');
    canvas.width=width*scale;canvas.height=height*scale;
    const ctx=canvas.getContext('2d');ctx.scale(scale,scale);
    ctx.fillStyle='#080d12';ctx.fillRect(0,0,width,height);
    ctx.strokeStyle='#cbb66d';ctx.lineWidth=8;ctx.strokeRect(12,12,width-24,height-24);
    ctx.strokeStyle='#63e6b5';ctx.lineWidth=1;ctx.beginPath();ctx.arc(width-78,76,30,0,Math.PI*2);ctx.stroke();
    ctx.fillStyle='#63e6b5';ctx.font='20px monospace';ctx.textAlign='center';ctx.fillText('A7',width-78,83);
    ctx.fillStyle='#efe8cd';ctx.font='16px monospace';ctx.fillText('PRESENTED BY BILLORAX',width/2,68);
    ctx.fillStyle='#63e6b5';ctx.font='10px monospace';ctx.fillText('www.billorax.live',width/2,86);
    ctx.fillStyle='#f4eac2';ctx.font='bold 34px serif';ctx.fillText('CERTIFICATE OF ACHIEVEMENT',width/2,125);
    ctx.fillStyle='#efe8cd';ctx.font='30px serif';ctx.fillText(document.getElementById('certificateNamePreview').textContent,width/2,190);
    ctx.strokeStyle='#cbb66d';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(width*.24,205);ctx.lineTo(width*.76,205);ctx.stroke();
    ctx.fillStyle='#c9d2cd';ctx.font='13px sans-serif';
    ctx.fillText('This certificate recognizes successful completion of The Seventh Paradox,',width/2,245);
    ctx.fillText('demonstrating reasoning, investigation, awareness and puzzle-solving skills.',width/2,265);
    ctx.font='11px monospace';ctx.fillStyle='#b9c4b9';
    const meta=[
      'CHALLENGE: THE SEVENTH PARADOX',
      'CATEGORY: Cybersecurity — Capture the Flag',
      'VERIFIED AT (UTC): '+paper.dataset.completedAt.slice(0,19).replace('T',' ')+' UTC',
      'COMPLETION REF: '+paper.dataset.completionReference,
      document.getElementById('certificateIdPreview').textContent,
      '1,000 ACHIEVEMENT COINS'
    ];
    meta.forEach((line,index)=>ctx.fillText(line,width/2, height-150+index*18));
    const link=document.createElement('a');link.download='seventh-paradox-certificate.png';link.href=canvas.toDataURL('image/png');link.click();
  })}
  const printButton=document.getElementById('printCertificate');
  if(printButton){printButton.addEventListener('click',()=>print())}

  const certVerifyForm=document.getElementById('certificateVerifyForm');
  if(certVerifyForm){certVerifyForm.addEventListener('submit',async e=>{e.preventDefault();const id=document.getElementById('certificateVerifyInput').value.trim();const r=await fetch('/api/certificate/verify?id='+encodeURIComponent(id));const d=await r.json();const el=document.getElementById('certificateVerifyResult');if(d.valid){el.classList.add('valid');el.innerHTML='<span>VALID CERTIFICATE</span><strong>'+d.completion.participant_name+'</strong><p>'+d.completion.completion_reference+' // Verified '+d.completion.completed_at.slice(0,19).replace('T',' ')+' UTC</p>'}else{el.classList.remove('valid');el.innerHTML='<span>UNKNOWN CERTIFICATE ID</span>'}})}

  const claim=document.getElementById('claimReward');
  if(claim){claim.addEventListener('click',async()=>{const r=await fetch('/api/reward/claim',{method:'POST'});const d=await r.json();if(!d.ok){claim.textContent='Certificate required';return}const reference=document.querySelector('[data-completion-reference]')?.textContent||'';const subject='The Seventh Paradox — Reward Claim';const body='Participant name: '+(document.querySelector('#certificateNamePreview')?.textContent||'Please add preferred certificate name')+'\\nCompletion reference: '+reference+'\\nCertificate ID: '+(document.querySelector('[data-certificate-id]')?.textContent||'Please attach certificate')+'\\nCompletion date: '+(document.querySelector('.achievement-panel div:nth-child(4) strong')?.textContent||'')+'\\nRequest for reward verification\\n\\nPlease attach a screenshot of the successful completion screen.';location.href='mailto:info@billorax.live?subject='+encodeURIComponent(subject)+'&body='+encodeURIComponent(body);claim.textContent=d.duplicate?'Claim already recorded':'Claim recorded'})}
})();
