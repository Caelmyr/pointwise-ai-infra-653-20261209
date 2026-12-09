"""Deterministic representative corpus with shared and independent material."""
from dataclasses import dataclass
from pathlib import Path

from .fields import Sample, text_bytes
from lineage.framing import encode


PROMPTS = (
    'Locate an invoice', 'Restore project settings', 'Review notification preferences',
    'Find the return policy', 'Compare service plans', 'Show billing history',
    'Manage team access', 'Update your contact details',
)
VARIANTS = ('Original', 'Localized', 'Rewritten', 'Scoring view')


@dataclass(frozen=True, slots=True)
class Profile:
    shared: int
    independent: int
    context_copies: int

    def __post_init__(self):
        for name in ('shared', 'independent', 'context_copies'):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f'{name} must be a nonnegative integer')
        text_bytes(sample_text(0, 0, max(self.shared, self.independent), self.context_copies))



def sample_text(topic_index, variant, case_number, copies):
    topic = PROMPTS[topic_index]
    description = f'{VARIANTS[variant]} material for {topic.lower()} in request {case_number}. '
    context = f'The related service copied the context of the request. 原始语料及改写均可审计。 '
    return description + context * copies


def shared_family(number, copies):
    family = f'group-{number:05}'
    original, rewritten = f'{family}/original', f'{family}/rewrite'
    train, evaluation = f'{family}/train', f'{family}/eval'
    topic = number % len(PROMPTS)
    difference = number % 11 - 5
    return (
        Sample(evaluation, original, 'holdout', sample_text(topic, 3, number, copies), 50 + difference, 50),
        Sample(train, rewritten, 'train', sample_text(topic, 2, number, copies), 45 - difference, 45),
        Sample(rewritten, original, None, sample_text(topic, 1, number, copies), 0, 0),
        Sample(original, None, None, sample_text(topic, 0, number, copies), 0, 0),
    )


def independent_record(number, copies):
    role = ('train', 'holdout')[number % 2]
    text = sample_text(number % len(PROMPTS), 0, number, copies)
    return Sample(f'solo-{number:05}', None, role, text, number % 17, number % 13)


def records(profile):
    for number in range(profile.shared):
        yield from shared_family(number, profile.context_copies)
    for number in range(profile.independent):
        yield independent_record(number, profile.context_copies)


DEFAULT = Profile(2048, 512, 9)


def generate(directory: Path, profile=DEFAULT):
    directory.mkdir(parents=True, exist_ok=True)
    offered = []
    with (directory / 'catalog.ndjson').open('wb') as output:
        for sample in records(profile):
            output.write(encode(sample.wire()))
            if sample.role is not None:
                offered.append(sample.record_id)
    (directory / 'prepare.ndjson').write_bytes(encode({'seq': 1, 'op': 'prepare', 'ids': offered}))
    return {'records': profile.shared * 4 + profile.independent, 'offers': len(offered)}
