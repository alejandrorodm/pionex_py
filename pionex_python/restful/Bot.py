"""
Bot API — spot grid, futures grid, smart copy and custom signal endpoints.

Mirrors https://www.pionex.com/docs/api-docs/bot-api/general-info
(OpenAPI: https://github.com/pionex-official/pionex-open-api/blob/main/openapi_bot.yaml)

All endpoints require an API key with the appropriate trade permission. The
spec uses two casing conventions in the same surface:

    - spot grid + futures grid endpoints accept ``buOrderId`` / ``buOrderData``
    - smart copy endpoints accept ``bu_order_id`` / ``bu_order_data``

This module preserves the casing each endpoint expects so the request signs
correctly. Don't try to "normalize" them.
"""

from pionex_python.internal.RestClient import RestClient


class Bot(RestClient):
    """
    Authenticated bot endpoints.

    Construct once with an API key + secret and call the methods you need:

        bot = Bot(api_key, api_secret)
        bot.list_orders(status='RUNNING')
        bot.create_spot_grid(base='BTC', quote='USDT', bu_order_data={...})
    """

    VALID_ADJUST_TYPES = ('invest_in', 'adjust_params', 'invest_in_trigger')
    VALID_GRID_TYPES = ('arithmetic', 'geometric')
    VALID_TRENDS = ('long', 'short', 'no_trend')
    VALID_STOP_TYPES = ('price', 'profit_amount', 'profit_ratio', 'price_limit')

    def __init__(self, key, secret):
        super().__init__(key, secret)

    # ====================================================================
    # Generic listing
    # ====================================================================

    def list_orders(self, status: str = None, base: str = None, quote: str = None,
                    pageToken: str = None, buOrderTypes=None):
        """
        GET /api/v1/bot/orders — list bot orders the API key owns.

        Args:
            status: Filter by status (e.g. ``RUNNING``, ``FINISHED``).
            base, quote: Optional symbol filters.
            pageToken: Cursor for the next page.
            buOrderTypes: List or comma-separated string of bot types
                (e.g. ``['SPOT_GRID', 'FUTURES_GRID']``).
        """
        if isinstance(buOrderTypes, list):
            buOrderTypes = ','.join(buOrderTypes)
        return self._send_request(
            'GET', '/api/v1/bot/orders',
            status=status, base=base, quote=quote,
            pageToken=pageToken, buOrderTypes=buOrderTypes,
        )

    # ====================================================================
    # Spot grid
    # ====================================================================

    def get_spot_grid_order(self, buOrderId: str):
        """GET /api/v1/bot/orders/spotGrid/order — single spot grid bot."""
        return self._send_request(
            'GET', '/api/v1/bot/orders/spotGrid/order',
            buOrderId=buOrderId,
        )

    def get_spot_grid_ai_strategy(self, base: str, quote: str):
        """
        GET /api/v1/bot/orders/spotGrid/aiStrategy — Pionex's AI-recommended
        grid params (top / bottom / row) for a symbol.
        """
        return self._send_request(
            'GET', '/api/v1/bot/orders/spotGrid/aiStrategy',
            base=base, quote=quote,
        )

    def check_spot_grid_params(self, base: str, quote: str, buOrderData: dict):
        """POST /api/v1/bot/orders/spotGrid/checkParams — validate before creating."""
        data = {'base': base, 'quote': quote, 'buOrderData': buOrderData}
        return self._send_request(
            'POST', '/api/v1/bot/orders/spotGrid/checkParams', data=data,
        )

    def create_spot_grid(self, base: str, quote: str, buOrderData: dict,
                         note: str = None):
        """
        POST /api/v1/bot/orders/spotGrid/create — start a spot grid bot.

        Required fields inside ``buOrderData``:

            top (str)              upper grid price
            bottom (str)           lower grid price
            row (int)              grid level count (2-200)
            gridType (str)         'arithmetic' or 'geometric'
            quoteTotalInvestment   investment in quote currency

        Optional: lossStop / lossStopType, profitStop / profitStopType,
        baseInvestment, etc. — see openapi_bot.yaml.

        Helpers: ``Bot.spot_grid_data(...)`` builds a valid dict.
        """
        if buOrderData.get('gridType') not in self.VALID_GRID_TYPES:
            raise ValueError(
                f"gridType must be one of {self.VALID_GRID_TYPES}"
            )
        data = {'base': base, 'quote': quote, 'buOrderData': buOrderData}
        if note is not None:
            data['note'] = note
        return self._send_request(
            'POST', '/api/v1/bot/orders/spotGrid/create', data=data,
        )

    def adjust_spot_grid_params(self, buOrderId: str, top: str = None,
                                bottom: str = None, row: int = None,
                                quoteInvest: str = None):
        """POST /api/v1/bot/orders/spotGrid/adjustParams — modify a running spot grid."""
        data = {'buOrderId': buOrderId, 'top': top, 'bottom': bottom,
                'row': row, 'quoteInvest': quoteInvest}
        data = {k: v for k, v in data.items() if v is not None}
        return self._send_request(
            'POST', '/api/v1/bot/orders/spotGrid/adjustParams', data=data,
        )

    def invest_in_spot_grid(self, buOrderId: str, quoteInvest: str):
        """POST /api/v1/bot/orders/spotGrid/investIn — add capital to a running grid."""
        data = {'buOrderId': buOrderId, 'quoteInvest': str(quoteInvest)}
        return self._send_request(
            'POST', '/api/v1/bot/orders/spotGrid/investIn', data=data,
        )

    def cancel_spot_grid(self, buOrderId: str, closeSellModel: str = None,
                         slippage: str = None):
        """POST /api/v1/bot/orders/spotGrid/cancel — close a spot grid bot."""
        data = {'buOrderId': buOrderId, 'closeSellModel': closeSellModel,
                'slippage': slippage}
        data = {k: v for k, v in data.items() if v is not None}
        return self._send_request(
            'POST', '/api/v1/bot/orders/spotGrid/cancel', data=data,
        )

    def extract_spot_grid_profit(self, buOrderId: str, amount):
        """POST /api/v1/bot/orders/spotGrid/profit — withdraw profit without closing."""
        data = {'buOrderId': buOrderId, 'amount': str(amount)}
        return self._send_request(
            'POST', '/api/v1/bot/orders/spotGrid/profit', data=data,
        )

    @staticmethod
    def spot_grid_data(top, bottom, row: int, quoteTotalInvestment,
                       gridType: str = 'arithmetic',
                       lossStop=None, lossStopType=None, lossStopDelay=None,
                       profitStop=None, profitStopType=None, **extra) -> dict:
        """
        Convenience: build a valid ``buOrderData`` dict for ``create_spot_grid``.

        Mandatory args mirror the API. Extra keyword args are passed through
        verbatim so future fields keep working without a code change.
        """
        if gridType not in Bot.VALID_GRID_TYPES:
            raise ValueError(f"gridType must be one of {Bot.VALID_GRID_TYPES}")
        if not (2 <= int(row) <= 200):
            raise ValueError("row must be between 2 and 200")
        body = {
            'top': str(top),
            'bottom': str(bottom),
            'row': int(row),
            'gridType': gridType,
            'quoteTotalInvestment': str(quoteTotalInvestment),
        }
        if lossStop is not None:
            body['lossStop'] = str(lossStop)
        if lossStopType is not None:
            body['lossStopType'] = lossStopType
        if lossStopDelay is not None:
            body['lossStopDelay'] = int(lossStopDelay)
        if profitStop is not None:
            body['profitStop'] = str(profitStop)
        if profitStopType is not None:
            body['profitStopType'] = profitStopType
        body.update(extra)
        return body

    # ====================================================================
    # Futures grid
    # ====================================================================

    def get_futures_grid_order(self, buOrderId: str, lang: str = None):
        """GET /api/v1/bot/orders/futuresGrid/order."""
        return self._send_request(
            'GET', '/api/v1/bot/orders/futuresGrid/order',
            buOrderId=buOrderId, lang=lang,
        )

    def check_futures_grid_params(self, base: str, quote: str, buOrderData: dict):
        """
        POST /api/v1/bot/orders/futuresGrid/checkParams.

        ``base`` must end with ``.PERP`` for perpetual contracts.
        """
        data = {'base': base, 'quote': quote, 'buOrderData': buOrderData}
        return self._send_request(
            'POST', '/api/v1/bot/orders/futuresGrid/checkParams', data=data,
        )

    def create_futures_grid(self, base: str, quote: str, buOrderData: dict,
                            copyFrom: str = None, copyType: str = None,
                            copyBotOrderId: str = None):
        """
        POST /api/v1/bot/orders/futuresGrid/create — start a futures grid bot.

        Required fields inside ``buOrderData``:
            top, bottom (str)      grid bounds
            row (int)              grid level count
            grid_type (str)        'arithmetic' or 'geometric'
            trend (str)            'long', 'short' or 'no_trend'
            leverage (int)         contract leverage
            quoteInvestment (str)  investment in quote currency
        """
        data = {'base': base, 'quote': quote, 'buOrderData': buOrderData}
        if copyFrom is not None:
            data['copyFrom'] = copyFrom
        if copyType is not None:
            data['copyType'] = copyType
        if copyBotOrderId is not None:
            data['copyBotOrderId'] = copyBotOrderId
        return self._send_request(
            'POST', '/api/v1/bot/orders/futuresGrid/create', data=data,
        )

    def adjust_futures_grid(self, buOrderId: str, type: str, openPrice,
                            extraMargin: bool, quoteInvestment=None,
                            bottom: str = None, top: str = None,
                            row=None, extraMarginAmount=None,
                            isRecommend: bool = None,
                            isReinvest: bool = None,
                            investCoin: str = None,
                            investmentFrom: str = None,
                            condition: str = None,
                            conditionDirection: str = None,
                            slippage: str = None,
                            adjustParamsSence: str = None,
                            keepInvestment: bool = None,
                            check: bool = False):
        """POST /api/v1/bot/orders/futuresGrid/adjustParams.

        `keepInvestment=True` changes only range/rows; without it Pionex
        recalculates the investment base. `check=True` calls
        adjustParamsCheck (same body, dry run, changes nothing).
        """
        if type not in self.VALID_ADJUST_TYPES:
            raise ValueError(f"type must be one of {self.VALID_ADJUST_TYPES}")
        data = {
            'buOrderId': buOrderId,
            'type': type,
            'openPrice': openPrice,
            'extraMargin': bool(extraMargin),
            'quoteInvestment': quoteInvestment,
            'bottom': bottom,
            'top': top,
            'row': row,
            'extraMarginAmount': extraMarginAmount,
            'isRecommend': isRecommend,
            'isReinvest': isReinvest,
            'investCoin': investCoin,
            'investmentFrom': investmentFrom,
            'condition': condition,
            'conditionDirection': conditionDirection,
            'slippage': slippage,
            'adjustParamsSence': adjustParamsSence,
            'keepInvestment': keepInvestment,
        }
        data = {k: v for k, v in data.items() if v is not None}
        path = '/api/v1/bot/orders/futuresGrid/adjustParams'
        return self._send_request('POST', path + ('Check' if check else ''), data=data)

    def reduce_futures_grid(self, buOrderId: str, openPrice, reduceNum,
                            slippage: str = None, condition: str = None,
                            conditionDirection: str = None,
                            check: bool = False):
        """POST /api/v1/bot/orders/futuresGrid/reduce — partial close.

        `check=True` calls reduceCheck (dry run, changes nothing).
        """
        data = {
            'buOrderId': buOrderId,
            'openPrice': str(openPrice),
            'reduceNum': reduceNum,
            'slippage': slippage,
            'condition': condition,
            'conditionDirection': conditionDirection,
        }
        data = {k: v for k, v in data.items() if v is not None}
        path = '/api/v1/bot/orders/futuresGrid/reduce'
        return self._send_request('POST', path + ('Check' if check else ''), data=data)

    def update_futures_grid_trigger(self, buOrderId: str, items: list):
        """POST /api/v1/bot/orders/futuresGrid/updateTriggerProfitLoss.

        Sets, changes or clears (value '') take-profit / stop-loss of a running
        bot. This endpoint uses snake_case, unlike the rest of futuresGrid.
        Items: {type: stop_loss|stop_profit, stop_type: price|..., value: str}.
        """
        data = {'bu_order_id': buOrderId, 'list': items}
        return self._send_request(
            'POST', '/api/v1/bot/orders/futuresGrid/updateTriggerProfitLoss', data=data,
        )

    def cancel_futures_grid(self, buOrderId: str = None, closeNote: str = None,
                            closeSellModel: str = None,
                            immediate: bool = None,
                            closeSlippage: str = None):
        """POST /api/v1/bot/orders/futuresGrid/cancel — close a futures grid bot."""
        data = {
            'buOrderId': buOrderId,
            'closeNote': closeNote,
            'closeSellModel': closeSellModel,
            'immediate': immediate,
            'closeSlippage': closeSlippage,
        }
        data = {k: v for k, v in data.items() if v is not None}
        return self._send_request(
            'POST', '/api/v1/bot/orders/futuresGrid/cancel', data=data,
        )

    @staticmethod
    def futures_grid_data(top, bottom, row: int, quoteInvestment,
                          leverage: int, trend: str = 'no_trend',
                          grid_type: str = 'arithmetic', **extra) -> dict:
        """Convenience constructor for ``create_futures_grid``'s buOrderData."""
        if grid_type not in Bot.VALID_GRID_TYPES:
            raise ValueError(f"grid_type must be one of {Bot.VALID_GRID_TYPES}")
        if trend not in Bot.VALID_TRENDS:
            raise ValueError(f"trend must be one of {Bot.VALID_TRENDS}")
        body = {
            'top': str(top),
            'bottom': str(bottom),
            'row': int(row),
            'grid_type': grid_type,
            'trend': trend,
            'leverage': int(leverage),
            'quoteInvestment': str(quoteInvestment),
        }
        body.update(extra)
        return body

    # ====================================================================
    # Smart copy (note: snake_case body fields)
    # ====================================================================

    def get_smart_copy_order(self, buOrderId: str, lang: str = None):
        """GET /api/v1/bot/orders/smartCopy/order."""
        return self._send_request(
            'GET', '/api/v1/bot/orders/smartCopy/order',
            buOrderId=buOrderId, lang=lang,
        )

    def check_smart_copy_params(self, base: str, quote: str, leverage: int,
                                quote_investment, signal_type: str = None,
                                signal_param: str = None):
        """POST /api/v1/bot/orders/smartCopy/checkParams."""
        data = {
            'base': base,
            'quote': quote,
            'leverage': int(leverage),
            'quote_investment': str(quote_investment),
        }
        if signal_type is not None:
            data['signal_type'] = signal_type
        if signal_param is not None:
            data['signal_param'] = signal_param
        return self._send_request(
            'POST', '/api/v1/bot/orders/smartCopy/checkParams', data=data,
        )

    def create_smart_copy(self, base: str, quote: str, bu_order_data: dict,
                          key_id: str = None, note: str = None,
                          copy_from: str = None, copy_type: str = None):
        """POST /api/v1/bot/orders/smartCopy/create."""
        data = {'base': base, 'quote': quote, 'bu_order_data': bu_order_data}
        for k, v in (('key_id', key_id), ('note', note),
                     ('copy_from', copy_from), ('copy_type', copy_type)):
            if v is not None:
                data[k] = v
        return self._send_request(
            'POST', '/api/v1/bot/orders/smartCopy/create', data=data,
        )

    def cancel_smart_copy(self, bu_order_id: str, close_note: str = None,
                          convert_into_earn_coin: bool = None):
        """POST /api/v1/bot/orders/smartCopy/cancel."""
        data = {'bu_order_id': bu_order_id}
        if close_note is not None:
            data['close_note'] = close_note
        if convert_into_earn_coin is not None:
            data['convert_into_earn_coin'] = bool(convert_into_earn_coin)
        return self._send_request(
            'POST', '/api/v1/bot/orders/smartCopy/cancel', data=data,
        )

    # ====================================================================
    # Custom trading signal
    # ====================================================================

    def push_signal(self, signalType: str, signalParam: str,
                    base: str, quote: str, time: str, price,
                    data: dict):
        """
        POST /api/v1/bot/signal/listener — push a custom signal to a smart-copy
        bot listening on ``signalType``.

        Args:
            signalType: ASCII identifier (max 1000 chars) — must match the
                signal_type the smart-copy bot was created with.
            signalParam: ASCII string (max 5000 chars) of free-form params.
            base, quote: Symbol of the action.
            time: RFC3339 timestamp (e.g. ``'2026-04-28T12:00:00Z'``).
            price: Price at signal time.
            data: dict with at least ``action`` ('buy'/'sell'),
                ``position_size`` and ``contracts``.
        """
        if data.get('action') not in ('buy', 'sell'):
            raise ValueError("data['action'] must be 'buy' or 'sell'")
        body = {
            'signalType': signalType,
            'signalParam': signalParam,
            'base': base,
            'quote': quote,
            'time': time,
            'price': str(price),
            'data': data,
        }
        return self._send_request('POST', '/api/v1/bot/signal/listener', data=body)
