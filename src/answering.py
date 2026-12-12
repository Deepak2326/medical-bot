"""Knowledge-base-first answering with a bounded web fallback."""
import json
import re
from html import escape
from pathlib import PurePosixPath
from urllib.parse import urlparse
import requests
from pydantic import BaseModel, Field
from src.prompt import ASSESS_PROMPT, ANSWER_PROMPT

MEDICAL_DOMAINS = ('who.int', 'cdc.gov', 'nih.gov', 'nhs.uk', 'fda.gov', 'medlineplus.gov')

class Assessment(BaseModel):
    sufficient: bool
    needs_current_information: bool
    search_query: str = ''
    clarification: str = ''

class Section(BaseModel):
    heading: str
    points: list[str]
    source_ids: list[str] = Field(default_factory=list)

class Answer(BaseModel):
    direct_answer: str
    source_ids: list[str] = Field(default_factory=list)
    sections: list[Section] = Field(default_factory=list)
    uncertainty: str = ''

def safe_query(query):
    # Defense in depth after the model's clinical-concepts-only rewrite.
    query = re.sub(r'https?://\S+|\b\S+@\S+\b', ' ', query)
    query = re.sub(r'\b\d[\d\s()+.-]{5,}\d\b', ' ', query)
    return ' '.join(query.split())[:300]

def allowed_url(url):
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or '').lower()
        return (parsed.scheme == 'https' and not parsed.username and not parsed.password
                and any(host == d or host.endswith('.' + d) for d in MEDICAL_DOMAINS))
    except (ValueError, TypeError):
        return False

def search_web(query, api_key):
    if not api_key or not query:
        return [], 'unavailable'
    try:
        response = requests.post('https://api.tavily.com/search',
            headers={'Authorization': f'Bearer {api_key}'},
            json={'query': query, 'topic': 'general', 'search_depth': 'advanced',
                  'max_results': 5, 'include_domains': list(MEDICAL_DOMAINS),
                  'include_answer': False, 'include_raw_content': False}, timeout=(5, 20))
        response.raise_for_status()
        sources, seen = [], set()
        for item in response.json().get('results', []):
            url, content = item.get('url', ''), item.get('content', '')
            if not allowed_url(url) or not content or url in seen:
                continue
            seen.add(url)
            sources.append({'id': f'W{len(sources) + 1}', 'title': item.get('title') or url,
                            'url': url, 'content': content[:6000]})
            if len(sources) == 5:
                break
        return sources, 'searched' if sources else 'no_results'
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        # Never log request objects: they contain credentials and queries.
        return [], 'unavailable'

def render_answer(answer, sources, status):
    """Only our HTML is rendered; source and model text are always escaped."""
    known, used = {s['id']: s for s in sources}, []
    def citations(ids):
        valid = list(dict.fromkeys(i for i in ids if i in known))
        used.extend(i for i in valid if i not in used)
        return ' ' + ' '.join(f'[{escape(i)}]' for i in valid) if valid else ''
    html = '<div class="answer-content"><p>' + escape(answer.direct_answer)
    html += citations(answer.source_ids) + '</p>'
    for section in answer.sections:
        html += '<h6>' + escape(section.heading) + citations(section.source_ids) + '</h6><ul>'
        html += ''.join('<li>' + escape(point) + '</li>' for point in section.points) + '</ul>'
    if answer.uncertainty:
        html += '<p><strong>Limitations:</strong> ' + escape(answer.uncertainty) + '</p>'
    notices = {'unavailable': 'Web verification is currently unavailable. This answer may be incomplete.',
               'no_results': 'Web search returned no usable evidence from the selected medical sources.',
               'assessment_failed': 'I could not reliably assess the evidence. Please try again.'}
    if status in notices:
        html += '<p><em>' + notices[status] + '</em></p>'
    if used:
        html += '<h6>Sources</h6><ul>'
        for source_id in used:
            source = known[source_id]
            label = escape(f'[{source_id}] {source["title"]}')
            if source.get('url') and allowed_url(source['url']):
                label = f'<a href="{escape(source["url"], quote=True)}" target="_blank" rel="noopener noreferrer">{label}</a>'
            html += '<li>' + label + '</li>'
        html += '</ul>'
    return html + '</div>'

class MedicalAnswerService:
    def __init__(self, retriever, model, tavily_key=None, search=search_web):
        self.retriever = retriever
        self.assessor = model.with_structured_output(Assessment)
        self.writer = model.with_structured_output(Answer)
        self.tavily_key, self.search = tavily_key, search

    def answer(self, question):
        try:
            docs = self.retriever.invoke(question)
        except Exception:
            docs = []
        sources = []
        for doc in docs[:3]:
            if doc.page_content.strip():
                name = str(doc.metadata.get('source', 'Knowledge base')).replace('\\', '/')
                sources.append({'id': f'K{len(sources) + 1}', 'title': PurePosixPath(name).name,
                                'content': doc.page_content[:6000]})
        payload = {'question': question, 'evidence': sources}
        try:
            assessment = self.assessor.invoke([('system', ASSESS_PROMPT), ('human', json.dumps(payload))])
            if not isinstance(assessment, Assessment):
                assessment = Assessment.model_validate(assessment)
        except Exception:
            return render_answer(Answer(direct_answer='I cannot reliably verify an answer right now.'),
                                 [], 'assessment_failed')
        if assessment.clarification.strip():
            return render_answer(Answer(direct_answer=assessment.clarification), [], 'not_needed')
        status = 'not_needed'
        if not sources or not assessment.sufficient or assessment.needs_current_information:
            results, status = self.search(safe_query(assessment.search_query), self.tavily_key)
            sources.extend(results)
        if not sources:
            return render_answer(Answer(direct_answer='I could not find enough reliable evidence to answer this question.',
                                        uncertainty='Please clarify your question or consult a qualified healthcare professional.'), [], status)
        payload.update(evidence=sources, web_search_status=status,
                       knowledge_base_sufficient=assessment.sufficient,
                       needs_current_information=assessment.needs_current_information)
        try:
            answer = self.writer.invoke([('system', ANSWER_PROMPT), ('human', json.dumps(payload))])
            if not isinstance(answer, Answer):
                answer = Answer.model_validate(answer)
        except Exception:
            answer = Answer(direct_answer="I couldn't generate a verified answer right now. Please try again.")
        return render_answer(answer, sources, status)
