"""How a price is written, the same on screen and in the dialogue.

Below 1: 3 significant figures. From 1 up: 2 decimal places. Never an exponent; thousands take commas; trailing
zeros are dropped. A price counted in BTC or BSV is written in sats when that takes fewer characters. Sats are
rounded to the nearest sat ("108 sats", not "108.03"); below half a sat, where that would give 0, they follow the
rule above ("0.00665 sats").
"""
import math

SATS = {'BTC', 'BSV'}                      # tickers whose prices may be written in sats (100,000,000 a coin)
WHOLE_SATS = {'BTC', 'BSV'}                # tickers whose sats are rounded to the nearest sat


def rounded(x, whole=False):
    """x written out: to the nearest whole, or 3 significant figures below 1, or 2 decimal places from 1 up."""
    if x == 0:
        return '0'
    if whole:
        s = f'{round(x):,}'
    elif x >= 1:
        s = f'{x:,.2f}'
    else:
        s = f'{x:.{2 - math.floor(math.log10(x))}f}'
    return s.rstrip('0').rstrip('.') if '.' in s else s


def price(ticker, value):
    """A price counted in ticker, as (number, unit): unit is 'sats' or ''. value None is unknown: ('?', '')."""
    if value is None:
        return '?', ''
    coin = rounded(value)
    if ticker in SATS:
        sats = value * 1e8
        sats = rounded(sats, whole=ticker in WHOLE_SATS and sats >= 0.5)
        if len(sats + ' sats') < len(coin):
            return sats, 'sats'
    return coin, ''
