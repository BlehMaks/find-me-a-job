import copy
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from fmj import campaign, documents, store
from fmj.records import read_events, save_record
from fmj.workspace import atomic_write_json, create_workspace, load_workspace


_read_text = Path.read_text


def cp1252_read_text(path, encoding=None, errors=None):
    """Model Windows' legacy default without changing explicitly encoded reads."""
    return _read_text(path, encoding=encoding or 'cp1252', errors=errors)


class UTF8Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'private'
        self.config = create_workspace(self.root)
        self.text = 'Engineer’s résumé: Müller, Мария'

    def test_document_registration_preserves_frozen_unicode_and_rejects_real_edits(self):
        content = {'name': 'Мария Müller', 'summary': self.text}
        profile = documents.select_templates('industry')[0]
        for index, (pointer, value) in enumerate(documents.factual_fields(content, profile).items()):
            save_record(self.root, 'fact', {
                'id': f'field-{index}', 'subject': 'synthetic-candidate', 'field': pointer,
                'value': value, 'status': 'candidate_confirmed',
                'confirmed_by': 'synthetic-candidate', 'confirmed_at': '2026-01-01T00:00:00Z'})
        directory = self.root / 'artifacts' / 'bundle'
        with patch.object(Path, 'read_text', cp1252_read_text):
            bound = documents.bind_dependencies(self.root, content, profile)
            sources = documents.render_sources(bound, profile, directory)
            atomic_write_json(directory / 'manifest.json', {
                'workspace_id': self.config['id'], 'artifact_hashes': documents._artifact_hashes(directory)})
            registered = documents.register_document(self.root, directory)
            self.assertEqual(bound['dependencies'], registered['dependencies'])
            self.assertIn(self.text, Path(sources['standard']).read_text(encoding='utf-8'))
            self.assertIn(self.text, Path(sources['inactive']).read_text(encoding='utf-8'))
            changed = copy.deepcopy(bound)
            changed['summary'] += ' Changed wording.'
            atomic_write_json(directory / 'canonical.json', changed)
            with self.assertRaisesRegex(documents.DocumentError, 'wording changed'):
                documents.register_document(self.root, directory)
            (directory / 'canonical.json').write_bytes(b'\xff')
            with self.assertRaises(UnicodeDecodeError):
                documents.register_document(self.root, directory)

    def test_legacy_migration_preserves_unicode_events_operations_and_runtime(self):
        save_record(self.root, 'campaign-policy', {
            'id': 'campaign', 'approved': True, 'markets': ['example'], 'languages': ['en'],
            'approved_titles': ['Researcher'], 'hard_exclusions': {},
            'resource_classes': ['official'], 'expansion_authority': True})
        operation = campaign.create_operation(self.root, {
            'employer': self.text, 'title': 'Researcher', 'resource_class': 'official',
            'url': 'https://example.invalid/jobs/one'}, 'campaign', actor=self.text)
        events = read_events(self.root)
        for event in events:
            atomic_write_json(self.root / 'events' / f"{event['sequence']:08d}.json", event)
        atomic_write_json(self.root / 'operations' / (operation['id'] + '.json'), operation)
        for relative in ('campaign.json', 'telegram-state.json', 'telegram-questions/one.json'):
            atomic_write_json(self.root / 'runtime' / relative, {'label': self.text})
        atomic_write_json(self.root / 'workspace.json', {**load_workspace(self.root), 'schema_version': 1})
        (self.root / 'career.sqlite3').unlink()
        with patch.object(Path, 'read_text', cp1252_read_text):
            self.assertEqual('validated_dry_run', store.migrate(self.root)['status'])
            self.assertEqual('migrated', store.migrate(self.root, apply=True)['status'])
            self.assertEqual(events, read_events(self.root))
            restored = campaign.load_operation(self.root, operation['id'])
            self.assertEqual(self.text, restored['intent']['opportunity']['employer'])
            for key in ('campaign', 'telegram', 'telegram-question:one'):
                self.assertEqual(self.text, store.state(self.root, key)['label'])

    def test_document_validation_does_not_include_private_keys(self):
        with self.assertRaises(documents.DocumentError) as failure:
            documents.validate_content({'name': 'Synthetic', 'dependencies': {'private-field-name': '\x01'}})
        self.assertNotIn('private-field-name', str(failure.exception))

    def test_tool_diagnostic_decoding_is_explicit_and_tolerant(self):
        result = subprocess.CompletedProcess(['synthetic'], 0, stdout=self.text, stderr='')
        with patch.object(documents.subprocess, 'run', return_value=result) as run:
            self.assertEqual(self.text, documents._run(['synthetic'], self.root).stdout)
        self.assertEqual('utf-8', run.call_args.kwargs['encoding'])
        self.assertEqual('replace', run.call_args.kwargs['errors'])


if __name__ == '__main__':
    unittest.main()
