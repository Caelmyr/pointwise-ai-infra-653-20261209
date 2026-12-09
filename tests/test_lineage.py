import unittest

from lineage.source.api import Origins
from lineage.source.fields import CatalogError
from support import build, manifests, record


class TestOrigins(unittest.TestCase):
    def test_root_walks_every_ancestry_level_to_the_original(self):
        catalog = build(
            record('root', role=None),
            record('localized', parent='root', role=None),
            record('rewrite', parent='localized', role=None),
            record('leaf', parent='rewrite'),
        )
        origins = Origins(catalog)
        self.assertEqual(origins.root('leaf'), 'root')
        self.assertEqual(origins.root('rewrite'), 'root')
        self.assertEqual(origins.root('root'), 'root')
        # memoized results stay stable
        self.assertEqual(origins.root('leaf'), 'root')

    def test_records_listed_before_their_parents_still_resolve(self):
        catalog = build(
            record('leaf', parent='mid'),
            record('mid', parent='root', role=None),
            record('root', role=None),
        )
        self.assertEqual(Origins(catalog).root('leaf'), 'root')

    def test_cyclic_ancestry_is_rejected_when_the_catalog_loads(self):
        with self.assertRaisesRegex(CatalogError, 'cyclic ancestry'):
            build(
                record('a', parent='b', role=None),
                record('b', parent='a', role=None),
            )

    def test_prepare_reports_the_true_original_source(self):
        catalog = build(
            record('root', role=None),
            record('middle', parent='root', role=None),
            record('variant', parent='middle', role='holdout'),
        )
        prepared = manifests(catalog).prepare(['variant'])
        self.assertEqual(prepared[0].root, 'root')

    def test_adopt_rejects_an_offer_that_stops_at_an_intermediate_record(self):
        catalog = build(
            record('root', role=None),
            record('middle', parent='root', role=None),
            record('variant', parent='middle'),
        )
        producer = manifests(catalog)
        offer = producer.prepare(['variant'])[0].wire()
        offer['root'] = 'middle'
        with self.assertRaisesRegex(ValueError, 'original source'):
            producer.verify([offer])


class TestRootExclusivity(unittest.TestCase):
    def _family(self):
        # one original source feeding both a train and a holdout variant
        return build(
            record('root', role=None),
            record('source-copy', parent='root', role=None),
            record('train-variant', parent='source-copy', role='train'),
            record('holdout-variant', parent='root', role='holdout'),
            record('solo-train'),
            record('solo-holdout', role='holdout'),
        )

    def test_within_one_manifest_first_offer_claims_the_shared_root(self):
        producer = manifests(self._family())
        offers = producer.prepare(['train-variant', 'holdout-variant', 'solo-train', 'solo-holdout'])
        from lineage.release.api import Adopter, Ledger
        adopter = Adopter(producer, Ledger())
        result = adopter.adopt([o.wire() for o in offers])
        self.assertEqual(result.published, ('train-variant', 'solo-train', 'solo-holdout'))
        self.assertEqual(result.withheld, ('holdout-variant',))

    def test_later_manifest_cannot_take_a_root_already_delivered_to_the_other_side(self):
        from lineage.release.api import Adopter, Ledger
        producer = manifests(self._family())
        adopter = Adopter(producer, Ledger())
        first = producer.prepare(['holdout-variant'])
        self.assertEqual(adopter.adopt([o.wire() for o in first]).withheld, ())
        second = producer.prepare(['train-variant', 'solo-train'])
        result = adopter.adopt([o.wire() for o in second])
        self.assertEqual(result.published, ('solo-train',))
        self.assertEqual(result.withheld, ('train-variant',))
        # the losing side can retry later without duplicating the winner
        retry = adopter.adopt([o.wire() for o in first])
        self.assertEqual(retry.published, ('holdout-variant',))
        self.assertEqual(retry.withheld, ())

    def test_two_variants_of_the_same_role_sharing_a_root_both_deliver(self):
        catalog = build(
            record('root', role=None),
            record('t1', parent='root', role='train'),
            record('t2', parent='root', role='train'),
        )
        producer = manifests(catalog)
        from lineage.release.api import Adopter, Ledger
        result = Adopter(producer, Ledger()).adopt([o.wire() for o in producer.prepare(['t1', 't2'])])
        self.assertEqual(result.published, ('t1', 't2'))
        self.assertEqual(result.withheld, ())

    def test_rejected_manifest_leaves_both_exports_unchanged_and_recovery_works(self):
        from lineage.release.api import Adopter, Ledger
        producer = manifests(self._family())
        ledger = Ledger()
        adopter = Adopter(producer, ledger)
        good = producer.prepare(['solo-train'])
        adopter.adopt([o.wire() for o in good])
        staged = [o.wire() for o in producer.prepare(['solo-holdout', 'holdout-variant'])]
        staged[0]['sha256'] = 'f' * 64
        with self.assertRaisesRegex(ValueError, 'fingerprint mismatch'):
            adopter.adopt(staged)
        self.assertEqual([o.record_id for o in ledger.records('train')], ['solo-train'])
        self.assertEqual(ledger.records('holdout'), ())
        recovered = adopter.adopt([o.wire() for o in producer.prepare(['solo-holdout'])])
        self.assertEqual(recovered.published, ('solo-holdout',))
        self.assertEqual([o.record_id for o in ledger.records('holdout')], ['solo-holdout'])


if __name__ == '__main__':
    unittest.main()
