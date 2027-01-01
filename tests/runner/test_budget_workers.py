"""Worker-side fault injection and exact design binding for the local budget rehearsal."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.agents import budget, design
from chart_chandler.agents.rehearsal import BudgetRehearsal, DuplicateRequest
from chart_chandler.contracts import digest
from chart_chandler.intake import propose
from chart_chandler.workflow import Factory

USER = "TEST DOUBLE · local worker"
MODELS = {"critic": "fixture-critic", "repair": "fixture-repair"}


class BudgetWorkers(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.factory = Factory(self.root / "runs")
        self.pool = BudgetRehearsal(self.factory, 2)
        self.inputs = dict(audience="Walk leaders", purpose="Trace the trail near streams.",
                           geography=dict(source="juniper-wash"), page_budget=3, needs=["water", "paper"])
        self.offer = design.offer(propose(self.inputs), self.root / "first")
        spec, = [row["spec"] for row in self.offer["options"] if row["recipe"] == "large_type"]
        draft = self.factory.store.create(spec)
        self.approval = self.factory.authority.approve(draft["id"], digest(spec), USER)["id"]

    def decision(self, offer=None):
        plan = budget.propose(self.factory, self.approval, **MODELS, max_cost_usd=1, design=offer)
        return budget.confirm(self.factory, plan, plan["sha256"], USER, design=offer), plan["sha256"]

    def test_design_choice_survives_another_offer_for_the_same_spec(self):
        args = (*self.decision(self.offer), "critic", MODELS["critic"], digest(1), 100)
        for changed in (None, self.offer | {"options": []}):
            with self.subTest(omitted=changed is None), self.assertRaises(ValueError):
                self.pool.reserve(*args, design=changed)
        self.pool.reserve(*args, design=self.offer)
        # The same large-type MapSpec is also the default for an explicit large-type brief.
        other = propose(self.inputs | {"needs": [*self.inputs["needs"], "large_type"]})
        replacement = design.offer(other, self.root / "second")
        revised = self.decision(replacement)
        self.assertNotEqual(revised[1], args[1])
        with self.assertRaisesRegex(ValueError, "original budget decision"):
            self.pool.reserve(*revised, "repair", MODELS["repair"], digest(2), 100, design=replacement)
        self.assertEqual(self.pool.status()["held_microusd"], 100)

    def test_distinct_roles_compete_for_one_job_limit(self):
        terms = self.decision()
        ready = Barrier(2, timeout=10)

        def compete(role):
            worker = BudgetRehearsal(Factory(self.root / "runs"), 2)
            ready.wait()
            try:
                worker.reserve(*terms, role, MODELS[role], digest(role), 600_000)
            except ValueError as error:
                self.assertIn("exceeds", str(error))
                return 0
            return 1

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertEqual(sum(workers.map(compete, MODELS)), 1)
        self.assertEqual(self.pool.status()["available_microusd"], 1_400_000)

    def test_disconnect_after_commit_before_receipt_delivery(self):
        connect = self.factory.store.connect

        @contextmanager
        def disconnected():
            with connect() as db:
                yield db
                inserted = db.total_changes > 0
            if inserted:
                raise ConnectionError("lost acknowledgement")

        args = (*self.decision(), "critic", MODELS["critic"], digest(1), 600_000)
        with patch.object(self.factory.store, "connect", disconnected), self.assertRaises(ConnectionError):
            self.pool.reserve(*args)
        reopened = BudgetRehearsal(Factory(self.root / "runs"), 2)
        recovered = reopened.lookup(self.approval, digest(1))
        self.assertEqual(recovered["decision_sha256"], digest(args[0]))
        self.assertIsNone(recovered["final_microusd"])
        with self.assertRaises(DuplicateRequest):
            reopened.reserve(*args)
        self.assertEqual(reopened.status()["held_microusd"], 600_000)
        reopened.settle(recovered["receipt"], 123)
        self.assertEqual(reopened.status()["available_microusd"], 2_000_000 - 123)
