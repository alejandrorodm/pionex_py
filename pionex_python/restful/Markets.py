from pionex_python.internal.RestClient import RestClient
from pionex_python.internal.PionexExceptions import (
    assert_valid_market_type,
    assert_valid_kline_interval,
)


class Markets(RestClient):
    """
    Public market-data endpoints.

    Mirrors https://pionex-doc.gitbook.io/apidocs/restful/markets
    """

    def __init__(self):
        super().__init__()

    def get_trades(self, symbol: str, limit: int = None):
        """
        GET /api/v1/market/trades — recent trades for a symbol (default 100, 10-500).
        """
        return self._send_request(
            'GET', '/api/v1/market/trades',
            symbol=symbol, limit=limit,
        )

    def get_depth(self, symbol: str, limit: int = None):
        """
        GET /api/v1/market/depth — order book (default 20, range 1-1000).
        """
        return self._send_request(
            'GET', '/api/v1/market/depth',
            symbol=symbol, limit=limit,
        )

    def get_24hr_ticker(self, symbol: str = None, type: str = None):
        """
        GET /api/v1/market/tickers — 24h rolling stats (open/close/high/low/volume).
        """
        assert_valid_market_type(type)
        return self._send_request(
            'GET', '/api/v1/market/tickers',
            symbol=symbol, type=type,
        )

    def get_book_ticker(self, symbol: str = None, type: str = None):
        """
        GET /api/v1/market/bookTickers — best bid/ask per symbol.
        """
        assert_valid_market_type(type)
        return self._send_request(
            'GET', '/api/v1/market/bookTickers',
            symbol=symbol, type=type,
        )

    def get_klines(self, symbol: str, interval: str, endTime: int = None, limit: int = None):
        """
        GET /api/v1/market/klines — candlesticks.

        interval one of: 1M, 5M, 15M, 30M, 60M, 4H, 8H, 12H, 1D.
        limit defaults to 100, range 1-500.
        """
        assert_valid_kline_interval(interval)
        return self._send_request(
            'GET', '/api/v1/market/klines',
            symbol=symbol, interval=interval, endTime=endTime, limit=limit,
        )

    # ---- convenience helpers -------------------------------------------------

    def get_price(self, symbol: str, market_type: str = 'SPOT') -> float:
        """
        Best mid-price for a symbol, computed as (bid + ask) / 2.

        Falls back to last traded price from the 24h ticker if the book ticker
        does not include both sides (e.g. very illiquid pair).
        """
        book = self.get_book_ticker(symbol=symbol, type=market_type)['data']['tickers']
        if book:
            t = book[0]
            try:
                bid = float(t['bidPrice'])
                ask = float(t['askPrice'])
                if bid > 0 and ask > 0:
                    return (bid + ask) / 2.0
            except (KeyError, TypeError, ValueError):
                pass

        tick = self.get_24hr_ticker(symbol=symbol, type=market_type)['data']['tickers']
        if tick:
            return float(tick[0]['close'])
        raise ValueError(f'No price available for {symbol}')

    def get_klines_history(self, symbol: str, interval: str, total: int,
                           endTime: int = None):
        """
        Pull more than 500 candles by paging backwards.

        Returns a flat list of klines ordered oldest-first.
        """
        assert_valid_kline_interval(interval)
        all_klines = []
        cursor = endTime
        remaining = total
        while remaining > 0:
            chunk = min(500, remaining)
            response = self.get_klines(
                symbol=symbol, interval=interval, endTime=cursor, limit=chunk,
            )
            klines = response['data']['klines']
            if not klines:
                break
            all_klines = klines + all_klines
            remaining -= len(klines)
            # API returns newest-first; oldest one tells us where to continue
            oldest = min(int(k['time']) for k in klines)
            if cursor is not None and oldest >= cursor:
                break
            cursor = oldest - 1
            if len(klines) < chunk:
                break
        all_klines.sort(key=lambda k: int(k['time']))
        return all_klines
