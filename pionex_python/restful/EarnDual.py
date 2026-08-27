"""
Earn API — Dual Investment.

Mirrors https://www.pionex.com/docs/api-docs/earn-api/general-info
(OpenAPI: https://github.com/pionex-official/pionex-open-api/blob/main/openapi_earn_dual.yaml)

The product list, prices, index and delivery prices are public. Balances,
invest/revoke/collect and history require API key + secret. The same client
class can be used for both — pass key/secret only when you need the
authenticated routes.

Quote-currency convention used by Pionex:
    - For BTC/ETH pairs use ``quote='USDXO'`` (USDC + USDT bundled).
    - For everything else use ``quote='USDT'``.
"""

from pionex_python.internal.RestClient import RestClient


class EarnDual(RestClient):
    """
    Dual Investment endpoints. Public methods do not need credentials.

        public = EarnDual()
        public.list_open_products(base='BTC', quote='USDXO', type='DUAL_BASE')

        private = EarnDual(api_key, api_secret)
        private.get_balances()
    """

    VALID_TYPES = ('DUAL_BASE', 'DUAL_CURRENCY')

    def __init__(self, key: str = '', secret: str = ''):
        super().__init__(key, secret)

    # ---- public --------------------------------------------------------------

    def list_symbols(self, base: str = None):
        """GET /api/v1/earn/dual/symbols — supported pairs (filter by base optional)."""
        return self._send_request(
            'GET', '/api/v1/earn/dual/symbols',
            base=base,
        )

    def list_open_products(self, base: str, quote: str, type: str,
                           currency: str = None):
        """
        GET /api/v1/earn/dual/openProducts — products currently available.

        Args:
            type: 'DUAL_BASE' (invest base, e.g. BTC) or 'DUAL_CURRENCY'
                  (invest quote, e.g. USDT).
        """
        if type not in self.VALID_TYPES:
            raise ValueError(f"type must be one of {self.VALID_TYPES}")
        return self._send_request(
            'GET', '/api/v1/earn/dual/openProducts',
            base=base, quote=quote, type=type, currency=currency,
        )

    def get_prices(self, base: str, quote: str, productIds):
        """
        GET /api/v1/earn/dual/prices — current product prices (yields).

        ``productIds`` may be a list or comma-separated string.
        """
        if isinstance(productIds, list):
            productIds = ','.join(productIds)
        return self._send_request(
            'GET', '/api/v1/earn/dual/prices',
            base=base, quote=quote, productIds=productIds,
        )

    def get_index(self, base: str, quote: str):
        """GET /api/v1/earn/dual/index — underlying index price."""
        return self._send_request(
            'GET', '/api/v1/earn/dual/index',
            base=base, quote=quote,
        )

    def get_delivery_prices(self, base: str, quote: str = None,
                            startTime: int = None, endTime: int = None):
        """GET /api/v1/earn/dual/deliveryPrices — historical delivery prices."""
        return self._send_request(
            'GET', '/api/v1/earn/dual/deliveryPrices',
            base=base, quote=quote,
            startTime=startTime, endTime=endTime,
        )

    # ---- authenticated -------------------------------------------------------

    def get_balances(self, merge: bool = None):
        """GET /api/v1/earn/dual/balances — user dual-investment balances."""
        self._require_auth()
        return self._send_request(
            'GET', '/api/v1/earn/dual/balances',
            merge=merge,
        )

    def invest(self, base: str, productId: str = None,
               baseAmount=None, currencyAmount=None,
               profit: str = None, clientDualId: str = None):
        """
        POST /api/v1/earn/dual/invest — create a dual-investment order.

        Provide exactly one of ``baseAmount`` or ``currencyAmount``.
        ``profit`` (the expected yield) must match the current price from
        ``get_prices`` to avoid INVALID_PROFIT errors.
        """
        self._require_auth()
        if (baseAmount is None) == (currencyAmount is None):
            raise ValueError(
                "exactly one of baseAmount or currencyAmount must be provided"
            )
        data = {
            'base': base,
            'productId': productId,
            'baseAmount': str(baseAmount) if baseAmount is not None else None,
            'currencyAmount': (str(currencyAmount)
                               if currencyAmount is not None else None),
            'profit': profit,
            'clientDualId': clientDualId,
        }
        data = {k: v for k, v in data.items() if v is not None}
        return self._send_request('POST', '/api/v1/earn/dual/invest', data=data)

    def revoke_invest(self, base: str, productId: str, clientDualId: str):
        """DELETE /api/v1/earn/dual/invest — revoke an unsettled investment."""
        self._require_auth()
        data = {
            'base': base,
            'productId': productId,
            'clientDualId': clientDualId,
        }
        return self._send_request('DELETE', '/api/v1/earn/dual/invest', data=data)

    def batch_query_invests(self, base: str = None, clientDualIds=None):
        """POST /api/v1/earn/dual/invests — batch-query orders by clientDualId."""
        self._require_auth()
        if isinstance(clientDualIds, str):
            clientDualIds = [clientDualIds]
        data = {}
        if base is not None:
            data['base'] = base
        if clientDualIds is not None:
            data['clientDualIds'] = list(clientDualIds)
        return self._send_request('POST', '/api/v1/earn/dual/invests', data=data)

    def get_records(self, base: str, endTime: int,
                    quote: str = None, currency: str = None,
                    filter: str = None, startTime: int = None,
                    limit: int = None):
        """GET /api/v1/earn/dual/records — investment history."""
        self._require_auth()
        return self._send_request(
            'GET', '/api/v1/earn/dual/records',
            base=base, endTime=endTime,
            quote=quote, currency=currency, filter=filter,
            startTime=startTime, limit=limit,
        )

    def collect(self, base: str, productId: str, clientDualId: str):
        """POST /api/v1/earn/dual/collect — claim settled earnings."""
        self._require_auth()
        data = {
            'base': base,
            'productId': productId,
            'clientDualId': clientDualId,
        }
        return self._send_request('POST', '/api/v1/earn/dual/collect', data=data)

    # ---- internal ------------------------------------------------------------

    def _require_auth(self):
        if not self.key or not self.secret:
            raise PermissionError(
                'EarnDual: this endpoint requires an API key and secret'
            )
