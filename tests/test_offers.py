import unittest

from lineage.release.offers import ManifestError, Offer
from support import build, manifests, record


class TestOffer(unittest.TestCase):
    def setUp(self):
        self.catalog = build(record('eval', role='holdout'), record('train'), record('original', role=None))
        self.producer = manifests(self.catalog)

    def test_manifest_uses_caller_order_and_exact_role(self):
        prepared = self.producer.prepare(['train', 'eval'])
        self.assertEqual([entry.record_id for entry in prepared], ['train', 'eval'])
        self.assertEqual([entry.role for entry in prepared], ['train', 'holdout'])
        self.assertEqual([entry.root for entry in prepared], ['train', 'eval'])
        for item in prepared:
            self.assertEqual(item, Offer.from_wire(item.wire()))

    def test_cannot_offer_a_provenance_only_record(self):
        with self.assertRaisesRegex(ManifestError, 'no export role'):
            self.producer.prepare(['original'])

    def test_duplicate_occurrences_fail_in_prepare_and_adopt(self):
        with self.assertRaisesRegex(ManifestError, 'duplicate offer train'):
            self.producer.prepare(['train', 'train'])
        good = self.producer.prepare(['train'])[0].wire()
        with self.assertRaisesRegex(ManifestError, 'duplicate offer train'):
            self.producer.verify([good, good])

    def test_role_swap_and_same_shape_wrong_fingerprint(self):
        good = self.producer.prepare(['train'])[0].wire()
        with self.assertRaisesRegex(ManifestError, 'role mismatch'):
            self.producer.verify([good | {'role': 'holdout'}])
        with self.assertRaisesRegex(ManifestError, 'fingerprint mismatch'):
            self.producer.verify([good | {'sha256': '0' * 64}])

    def test_wrong_envelope_fails_before_any_offer_is_returned(self):
        good = self.producer.prepare(['train'])[0].wire()
        with self.assertRaisesRegex(ManifestError, 'wrong offer fields'):
            self.producer.verify([good, {'id': 'eval'}])
        with self.assertRaisesRegex(ManifestError, '64 lowercase hexadecimal characters'):
            self.producer.verify([good | {'sha256': 'A' * 64}])
        self.assertEqual(self.producer.verify([]), [])
