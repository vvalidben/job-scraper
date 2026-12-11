"""Conservative local relevance checks for broad job-board search responses."""
import html
import re
import unicodedata


def normalized(value):
    text = html.unescape(re.sub(r'<[^>]+>', ' ', str(value or '')))
    return ''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c))


CYBER_TOPICS = (
    r'cyber(?:[\s-]*(?:security|securite|defen[cs]e))?|soc|siem|pentest(?:ing|er)?|'
    r'penetration testing|securite informatique|securite des systemes(?: d.information)?|'
    r'information security|network security|cloud security|application security')
CYBER_QUERY = re.compile(r'\b(?:' + CYBER_TOPICS + r')\b')
CYBER_ROLE = re.compile(
    r'\b(?:' + CYBER_TOPICS +
    r'|it security|security operations(?: cent(?:er|re))?|securite des reseaux?|'
    r'securite reseaux?|reseaux? (?:et |& )?securite|network (?:and|&) security|'
    r'offensive security|defensive security|security compliance|'
    r'red team|blue team|'
    r'ethical hack(?:ing|er)|test(?:s)? d.intrusion|incident response|reponse aux incidents|'
    r'threat hunting|vulnerability (?:management|assessment)|gestion des vulnerabilites|'
    r'identity (?:and |& )?access management|gestion des identites|iam|'
    r'(?:ai|model|machine learning) security)\b')
ROLE_CONTEXT = re.compile(
    r'\b(?:you(?: will|.ll)?|your (?:role|tasks|responsibilities|skills)|vous|vos|tes|missions?|'
    r'responsibilities|requirements|qualifications|skills|competences|profil|experience|'
    r'seeking|hiring|recherch\w*|recrut\w*|responsable|responsible)\b')
COMPANY_CONTEXT = re.compile(
    r'\b(?:about (?:us|the company)|who we are|our (?:company|clients|services)|'
    r'we (?:offer|provide|speciali[sz]e)|notre (?:entreprise|societe|groupe)|nos clients|'
    r'equal opportunity|benefits|avantages)\b')
INTERNSHIP_WORDS = re.compile(
    r'\b(?:internships?|interns?|interships?|stages?|stagiaires?|pfe|pfa|jobs?|'
    r'opportunities|opportunites|emplois?|offres?|and|et|de|des|du|en|in|for|a|an|the)\b')
COMMERCIAL_ROLE = re.compile(
    r'\b(?:business develop(?:er|ment)|commercial(?:e|es|s)?|sales|presales|'
    r'pre[ -]?sales(?:support)?|avant[ -]vente|prospection|marketing)\b')


def is_cyber_query(query):
    return bool(CYBER_QUERY.search(normalized(query)))


def cybersecurity_evidence(job, allow_commercial=False):
    title = normalized(job.get('title'))
    if not allow_commercial and COMMERCIAL_ROLE.search(title):
        return ''
    if CYBER_ROLE.search(title):
        return 'Cybersecurity role in the title'
    # Skills are source-provided job requirements; company names and source query labels
    # are deliberately not evidence that an unrelated role belongs to cybersecurity.
    if CYBER_ROLE.search(normalized(job.get('skills'))):
        return 'Cybersecurity skills required by the posting'
    description = normalized(job.get('description'))
    for sentence in re.split(r'[\n\r.!?]+', description):
        if not CYBER_ROLE.search(sentence) or COMPANY_CONTEXT.search(sentence):
            continue
        if ROLE_CONTEXT.search(sentence):
            return 'Cybersecurity responsibilities or requirements in the description'
        if re.search(r'\b(?:cyber(?:security|securite)|soc|siem|pentest\w*)\s+(?:intern\w*|stage|trainee)\b|'
                     r'\b(?:intern\w*|stage|stagiaire)\s+(?:(?:in|en|de)\s+)?(?:cyber\w*|soc|siem|securite informatique)\b', sentence):
            return 'Cybersecurity internship explicitly stated in the description'
    return ''


def relevance_evidence(job, query):
    """Semicolon-separated focuses are alternatives; internship words are not a topic."""
    terms = [term.strip() for term in re.split(r'[;|\n]', query or '') if term.strip()][:8]
    if not terms:
        return 'No search focus selected'
    text = normalized(' '.join(str(job.get(k) or '') for k in ('title', 'description', 'skills')))
    for term in terms:
        focus = normalized(term)
        cyber = is_cyber_query(focus)
        if cyber:
            evidence = cybersecurity_evidence(job, allow_commercial=bool(COMMERCIAL_ROLE.search(focus)))
            if not evidence:
                continue
            focus = CYBER_QUERY.sub(' ', focus)
        else:
            evidence = 'Search terms appear in the title, description or required skills'
        words = re.findall(r'[a-z0-9]+(?:[+#]+)?', INTERNSHIP_WORDS.sub(' ', focus))
        if all(re.search(r'(?<!\w)' + re.escape(word) + r'(?!\w)', text) for word in words):
            return evidence
    return ''


def matches_query(job, query):
    return bool(relevance_evidence(job, query))
