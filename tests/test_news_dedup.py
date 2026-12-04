import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import news_dedup as dedup
import news_intelligence as news

NOW = 1791201600


def event(title, source='Forex Factory Calendar', **kwargs):
    return dict(id=title+source, title=title, source=source, currency='USD',
                scheduled=NOW, first_seen=NOW, last_seen=NOW, url='https://example.com/calendar',
                record_type='calendar', published=None, calendar_impact='High', **kwargs)


def story(title, source='One', **kwargs):
    return dict(id=title+source, title=title, source=source, published=NOW,
                first_seen=NOW, url='https://example.com/story', summary='', **kwargs)


class DedupTests(unittest.TestCase):
    def test_calendar_different_titles_both_sources_and_zero_actual(self):
        rows = [event('CPI m/m'), event('Inflation Rate MoM', 'TradingView Calendar', country='US', actual='0', unit='%')]
        merged = dedup.merge_calendar(rows)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]['actual'], '0')
        self.assertEqual(len(merged[0]['sources']), 2)
        self.assertEqual(len(merged[0]['reports']), 2)
        self.assertNotIn('sources', rows[0])

    def test_country_and_word_order(self):
        rows = [event('German Final Services PMI', currency_unused=''),
                event('S&P Global Services PMI Final', 'TradingView Calendar', country='DE')]
        for row in rows: row['currency'] = 'EUR'
        self.assertEqual(len(dedup.merge_calendar(rows)), 1)

    def test_distinct_country_period_phase_core_and_time(self):
        base = event('CPI m/m')
        for other in [event('Core CPI m/m'), event('CPI y/y'), event('Final CPI m/m'),
                      dict(base, country='CA'), dict(base, scheduled=NOW+60)]:
            self.assertEqual(len(dedup.merge_calendar([base, other])), 2)

    def test_provider_values_not_mixed_and_highest_risk_kept(self):
        a=event('Trade Balance', forecast='1B')
        b=event('Balance of Trade', 'TradingView Calendar', country='US', forecast='', unit='USD', calendar_unused='')
        b['calendar_impact']='Low'
        row=dedup.merge_calendar([a,b])[0]
        self.assertEqual(row['forecast'], '')
        self.assertEqual(row['calendar_impact'], 'High')
        self.assertEqual(row['reports'][0]['forecast'], '1B')

    def test_same_story_different_titles(self):
        rows=[story('US CPI above expectations'),story('US consumer price index beats forecasts','Two')]
        self.assertTrue(dedup.same_story(*rows))
        self.assertEqual(len(dedup.merge_stories(rows)),1)
        self.assertEqual(len(dedup.merge_stories(rows)[0]['sources']),2)

    def test_different_releases_directions_prints_and_time(self):
        a=story('US CPI above expectations')
        for b in [story('US PPI above expectations'),story('US core CPI above expectations'),
                  story('US CPI below expectations'),dict(a,published=NOW+7*3600)]:
            self.assertFalse(dedup.same_story(a,b))
        self.assertFalse(dedup.same_story(story('US CPI 3.2% vs 3.0% expected'),story('US CPI 3.4% vs 3.0% expected')))

    def test_unknown_times_and_uninterpretable_paraphrases_stay_separate(self):
        a=story('Fed turns hawkish')
        self.assertFalse(dedup.same_story(a,dict(a,published=None)))
        self.assertFalse(dedup.same_story(story('Company announces a project'),story('Company reveals its plans')))
        self.assertFalse(dedup.same_story(story('Fed Powell signals rate cuts'),story('Fed Waller signals rate cuts')))

    def test_store_display_archive_and_analysis(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_intelligence.time.time',return_value=NOW):
            store=news.NewsStore(folder)
            rows=[event('CPI m/m'),event('Inflation Rate MoM','TradingView Calendar',country='US'),
                  story('US CPI above expectations'),story('US consumer price index beats forecasts','Two')]
            store.records={x['id']:x for x in rows}
            store.save()
            display=store.snapshot()
            self.assertEqual(len(display['calendar']),1)
            self.assertEqual(len(display['items']),1)
            self.assertEqual(len(store.records),4)
            analysis=store.snapshot(limit=None)
            self.assertEqual(len(analysis['items']),3)
            self.assertEqual(len(news.NewsStore(folder).records),4)


if __name__ == '__main__': unittest.main()
