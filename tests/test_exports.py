import unittest

from lineage.consumer.exports import export
from lineage.consumer.verify import ExportError, verify_read
from support import build, manifests, record


class TestExport(unittest.TestCase):
    def test_negative_and_positive_residuals_are_per_record(self):
        # TRAP-33
        catalog = build(record('x'), record('y', label=9, prediction=4))
        result = export('train', manifests(catalog).prepare(['x', 'y']), catalog).wire()
        self.assertEqual((result['numerator'], result['count']), (1, 2))
        self.assertEqual([r['id'] for r in result['records']], ['x', 'y'])
        self.assertEqual(result['records'][0]['text'], '正文')

    def test_holdout_square_is_exact_at_opposite_endpoints(self):
        # TRAP-31
        label = (1 << 63) - 1
        prediction = -(1 << 63)
        catalog = build(record('x', role='holdout', label=label, prediction=prediction))
        result = export('holdout', manifests(catalog).prepare(['x']), catalog).wire()
        self.assertEqual(result['numerator'], (2**64 - 1)**2)
        self.assertEqual(result['count'], 1)

    def test_zero_is_a_real_empty_export(self):
        catalog = build(record('x'))
        for role in ('train', 'holdout'):
            result = export(role, (), catalog).wire()
            self.assertEqual(result, {'role': role, 'records': [], 'numerator': 0, 'count': 0})

    def test_checker_rejects_fabricated_stats_or_body(self):
        catalog = build(record('x'))
        result = export('train', manifests(catalog).prepare(['x']), catalog).wire() | {'ok': True}
        self.assertEqual(verify_read(result, catalog).text_bytes, 6)
        with self.assertRaisesRegex(ExportError, 'numerator contradicts'):
            verify_read(result | {'numerator': 0}, catalog)
        with self.assertRaisesRegex(ExportError, 'body mismatch'):
            verify_read(result | {'records': [result['records'][0] | {'text': 'changed'}]}, catalog)

    def test_checker_rejects_duplicate_rows_and_wrong_role(self):
        catalog = build(record('x'))
        reply = export('train', manifests(catalog).prepare(['x']), catalog).wire() | {'ok': True}
        duplicate = reply | {'records': reply['records'] * 2, 'count': 2}
        with self.assertRaisesRegex(ExportError, 'identity, audience, or body mismatch'):
            verify_read(duplicate, catalog)
        with self.assertRaisesRegex(ExportError, 'identity, audience, or body mismatch'):
            verify_read(reply | {'role': 'holdout'}, catalog)

    def test_checker_rejects_an_intermediate_record_passed_off_as_root(self):
        catalog = build(
            record('root', role=None),
            record('middle', parent='root', role=None),
            record('leaf', parent='middle'),
        )
        reply = export('train', manifests(catalog).prepare(['leaf']), catalog).wire() | {'ok': True}
        self.assertEqual(verify_read(reply, catalog).roots, frozenset(('root',)))
        tampered = reply | {'records': [reply['records'][0] | {'root': 'middle'}]}
        with self.assertRaisesRegex(ExportError, 'original source record'):
            verify_read(tampered, catalog)
