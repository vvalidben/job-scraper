const $ = id => document.getElementById(id);
const labels = {
  en: {intro:'Review this posting, then save it to your local workspace.',title:'Job title *',company:'Company *',location:'Location',url:'Posting URL *',type:'Job type',unspecified:'Unspecified',internship:'Internship',fulltime:'Full-time',parttime:'Part-time',contract:'Contract',deadline:'Deadline',description:'Description / selected text',save:'Save to Studio',connection:'Connection settings',pair:'In Studio, open Workspace tools → Save from browser. Enable capture and copy the connection key here.',token:'Connection key',port:'Local port',test:'Save and test connection',privacy:'Captures only when you open this extension. Studio must be open. No application is submitted.',ready:'Connected to Studio.',saved:'Saved. Find this posting in Studio’s Saved library.',unavailable:'Could not connect. Open Studio, enable browser capture, and check the port and connection key.',key:'Paste the connection key from Studio and choose a port between 1024 and 65535.',restricted:'This page cannot be captured. Open a public http(s) job posting.',review:'Review the extracted fields. Fill in any missing company or title before saving.',pairFirst:'Set up your connection below before saving.',rejected:'Studio rejected the capture. Check the connection key, title, company and date.',saving:'Saving…',truncated:'The page description was limited to 100,000 characters. Review it before saving.'},
  fr: {intro:'Vérifiez cette offre, puis enregistrez-la dans votre espace local.',title:'Intitulé du poste *',company:'Entreprise *',location:'Lieu',url:'Lien de l’offre *',type:'Type de contrat',unspecified:'Non précisé',internship:'Stage',fulltime:'Temps plein',parttime:'Temps partiel',contract:'Contrat',deadline:'Date limite',description:'Description / texte sélectionné',save:'Enregistrer dans Studio',connection:'Paramètres de connexion',pair:'Dans Studio, ouvrez Outils → Enregistrer depuis le navigateur. Activez la capture et copiez la clé ici.',token:'Clé de connexion',port:'Port local',test:'Enregistrer et tester la connexion',privacy:'Capture uniquement à l’ouverture de cette extension. Studio doit être ouvert. Aucune candidature n’est envoyée.',ready:'Connexion à Studio établie.',saved:'Offre enregistrée. Retrouvez-la dans la bibliothèque de Studio.',unavailable:'Connexion impossible. Ouvrez Studio, activez la capture et vérifiez le port et la clé.',key:'Collez la clé de Studio et choisissez un port entre 1024 et 65535.',restricted:'Cette page ne peut pas être capturée. Ouvrez une offre publique http(s).',review:'Vérifiez les champs extraits et complétez l’entreprise et l’intitulé avant d’enregistrer.',pairFirst:'Configurez la connexion ci-dessous avant d’enregistrer.',rejected:'Capture refusée. Vérifiez la clé, l’intitulé, l’entreprise et la date.',saving:'Enregistrement…',truncated:'La description a été limitée à 100 000 caractères. Vérifiez-la avant d’enregistrer.'}
};
let language = 'en';
function translate(next) {
  language = next === 'fr' ? 'fr' : 'en';
  $('language').value = language;
  document.documentElement.lang = language;
  document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = labels[language][el.dataset.i18n]; });
}
function status(key) { $('status').textContent = labels[language][key]; }
function connection() {
  const port = Number($('port').value), token = $('token').value.trim();
  if (!Number.isInteger(port) || port < 1024 || port > 65535 || !/^[A-Za-z0-9_-]{32,128}$/.test(token)) throw new Error('key');
  return {port, token};
}
async function request(path, data) {
  const config = connection();
  let response;
  try {
    response = await fetch(`http://127.0.0.1:${config.port}${path}`, {
      method: data ? 'POST' : 'GET', headers: {'Authorization':`Bearer ${config.token}`, ...(data ? {'Content-Type':'application/json'} : {})},
      ...(data ? {body:JSON.stringify(data)} : {}), signal:AbortSignal.timeout(8000)
    });
  } catch (_) { throw new Error('unavailable'); }
  const result = await response.json();
  if (!response.ok) throw new Error(response.status === 401 ? 'key' : 'rejected');
  if (result.language) translate(result.language);
  return result;
}
$('language').addEventListener('change', async () => { translate($('language').value); await chrome.storage.local.set({language}); });
$('pair').addEventListener('click', async () => {
  try {
    await chrome.storage.local.set(connection());
    await request('/status');
    status('ready');
  } catch (error) { status(error.message in labels[language] ? error.message : 'unavailable'); }
});
$('capture').addEventListener('submit', async event => {
  event.preventDefault();
  $('save').disabled = true;
  status('saving');
  try {
    const data = Object.fromEntries(['title','company','location','url','description','job_type','deadline'].map(name => [name,$(name).value]));
    const url = new URL(data.url);
    if (!['http:','https:'].includes(url.protocol)) throw new Error('restricted');
    await chrome.storage.local.set(connection());
    await request('/capture', data);
    status('saved');
  } catch (error) { status(error.message in labels[language] ? error.message : 'unavailable'); }
  finally { $('save').disabled = false; }
});
(async () => {
  await chrome.storage.local.setAccessLevel({accessLevel:'TRUSTED_CONTEXTS'});
  const config = await chrome.storage.local.get(['port','token','language']);
  $('port').value = config.port || 52731;
  $('token').value = config.token || '';
  translate(config.language);
  if (!config.token) { $('connection').open = true; status('pairFirst'); }
  else { try { await request('/status'); } catch (_) { status('unavailable'); } }
  try {
    const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
    if (!tab?.id || !/^https?:\/\//.test(tab.url || '')) throw new Error('restricted');
    const [{result}] = await chrome.scripting.executeScript({target:{tabId:tab.id},files:['capture.js']});
    if (!result) throw new Error('restricted');
    for (const name of ['title','company','location','url','description','job_type','deadline']) $(name).value = result[name] || '';
    if (config.token) status(result.description.length >= 100000 ? 'truncated' : 'review');
  } catch (_) { status('restricted'); }
})();
