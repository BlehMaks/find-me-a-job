import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from fmj.documents import render_sources, select_templates


class SkillFormattingTests(unittest.TestCase):
    def test_labels_include_colon_inside_bold_and_languages_stay_bold(self):
        content = {'name': 'Synthetic Candidate', 'skills': [
            {'label': 'Tools & methods', 'items': ['Python', 'Testing']},
            {'label': 'Languages', 'items': ['English C1', 'French B2'], 'spoken_languages': True},
        ]}
        with tempfile.TemporaryDirectory() as temporary:
            files = render_sources(content, select_templates('industry')[0], Path(temporary) / 'bundle')
            for path in files.values():
                source = Path(path).read_text(encoding='utf-8')
                self.assertIn(r'\textbf{Tools \& methods:} Python; Testing\par', source)
                self.assertIn(r'\textbf{Languages:} \textbf{English C1; French B2}\par', source)


@unittest.skipUnless(shutil.which('xelatex'), 'real XeLaTeX unavailable')
class DocumentLayoutTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.sequence = 0

    def build_pages(self, entry, family='industry', spacer=None, skills=None):
        from pypdf import PdfReader

        self.sequence += 1
        output = Path(self.temporary.name) / str(self.sequence)
        content = {'name': 'Synthetic Candidate', 'experience': [entry]}
        if skills:
            content['skills'] = skills
        files = render_sources(content, select_templates(family)[0], output)
        pages = {}
        for mode, path in files.items():
            path = Path(path)
            if spacer is not None:
                source = path.read_text(encoding='utf-8')
                # Deliberately leave just enough page space for a stranded title.
                filler = rf'\vspace*{{{spacer}pt}}\noindent Synthetic filler.\par' + '\n'
                source = source.replace(r'\entryheading{', filler + r'\entryheading{', 1)
                path.write_text(source, encoding='utf-8')
            result = subprocess.run(['xelatex', '-no-shell-escape', '-interaction=nonstopmode', '-halt-on-error', path.name],
                                    cwd=output, capture_output=True, text=True,
                                    encoding='utf-8', errors='replace', timeout=120)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            warnings = [line for line in path.with_suffix('.log').read_text(encoding='utf-8').splitlines()
                        if 'Overfull' in line]
            self.assertEqual([], warnings)
            pages[mode] = [page.extract_text() for page in PdfReader(path.with_suffix('.pdf')).pages]
        return pages

    @staticmethod
    def entry(**changes):
        return {'title': 'BOUNDARYTITLE', 'organization': 'Synthetic Company',
                'start': '2022', 'end': '2025',
                'bullets': ['OPENINGBODY: Developed the synthetic integration and checked the result.',
                            'FINALBODY: Documented the integration for the next team.'], **changes}

    def test_entry_heading_stays_with_opening_body_at_page_boundary(self):
        cases = [({}, 'OPENINGBODY'),
                 ({'description': 'DESCRIPTIONBODY: A documented synthetic assignment.'}, 'DESCRIPTIONBODY'),
                 ({'links': [{'label': 'PROOFBODY', 'url': 'https://example.invalid/work'}]}, 'PROOFBODY'),
                 ({'title': 'BOUNDARYTITLE ' + 'Documented synthetic integration ' * 8 + 'ENDTITLE'}, 'OPENINGBODY')]
        for family in ('industry', 'academic', 'portfolio'):
            for changes, opening in cases:
                with self.subTest(family=family, opening=opening, multiline=bool(changes.get('title'))):
                    versions = self.build_pages(self.entry(**changes), family, spacer=650)
                    for mode, pages in versions.items():
                        heading_page = next(i for i, page in enumerate(pages) if 'BOUNDARYTITLE' in page)
                        body_page = next(i for i, page in enumerate(pages) if opening in page)
                        self.assertEqual(heading_page, body_page, (mode, pages))
                        if 'title' in changes:
                            self.assertIn('ENDTITLE', pages[heading_page])

    def test_long_entry_still_spans_pages_and_skill_text_extracts(self):
        entry = self.entry(bullets=['OPENINGBODY: Developed the synthetic integration and checked the result.'] +
                           ['Documented a synthetic implementation and checked its behaviour.'] * 70 +
                           ['FINALBODY: Delivered the documented synthetic implementation.'])
        skills = [{'label': 'Tools & methods', 'items': ['Python', 'Testing']},
                  {'label': 'Languages', 'items': ['English C1', 'French B2'], 'spoken_languages': True}]
        versions = self.build_pages(entry, skills=skills)
        for mode, pages in versions.items():
            self.assertGreater(len(pages), 1, mode)
            self.assertIn('BOUNDARYTITLE', pages[0])
            self.assertIn('OPENINGBODY', pages[0])
            self.assertIn('FINALBODY', pages[-1])
            text = '\n'.join(pages)
            self.assertIn('Tools & methods: Python; Testing', text)
            self.assertIn('Languages: English C1; French B2', text)
        self.assertEqual(versions['standard'], versions['inactive'])
