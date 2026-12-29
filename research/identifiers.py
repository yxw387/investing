"""Read the State Street SPY holdings export locally, without redistributing it."""
import re
from datetime import datetime
from xml.etree import ElementTree
from zipfile import ZipFile

SPY_URL = ('https://www.ssga.com/us/en/intermediary/etfs/library-content/products/'
           'fund-data/etfs/us/holdings-daily-us-en-spy.xlsx')


def valid_cusip(code):
    if not re.fullmatch('[0-9A-Z]{8}[0-9]', code):
        return False
    values = [int(ch, 36) * (1 + i % 2) for i, ch in enumerate(code)]
    return sum(v // 10 + v % 10 for v in values) % 10 == 0


def load_spy(path):
    # Only read text cells. Preserve leading zeros and ignore formulas and links.
    with ZipFile(path) as book:
        if sum(item.file_size for item in book.infolist()) > 16_000_000:
            raise ValueError('Unexpected SPY workbook size')
        strings = [''.join(cell.itertext()).strip() for cell in
                   ElementTree.fromstring(book.read('xl/sharedStrings.xml'))]
        sheet = ElementTree.fromstring(book.read('xl/worksheets/sheet1.xml'))
    rows = {}
    for row in sheet.find('{*}sheetData'):
        cells = {}
        for cell in row:
            if cell.get('t') == 's' and cell.find('{*}f') is None:
                index = int(cell.findtext('{*}v'))
                if not 0 <= index < len(strings):
                    raise ValueError('Invalid SPY shared string')
                cells[cell.attrib['r'].rstrip('0123456789')] = strings[index]
        rows[int(row.attrib['r'])] = cells
    if (rows[2].get('B') != 'SPY' or rows[5].get('B') != 'Ticker'
            or rows[5].get('C') != 'Identifier' or rows[5].get('H') != 'Local Currency'):
        raise ValueError('Unexpected SPY header')
    as_of = datetime.strptime(rows[3]['B'], 'As of %d-%b-%Y').date()
    symbols, reverse = {}, {}
    for number, row in rows.items():
        if number <= 5 or row.get('H') != 'USD':
            continue
        ticker = row.get('B', '').replace('.', '-')
        if not re.fullmatch('[A-Z]{1,5}(-[A-Z])?', ticker):
            continue  # cash and non-listed rights
        cusip = row.get('C', '')
        if not valid_cusip(cusip) or cusip in symbols or ticker in reverse:
            raise ValueError('Invalid or ambiguous SPY identifier: ' + ticker)
        symbols[cusip] = ticker
        reverse[ticker] = cusip
    if len(symbols) < 490:
        raise ValueError('Incomplete SPY holdings')
    return dict(as_of=as_of.isoformat(), source=SPY_URL, rows=symbols)
