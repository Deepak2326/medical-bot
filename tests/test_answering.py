import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
import requests
from src.answering import (Assessment, Answer, Section, MedicalAnswerService,
                           search_web, render_answer, allowed_url, safe_query)

class AnswerTests(unittest.TestCase):
    def service(self, sufficient=True, current=False, docs=True):
        retriever = Mock()
        retriever.invoke.return_value = [SimpleNamespace(page_content='Relevant evidence',
            metadata={'source': 'data/book.pdf'})] if docs else []
        assessor, writer = Mock(), Mock()
        assessor.invoke.return_value = Assessment(sufficient=sufficient,
            needs_current_information=current, search_query='generic medical question')
        writer.invoke.return_value = Answer(direct_answer='Evidence-based response', source_ids=['K1'])
        model = Mock()
        model.with_structured_output.side_effect = [assessor, writer]
        search = Mock(return_value=([{'id':'W1', 'title':'NHS', 'url':'https://www.nhs.uk/test',
                                    'content':'Web evidence'}], 'searched'))
        service = MedicalAnswerService(retriever, model, 'fake-key', search)
        return service, assessor, writer, search

    def test_supported_question_skips_web(self):
        service, _, _, search = self.service()
        html = service.answer('Question')
        search.assert_not_called()
        self.assertIn('book.pdf', html)

    def test_insufficient_evidence_searches_and_passes_sources(self):
        service, _, writer, search = self.service(sufficient=False)
        service.answer('Question')
        search.assert_called_once_with('generic medical question', 'fake-key')
        payload = json.loads(writer.invoke.call_args.args[0][1][1])
        self.assertEqual([s['id'] for s in payload['evidence']], ['K1', 'W1'])

    def test_current_question_searches_even_with_kb_support(self):
        service, _, _, search = self.service(current=True)
        service.answer('Latest guidance?')
        search.assert_called_once()

    def test_no_documents_searches_even_if_assessor_says_sufficient(self):
        service, _, _, search = self.service(docs=False)
        service.answer('Question')
        search.assert_called_once()

    def test_retrieval_failure_uses_fallback(self):
        service, _, _, search = self.service()
        service.retriever.invoke.side_effect = RuntimeError('Offline')
        service.answer('Question')
        search.assert_called_once()

    def test_search_outage_is_disclosed(self):
        service, _, _, search = self.service(sufficient=False)
        search.return_value = ([], 'unavailable')
        self.assertIn('Web verification is currently unavailable', service.answer('Question'))

    def test_no_evidence_does_not_generate_answer(self):
        service, _, writer, search = self.service(docs=False)
        search.return_value = ([], 'no_results')
        self.assertIn('not find enough reliable evidence', service.answer('Question'))
        writer.invoke.assert_not_called()

    def test_clarification_avoids_search(self):
        service, assessor, writer, search = self.service()
        assessor.invoke.return_value.clarification = 'Which medicine do you mean?'
        self.assertIn('Which medicine', service.answer('Can I take it?'))
        search.assert_not_called()
        writer.invoke.assert_not_called()

    def test_malformed_assessment_fails_closed(self):
        service, assessor, writer, search = self.service()
        assessor.invoke.return_value = {'invalid': True}
        self.assertIn('could not reliably assess', service.answer('Question'))
        search.assert_not_called()
        writer.invoke.assert_not_called()

    def test_generation_failure_is_readable(self):
        service, _, writer, _ = self.service()
        writer.invoke.side_effect = RuntimeError('Unavailable')
        self.assertIn('Please try again', service.answer('Question'))

    def test_safe_rendering_and_citation_validation(self):
        result = render_answer(Answer(direct_answer='<script>alert(1)</script>',
            source_ids=['W1', 'invented'], sections=[Section(heading='<img>', points=['<svg>'])]),
            [{'id':'W1','title':'<NHS>','url':'https://www.nhs.uk/test'}], 'searched')
        self.assertNotIn('<script>', result)
        self.assertNotIn('invented', result)
        self.assertIn('&lt;script&gt;', result)
        self.assertIn('rel="noopener noreferrer"', result)

    @patch('src.answering.requests.post')
    def test_tavily_filters_untrusted_and_duplicate_urls(self, post):
        post.return_value.json.return_value = {'results': [
            {'url':'https://nhs.uk.evil.example/test', 'content':'bad'},
            {'url':'https://www.nhs.uk/test', 'content':'good'},
            {'url':'https://www.nhs.uk/test', 'content':'duplicate'}]}
        sources, status = search_web('question', 'fake')
        self.assertEqual(status, 'searched')
        self.assertEqual(len(sources), 1)
        self.assertEqual(post.call_args.kwargs['timeout'], (5, 20))

    @patch('src.answering.requests.post', side_effect=requests.Timeout)
    def test_tavily_timeout(self, post):
        self.assertEqual(search_web('question', 'fake'), ([], 'unavailable'))

    @patch('src.answering.requests.post')
    def test_missing_key_does_not_call_api(self, post):
        self.assertEqual(search_web('question', None), ([], 'unavailable'))
        post.assert_not_called()

    def test_query_removes_contacts(self):
        query = safe_query('asthma me@example.com 9876543210 https://example.com/private')
        self.assertEqual(query, 'asthma')
        self.assertFalse(allowed_url('javascript:alert(1)'))
        self.assertFalse(allowed_url('https://nhs.uk@evil.example'))

if __name__ == '__main__':
    unittest.main()
