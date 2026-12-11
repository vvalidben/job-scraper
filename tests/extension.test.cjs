/* Offline browser API contract tests; run with node --test tests/extension.test.cjs. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '..', 'browser-extension');
const captureScript = fs.readFileSync(path.join(root, 'capture.js'), 'utf8');
const popupScript = fs.readFileSync(path.join(root, 'popup.js'), 'utf8');

function extract(postings, {url='https://example.com/jobs/1', selection='', visible={}} = {}) {
  const context = {
    URL, location: new URL(url), window:{getSelection:()=>({toString:()=>selection})},
    document:{title:'Fallback title',querySelectorAll:selector=>selector.includes('ld+json') ? [{textContent:JSON.stringify(postings)}] : [],
      querySelector:selector=>visible[selector] ? {innerText:visible[selector]} : null},
    DOMParser:class { parseFromString(html) { return {querySelectorAll:()=>[], body:{textContent:html.replace(/<[^>]*>/g,'')}}; } }
  };
  return vm.runInNewContext(captureScript, context);
}

test('extracts the current structured posting instead of a recommended job', () => {
  const result = extract({'@graph':[
    {'@type':'JobPosting',url:'https://example.com/jobs/other',title:'Recommended',hiringOrganization:{name:'Wrong'}},
    {'@type':'JobPosting',url:'https://example.com/jobs/1',title:'SOC Intern',hiringOrganization:{name:'Example'},description:'<p>Python and SIEM</p>',employmentType:'INTERN',validThrough:'2027-01-30T00:00:00',jobLocation:{address:{addressLocality:'Rabat',addressCountry:'MA'}}}
  ]});
  assert.equal(result.title,'SOC Intern');
  assert.equal(result.company,'Example');
  assert.equal(result.location,'Rabat, MA');
  assert.equal(result.description,'Python and SIEM');
  assert.equal(result.job_type,'internship');
  assert.equal(result.deadline,'2027-01-30');
});

test('selection overrides description and ambiguous recommendations fall back to visible content', () => {
  const result = extract([{'@type':'JobPosting',url:'https://example.com/jobs/a',title:'Wrong A'}, {'@type':'JobPosting',url:'https://example.com/jobs/b',title:'Wrong B'}],
    {selection:'Selected requirements',visible:{h1:'Visible job'}});
  assert.equal(result.title,'Visible job');
  assert.equal(result.company,'');
  assert.equal(result.description,'Selected requirements');
});

test('bounds extracted content and tolerates malformed optional fields', () => {
  const result = extract({'@type':'JobPosting',title:'Stage SOC',hiringOrganization:7,description:'x'.repeat(150000),jobLocation:42});
  assert.equal(result.company,'');
  assert.equal(result.description.length,100000);
  assert.equal(result.job_type,'internship');
});

async function popup({token='',language='en',responseStatus=200} = {}) {
  const elements = new Map();
  const names = ['title','company','location','url','description','job_type','deadline','language','token','port','save','status','pair','connection','capture'];
  for (const name of names) elements.set(name,{value:'',textContent:'',disabled:false,open:false,events:{},addEventListener(event,callback){this.events[event]=callback;}});
  const calls = [], saved = {};
  const context = {
    URL, AbortSignal,
    document:{getElementById:id=>elements.get(id),documentElement:{lang:'en'},querySelectorAll:()=>[]},
    chrome:{storage:{local:{setAccessLevel:async()=>{},get:async()=>({token,language,port:52731}),set:async data=>Object.assign(saved,data)}},
      tabs:{query:async()=>[{id:1,url:'https://example.com/jobs/1'}]},scripting:{executeScript:async()=>[{result:{title:'SOC Intern',company:'Example',url:'https://example.com/jobs/1',description:'Keep this snapshot',job_type:'internship'}}]}},
    fetch:async(url,options)=>{calls.push({url,options});return {ok:responseStatus===200,status:responseStatus,json:async()=>({language:'fr',ok:responseStatus===200})};}
  };
  await vm.runInNewContext(popupScript,context);
  return {elements,calls,saved};
}

test('pairs locally and saves the reviewed posting with the pairing key', async () => {
  const {elements,calls,saved} = await popup();
  assert.equal(elements.get('connection').open,true);
  assert.equal(elements.get('description').value,'Keep this snapshot');
  elements.get('token').value='a'.repeat(43);
  elements.get('port').value='52731';
  await elements.get('pair').events.click();
  assert.equal(saved.token,'a'.repeat(43));
  await elements.get('capture').events.submit({preventDefault(){}});
  assert.equal(calls.length,2);
  assert.equal(calls[1].url,'http://127.0.0.1:52731/capture');
  assert.equal(calls[1].options.headers.Authorization,'Bearer '+'a'.repeat(43));
  assert.equal(JSON.parse(calls[1].options.body).description,'Keep this snapshot');
  assert.match(elements.get('status').textContent,/Offre enregistrée/);
  assert.equal(elements.get('save').disabled,false);
});

test('authentication failure retains the draft and reports the connection problem', async () => {
  const {elements} = await popup({token:'a'.repeat(43),responseStatus:401});
  await elements.get('capture').events.submit({preventDefault(){}});
  assert.equal(elements.get('description').value,'Keep this snapshot');
  assert.match(elements.get('status').textContent,/connection key/);
  assert.equal(elements.get('save').disabled,false);
});
