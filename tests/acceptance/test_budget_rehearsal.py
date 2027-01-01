"""A6. Competing workers share a fixed rehearsal budget without dispatching a model."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.agents import budget
from chart_chandler.agents.rehearsal import BudgetBusy, BudgetRehearsal, DuplicateRequest
from chart_chandler.contracts import ROOT, digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.workflow import Factory


USER = "TEST DOUBLE · budget rehearsal"
CRITIC, REPAIR = "fixture:critic", "fixture:repair"
USD = 1_000_000


def compete(workers, requests):
    """Start simultaneous writes through separate registry connections."""
    ready = Barrier(len(workers), timeout=10)

    def attempt(worker, request):
        ready.wait()
        try:
            worker.reserve(*request)
        except ValueError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=len(workers)) as pool:
        return sum(pool.map(attempt, workers, requests))


class BudgetTests(TestCase):
    def setUp(self):
        self.enterContext(patch("chart_chandler.agents.models._local", side_effect=AssertionError("model call")))
        self.path = Path(self.enterContext(TemporaryDirectory())) / "runs"
        self.factory = Factory(self.path)
        self.pool = BudgetRehearsal(self.factory, total_usd=2)
        source = json.loads((ROOT / "examples/intake/workshop.json").read_bytes())
        self.spec = drafts(propose(source))[0]
        self.first = self.decision()

    def decision(self, approval=None, cap=1):
        if approval is None:
            draft = self.factory.store.create(self.spec)
            approval = self.factory.authority.approve(draft["id"], digest(self.spec), USER)["id"]
        plan = budget.propose(self.factory, approval, CRITIC, REPAIR, max_cost_usd=cap)
        return budget.confirm(self.factory, plan, plan["sha256"], USER), plan["sha256"]

    def check_balance(self, held, spent):
        state = self.pool.status()
        self.assertIs(state["live_calls"], False)
        self.assertIs(state["simulated"], True)
        self.assertEqual(state["limit_microusd"], 2 * USD)
        self.assertEqual(state["held_microusd"], held)
        self.assertEqual(state["spent_microusd"], spent)
        self.assertEqual(state["available_microusd"], 2 * USD - held - spent)

    def test_restart_and_settlement_preserve_both_ceiling_and_duplicate_guards(self):
        receipt = self.pool.reserve(*self.first, "critic", CRITIC, digest(1), 900_001)
        self.pool = BudgetRehearsal(Factory(self.path), 2)
        self.check_balance(900_001, 0)
        with self.assertRaises(ValueError):
            self.pool.reserve(*self.first, "repair", REPAIR, digest(2), 100_000)
        for cost in (-1, 900_002, True, 1.0, None):
            with self.subTest(cost=cost), self.assertRaises(ValueError):
                self.pool.settle(receipt, cost)
        self.check_balance(900_001, 0)
        self.pool.settle(receipt, 400_001)
        self.pool.settle(receipt, 400_001)
        with self.assertRaises(ValueError):
            self.pool.settle(receipt, 0)
        with self.assertRaises(ValueError):
            self.pool.reserve(*self.first, "repair", REPAIR, digest(1), 1)
        with self.assertRaises(ValueError):
            self.pool.reserve(*self.first, "repair", REPAIR, digest(2), 600_000)
        second = self.pool.reserve(*self.first, "repair", REPAIR, digest(2), 599_999)
        self.check_balance(599_999, 400_001)
        self.pool.settle(second, 599_999)
        self.check_balance(0, USD)

    def test_lost_receipt_lookup_recovers_the_same_hold_and_never_reserves_again(self):
        approval = self.first[0]["proposal"]["approval_id"]
        other = self.decision()[0]["proposal"]["approval_id"]
        request = digest("lost receipt")
        args = (*self.first, "critic", CRITIC, request, 750_001)
        self.assertIsNone(self.pool.lookup(approval, request))
        original = self.pool.reserve(*args)
        self.pool = BudgetRehearsal(Factory(self.path), 2)
        self.assertIsNone(self.pool.lookup(other, request))
        self.assertIsNone(self.pool.lookup(approval, digest("other request")))
        recovered = self.pool.lookup(approval, request)
        self.assertIs(recovered["simulated"], True)
        self.assertTrue(original.startswith("simulated-"))
        self.assertEqual(recovered["receipt"], original)
        with self.assertRaises(ValueError):
            self.pool.settle(original.encode(), 0)
        self.assertEqual(recovered["ceiling_microusd"], 750_001)
        self.assertIsNone(recovered["final_microusd"])
        self.assertEqual((recovered["role"], recovered["model"]), ("critic", CRITIC))
        with self.assertRaises(DuplicateRequest):
            self.pool.reserve(*args)
        self.check_balance(750_001, 0)
        self.pool.settle(recovered["receipt"], 45_678)
        final = self.pool.lookup(approval, request)
        self.assertEqual((final["receipt"], final["final_microusd"]), (original, 45_678))
        with self.assertRaises(DuplicateRequest):
            self.pool.reserve(*args)
        self.check_balance(0, 45_678)

    def test_settled_charges_follow_registry_and_unknown_receipts_cannot_release_holds(self):
        receipt = self.pool.reserve(*self.first, "critic", CRITIC, digest(1), USD)
        other = BudgetRehearsal(Factory(self.path.parent / "independent"), 2)
        with self.assertRaises(ValueError):
            other.settle(receipt, 0)
        self.pool.settle(receipt, USD)
        self.pool = BudgetRehearsal(Factory(self.path), 2)
        job = self.decision(cap=3)
        with self.assertRaises(ValueError):
            self.pool.reserve(*job, "critic", CRITIC, digest(2), USD + 1)
        self.check_balance(0, USD)
        self.pool.reserve(*job, "critic", CRITIC, digest(2), USD)
        self.check_balance(USD, USD)

    def test_concurrent_maps_cannot_overdraw_registry_even_by_one_microdollar(self):
        workers = [BudgetRehearsal(Factory(self.path), 2) for _ in range(4)]
        requests = [(*self.decision(), "critic", CRITIC, digest(i), 666_667) for i in range(4)]
        self.assertEqual(compete(workers, requests), 2)
        self.check_balance(1_333_334, 0)
        self.pool.reserve(*self.first, "repair", REPAIR, digest(5), 666_666)
        self.check_balance(2 * USD, 0)
        with self.assertRaises(ValueError):
            self.pool.reserve(*self.first, "critic", CRITIC, digest(6), 1)

    def test_duplicate_race_and_alternate_budget_cannot_reopen_a_map(self):
        workers = [BudgetRehearsal(Factory(self.path), 2) for _ in range(4)]
        request = (*self.first, "critic", CRITIC, digest(1), 1)
        self.assertEqual(compete(workers, [request] * len(workers)), 1)
        self.check_balance(1, 0)
        revised = self.decision(self.first[0]["proposal"]["approval_id"], cap=2)
        with self.assertRaises(ValueError):
            self.pool.reserve(*revised, "critic", CRITIC, digest(2), 1)
        self.check_balance(1, 0)

    def test_reconfirmation_and_changed_request_are_not_idempotent_retries(self):
        self.assertTrue(issubclass(DuplicateRequest, ValueError))
        request = digest("same request")
        self.pool.reserve(*self.first, "critic", CRITIC, request, 500)
        self.pool = BudgetRehearsal(Factory(self.path), 2)
        again = self.decision(self.first[0]["proposal"]["approval_id"])
        self.assertEqual(self.first[1], again[1])
        self.assertNotEqual(self.first[0]["confirmed_at"], again[0]["confirmed_at"])
        for args in ((*self.first, "critic", CRITIC, request, 501),
                     (*self.first, "repair", REPAIR, request, 500),
                     (*again, "critic", CRITIC, digest("new request"), 500)):
            with self.subTest(role=args[2], cap=args[-1]):
                with self.assertRaises(ValueError) as raised:
                    self.pool.reserve(*args)
                self.assertNotIsInstance(raised.exception, DuplicateRequest)
        self.check_balance(500, 0)

    def test_busy_writer_does_not_consume_a_reservation(self):
        self.assertTrue(issubclass(BudgetBusy, RuntimeError))
        connect = sqlite3.connect

        def impatient(path, **options):
            return connect(path, **(options | {"timeout": 0}))

        args = (*self.first, "critic", CRITIC, digest(1), USD)
        with self.factory.store.connect() as other:
            other.execute("BEGIN IMMEDIATE")
            with patch.object(sqlite3, "connect", impatient), self.assertRaises(BudgetBusy):
                self.pool.reserve(*args)
        self.check_balance(0, 0)
        self.pool.reserve(*args)
        self.check_balance(USD, 0)

    def test_interrupt_before_commit_rolls_back_an_insert(self):
        connect = self.factory.store.connect

        @contextmanager
        def interrupted():
            with connect() as db:
                yield db
                if db.in_transaction and db.total_changes:
                    raise InterruptedError("before commit")

        args = (*self.first, "critic", CRITIC, digest(1), USD)
        with patch.object(self.factory.store, "connect", interrupted), self.assertRaises(InterruptedError):
            self.pool.reserve(*args)
        self.pool = BudgetRehearsal(Factory(self.path), 2)
        self.check_balance(0, 0)
        self.pool.reserve(*args)
        self.check_balance(USD, 0)

    def test_bad_terms_never_reserve_and_replay_grants_stay_separate(self):
        decision, expected = self.first
        request = ("critic", CRITIC, digest(1), 1)
        forged = decision | {"proposal": decision["proposal"] | {"max_cost_usd": 2}}
        for args in ((decision, digest("wrong pin")), (forged, expected), (decision | {"executable": True}, expected),
                     (decision | {"reviewer": " "}, expected), self.decision(cap=0), ({}, expected)):
            with self.subTest(proposal=args[1]), self.assertRaises(ValueError):
                self.pool.reserve(*args, *request)
        for invalid in (("repair", CRITIC, digest(1), 1), ("unknown", CRITIC, digest(1), 1),
                        ("critic", CRITIC, "z" * 64, 1), ("critic", CRITIC, "abc", 1)):
            with self.subTest(request=invalid), self.assertRaises(ValueError):
                self.pool.reserve(*self.first, *invalid)
        for amount in (True, 1.5, 0, -1, 2**64):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                self.pool.reserve(*self.first, *request[:3], amount)
        self.check_balance(0, 0)
        self.pool.settle(self.pool.reserve(*self.first, *request), 0)
        with self.assertRaises(ValueError):
            self.pool.reserve(*self.first, *request)
        self.check_balance(0, 0)

    def test_registry_limit_cannot_be_changed_on_reopen(self):
        for limit in (0, -1, True, 2.0, 3, 2**64):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                BudgetRehearsal(Factory(self.path), limit)
        self.check_balance(0, 0)
