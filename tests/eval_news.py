"""Headline-level evaluation of the news engine against the hand-labelled corpus.

  coverage    = of headlines a human labels directional, how many the engine fires on
  precision   = of those it fires on, how many have the correct sign (wrong sign counted)
  false_fire  = of headlines labelled "no signal", how many the engine still fires on
"""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import news_intelligence as news
from news_corpus import CORPUS, INSTRUMENTS

NOW = 1_790_000_000.0


def build(spec):
    return news.instrument(SimpleNamespace(name=spec['name'], currency_base=spec['base'],
        currency_profit=spec['quote'], description=spec['description'], path=spec['path'], trade_mode=4))


def article(source, title, summary):
    return dict(id=source + title, title=title, summary=summary, source=source,
        url='https://example.com/x', published=NOW - 3600, first_seen=NOW - 3600, last_seen=NOW, category='')


def evaluate(verbose=False):
    labelled = fired_on_labelled = correct = unlabelled = false_fire = wrong = 0
    misses, errors = [], []
    for key, spec in INSTRUMENTS.items():
        ins = build(spec)
        for source, title, summary, labels in CORPUS:
            truth = labels.get(key, 0)
            hit = news.impact(article(source, title, summary), ins)
            sign = hit['sign'] if hit else 0
            if truth:
                labelled += 1
                if sign:
                    fired_on_labelled += 1
                    if sign == truth: correct += 1
                    else:
                        wrong += 1
                        errors.append((key, title, truth, sign, hit['reason']))
                else:
                    misses.append((key, title, truth))
            else:
                unlabelled += 1
                if sign:
                    false_fire += 1
                    errors.append((key, title, 0, sign, hit['reason']))
    out = dict(labelled=labelled, coverage=fired_on_labelled / labelled,
        precision=correct / fired_on_labelled if fired_on_labelled else 0,
        wrong_sign=wrong, false_fire=false_fire, unlabelled=unlabelled,
        false_fire_rate=false_fire / unlabelled)
    if verbose:
        out['misses'], out['errors'] = misses, errors
    return out


def load_legacy(path):
    import importlib.util
    spec = importlib.util.spec_from_file_location('legacy_news', path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


if __name__ == '__main__':
    # usage: eval_news.py [dev|holdout|holdout2] [--legacy path/to/old/news_intelligence.py] [-v]
    import news_corpus, news_holdout, news_holdout2
    names = {'dev': news_corpus, 'holdout': news_holdout, 'holdout2': news_holdout2}
    which = next((a for a in sys.argv[1:] if a in names), 'dev')
    CORPUS[:] = names[which].CORPUS
    if '--legacy' in sys.argv:
        news = load_legacy(sys.argv[sys.argv.index('--legacy') + 1])
    print('corpus:', which, '| engine:', 'legacy' if '--legacy' in sys.argv else 'current')
    r = evaluate(verbose='-v' in sys.argv)
    print('directional labels      :', r['labelled'])
    print('coverage (fires)        : %.0f%%' % (100 * r['coverage']))
    print('precision (right sign)  : %.0f%%' % (100 * r['precision']))
    print('wrong-sign fires        :', r['wrong_sign'])
    print('false fires on no-signal: %d of %d (%.1f%%)' % (r['false_fire'], r['unlabelled'], 100 * r['false_fire_rate']))
    if '-v' in sys.argv:
        print('\nERRORS (instrument | headline | truth | engine | why)')
        for e in r['errors']: print(' ', e)
        print('\nMISSES sample:')
        for m in r['misses'][:25]: print(' ', m)
