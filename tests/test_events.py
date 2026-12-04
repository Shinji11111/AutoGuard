"""Event extraction: the instrument-independent news-to-data step."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import news_events as ne


def fx(title):
    out = {}
    for e in ne.extract(dict(title=title, summary='')):
        for k, v in e['effects'].items():
            out[k] = out.get(k, 0) + v
    return out


class EventTests(unittest.TestCase):
    def test_negated_easing_is_hawkish(self):
        for t in ('Powell says Fed is in no hurry to cut rates', "Fed signals fewer cuts this year", 'ECB rules out further rate cuts'):
            self.assertGreater(fx(t).get('ccy:USD', fx(t).get('ccy:EUR', 0)), 0, t)

    def test_hope_language_flips_correctly(self):
        self.assertGreater(fx('Hot US inflation data dents hopes for Fed rate cuts')['ccy:USD'], 0)
        self.assertLess(fx('Soft jobs data boosts hopes for Fed rate cuts')['ccy:USD'], 0)

    def test_verbs_bind_to_their_subject(self):
        e = fx('Yen weakens past 150 per dollar')
        self.assertNotIn('ccy:USD', e)                      # the yen weakened, not the dollar
        self.assertEqual(e['pair:USDJPY'] > 0, True)

    def test_against_another_currency_is_pair_specific(self):
        e = fx('US dollar slides to six-month low against yen')
        self.assertNotIn('ccy:USD', e)
        self.assertLess(e['pair:USDJPY'], 0)

    def test_inventories_are_read_as_price_drivers(self):
        self.assertGreater(fx('US crude stockpiles unexpectedly drop')['oil'], 0)
        self.assertLess(fx('Crude falls as US inventories rise more than expected')['oil'], -.8)

    def test_surprise_needs_explicit_comparison_and_context(self):
        self.assertLess(fx('US CPI 3.2% vs 3.0% expected')['ccy:USD'] * -1, 0)
        self.assertEqual(fx('US CPI expected to beat consensus'), {})
        self.assertEqual(fx('Fed says inflation rises'), {})
        self.assertGreater(fx('US jobless claims rise to 260,000, highest since 2021')['ccy:USD'] * -1, 0)

    def test_hedges_and_questions_abstain(self):
        for t in ('Fed may cut rates', 'Will the ECB raise rates?', "Fed's Jefferson says more rate hikes possible", 'Oil may rise if OPEC extends cuts'):
            self.assertEqual(fx(t), {}, t)

    def test_risk_events_use_textbook_channels_only(self):
        e = fx('Stocks tumble as tariff fears return')
        self.assertGreater(e['ccy:JPY'], 0); self.assertGreater(e['gold'], 0); self.assertLess(e['ccy:AUD'], 0)
        self.assertNotIn('oil', e)
        self.assertEqual(fx('Crude oil steadies after sharp selloff'), {})   # an oil selloff is not risk-off

    def test_tariff_target_currency_is_penalised(self):
        self.assertLess(fx('Trump threatens new tariffs on European goods')['ccy:EUR'], 0)

    def test_summary_is_a_lower_weight_fallback(self):
        ev = ne.extract(dict(title='Central bank publishes statement', summary='ECB raises rates. More text.'))
        self.assertEqual(ev[0]['src'], 'summary')
        self.assertAlmostEqual(ev[0]['effects']['ccy:EUR'], .6)


if __name__ == '__main__':
    unittest.main()
