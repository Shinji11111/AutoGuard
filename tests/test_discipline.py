import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'/'tracker'))
from discipline import evaluate, DisciplineRules


class DisciplineTests(unittest.TestCase):
    def test_restart_reconstruction_and_partial_debits(self):
        deals=[dict(time=100,net=-7),dict(time=200,net=-100),dict(time=300,net=50)]
        lives=[dict(close=300,net=-57)]
        a=evaluate(400,9943,9943,deals,lives)
        self.assertEqual(a,evaluate(400,9943,9943,deals,lives))
        self.assertEqual(a['streak'],1)
        self.assertEqual(a['debits'],107)
        self.assertFalse(a['cooldown_ok'])

    def test_ph_0800_reset_clears_previous_day_cooldown(self):
        a=evaluate(86410,9900,9900,[dict(time=86390,net=-100)],[dict(close=86390,net=-100)])
        self.assertEqual(a['streak'],0)
        self.assertEqual(a['debits'],0)
        self.assertTrue(a['cooldown_ok'])
        self.assertEqual(a['reset_at'],172800)

    def test_third_loss_locks_until_ph_reset_even_after_win(self):
        lives=[dict(close=t,net=-1) for t in (86000,86100,86200)]
        before=evaluate(86399,10000,10000,[],lives+[dict(close=86300,net=10)])
        self.assertEqual(before['streak'],0)
        self.assertFalse(before['streak_ok'])
        after=evaluate(86400,10000,10000,[],lives)
        self.assertTrue(after['streak_ok'])
        self.assertTrue(after['cooldown_ok'])
        self.assertEqual(after['day_start'],86400)

    def test_cooldown_expiry_does_not_release_third_loss_lock(self):
        lives=[dict(close=t,net=-1) for t in (1,2,3)]
        a=evaluate(4000,10000,10000,[],lives)
        self.assertTrue(a['cooldown_ok'])
        self.assertFalse(a['streak_ok'])

    def test_costs_floating_and_streak(self):
        a=evaluate(2000,9900,9700,[],[dict(close=t,net=-1) for t in (1,2,3)])
        self.assertFalse(a['daily_ok']);self.assertFalse(a['streak_ok'])
        self.assertTrue(evaluate(2000,9900,9700,[],[],DisciplineRules(floating=False))['daily_ok'])

    def test_boundary_hour_and_cash_flow(self):
        a=evaluate(90000,11000,11000,[dict(time=86500,net=1000,trade=False)],[],DisciplineRules(boundary_hour=1))
        self.assertEqual(a['day_start'],90000)
        self.assertEqual(a['debits'],0)


if __name__=='__main__':unittest.main()
