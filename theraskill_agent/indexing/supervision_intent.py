"""Development-only domain check. The 32 anchors contain no evaluation queries.

The projection compares mean similarity to two fixed groups of short
bilingual prompts. Its output is a signed difference, not a probability or a
clinical classifier. It can only withhold candidates, never override safety.
"""
from __future__ import annotations

import numpy as np

VERSION = 'context-margin-1'
MINIMUM = 0.0


def build_axis(corpus, prompts):
    from .supervision.build import DIM
    forms = [text for group in ('context', 'task') for pair in prompts[group] for text in pair]
    if len(forms) != 32 or len(set(forms)) != 32:
        raise ValueError('Expected 16 different bilingual anchor pairs')
    vectors = corpus.encode(forms)
    axis = vectors[:16].mean(axis=0) - vectors[16:].mean(axis=0)
    if axis.shape != (DIM,) or not np.isfinite(axis).all() or np.linalg.norm(axis) < 1e-6:
        raise ValueError('Invalid domain projection')
    return axis


def decision(axis, vector, signals):
    if signals.exact or any(t['exact'] for t in signals.matched):
        return True, None
    margin = float(vector @ axis)
    if not np.isfinite(margin):
        raise ValueError('Non-finite domain comparison')
    return margin >= MINIMUM, margin
