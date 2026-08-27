from pionex_python.internal.RestClient import RestClient
from pionex_python.internal.PionexExceptions import (
    assert_valid_market_type,
    assert_valid_kline_interval,
)

# rename built-in so we can have a `type` argument in public methods
type_func = type


class Common(RestClient):
    """
    Public, unauthenticated endpoints.

    Mirrors https://pionex-doc.gitbook.io/apidocs/restful/common
    """

    def __init__(self):
        super().__init__()

    def market_data(self, symbols=None, market_type: str = None):
        """
        Fetch trading symbol metadata (precision, min size, etc.).

        GET /api/v1/common/symbols

        Parameters:
            symbols (str | list[str], optional): Single symbol or list of symbols.
            market_type (str, optional): 'SPOT' or 'PERP'. Defaults to SPOT
                server-side when no symbol is given.

        Returns:
            dict: Raw API response.
        """
        assert_valid_market_type(market_type)
        if type_func(symbols) == list:
            symbols = ','.join(symbols)
        return self._send_request(
            'GET', '/api/v1/common/symbols',
            symbols=symbols, type=market_type,
        )

    def list_symbols(self, market_type: str = 'SPOT', only_enabled: bool = True):
        """
        Convenience helper. Returns just the list of symbol names
        (e.g. ['BTC_USDT', 'ETH_USDT', ...]).
        """
        data = self.market_data(market_type=market_type)['data']['symbols']
        if only_enabled:
            data = [s for s in data if s.get('enable', True)]
        return [s['symbol'] for s in data]

    def get_symbol_info(self, symbol: str, market_type: str = 'SPOT'):
        """
        Convenience helper. Returns the metadata dict for a single symbol or
        None if it doesn't exist.
        """
        result = self.market_data(symbols=[symbol], market_type=market_type)
        for s in result['data']['symbols']:
            if s['symbol'] == symbol:
                return s
        return None

    def klines(self, symbol: str, interval: str, endTime: int = None, limit: int = None):
        """
        Backwards-compatible alias for Markets.get_klines.

        GET /api/v1/market/klines
        """
        assert_valid_kline_interval(interval)
        return self._send_request(
            'GET', '/api/v1/market/klines',
            symbol=symbol, interval=interval, endTime=endTime, limit=limit,
        )
