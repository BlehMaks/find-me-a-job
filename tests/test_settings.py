import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fmj.__main__ import main
from fmj import tracking
from fmj.campaign import AuthorityError
from fmj.records import read_events
from fmj.workspace import create_workspace, load_workspace, locked_workspace, update_settings, WorkspaceError


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'private'
        create_workspace(self.root)

    def test_change_defaults_preserves_identity_history_and_deadlines(self):
        deadline = '2026-12-01T10:00:00+00:00'
        action = tracking.action(self.root, 'follow_up', 'owner', due_at=deadline,
                                 deadline_source='Synthetic employer deadline')
        before = load_workspace(self.root)
        events = read_events(self.root)
        updated = update_settings(self.root, time_zone='Europe/Berlin', locale='de')
        self.assertEqual(before['id'], updated['id'])
        self.assertEqual(before['external_root'], updated['external_root'])
        self.assertEqual('Europe/Berlin', load_workspace(self.root)['time_zone'])
        self.assertEqual('de', updated['locale'])
        self.assertEqual(events, read_events(self.root)[:-2])
        self.assertEqual({'before': 'UTC', 'after': 'Europe/Berlin'},
                         read_events(self.root)[-1]['data']['changes']['time_zone'])
        saved = next(item for item in tracking.query(self.root, 'actions') if item['id'] == action['id'])
        self.assertEqual(deadline, saved['due_at'])
        self.assertEqual('UTC', saved['time_zone'])
        fresh = tracking.action(self.root, 'follow_up', 'owner')
        self.assertEqual('Europe/Berlin', fresh['time_zone'])
        count = len(read_events(self.root))
        update_settings(self.root, time_zone='Europe/Berlin')
        self.assertEqual(count, len(read_events(self.root)))

    def test_invalid_or_unauthorized_change_preserves_configuration(self):
        before = (self.root / 'workspace.json').read_bytes()
        for values in ({'time_zone': 'Not/A_Zone'}, {'locale': ''}, {}):
            with self.assertRaises(WorkspaceError):
                update_settings(self.root, **values)
            self.assertEqual(before, (self.root / 'workspace.json').read_bytes())
        with self.assertRaises(AuthorityError):
            update_settings(self.root, actor='untrusted-agent', time_zone='Europe/Berlin')
        self.assertEqual(before, (self.root / 'workspace.json').read_bytes())
        managed = Path(self.temp.name) / 'managed'
        create_workspace(managed, mode='managed', owner='candidate', operator='operator')
        with self.assertRaises(AuthorityError):
            update_settings(managed, actor='candidate', time_zone='Europe/Berlin')
        update_settings(managed, actor='operator', time_zone='Europe/Berlin')

    def test_failed_write_keeps_audited_request_without_claiming_change(self):
        before = load_workspace(self.root)
        events = read_events(self.root)
        with patch('fmj.workspace.atomic_write_json', side_effect=OSError('Synthetic failure')):
            with self.assertRaises(OSError):
                update_settings(self.root, time_zone='Europe/Berlin')
        self.assertEqual(before, load_workspace(self.root))
        self.assertEqual(events, read_events(self.root)[:-1])
        request = read_events(self.root)[-1]
        self.assertEqual('workspace_settings_change_requested', request['type'])
        update_settings(self.root, time_zone='Europe/Berlin')
        resolved = next(event for event in read_events(self.root)
                        if event['type'] == 'workspace_settings_change_not_applied')
        self.assertEqual(request['id'], resolved['data']['request_id'])

    def test_crash_after_replace_has_durable_request_and_retry_finishes_audit(self):
        script = '''import os, sys
from fmj import workspace
original = workspace.atomic_write_json
def write_then_exit(path, value):
    original(path, value)
    os._exit(74)
workspace.atomic_write_json = write_then_exit
workspace.update_settings(sys.argv[1], time_zone="Europe/Berlin")
'''
        result = subprocess.run([sys.executable, '-c', script, str(self.root)],
                                cwd=Path(__file__).resolve().parent.parent, capture_output=True, timeout=20)
        self.assertEqual(74, result.returncode, result.stderr)
        self.assertEqual('Europe/Berlin', load_workspace(self.root)['time_zone'])
        request = read_events(self.root)[-1]
        self.assertEqual('workspace_settings_change_requested', request['type'])
        update_settings(self.root, time_zone='Europe/Berlin')
        completed = read_events(self.root)[-1]
        self.assertEqual('workspace_settings_changed', completed['type'])
        self.assertEqual(request['id'], completed['data']['request_id'])

    def test_settings_refuses_an_outer_transaction_that_could_undo_its_audit(self):
        before = load_workspace(self.root)
        with locked_workspace(self.root):
            with self.assertRaisesRegex(WorkspaceError, 'standalone'):
                update_settings(self.root, time_zone='Europe/Berlin')
        self.assertEqual(before, load_workspace(self.root))

    def test_cli_updates_existing_workspace_without_reinitializing(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(['settings', 'set', '--workspace', str(self.root),
                         '--timezone', 'America/New_York', '--language', 'en-US'])
        self.assertEqual(0, code)
        self.assertEqual('America/New_York', json.loads(output.getvalue())['time_zone'])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, main(['settings', 'show', '--workspace', str(self.root)]))


if __name__ == '__main__':
    unittest.main()
