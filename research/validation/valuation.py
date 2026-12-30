"""Adapt the repository's personal-valuation checker. Never dispatch to input paths."""
from copy import deepcopy
from datetime import date
import importlib.util
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / '.cursor/skills/personal-valuation/scripts'
ARCHIVE = ROOT / 'valuations'
EXAMPLES = ROOT / 'examples/personal-valuation'


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    original = sys.path[:]
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = original
    return module


cv = _load('check_valuation', CHECKER / 'check_valuation.py')
legacy = _load('verify_20261229', ARCHIVE / 'verify_20261229.py')


def _safe_record(record, path):
    """Resolve once, before passing previous_record to the existing file reader."""
    previous = record.get('previous_record')
    if not previous:
        return record
    name = Path(previous)
    for root in (path.parent, ROOT):
        candidate = (root / name).resolve()
        allowed = ((candidate.is_relative_to(ARCHIVE) and candidate.name == 'record.json')
                   or (candidate.is_relative_to(EXAMPLES) and candidate.suffix == '.json'))
        if allowed and candidate != path and candidate.is_file():
            prior = cv.load_json(candidate)['identity']
            if prior['ticker'] != record['identity']['ticker'] or (
                    prior['valuation_date'] > record['identity']['valuation_date']):
                raise ValueError('Previous model has different ticker or later date')
            return dict(record, previous_record=str(candidate))
    raise ValueError('Expected prior valuation under valuations/ or examples/personal-valuation/')


def _ledger(record):
    model, ident, hist = (record[key] for key in ('model_input', 'identity', 'history'))
    problems = []
    for obj in (ident, hist):
        if not model.get('units') or obj.get('units', model['units']) != model['units']:
            problems.append('units')
    if 'current_price' in model and model['current_price'] != ident.get('price'):
        problems.append('current_price')
    if model.get('cashflow_basis', 'fcff') != record['bridge_policy']['cashflow_basis']:
        problems.append('cashflow_basis')
    if 'shares' in model and model['shares'] != hist['shares']:
        problems.append('shares')
    if model.get('cashflow_basis') == 'fcff':
        for scenario in model['scenarios']:
            for branch in scenario['branches']:
                for key in ('cash', 'debt'):
                    if branch.get('equity_bridge', {}).get(key, 0) != hist[key]:
                        problems.append(f"{scenario['name']}/{branch['name']}/{key}")
    day = date.fromisoformat(ident['valuation_date'])
    if ident.get('price_date') and date.fromisoformat(ident['price_date']) > day:
        problems.append('future price')
    base = model.get('base', {})
    for key in ('revenue','shares','cash','debt'):
        if key in base and not math.isclose(base[key],hist[key],abs_tol=1e-8):
            problems.append(key + ' model vs history')
    for i, source in enumerate(record['sources']):
        if date.fromisoformat(source['publication_date']) > day:
            problems.append(f'sources[{i}] future disclosure')
        key = source['input'].lower().removeprefix('ltm ')
        key = {'diluted shares':'shares','basic shares':'shares','investments':'cross_holdings'}.get(key,key)
        if key in ('close', 'cross_holdings','other_claims','option_value','minority_interest'):
            value = source.get('value')
            if key == 'close':
                amounts = [ident['price']]
            elif base:
                amounts = [base.get(key,0)]
            else:
                amounts = [b.get('equity_bridge',{}).get(key,0) for s in model['scenarios'] for b in s['branches']]
            if type(value) not in (float,int) or not all(math.isclose(value,v,abs_tol=1e-8) for v in amounts):
                problems.append(f'sources[{i}] {key} vs model')
        if key in ('revenue', 'cash', 'debt', 'shares', 'ebit'):
            value = source.get('value')
            if type(value) not in (float, int) or not math.isclose(value, hist[key], abs_tol=1e-8):
                problems.append(f'sources[{i}] {key} vs history')
    return problems


def _scenarios(record, output):
    """Apply the independent calculation checks outside the base case as well."""
    model = record['model_input']
    names = [s['name'].casefold() for s in output['scenario_results']]
    if len(names) != len(set(names)):
        raise ValueError('Duplicate scenario names')
    for scenario, result in zip(model['scenarios'], output['scenario_results'], strict=True):
        if record['tool']['name'] == 'value_fcff.py':
            # Use unrounded discount factors to avoid amplifying rounding in large forecasts.
            full = cv.value_fcff.value_scenario(model, scenario, False)
            errors = cv.independent_fcff({'scenario_results': [full]}, model)
        else:
            errors = cv.independent_cashflows({'scenario_results': [result]}, model)
        if errors:
            raise ValueError(f"{result['name']}: " + ', '.join(errors))
    return ', '.join(names)


def _sensitivity(record, output):
    """Verify saved FCFF grids, their centre and optional flat-margin stresses."""
    scenarios = output['scenario_results']
    saved = record['saved_output']['scenario_results']
    for case, archived in zip(scenarios, saved, strict=True):
        grid = case['sensitivity']
        middle = grid['rows'][2]
        if (grid != archived['sensitivity']
                or grid['terminal_cost_of_capital'][2] != case['terminal']['cost_of_capital']
                or middle['terminal_growth'] != case['terminal']['growth']
                or middle['value_per_share'][2] != cv.per_share(case)):
            raise ValueError(f"{case['name']} sensitivity grid inconsistent")
    for key, value in record.get('sensitivity', {}).items():
        match = re.fullmatch(r'flat_(\d+(?:\.\d+)?)pct', key)
        if match:
            trial = deepcopy(record['model_input'])
            base = cv.value_fcff.scenario_by_name(trial, 'Base')
            cv.value_fcff.set_driver(base, 'ebit_margin', float(match[1]) / 100)
            actual = cv.per_share(cv.value_fcff.value_scenario(trial, base, False))
            if not math.isclose(actual, value, abs_tol=1e-6):
                raise ValueError(f'{key} does not reprice')


def _reverse(record):
    ident = record['identity']
    if 'reverse_case' in record:
        if (ident['valuation_date'] != '2026-12-29'
                or ident['ticker'] not in ('PDD', 'TME', 'MRNA', 'TSLA', 'TWST')):
            return None
        actual = legacy.reprice(record)
        if 'growth_at_30pct_margin' in record.get('sensitivity', {}):
            high = legacy.reprice(record, high_margin=True)
            if abs(high - ident['price']) > .001:
                raise ValueError('30% margin case does not recover market price')
        saved = record['reverse_case']['recovered']
    else:
        primary = record.get('reverse_valuation', {}).get('primary')
        if not primary:
            return None
        model = deepcopy(record['model_input'])
        case = cv.value_fcff.scenario_by_name(model, primary['scenario'])
        cv.value_fcff.set_driver(case, primary['driver'], primary['implied'])
        actual = cv.per_share(cv.value_fcff.value_scenario(model, case, False))
        saved = primary['recovered_price']
        if primary['price'] != ident['price']:
            raise ValueError('Reverse target differs from quote')
    if not all(math.isclose(v, ident['price'], abs_tol=.001) for v in (actual, saved)):
        raise ValueError('Reverse price mismatch')
    return actual


def validate(record: dict, path: Path) -> list[dict]:
    checks = []

    def emit(name, status, evidence, fix='', severity='Critical'):
        checks.append(dict(id='valuation.' + name, status=status, severity=severity,
                           evidence=evidence, fix=fix))

    errors = (ValueError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError,
              AssertionError, StopIteration, RecursionError, OSError, RuntimeError)
    stage = 'previous_comparison'
    try:
        record = _safe_record(record, Path(path).resolve())
        stage = 'ledger'
        issues = _ledger(record)
        emit(stage, 'FAIL' if issues else 'PASS', ', '.join(issues) or 'Inputs agree with history and dates',
             'Reconcile original source amounts, dates and units.' if issues else '')
        stage = 'wacc_vs_growth'
        if record['tool']['name'] == 'value_fcff.py':
            for case in record['model_input']['scenarios']:
                terminal = case['terminal']
                if not terminal['cost_of_capital'] > terminal['growth']:
                    raise ValueError(f"{case['name']} terminal WACC must exceed growth")
        stage = 'calculator'
        result = cv.evaluate(record, path)
        for check in result['checks']:
            severity = 'Major' if check['name'] == 'reverse_valuation' else 'Critical'
            status = 'NA' if not check['required'] else 'PASS' if check['passed'] else 'FAIL'
            emit(check['name'], status, check['detail'],
                 'Reconcile with personal-valuation and rerun.' if status == 'FAIL' else '', severity)
    except errors as exc:
        emit(stage, 'FAIL', f'{type(exc).__name__}: {exc}'[:350],
             f'Reconcile {stage} with the original model and rerun.')
        return checks

    try:
        emit('all_scenarios', 'PASS', _scenarios(record, result['output']))
    except errors as exc:
        emit('all_scenarios', 'FAIL', f'{type(exc).__name__}: {exc}'[:350],
             'Reconcile scenario assumptions and discounted cash flows.')
    try:
        if not record.get('saved_output'):
            emit('saved_output', 'FAIL', 'No archived result to reproduce', 'Archive calculator output and rerun.')
        elif record['tool']['name'] == 'value_fcff.py':
            stage = 'sensitivity'
            _sensitivity(record, result['output'])
            emit(stage, 'PASS', 'FCFF grids match recomputation and scenario centres.')
        else:
            emit('sensitivity', 'NA', 'Explicit cashflows do not produce an FCFF grid.')
    except errors as exc:
        emit('sensitivity', 'FAIL', f'{type(exc).__name__}: {exc}'[:350],
             'Rebuild sensitivity grids from the same model inputs.')
    stage = 'saved_reverse'
    try:
        actual = _reverse(record)
        if actual is not None:
            emit(stage, 'PASS', f'Saved driver reprices to {actual:.4f}')
        elif ('reverse_case' in record or (record['tool']['name'] == 'value_cashflows.py'
                                          and record['identity'].get('price') is not None)):
            emit(stage, 'UNKNOWN', 'No supported reverse driver for this quoted model.',
                 'Provide an independent reverse calculation.', 'Major')
    except errors as exc:
        emit(stage, 'FAIL', f'{type(exc).__name__}: {exc}'[:350],
             f'Reconcile {stage} with the original model and rerun.')
    return checks
