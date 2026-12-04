"""Regression tests for the C21 audit fixes in research_search and research_sources."""
from pathlib import Path
import sys
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACKAGE / 'skills/econ-literature/scripts'))
import research_search as search
import research_sources as sources


class FakeOwner:
    SourceResponseError = sources.SourceResponseError

    def __init__(self, total, per_page):
        self.total, self.per_page, self.saved = total, per_page, None

    def crossref_page(self, parameters, directory, name, page_limit=None):
        return [{'doi': '10.1/x'}], self.total, {'name': name}

    def work_identity(self, work):
        return ('doi', work['doi'])

    def save_record(self, directory, record):
        self.saved = record


class PagedCoverageTest(unittest.TestCase):
    def coverage(self, total):
        with tempfile.TemporaryDirectory() as directory:
            record = search.search_paged(FakeOwner(total, 20), ['q'], Path(directory), per_page=20, pages=2)
        return record['coverage'][0]

    def test_short_page_before_the_total_is_incomplete(self):
        self.assertFalse(self.coverage(100)['complete'])

    def test_all_items_received_is_complete(self):
        self.assertTrue(self.coverage(1)['complete'])


class PublicationDetailsTest(unittest.TestCase):
    def test_null_print_date_does_not_hide_online_year(self):
        meta = {'type': 'journal-article', 'publication_dates': {'published_print': None, 'published_online': '2025-01-01'}}
        out = search.publication_details(meta, '2026-12-04')
        self.assertEqual((out['status'], out['formal_publication_year']), ('published', 2025))

    def test_csl_issued_year_marks_a_journal_article_published(self):
        meta = {'type': 'article-journal', 'year': 2020, 'publication_dates': {'issued': '2020'}}
        self.assertEqual(search.publication_details(meta, '2026-12-04')['status'], 'published')

    def test_null_publisher_on_a_working_paper_is_ranked(self):
        plan = search.search_plan(['labor'], '2026-12-04')
        out = search.venue_priority({'publisher': None}, plan, {'status': 'working_paper', 'window': 'R0'})
        self.assertIsInstance(out, dict)


class CslIssuedTest(unittest.TestCase):
    def test_precision_is_kept(self):
        for parts, iso in (([[2020]], '2020'), ([[2020, 3]], '2020-03'), ([[2020, 3, 9]], '2020-03-09')):
            self.assertEqual(sources.csl_issued_date({'issued': {'date-parts': parts}}), iso)

    def test_absent_unknown_and_invalid_dates(self):
        for entry in ({}, {'issued': {}}, {'issued': {'date-parts': [[None]]}}):
            self.assertIsNone(sources.csl_issued_date(entry))
        for parts in ([[2020, 13]], [['2020']], [[2020, 1, 1, 1]], 5):
            with self.assertRaises(ValueError):
                sources.csl_issued_date({'issued': {'date-parts': parts}})


class SpanQuantitySignTest(unittest.TestCase):
    def negative(self, text):
        return search.span_quantities(text, 0, len(text))[0]['negative']

    def test_signs(self):
        self.assertFalse(self.negative('+0.8%'))
        self.assertTrue(self.negative('-0.8%'))
        self.assertFalse(self.negative('0.8%'))


class DeletedWrappersTest(unittest.TestCase):
    def test_wrappers_are_gone(self):
        self.assertFalse(hasattr(search, 'pages_from_bytes'))
        self.assertFalse(hasattr(search, 'check_quote_boundary'))


if __name__ == '__main__':
    unittest.main()
