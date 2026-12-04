"""Submission manifest closure for two LaTeX versions and shared artifacts."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / 'skills/econ-writing/scripts/manuscript_check.py'


class SubmissionCheck(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'submission.json'
        self.paper = r"""\documentclass{article}
\title{A Study}
\author{Jane Example}
\begin{document}
\maketitle
Three words here. See \cref{fig:one,fig:two} and \ref{app:extra}.
\citep[see][p. 1]{source}
\begin{figure}\includegraphics{fig1.pdf}\label{fig:one}\end{figure}
\begin{figure}\includegraphics{fig2}\label{fig:two}\end{figure}
\begin{table}\input{table.tex}\label{tab:one}\end{table}
\input{appendix}
\bibliography{refs}
\end{document}
"""
        self.write('paper.tex', self.paper)
        self.write('anonymous.tex', self.paper.replace(r'\author{Jane Example}', ''))
        self.write('refs.bib', '@article{source, title={Source}, year={2000}}\n')
        self.write('fig1.pdf', '%PDF-1.4\n1\n%%EOF\n')
        self.write('fig2.pdf', '%PDF-1.4\n2\n%%EOF\n')
        self.write('table.tex', r'\begin{tabular}{c} 1 \end{tabular}')
        self.write('appendix.tex', r'\section{Extra}\label{app:extra} \cite{source}')
        self.write('results.csv', 'estimate\n1\n')
        self.write('replication.py', '# synthetic code\n')
        self.write('README.md', '# Replication\n\n' + ''.join(
            f'{self.sha(name)}  {name}\n' for name in ('fig1.pdf', 'fig2.pdf', 'table.tex', 'results.csv')))
        self.metadata = {'title': 'A Study', 'authors': ['Jane Example'], 'word_count': 5, 'version': 'r1'}
        self.write('metadata.json', json.dumps(self.metadata))
        self.write('letter.txt', 'Title: A Study\nAuthors: Jane Example\nWord count: 5\nVersion: r1\nDear Editor,\n')
        items = [
            ('manuscript', 'paper.tex'), ('anonymous', 'anonymous.tex'),
            ('bib', 'refs.bib'), ('metadata', 'metadata.json'), ('cover_letter', 'letter.txt'),
            ('readme', 'README.md'), ('figure', 'fig1.pdf', 'fig:one'), ('figure', 'fig2.pdf', 'fig:two'),
            ('table', 'table.tex', 'tab:one'), ('appendix', 'appendix.tex', 'app:extra'),
            ('result', 'results.csv'), ('replication', 'replication.py'),
        ]
        self.manifest = {
            'journal': 'Example Journal', 'version': 'r1',
            'authors': [{'name': 'Jane Example', 'affiliation': 'Example University'}],
            'acknowledgments': ['Research Fund'],
            'files': [{'role': role, 'path': name, **({'label': label[0]} if label else {})}
                      for role, name, *label in items],
            'limits': {'max_words': 5, 'max_figures': 2, 'max_tables': 1,
                       'formats': {role: [Path(name).suffix[1:]] for role, name, *_ in items}},
        }

    def write(self, name, text):
        (self.root / name).write_text(text, encoding='utf-8')

    def sha(self, name):
        return hashlib.sha256((self.root / name).read_bytes()).hexdigest()

    def run_check(self, code, check=None, field=None, file=None):
        self.write('submission.json', json.dumps(self.manifest))
        result = subprocess.run([sys.executable, str(SCRIPT), 'submission', str(self.path)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        if check:
            self.assertTrue(any(row['check'] == check and (field is None or row['field'] == field)
                                and (file is None or row['file'] == file)
                                for row in report['findings']), report)
            for row in report['findings']:
                self.assertIn('submission ' + str(self.path), row['next_command'])
                self.assertTrue(row['field'] and row['file'] and row['message'])
        return report

    def test_complete_manifest(self):
        report = self.run_check(0)
        self.assertEqual(report['findings'], [])
        self.assertEqual(report['word_count'], 5)
        self.assertEqual({x['path']: x['sha256'] for x in report['files']},
                         {x['path']: self.sha(x['path']) for x in self.manifest['files']})

    def test_complete_with_nested_appendix_label_and_placement(self):
        self.write('appendix.tex', r'\section{Extra}\label{app:extra}\subsection{Part}\label{app:part}')
        paper = self.paper.replace(r'\ref{app:extra}', r'\ref{app:part}').replace(r'\begin{figure}', r'\begin{figure}[ht]')
        self.write('paper.tex', paper)
        self.write('anonymous.tex', paper.replace(r'\author{Jane Example}', ''))
        self.run_check(0)

    def test_b_missing_range_end(self):
        self.write('paper.tex', self.paper.replace(r'\cref{fig:one,fig:two}', r'\crefrange{fig:one}{fig:absent}'))
        self.run_check(1, 'b', 'crefrange', 'paper.tex')

    def test_c_multiple_cite_arguments(self):
        self.write('paper.tex', self.paper.replace(r'\citep[see][p. 1]{source}', r'\parencites{source}[p. 1]{absent}'))
        self.run_check(1, 'c', 'parencites', 'paper.tex')

    def test_a_missing_file(self):
        (self.root / 'fig2.pdf').unlink()
        self.run_check(1, 'a', 'path', 'fig2.pdf')

    def test_a_wrong_pinned_hash(self):
        self.manifest['files'][0]['sha256'] = '0' * 64
        self.run_check(1, 'a', 'sha256', 'paper.tex')

    def test_a_missing_role(self):
        self.manifest['files'] = [x for x in self.manifest['files'] if x['role'] != 'cover_letter']
        self.run_check(1, 'a', 'files.cover_letter', str(self.path))

    def test_b_missing_figure_path(self):
        self.write('paper.tex', self.paper.replace('fig1.pdf', 'absent.pdf'))
        self.run_check(1, 'b', 'includegraphics', 'paper.tex')

    def test_b_missing_table_label(self):
        self.write('paper.tex', self.paper.replace(r'\label{tab:one}', r'\label{tab:wrong}'))
        self.run_check(1, 'b', 'label', 'paper.tex')

    def test_b_missing_appendix_reference(self):
        self.write('paper.tex', self.paper.replace(r'\ref{app:extra}', r'\ref{app:other}'))
        self.run_check(1, 'b', 'ref', 'paper.tex')

    def test_b_swapped_figure_label(self):
        self.write('paper.tex', self.paper.replace('fig:one', 'TEMP').replace('fig:two', 'fig:one').replace('TEMP', 'fig:two'))
        self.run_check(1, 'b', 'label', 'paper.tex')

    def test_c_missing_key(self):
        self.write('paper.tex', self.paper.replace('{source}', '{source,absent}'))
        self.run_check(1, 'c', 'citep', 'paper.tex')

    def test_c_appendix_key(self):
        self.write('appendix.tex', r'\section{Extra}\label{app:extra}\cite{absent}')
        self.run_check(1, 'c', 'cite', 'appendix.tex')

    def test_d_author(self):
        self.write('anonymous.tex', self.paper)
        self.run_check(1, 'd', 'anonymity', 'anonymous.tex')

    def test_d_affiliation(self):
        self.write('anonymous.tex', self.paper.replace(r'\author{Jane Example}', r'\affiliation{Example University}'))
        self.run_check(1, 'd', 'anonymity', 'anonymous.tex')

    def test_d_acknowledgments(self):
        self.write('anonymous.tex', self.paper.replace(r'\author{Jane Example}', '% Research Fund'))
        self.run_check(1, 'd', 'anonymity', 'anonymous.tex')

    def test_e_missing_readme(self):
        (self.root / 'README.md').unlink()
        self.run_check(1, 'e', 'README', 'README.md')

    def test_e_stale_result(self):
        self.write('results.csv', 'estimate\n2\n')
        self.run_check(1, 'e', 'result checksums', 'README.md')

    def test_e_stale_figure(self):
        self.write('fig1.pdf', '%PDF-1.4\n3\n%%EOF\n')
        self.run_check(1, 'e', 'result checksums', 'README.md')

    def test_f_metadata_fields(self):
        for key, value in [('title', 'Other'), ('authors', ['Other']), ('word_count', 6), ('version', 'r0')]:
            with self.subTest(key=key):
                self.write('metadata.json', json.dumps(dict(self.metadata, **{key: value})))
                self.run_check(1, 'f', key, 'metadata.json')

    def test_f_cover_letter_fields(self):
        for field, value in [('Title', 'Other'), ('Authors', 'Other'), ('Word count', '6'), ('Version', 'r0')]:
            with self.subTest(field=field):
                letter = 'Title: A Study\nAuthors: Jane Example\nWord count: 5\nVersion: r1\n'
                self.write('letter.txt', '\n'.join(f'{field}: {value}' if line.startswith(field + ':') else line
                                                  for line in letter.splitlines()))
                self.run_check(1, 'f', field.lower().replace(' ', '_'), 'letter.txt')

    def test_f_anonymous_title(self):
        self.write('anonymous.tex', self.paper.replace(r'\author{Jane Example}', '').replace('A Study', 'Old Study'))
        self.run_check(1, 'f', 'title/word_count', 'anonymous.tex')

    def test_g_word_count(self):
        self.manifest['limits']['max_words'] = 4
        self.run_check(1, 'g', 'word count', 'paper.tex')

    def test_g_figure_count(self):
        self.manifest['limits']['max_figures'] = 1
        self.run_check(1, 'g', 'limits.max_figures')

    def test_g_table_count(self):
        self.manifest['limits']['max_tables'] = 0
        self.run_check(1, 'g', 'limits.max_tables')

    def test_g_format(self):
        self.manifest['limits']['formats']['figure'] = ['png']
        self.run_check(1, 'g', 'format', 'fig1.pdf')


if __name__ == '__main__':
    unittest.main()
