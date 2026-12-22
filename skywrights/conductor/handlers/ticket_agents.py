"""The ticket steps that hand a task to an agent: the builder, the scouts, the consult and the review.

The phases hand these out themselves (`Build.hand_out`, `Review.hand_out`, the scouts the session pulls after the
BUILD or REVIEW line, the builder's or reviewer's `ASK:` reply), so the walk only needs a handler for every type:
each returns None and does nothing.
"""


def _passes(c, step, ctx):
    return None


HANDLES = {("ticket", kind): _passes for kind in ("agent", "scout", "consult", "review")}
