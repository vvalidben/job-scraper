/* Runs in the isolated world only after the user opens the extension. */
(() => {
  const limit = value => (typeof value === 'string' || typeof value === 'number') ? String(value).trim().slice(0, 100000) : '';
  const plain = value => {
    const doc = new DOMParser().parseFromString(String(value || '').slice(0, 300000), 'text/html');
    doc.querySelectorAll('script,style').forEach(node => node.remove());
    doc.querySelectorAll('br').forEach(node => node.replaceWith('\n'));
    doc.querySelectorAll('p,li,div').forEach(node => node.append('\n'));
    return limit(doc.body.textContent);
  };
  const postings = [];
  let visited = 0;
  function visit(node, depth = 0) {
    if (!node || depth > 12 || ++visited > 3000) return;
    if (Array.isArray(node)) return node.forEach(item => visit(item, depth + 1));
    if (typeof node !== 'object') return;
    const types = Array.isArray(node['@type']) ? node['@type'] : [node['@type']];
    if (types.includes('JobPosting')) postings.push(node);
    Object.values(node).forEach(value => { if (typeof value === 'object') visit(value, depth + 1); });
  }
  [...document.querySelectorAll('script[type="application/ld+json"]')].slice(0, 30).forEach(node => {
    if (node.textContent.length > 1000000) return;
    try { visit(JSON.parse(node.textContent)); } catch (_) { /* Fall back to visible content. */ }
  });
  const samePage = value => {
    try {
      const candidate = new URL(value, location.href), current = new URL(location.href);
      return candidate.origin === current.origin && candidate.pathname.replace(/\/$/, '') === current.pathname.replace(/\/$/, '');
    } catch (_) { return false; }
  };
  const matching = postings.filter(item => [item.url, item['@id']].some(value => typeof value === 'string' && samePage(value)));
  const job = matching.length === 1 ? matching[0] : (postings.length === 1 && !postings[0].url ? postings[0] : {});
  const text = selector => limit(document.querySelector(selector)?.innerText);
  const organization = job.hiringOrganization;
  const company = typeof organization === 'string' ? organization : (organization?.name || '');
  const place = Array.isArray(job.jobLocation) ? job.jobLocation[0] : job.jobLocation;
  const address = place?.address;
  const city = typeof address === 'string' ? address : [address?.addressLocality, address?.addressRegion, address?.addressCountry].filter(value => typeof value === 'string').join(', ');
  const selection = limit(window.getSelection()?.toString());
  const title = typeof job.title === 'string' ? plain(job.title) : text('h1') || document.title;
  const type = Array.isArray(job.employmentType) ? job.employmentType.join(' ') : String(job.employmentType || '');
  const description = selection || (typeof job.description === 'string' ? plain(job.description) : '') ||
    text('#jobDescriptionText, [itemprop="description"], .jobs-description, [data-testid="job-description"], main') || text('body');
  return {
    title: limit(title).slice(0, 500), company: limit(company || text('[itemprop="hiringOrganization"], .job-details-jobs-unified-top-card__company-name, [data-testid="company-name"]')).slice(0, 500),
    location: limit(city || text('[itemprop="jobLocation"], [data-testid="job-location"]')).slice(0, 1000),
    url: location.href.slice(0, 4000), description,
    job_type: /intern|stage|stagiaire/i.test(type + ' ' + title) ? 'internship' : (/FULL_TIME/i.test(type) ? 'fulltime' : (/PART_TIME/i.test(type) ? 'parttime' : (/CONTRACT/i.test(type) ? 'contract' : ''))),
    deadline: typeof job.validThrough === 'string' && /^\d{4}-\d{2}-\d{2}/.test(job.validThrough) ? job.validThrough.slice(0, 10) : ''
  };
})();
