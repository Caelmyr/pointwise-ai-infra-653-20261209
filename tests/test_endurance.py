"""Long-running session endurance: many rounds, rejections and re-reads."""
from io import BytesIO
import unittest

from lineage.framing import decode, encode
from lineage.protocol.session import Session, serve
from support import build, record


ROUNDS = 256


def build_catalog():
    rows = [
        record('shared-root', role=None),
        record('shared-mid', parent='shared-root', role=None),
    ]
    for round_index in range(ROUNDS):
        rows.append(record(f'shared-train-{round_index}', parent='shared-mid', role='train',
                           label=round_index % 7, prediction=1))
        rows.append(record(f'shared-holdout-{round_index}', parent='shared-root', role='holdout',
                           label=round_index % 5, prediction=2))
        rows.append(record(f'own-train-{round_index}', label=round_index % 3, prediction=1))
        rows.append(record(f'own-holdout-{round_index}', role='holdout',
                           label=round_index % 11, prediction=2))
    return build(*rows)


class TestEndurance(unittest.TestCase):
    def test_one_process_serves_256_prepare_adopt_read_rounds_with_rejections(self):
        catalog = build_catalog()
        session = Session(catalog)

        def handle(payload):
            out = BytesIO()
            serve(BytesIO(encode(payload)), out, session)
            return decode(out.getvalue())

        prepared_by_round = {}
        for round_index in range(ROUNDS):
            seq_base = round_index * 4
            prepared = handle({'seq': seq_base + 1, 'op': 'prepare',
                               'ids': [f'shared-train-{round_index}', f'shared-holdout-{round_index}',
                                       f'own-train-{round_index}', f'own-holdout-{round_index}']})
            self.assertTrue(prepared['ok'], prepared)
            prepared_by_round[round_index] = prepared['offers']
            if round_index % 4 == 3:
                # a tampered manifest must be rejected without changing publication
                adoption = handle({'seq': seq_base + 2, 'op': 'adopt', 'offers': [
                    {'id': f'own-train-{round_index}', 'role': 'train',
                     'root': f'own-train-{round_index}', 'sha256': '0' * 64}]})
                self.assertFalse(adoption['ok'])
                self.assertIn('fingerprint mismatch', adoption['error'])
            else:
                adoption = handle({'seq': seq_base + 2, 'op': 'adopt',
                                   'offers': prepared_by_round[round_index]})
                self.assertTrue(adoption['ok'], adoption)
            train_view = handle({'seq': seq_base + 3, 'op': 'read', 'role': 'train'})
            holdout_view = handle({'seq': seq_base + 4, 'op': 'read', 'role': 'holdout'})
            self.assertTrue(train_view['ok'] and holdout_view['ok'])

        final_train = handle({'seq': 10_000, 'op': 'read', 'role': 'train'})
        final_holdout = handle({'seq': 10_001, 'op': 'read', 'role': 'holdout'})
        accepted_rounds = ROUNDS - ROUNDS // 4
        # shared root is claimed by train in round 0; each accepted round then
        # contributes one shared train record plus one independent record per side
        self.assertEqual(final_train['count'], 2 * accepted_rounds)
        self.assertEqual(final_holdout['count'], accepted_rounds)
        train_roots = {row['root'] for row in final_train['records']}
        holdout_roots = {row['root'] for row in final_holdout['records']}
        self.assertIn('shared-root', train_roots)
        self.assertNotIn('shared-root', holdout_roots)
        self.assertFalse(train_roots & holdout_roots)

        train_metric = sum(catalog.get(row['id']).label - catalog.get(row['id']).prediction
                           for row in final_train['records'])
        holdout_metric = sum((catalog.get(row['id']).label - catalog.get(row['id']).prediction) ** 2
                             for row in final_holdout['records'])
        self.assertEqual(final_train['numerator'], train_metric)
        self.assertEqual(final_holdout['numerator'], holdout_metric)

        # a rejected round's legal manifest is still adoptable afterwards
        recovery = handle({'seq': 10_002, 'op': 'adopt', 'offers': prepared_by_round[3]})
        self.assertTrue(recovery['ok'], recovery)
        self.assertIn('own-train-3', recovery['published'])
        self.assertEqual(recovery['withheld'], ['shared-holdout-3'])

    def test_replies_are_delivered_while_the_input_pipe_stays_open(self):
        # one long-lived stream: every reply is flushed before EOF
        catalog = build(record('t1'), record('h1', role='holdout'))
        session = Session(catalog)
        stream = BytesIO()
        out = BytesIO()
        for round_index in range(ROUNDS):
            stream.write(encode({'seq': round_index * 2 + 1, 'op': 'prepare', 'ids': ['t1', 'h1']}))
            stream.write(encode({'seq': round_index * 2 + 2, 'op': 'read', 'role': 'train'}))
        stream.seek(0)
        serve(stream, out, session)
        replies = [decode(line) for line in out.getvalue().splitlines()]
        self.assertEqual(len(replies), 2 * ROUNDS)
        self.assertTrue(all(reply['ok'] for reply in replies))
        self.assertEqual([reply['seq'] for reply in replies[:4]], [1, 2, 3, 4])


if __name__ == '__main__':
    unittest.main()
