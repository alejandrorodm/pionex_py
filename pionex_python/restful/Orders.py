from pionex_python.internal.RestClient import RestClient

import time


class Orders(RestClient):
    """
    Authenticated trade endpoints (spot orders).

    Mirrors https://pionex-doc.gitbook.io/apidocs/restful/orders
    """

    VALID_SIDES = ('BUY', 'SELL')
    VALID_TYPES = ('LIMIT', 'MARKET')
    MAX_MASS_ORDERS = 20

    def __init__(self, key, secret):
        super().__init__(key, secret)

    # ---- validators ---------------------------------------------------------

    @classmethod
    def assert_valid_order_side_type(cls, side, type):
        assert side in cls.VALID_SIDES, f"unknown side: {side!r}"
        assert type in cls.VALID_TYPES, f"unknown type: {type!r}"

    @classmethod
    def assert_valid_mass_orders(cls, orders):
        assert orders, "orders must be a non-empty list"
        assert len(orders) <= cls.MAX_MASS_ORDERS, (
            f"mass order supports up to {cls.MAX_MASS_ORDERS} orders, got {len(orders)}"
        )
        for order in orders:
            assert order.get('side') in cls.VALID_SIDES, "unknown side"
            assert order.get('type') == 'LIMIT', "mass orders only support LIMIT"
            assert order.get('size'), "order needs to have a size"
            assert order.get('price'), "limit order needs to have a price"

    # ---- core endpoints -----------------------------------------------------

    def new_order(self, symbol: str = None, side: str = None, type: str = None,
                  clientOrderId: str = None, size: str = None, price: str = None,
                  amount: str = None, IOC: bool = None, order: dict = None):
        """
        POST /api/v1/trade/order — create a single spot order.

        You may either pass keyword arguments directly, or pass a dict via
        ``order=`` (matches the README quickstart example).

        Required:
            symbol, side ('BUY'/'SELL'), type ('LIMIT'/'MARKET').
        Conditional:
            - LIMIT: price + size
            - MARKET BUY: amount (quote currency total to spend)
            - MARKET SELL: size (base currency to sell)
        """
        if order is not None:
            symbol = order.get('symbol', symbol)
            side = order.get('side', side)
            type = order.get('type', type)
            clientOrderId = order.get('clientOrderId', clientOrderId)
            size = order.get('size', size)
            price = order.get('price', price)
            amount = order.get('amount', amount)
            IOC = order.get('IOC', IOC)

        self.assert_valid_order_side_type(side, type)
        if type == 'LIMIT':
            assert price and size, "LIMIT orders require price and size"
        elif type == 'MARKET':
            if side == 'BUY':
                assert amount, "MARKET BUY orders require amount (quote total)"
            else:
                assert size, "MARKET SELL orders require size (base size)"

        data = {
            "symbol": symbol,
            "side": side,
            "type": type,
            "clientOrderId": clientOrderId,
            "size": size,
            "price": price,
            "amount": amount,
            "IOC": IOC,
        }
        # strip None values so we don't sign extra fields
        data = {k: v for k, v in data.items() if v is not None}
        return self._send_request('POST', '/api/v1/trade/order', data=data)

    def new_multiple_order(self, symbol: str, orders: list = None):
        """
        POST /api/v1/trade/massOrder — up to 20 LIMIT orders for a symbol.
        """
        self.assert_valid_mass_orders(orders)
        data = {"symbol": symbol, "orders": orders}
        return self._send_request('POST', '/api/v1/trade/massOrder', data=data)

    def get_order(self, orderId: int):
        """GET /api/v1/trade/order — order details by orderId."""
        return self._send_request('GET', '/api/v1/trade/order', orderId=orderId)

    def get_order_by_client_order_id(self, clientOrderId):
        """
        GET /api/v1/trade/orderByClientOrderId — order details by clientOrderId.

        clientOrderId is a string (alphanumeric + hyphen, up to 64 chars).
        """
        return self._send_request(
            'GET', '/api/v1/trade/orderByClientOrderId',
            clientOrderId=clientOrderId,
        )

    def cancel_order(self, symbol: str, orderId: int):
        """DELETE /api/v1/trade/order — cancel one order."""
        data = {'symbol': symbol, 'orderId': orderId}
        return self._send_request('DELETE', '/api/v1/trade/order', data=data)

    def get_open_orders(self, symbol: str):
        """GET /api/v1/trade/openOrders — open orders for a symbol."""
        return self._send_request('GET', '/api/v1/trade/openOrders', symbol=symbol)

    def get_all_orders(self, symbol: str, startTime: int = None,
                       endTime: int = None, limit: int = None):
        """GET /api/v1/trade/allOrders — historical orders (default 50, max 200)."""
        return self._send_request(
            'GET', '/api/v1/trade/allOrders',
            symbol=symbol, startTime=startTime, endTime=endTime, limit=limit,
        )

    def get_fills(self, symbol: str, startTime: int = None, endTime: int = None):
        """GET /api/v1/trade/fills — recent fills for a symbol (latest 100)."""
        return self._send_request(
            'GET', '/api/v1/trade/fills',
            symbol=symbol, startTime=startTime, endTime=endTime,
        )

    def get_fills_by_order_id(self, orderId: int, fromId: int = None):
        """GET /api/v1/trade/fillsByOrderId — fills for one order."""
        return self._send_request(
            'GET', '/api/v1/trade/fillsByOrderId',
            orderId=orderId, fromId=fromId,
        )

    def cancel_all_orders(self, symbol: str):
        """DELETE /api/v1/trade/allOrders — cancel every open order on a symbol."""
        data = {'symbol': symbol}
        return self._send_request('DELETE', '/api/v1/trade/allOrders', data=data)

    # ---- convenience helpers -------------------------------------------------

    def cancel_orders(self, symbol: str, orderIds: list):
        """
        Cancel a specific list of orderIds. Pionex does not expose a batch
        cancel-by-id endpoint, so this just iterates. Failures per orderId are
        collected and returned rather than raising mid-loop.
        """
        results = []
        for oid in orderIds:
            try:
                results.append(self.cancel_order(symbol=symbol, orderId=oid))
            except Exception as exc:
                results.append({'orderId': oid, 'error': str(exc)})
        return results

    def market_buy(self, symbol: str, amount, clientOrderId: str = None,
                   IOC: bool = None):
        """Spot MARKET BUY using a quote-currency amount (e.g. 16 USDT)."""
        return self.new_order(
            symbol=symbol, side='BUY', type='MARKET',
            amount=str(amount), clientOrderId=clientOrderId, IOC=IOC,
        )

    def market_sell(self, symbol: str, size, clientOrderId: str = None,
                    IOC: bool = None):
        """Spot MARKET SELL using a base-currency size (e.g. 0.001 BTC)."""
        return self.new_order(
            symbol=symbol, side='SELL', type='MARKET',
            size=str(size), clientOrderId=clientOrderId, IOC=IOC,
        )

    def limit_buy(self, symbol: str, price, size, clientOrderId: str = None,
                  IOC: bool = None):
        """Spot LIMIT BUY."""
        return self.new_order(
            symbol=symbol, side='BUY', type='LIMIT',
            price=str(price), size=str(size),
            clientOrderId=clientOrderId, IOC=IOC,
        )

    def limit_sell(self, symbol: str, price, size, clientOrderId: str = None,
                   IOC: bool = None):
        """Spot LIMIT SELL."""
        return self.new_order(
            symbol=symbol, side='SELL', type='LIMIT',
            price=str(price), size=str(size),
            clientOrderId=clientOrderId, IOC=IOC,
        )

    def wait_for_order(self, orderId: int, timeout: float = 30.0,
                       poll_interval: float = 1.0):
        """
        Poll get_order until status == 'CLOSED' or timeout elapses.

        Returns the final order dict. Raises TimeoutError if the order is still
        OPEN when ``timeout`` is hit.
        """
        deadline = time.monotonic() + timeout
        while True:
            response = self.get_order(orderId=orderId)
            order = response['data']
            if order.get('status') == 'CLOSED':
                return order
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f'Order {orderId} still {order.get("status")} after {timeout}s'
                )
            time.sleep(poll_interval)
