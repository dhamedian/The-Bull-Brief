// Subscribe box on story / archive / glossary pages. Same Worker as the home page.
(function(){
  var ENDPOINT='https://bull-brief.dhamedian1.workers.dev/subscribe';
  var form=document.querySelector('.sub-form'); if(!form)return;
  var msg=document.querySelector('.sub-msg'), btn=form.querySelector('button');
  var utm={}; try{new URLSearchParams(location.search).forEach(function(v,k){if(k.indexOf('utm_')===0)utm[k]=v.slice(0,60);});}catch(e){}
  function say(t,ok){msg.textContent=t;msg.className='sub-msg '+(ok?'ok':'bad');}
  form.addEventListener('submit',function(e){
    e.preventDefault();
    var email=(form.email.value||'').trim();
    if(!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)){say('Please enter a valid email address.',false);return;}
    btn.disabled=true; btn.textContent='Subscribing…';
    fetch(ENDPOINT,{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({email:email,website:form.website.value,utm:utm})})
    .then(function(r){return r.json().catch(function(){return {};}).then(function(d){return {r:r,d:d};});})
    .then(function(x){
      if(x.r.ok&&x.d.ok){form.hidden=true;
        say(x.d.confirm?'Almost done: check your inbox for the confirm link.':x.d.already?"You're already on the list!":"✓ You're subscribed! Check your inbox.",true);}
      else say(x.d.error==='invalid_email'?"That email doesn't look right.":'Something went wrong. Try the form on the home page.',false);
    })
    .catch(function(){say("Couldn't reach the signup service. Try again in a minute.",false);})
    .then(function(){btn.disabled=false;btn.textContent='Subscribe free';});
  });
})();
