import contextlib
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest

from fmj import campaign, store, tracking
from fmj.__main__ import main
from fmj.records import read_events
from fmj.workspace import create_workspace
from test_store import setup_policy


class ManualSubmissionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'private'
        create_workspace(self.root)
        setup_policy(self.root)
        self.opp = {'employer': 'Synthetic Laboratory', 'requisition_id': 'REQ1',
                    'url': 'https://example.invalid/jobs/one', 'title': 'Researcher', 'resource_class': 'official'}
        self.operation = campaign.create_operation(self.root, self.opp, 'campaign')

    def record(self, **changes):
        data = {'submitted_at': datetime.now(timezone.utc).isoformat(),
                'confirmed_by': 'owner', 'evidence': 'Candidate confirmed submitting through the employer portal.'}
        data.update(changes)
        return campaign.record_manual_submission(self.root, self.operation['id'], **data)

    def test_human_submission_counts_once_without_agent_attempt_or_acknowledgement(self):
        submitted = datetime.now(timezone.utc).isoformat()
        result = self.record(submitted_at=submitted)
        self.assertEqual('submission_observed', result['stage'])
        self.assertEqual('unmatched', result['acknowledgement'])
        self.assertEqual('human_confirmation', result['submission_basis'])
        self.assertEqual('unverified_from_human_confirmation', result['submitted_snapshot'])
        self.assertEqual('unknown', result['route_snapshot']['route'])
        count = len(read_events(self.root))
        self.assertEqual(result, self.record(submitted_at=submitted))
        self.assertEqual(count, len(read_events(self.root)))
        self.assertEqual(1, tracking.report(self.root)['applications'])
        self.assertEqual([], store.rows(self.root, 'SELECT * FROM attempts'))
        self.assertEqual(0, tracking.report(self.root)['receipt_count'])
        again = campaign.create_operation(self.root, self.opp, 'campaign')
        self.assertEqual(result['id'], again['id'])
        receipt = {**self.opp, 'message_id': 'synthetic-receipt', 'evidence': 'Exact employer acknowledgement'}
        self.assertTrue(campaign.match_receipt(self.root, result['id'], receipt))
        self.assertTrue(campaign.match_receipt(self.root, result['id'], receipt))
        self.assertEqual(1, tracking.report(self.root)['applications'])
        self.assertEqual(1, tracking.report(self.root)['receipt_count'])
        self.assertEqual([], store.rows(self.root, 'SELECT * FROM attempts'))

    def test_old_submission_is_history_and_time_is_preserved(self):
        submitted = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
        self.record(submitted_at=submitted)
        application = tracking.query(self.root, 'applications')[0]
        self.assertEqual(1, application['historical'])
        self.assertEqual(submitted, application['submitted_at'])
        self.assertEqual([], store.rows(self.root, 'SELECT * FROM campaign_reviews'))

    def test_manual_success_does_not_rewrite_previous_failed_attempt(self):
        campaign.dispatch_operation(self.root, self.operation['id'], 'owner',
                                    lambda _: {'status': 'not_sent', 'evidence': 'Synthetic rejected form'},
                                    actual_form={'fields': {}, 'recipient': None, 'attachments': []}, controlled=True)
        before = store.rows(self.root, 'SELECT * FROM attempts')
        result = self.record()
        self.assertEqual(before, store.rows(self.root, 'SELECT * FROM attempts'))
        self.assertTrue(campaign.match_receipt(self.root, result['id'],
                         {**self.opp, 'evidence': 'Exact employer acknowledgement'}))
        self.assertEqual(before, store.rows(self.root, 'SELECT * FROM attempts'))

    def test_invalid_evidence_time_actor_and_uncertain_delivery_are_rejected(self):
        for values in ({'evidence': ''}, {'submitted_at': '2026-01-01T00:00:00'},
                       {'submitted_at': 'not-a-time'}, {'confirmed_by': 'someone-else'},
                       {'submitted_at': (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()},
                       {'actor': 'untrusted-agent'}):
            with self.subTest(values=values), self.assertRaises(campaign.CampaignBlocked):
                self.record(**values)
        self.assertEqual('ready', campaign.load_operation(self.root, self.operation['id'])['stage'])
        campaign.dispatch_operation(self.root, self.operation['id'], 'owner',
                                    lambda _: {'status': 'delivery_unknown'},
                                    actual_form={'fields': {}, 'recipient': None, 'attachments': []}, controlled=True)
        with self.assertRaises(campaign.CampaignBlocked):
            self.record()

    def test_cli_records_the_human_handoff_without_browser_capabilities(self):
        data = {'submitted_at': datetime.now(timezone.utc).isoformat(), 'confirmed_by': 'owner',
                'evidence': 'Candidate confirmed submission in the portal.'}
        path = self.root / 'artifacts' / 'manual.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(['campaign', 'record-submission', '--workspace', str(self.root),
                         '--operation', self.operation['id'], '--input', str(path)])
        self.assertEqual(0, code)
        self.assertEqual('unmatched', json.loads(output.getvalue())['acknowledgement'])


if __name__ == '__main__':
    unittest.main()
