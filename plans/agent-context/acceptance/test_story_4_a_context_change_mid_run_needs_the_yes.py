"""Story 4: a context change mid-run needs the yes (the ratchet and `propose`)."""

import json
import re
import unittest

import ctx_support as c

OLD, NEW = "Use the retry helper in util/net.py.", "Use the circuit breaker in util/net.py."


def template():
    return c.mode_flow_v3("careful")


def extra_scout():
    return c.named(c.scaffold("scout"), "extra-scout", phase="review", limit=1, enabled=True)


def extra_consult():
    return c.named(c.scaffold("consult"), "consult-before-review", role="architect",
                   question="Is the module boundary of this ticket right?")


def extra_review():
    return {"id": "extra-review", "type": "review", "version": 2, "reason": "Another look at every ticket.",
            "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "ticket"}}


def only_change(test, result, cls):
    test.assertEqual(result["class"], cls, result)
    test.assertTrue(result["changes"], result)
    test.assertEqual({item["class"] for item in result["changes"]}, {cls}, result)


def adopt_stricter(flow):
    flow["adopt"] = "stricter"
    return flow


def proposal(test, s, flow, reason="The run wants this change."):
    s.reply.write_text(json.dumps({"reason": reason, "flow": flow}), encoding="utf-8")
    return s.call("propose", str(s.reply))


def digest_of(out):
    found = re.search(r"(?m)^CHANGE (\w+) ([0-9a-f]{64})$", out)
    return (found[1], found[2]) if found else (None, None)


class ContextChangeNeedsTheYes(unittest.TestCase):
    # - [ ] `blocks diff` and `blocks propose` class adding, changing or removing a context on a template step as
    #       `looser`, never `forbidden` and never `stricter`.
    def test_adding_a_context_to_a_template_step_is_looser(self):
        old = template()
        for ident in ("build", "ticket-review", "feature-review", "ticket-ask", "build-scouts", "review-scouts",
                      "tester"):
            with self.subTest(step=ident):
                only_change(self, c.classify(old, c.with_contexts({ident: OLD})), "looser")

    def test_changing_a_context_on_a_template_step_is_looser(self):
        only_change(self, c.classify(c.with_contexts({"build": OLD}), c.with_contexts({"build": NEW})), "looser")

    # (edge cases: "Context removed mid-run": class looser)
    def test_removing_a_context_from_a_template_step_is_looser(self):
        only_change(self, c.classify(c.with_contexts({"build": OLD}), template()), "looser")

    def test_blocks_diff_classes_a_context_as_looser(self):
        flow = c.with_contexts({"build": OLD})
        got = c.blocks_json(self, "diff", "-", stdin=json.dumps(flow))
        only_change(self, got, "looser")

    # - [ ] An appended step that carries a context is `looser` even where the same step without context would be
    #       `stricter` (a scout, a read-only consult, a ticket review).
    # (edge cases: "Appended `scout` with a context": looser, not stricter)
    def test_an_appended_step_with_a_context_is_looser_where_it_would_be_stricter(self):
        old = template()
        for name, make, before in (("scout", extra_scout, "ticket-review"),
                                   ("consult", extra_consult, "ticket-review"),
                                   ("review", extra_review, "ticket-review")):
            with self.subTest(step=name):
                plain = c.add_ticket_step(old, make(), before=before)
                self.assertEqual(c.classify(old, plain)["class"], "stricter", "without a context")
                step = make()
                step["inputs"]["context"] = OLD
                with_context = c.add_ticket_step(old, step, before=before)
                only_change(self, c.classify(old, with_context), "looser")

    # - [ ] `blocks propose` of such a change is not adopted under `adopt: stricter`; it waits for the user.
    def test_a_proposal_that_adds_a_context_is_not_adopted_under_adopt_stricter(self):
        s = c.started(self, adopt_stricter(template()), plan=c.ONE)
        head = s.repo.head()
        code, out = proposal(self, s, adopt_stricter(c.with_contexts({"build": OLD})))
        self.assertEqual(code, 0, out)
        cls, digest = digest_of(out)
        self.assertEqual(cls, "looser", out)
        self.assertNotIn("ADOPTED", out)
        self.assertRegex(out, r"(?m)^APPROVAL %s$" % digest)
        self.assertEqual(s.repo.head(), head)
        code, out = s.call("next")
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("STOP"), out)
        self.assertIn("Block Flow change", out)

    def test_the_users_yes_commits_the_context_and_the_next_build_prompt_carries_it(self):
        s = c.started(self, adopt_stricter(template()), plan=c.ONE)
        code, out = proposal(self, s, adopt_stricter(c.with_contexts({"build": OLD})))
        cls, digest = digest_of(out)
        self.assertEqual(cls, "looser", out)
        code, out = s.call("propose", "approval=%s" % digest)
        self.assertEqual(code, 0, out)
        self.assertIn("COMMITTED Block Flow change %s" % digest, out)
        c.reach(s, "BUILD")
        c.assert_section(self, s.call("prompt")[1], OLD)

    def test_a_proposal_that_changes_or_removes_a_context_waits_for_the_user(self):
        start = adopt_stricter(c.with_contexts({"build": OLD}))
        for what, flow in (("change", adopt_stricter(c.with_contexts({"build": NEW}))),
                           ("remove", adopt_stricter(template()))):
            with self.subTest(what=what):
                s = c.started(self, c.deep(start), plan=c.ONE)
                head = s.repo.head()
                code, out = proposal(self, s, flow)
                self.assertEqual(code, 0, out)
                cls, digest = digest_of(out)
                self.assertEqual(cls, "looser", out)
                self.assertNotIn("ADOPTED", out)
                self.assertEqual(s.repo.head(), head)

    def test_an_appended_scout_with_a_context_is_not_adopted_under_adopt_stricter(self):
        s = c.started(self, adopt_stricter(template()), plan=c.ONE)
        step = extra_scout()
        step["inputs"]["context"] = OLD
        flow = adopt_stricter(c.add_ticket_step(template(), step, before="ticket-review"))
        code, out = proposal(self, s, flow)
        self.assertEqual(code, 0, out)
        cls, digest = digest_of(out)
        self.assertEqual(cls, "looser", out)
        self.assertNotIn("ADOPTED", out)

    # - [ ] A flow that carries a context at plan time is part of the plan: the yes to the plan accepts it, and it
    #       cannot change afterwards except through a proposal.
    def test_a_context_at_plan_time_is_pinned_once_the_plan_is_accepted(self):
        s = c.started(self, c.with_contexts({"build": OLD}), plan=c.ONE)
        changed = c.with_contexts({"build": NEW})
        s.write("plans/f/flow.json", json.dumps(changed, indent=2) + "\n")
        s.repo.commit("edit the context behind the run's back")
        code, out = s.call("next")
        self.assertEqual(code, 1, out)
        self.assertTrue(out.startswith("STOP"), out)


if __name__ == "__main__":
    unittest.main()
