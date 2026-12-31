"""Lossless Markdown intake. No network, execution, or evaluation of report expressions.

Line numbers are one-based. Cell start/end are zero-based Python string slice
indices on that line. None is UNKNOWN. Amounts are in the displayed units.
"""
from __future__ import annotations

import math
import re


def _norm(s):
    return re.sub(r"[\s_*.,/()（）%\-]+", "", s.casefold())


def _index(groups):
    return {_norm(label): key for key, labels in groups.items()
            for label in [key, *labels.split("|")]}


METRICS = _index({
    "gross_margin": "毛利率", "net_debt": "净债务",
    "gross_profit": "毛利润|毛利",
    "market_cap": "market capitalization|equity market value|市值|总市值",
    "outstanding": "shares outstanding|ordinary shares outstanding|流通在外股数",
    "cost_of_revenue": "cost of sales|cost of goods sold|COGS|营业成本",
    "assets": "总资产|total assets",
    "eps": "每股收益|diluted eps|diluted earnings per share",
    "pe": "市盈率|trailing P/E",
    "revenue": "sales|net sales|revenues|total revenue|收入|营收|营业收入",
    "ebit": "operating income|operating profit|营业利润|息税前利润",
    "margin": "operating margin|EBIT margin|营业利润率",
    "net_income": "net earnings|净利润",
    "ocf": "operating cash flow|CFO|cash from operations|net cash provided by operating activities|cash flows from operating activities|经营现金流|经营活动现金流",
    "capex": "capital expenditure|capital expenditures|资本开支|资本支出",
    "fcf": "free cash flow|自由现金流",
    "cash": "现金|现金及等价物|cash and equivalents|cash and cash equivalents",
    "debt": "债务|有息债务|total debt",
    "da": "D&A|折旧摊销|depreciation and amortization",
    "nwc_change": "change in operating NWC|change in NWC|ΔNWC|营运资本变动",
    "tax_rate": "tax|税率|有效税率",
    "nopat": "税后经营利润",
    "fcff": "企业自由现金流|公司自由现金流",
    "shares": "diluted shares outstanding|diluted shares|稀释股数|稀释股本|摊薄股数",
    "price": "closing price|share price|current price|market price|股价|当前股价|收盘价",
    "wacc": "加权平均资本成本",
    "terminal_growth": "terminal growth rate|perpetual growth|perpetual growth rate|永续增长率|永续增长|终值增长率",
    "terminal_roic": "终值ROIC|永续ROIC",
    "terminal_reinvestment": "terminal reinvestment rate|永续再投资率|终值再投资率",
    "growth": "revenue CAGR|CAGR|增长率",
    "revenue_growth": "revenue growth yoy|yoy revenue growth|revenue growth rate|营收增长率|收入增长率|收入增长|收入同比",
    "fcf_growth": "自由现金流增长率",
    "ebit_growth": "营业利润增长率",
    "reinvestment": "reinvestment rate|再投资率",
    "incremental_roic": "增量ROIC|ROIIC",
    "riskfree_rate": "无风险利率",
    "pv_explicit": "PV of explicit FCFF|PV of explicit cash flows|explicit PV|显性期现值|显性期FCFF现值",
    "pv_terminal": "PV of terminal value|terminal PV|终值现值",
    "ev": "enterprise value|企业价值",
    "equity": "equity value|股权价值",
    "per_share": "intrinsic value per share|value per share|fair value per share|每股价值|每股内在价值",
    "upside": "上涨空间",
    "probability": "概率|weight|权重",
    "fair_value": "公允价值|合理价值",
    "weighted_value": "probability-weighted fair value|weighted fair value|加权价值|概率加权公允价值",
    "share": "revenue share|占比|收入占比",
})
META = _index({
    "company": "issuer|company name|公司|公司名称|发行人",
    "next_check": "下次核验|下一次验证",
    "ticker": "symbol|股票代码|代码|exchange symbol", "cik": "SEC CIK|issuer cik",
    "as_of": "research date|研究日期|as of date|截至日期",
    "valuation_date": "估值日期", "currency": "币种|货币|reporting currency", "unit": "units|单位",
    "security": "instrument|security type|security class|证券类别|证券类型",
    "exchange": "交易所", "research_id": "研究编号", "profile": "研究类型",
    "published_at": "publication date|published|filed|price date|发布日期|披露日期",
    "period_end": "fiscal year end|报告期末|财年末",
    "period": "fiscal period|report period|报告期",
    "document_id": "文件编号|source id", "document_type": "form|文件类型",
    "amends": "修订对象|修订自", "url": "link|链接|locator", "simulated": "模拟",
})
THESIS = _index({
    "confidence": "置信度", "confidence_basis": "置信度依据|置信依据",
    "key_metrics": "metrics|关键指标|验证指标",
    "invalidation_conditions": "invalidation|失效条件|证伪条件",
    "next_review_trigger": "next review|下一次验证|下次验证|复核时间",
    "supporting_evidence": "source|sources|evidence|支持证据|来源",
    "contradicting_evidence": "counterevidence|counter-evidence|反证",
    "last_verified_at": "上次验证", "status": "状态", "statement": "论点",
})
SCALES = {"million": 1e6, "millions": 1e6, "m": 1e6, "mn": 1e6,
          "billion": 1e9, "billions": 1e9, "bn": 1e9, "b": 1e9,
          "thousand": 1e3, "k": 1e3, "百万": 1e6, "亿": 1e8, "万": 1e4}
SCALE = r"(?:millions?|billions?|thousand|mn|bn|m|b|k|百万|亿|万)"
CCY = r"(?:USD|EUR|GBP|JPY|CNY|RMB|HKD|CAD|AUD|CHF|TWD|KRW|INR|SGD|[$€£¥])"
AMOUNTS = set("market_cap outstanding cost_of_revenue net_debt assets gross_profit revenue ebit net_income ocf capex fcf cash debt da nwc_change nopat fcff shares pv_explicit pv_terminal ev equity".split())
NUMBER = re.compile(
    rf"(?P<open>\()?\s*(?P<ccy>{CCY})?\s*"
    r"(?P<n>[−+\-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+))"
    rf"\s*(?P<unit>{SCALE}|[%％])?\s*(?(open)\))", re.I)
PERIOD = re.compile(r"(?:FY\s*)?(\d{4})(?:\s*[- ]?Q([1-4]))?|TTM", re.I)
LINK = re.compile(r"https?://[^\s<>\])]+", re.I)


def _period(s):
    match = PERIOD.fullmatch(re.sub(r"\s*\([^()]*\)$", "", s.strip()))
    if not match:
        return ""
    year, q = match.groups()
    if not year:
        return "TTM"
    return year + "Q" + q if q else "FY" + year


def _units(s):
    currency = re.search(rf"(?<![a-z]){CCY}(?![a-z])", s, re.I)
    scale = re.search(rf"(?<![a-z]){SCALE}(?![a-z])", s, re.I)
    if not currency and "$" in s:
        currency = re.search(r"\$", s)
    return (currency[0].upper() if currency else None, scale[0].lower() if scale else None)


def _metric(label, scope):
    interval = re.fullmatch(r"(?:revenue )?(?:CAGR|growth|营收增长率)[, ]*(?:years?|第)?\s*(\d+)\s*[-–—~至]\s*(\d+)年?", label, re.I)
    if interval:
        return "growth_" + "_".join(interval.groups())
    bare = re.sub(rf"\s*[(（,]\s*(?:{CCY})?\s*(?:{SCALE}|%)?\s*[)）]?$", "", label, flags=re.I)
    # Recognize only explicit conventions. Unknown adjustments (e.g. ex-SBC)
    # must not silently turn into the headline metric.
    bare = re.sub(r"\s*[(（](?:FY\d{4}(?: YoY)?|cash outlays?|positive outlays?|all classes|"
                  r"OCF\s*[-−]\s*capex|market cap\s*\+\s*net debt|total debt\s*[-−]\s*(?:unrestricted )?cash|"
                  r"price\s*/\s*(?:FY\d{4} )?diluted EPS)[)）]$", "", bare, flags=re.I)
    key = METRICS.get(_norm(bare))
    if not key and re.fullmatch(r"[\w -]+ revenue",bare,re.I):
        key = 'component_'+_norm(bare)
    if key == "revenue_growth" and scope in ("forecast", "assumption"):
        return "growth"
    return key


def _number(raw):
    match = NUMBER.fullmatch(raw)
    if not match:
        return None, None, None
    value = float(match["n"].replace(",", "").replace("−", "-"))
    if match["open"]:
        value = -value if match["n"][0] not in "+-−" else None
    unit = (match["unit"] or "").lower()
    if value is not None and unit in ("%", "％"):
        value /= 100
    return (value if value is not None and math.isfinite(value) else None,
            match["ccy"], unit)


def _scope(title, default="history"):
    for name, pattern in (
        ("assumption", "assumption|假设参数|预测假设|估值假设"),
        ("base", "base year|基期|基年"),
        ("output", "output|bridge|估值结果|估值输出"),
        ("forecast", "forecast|projection|预测"),
        ("scenario", "scenario|情景|情境"),
        ("segment", "segment|分部"),
    ):
        if re.search(pattern, title, re.I):
            return name
    if re.match(r'^(?:valuation|估值)(?:$| +[|—])',title,re.I):
        return 'market'
    return default


def _split(line):
    """Return unescaped pipe-delimited cells with offsets, outer pipes optional."""
    spans = [m.start() for m in re.finditer(r"(?<!\\)\|", line)]
    cuts = [-1, *spans, len(line)]
    pairs = [(line[a+1:b], a+1) for a, b in zip(cuts, cuts[1:])]
    if not pairs[-1][0].strip():
        pairs.pop()
    if pairs and not pairs[0][0].strip():
        pairs.pop(0)
    return pairs


def _clean(s):
    return s.strip(" \t*\x60")


def _source(label, line):
    return dict(id=label, line=line, document_id=None, published_at=None,
                period_end=None, url=None, amends=None, identity={}, cells=[],
                simulated=False, locations={})


def parse(text: str) -> dict:
    lines = text.splitlines()
    meta = dict.fromkeys(("ticker", "company", "cik", "currency", "as_of",
                          "valuation_date", "security"))
    meta["simulated"] = bool(re.search(r"\bsimulated\b|\bSIM-|模拟", text, re.I))
    report = dict(text=text, headings=[], tables=[], meta=meta, locations={},
                  cells=[], sources=[], theses=[], links=[], dates=[], unknown=[])
    source = thesis = table = fence = correction = None
    in_comment = False
    scope, period = "history", ""
    currency = unit = None

    def field(name, val, line):
        nonlocal unit, currency, period
        if name == "unit":
            c, u = _units(val)
            currency, unit = c or currency, u
        if name == "currency":
            currency = val.upper()
        if name == "period":
            period = _period(val)
        target = source if source is not None else meta
        if source is not None and name in ("company", "ticker", "cik", "security", "exchange"):
            target = source["identity"]
        loc = (source or report)["locations"]
        if name == "simulated":
            val = bool(target.get(name)) or val.lower() in ("yes", "true", "1", "是")
        elif name in loc and target.get(name) != val:
            report["unknown"].append(dict(line=line, reason="conflicting " + name))
            val = None
        target[name] = (val or None) if name != "simulated" else val
        loc.setdefault(name, []).append(line)

    def cell(key, raw, offset, section, when, label=""):
        clean = _clean(raw)
        start = offset + raw.find(clean)
        value, symbol, suffix = _number(clean)
        c, u = _units(label)
        cc = (symbol or c or currency or "").upper()
        if cc in ("$", "¥") and currency:
            candidates = ("USD", "CAD", "AUD", "HKD", "SGD") if cc == "$" else ("JPY", "CNY", "RMB")
            if currency in candidates:
                cc = currency
        cc = {"€": "EUR", "£": "GBP"}.get(cc, cc)
        units = (suffix or u or unit) if key in AMOUNTS or key.startswith("component_") else (suffix or None)
        if key in ('eps','price','per_share','fair_value','weighted_value') and u:
            units = u
            value = None
        if suffix in ("%", "％") and key in AMOUNTS:
            value = None
        item = dict(key=key, raw=clean, value=value, start=start, end=start+len(clean),
                    line=n, scope=section, period=when, unit=units, currency=cc or None,
                    scale=SCALES.get(units, 1))
        (source or report)["cells"].append(item)
        if value is None and source and clean in ('—','–','-'):
            item['status'] = 'UNKNOWN'
        elif value is None:
            report["unknown"].append(dict(line=n, reason=key))

    for n, line in enumerate(lines, 1):
        s = line.strip()
        if fence:
            if s.startswith(fence) and not s.strip(fence[0]):
                fence = None
            continue
        if re.match(r"^`{3,}|^~{3,}", s):
            fence = s[:len(s)-len(s.lstrip(s[0]))]
            table = None
            continue
        if in_comment or s.startswith("<!--"):
            in_comment = "-->" not in s
            table = None
            continue
        if not s or "|" not in line:
            table = None
        if not s:
            continue
        for date in re.findall(r"\d{4}-\d{2}-\d{2}", line):
            report["dates"].append(dict(line=n, date=date))
        for link in LINK.findall(line):
            url = link.rstrip(".,。")
            report["links"].append(dict(line=n, url=url))
            if source and not source["url"]:
                field("url", url, n)
        heading = re.match(r"^(#{1,6})\s+(.+)$", s)
        if heading:
            title, level = _clean(heading[2]), len(heading[1])
            report["headings"].append(dict(title=title, level=level, line=n))
            if level == 1 and "company" not in report["locations"]:
                parts = re.split(r"\s+[—–-]\s+", title, maxsplit=1)
                if len(parts) == 2:
                    profile = r"quick screen|initial research|deep research|valuation|earnings update|thesis review"
                    if re.fullmatch(profile, parts[0], re.I):
                        meta["company"] = parts[1]
                    elif re.fullmatch(profile, parts[1], re.I):
                        meta["company"] = parts[0]
            doc = re.match(r"(?:appendix|attachment|source|附录|附件|来源)\s+([\w.-]+)", title, re.I)
            if source and level <= source["level"]:
                source = None
            if doc:
                source = _source(doc[1], n)
                source.update(level=level, simulated=bool(re.search("simulated|模拟", title, re.I)))
                report["sources"].append(source)
            if level <= 2 or doc:
                currency = None if source else meta["currency"]
                unit = None if source else _units(meta.get("unit") or "")[1]
                period = ""
            scope = _scope(title)
            if scope != "history":
                period = ""
            elif _period(title):
                period = _period(title)
            elif scope == 'history':
                years = re.findall(r'\bFY\d{4}\b',title,re.I)
                if len(years)==1:
                    period = _period(years[0])
            correction = thesis = None
            claim = re.match(r"(?:thesis|核心假设|投资假设|论点)\s*([\w.]+?)\s*[:：—–-]\s*(.+)", title, re.I)
            if claim and not source:
                thesis = dict(thesis_id=claim[1], statement=claim[2], line=n,
                              confidence=None, confidence_basis=None, key_metrics=[],
                              supporting_evidence=[], contradicting_evidence=[],
                              invalidation_conditions=[], next_review_trigger=None,
                              last_verified_at=None, status=None, locations={})
                report["theses"].append(thesis)
            continue

        if "|" in line:
            pairs = _split(line)
            row = [_clean(p[0]) for p in pairs]
            if len(row) > 1 and n < len(lines) and "|" in lines[n]:
                sep = _split(lines[n])
                if len(row) == len(sep) and all(re.fullmatch(r":?-{2,}:?", x.strip()) for x, _ in sep):
                    table = dict(headers=row, line=n, rows=[], scope=_scope(row[0], scope))
                    report["tables"].append(table)
                    continue
            if table:
                if n == table["line"] + 1:
                    continue
                headers, section = table["headers"], table["scope"]
                table["rows"].append(row)
                if len(row) != len(headers):
                    report["unknown"].append(dict(line=n, reason="row width"))
                    continue
                fields = [META.get(_norm(x)) for x in headers]
                if "published_at" in fields and ("url" in fields or "document_id" in fields):
                    entry = _source(str(len(report["sources"])+1), n)
                    for name, val in zip(fields, row):
                        if name:
                            link = LINK.search(val)
                            entry[name] = link[0] if name == "url" and link else val
                            entry["locations"][name] = [n]
                    report["sources"].append(entry)
                    continue
                if len(row) == 2 and _norm(row[0]) in META:
                    field(META[_norm(row[0])], row[1], n)
                    continue
                row_key = _metric(row[0], section)
                if not row_key and not any(_metric(h, section) for h in headers[1:]):
                    report["unknown"].append(dict(line=n, reason="unmapped row"))
                    continue
                for i, (raw, offset) in enumerate(pairs[1:], 1):
                    header = headers[i]
                    if _norm(header) in ("previous", "previouslyreported", "原值", "old"):
                        continue
                    key = row_key or _metric(header, section)
                    if not key:
                        continue
                    when = (_period(header if row_key else row[0]) or period)
                    if section in ("segment", "scenario"):
                        when = row[0]
                    if section == "forecast":
                        when = when.removeprefix("FY") or (row[0] if not row_key else "")
                    if row_key and not _period(header) and len(headers) > 2 and _norm(header) not in ("value", "corrected", "correctedamount", "新值", "修订后", "restated"):
                        continue
                    cell(key, raw, offset, section, when, row[0] + " " + header if row_key else header)
                    labels = {_norm(h):v for h,v in zip(headers,row)}
                    if not source and labels.get('source') and labels.get('location'):
                        report['cells'][-1]['citation'] = [labels['source'],labels['location']]
                continue

        amounts = re.match(r"amounts? in (.+)", s, re.I)
        if amounts:
            field("unit", re.split("[,.]", amounts[1])[0], n)
        if source and not source["amends"] and re.search(r"supersed(?:e[sd]?|ing)", s, re.I):
            ids = [d["document_id"] for d in report["sources"][:-1] if d["document_id"]]
            targets = [i for i in ids if re.search(r"(?<![\w-])" + re.escape(i) + r"(?![\w-])", s)]
            if len(targets) == 1:
                field("amends", targets[0], n)
        if source and source["amends"]:
            fy = re.findall(r"\bFY\d{4}\b", line, re.I)
            if len(fy) == 1:
                period = _period(fy[0])
        eps = re.search(r"(?:annual )?diluted earnings per share for (FY\d{4}) (?:were|was) (.+?)\.?$", line, re.I)
        close = re.search(r"closing price of .+? on \d{4}-\d{2}-\d{2} was (.+?)(?: per share)?\.?$", line, re.I)
        if eps or close:
            if eps:
                cell("eps", eps[2], eps.start(2), "history", _period(eps[1]))
            else:
                cell("price", close[1], close.start(1), "history", "")
                (source or report)["cells"][-1]['price_date'] = re.search(r'\d{4}-\d{2}-\d{2}',close[0])[0]
            continue
        pair = re.match(r"^\s*(?:[-+*]\s+)?([^:：=]{1,90})[:：=](.*)$", line)
        if not pair:
            continue
        label, val = _clean(pair[1]), _clean(pair[2]).rstrip(".。")
        marker = re.match(r'^(L\d+)\s+(.+)$',label,re.I) if source else None
        if marker:
            label = marker[2]
        name = _norm(label)
        if META.get(name) == "document_id" and (not source or source["document_id"]):
            source = _source(val, n)
            source["level"] = 2
            report["sources"].append(source)
            currency = unit = None
            period = ""
            scope = "history"
        if source and name=='fiscalyearend' and re.fullmatch(r'\d{4}-\d{2}-\d{2}',val):
            source['annual_end']='FY'+val[:4]
        if thesis and name in THESIS:
            key = THESIS[name]
            thesis["locations"][key] = n
            if key == "confidence":
                thesis[key] = _number(val)[0]
            elif isinstance(thesis[key], list):
                thesis[key].extend(x.strip() for x in re.split("[,;，；]", val) if x.strip())
            else:
                thesis[key] = val or None
        elif name in META:
            if META[name] != "url" or not LINK.search(val):
                field(META[name], _clean(pair[2]) if META[name] == "company" else val, n)
        elif _period(label) and not val:
            period = _period(label)
        else:
            year = re.match(r"^(FY\d{4})\s+(.+)", label, re.I)
            key = _metric(year[2] if year else label, scope)
            if key == "eps":
                val = re.sub(" per share$", "", val, flags=re.I)
            if key == "pe" and "=" in val:
                continue
            if key == "pe":
                val = val.rstrip("xX")
            if "=" in line and source and not source["document_id"] and _number(val)[0] is None:
                continue
            if source and source["amends"] and key and not val:
                correction = key
                continue
            if correction and name in ("correctedamount", "corrected", "修订后", "更正后"):
                key, correction = correction, None
            if key:
                dated = re.search(r"[(（](FY\d{4})(?: YoY)?[)）]$",label,re.I)
                when = _period(year[1]) if year else _period(dated[1]) if dated else period
                cite = re.fullmatch(r'(.+?)\s+\(([\w.-]+),\s*(L\d+)\)',val,re.I)
                if cite:
                    val = cite[1]
                if marker and not when and source.get('annual_end'):
                    when = source['annual_end']
                cell(key, val, line.find(val, pair.start(2)), scope, when, label)
                if marker:
                    source['cells'][-1]['marker'] = marker[1]
                elif cite and not source:
                    report['cells'][-1]['citation'] = list(cite.groups()[1:])
    report["sources"] = [d for d in report["sources"] if d["document_id"] or d["published_at"]
                         or d["cells"] or d["url"] or d["identity"]]
    # Resolve only explicit, unique document/line links. Never guess a missing year.
    for c in report['cells']:
        if 'citation' not in c:
            continue
        doc_id, label = c['citation']
        matches = [x for s in report['sources'] if s['document_id']==doc_id
                   for x in s['cells'] if x.get('marker')==label]
        if len(matches)!=1 or matches[0]['key']!=c['key'] or (c['period'] and c['period']!=matches[0]['period']):
            report['unknown'].append(dict(line=c['line'],reason='ambiguous citation'))
        else:
            c['period']=matches[0]['period']
    return report
