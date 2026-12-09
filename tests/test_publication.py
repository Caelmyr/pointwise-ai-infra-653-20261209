from io import BytesIO
import unittest

from lineage.framing import decode, encode
from lineage.protocol.session import Session, serve
from lineage.release.api import Adopter, Ledger
from support import build, manifests, record


class TestPublication(unittest.TestCase):
    def setUp(self):
        self.catalog = build(record('t1'), record('h1', role='holdout'), record('t2'))
        self.manifests = manifests(self.catalog)
        self.ledger = Ledger()
        self.adopter = Adopter(self.manifests, self.ledger)

    def wire(self, *record_ids):
        return [offer.wire() for offer in self.manifests.prepare(record_ids)]

    def test_manifest_failure_preserves_both_views(self):
        # TRAP-58
        self.adopter.adopt(self.wire('h1'))
        t1, t2 = self.wire('t1', 't2')
        with self.assertRaisesRegex(ValueError, 'fingerprint mismatch'):
            self.adopter.adopt([t1, t2 | {'sha256': '0' * 64}])
        self.assertEqual(self.ledger.records('train'), ())
        self.assertEqual([r.record_id for r in self.ledger.records('holdout')], ['h1'])
        self.assertEqual(self.adopter.adopt([t1]).published, ('t1',))

    def test_repeat_keeps_first_publication_order(self):
        # TRAP-57
        self.adopter.adopt(self.wire('t2'))
        self.assertEqual(self.adopter.adopt(self.wire('t1', 't2')).published, ('t1', 't2'))
        self.assertEqual([r.record_id for r in self.ledger.records('train')], ['t2', 't1'])

    def test_ledger_rejects_inconsistent_disposition_before_updates(self):
        one, two = self.manifests.prepare(['t1', 'h1'])
        with self.assertRaisesRegex(ValueError, 'published and withheld'):
            self.ledger.commit([one, two], [two])
        self.assertFalse(self.ledger.records('train'))
        self.assertFalse(self.ledger.records('holdout'))
        self.assertEqual(self.ledger.commit([one], [two]).wire(), {'published': ['t1'], 'withheld': ['h1']})

    def test_model_sessions_are_isolated(self):
        commands = ({'seq': 1, 'op': 'adopt', 'offers': self.wire('t1')},
                    {'seq': 2, 'op': 'read', 'role': 'train'})
        sink = BytesIO()
        serve(BytesIO(b''.join(map(encode, commands))), sink, Session(self.catalog))
        adopted, first = map(decode, sink.getvalue().splitlines())
        self.assertEqual(adopted['published'], ['t1'])
        self.assertEqual(first['count'], 1)
        second = BytesIO()
        serve(BytesIO(encode(commands[-1])), second, Session(self.catalog))
        self.assertEqual(decode(second.getvalue())['count'], 0)

    def test_snapshot_keeps_earlier_order_after_later_adoption(self):
        self.adopter.adopt(self.wire('t2', 'h1'))
        first = self.ledger.records('train')
        self.adopter.adopt(self.wire('t1'))
        second = self.ledger.records('train')
        self.assertEqual([r.record_id for r in first], ['t2'])
        self.assertEqual([r.record_id for r in second], ['t2', 't1'])
        self.assertEqual([r.record_id for r in self.ledger.records('holdout')], ['h1'])

    def test_manifest_failure_after_existing_training_keeps_both_exports(self):
        self.adopter.adopt(self.wire('t1'))
        staged = self.wire('h1', 't2')
        staged[1]['role'] = 'holdout'
        with self.assertRaisesRegex(ValueError, 'role mismatch'):
            self.adopter.adopt(staged)
        self.assertEqual([offer.record_id for offer in self.ledger.records('train')], ['t1'])
        self.assertFalse(self.ledger.records('holdout'))
        self.adopter.adopt(self.wire('h1'))
        self.assertEqual([offer.record_id for offer in self.ledger.records('holdout')], ['h1'])

    def test_empty_adoption_is_successful_and_has_no_effect(self):
        self.adopter.adopt(self.wire('t1', 'h1'))
        before = tuple(self.ledger.records(role) for role in ('train', 'holdout'))
        self.assertEqual(self.adopter.adopt([]).wire(), {'published': [], 'withheld': []})
        self.assertEqual(tuple(self.ledger.records(role) for role in ('train', 'holdout')), before)
