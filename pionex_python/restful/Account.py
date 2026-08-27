from pionex_python.internal.RestClient import RestClient


class Account(RestClient):
    """
    Authenticated account endpoints.

    Mirrors https://pionex-doc.gitbook.io/apidocs/restful/account
    """

    def __init__(self, key, secret):
        super().__init__(key, secret)

    def get_balances_raw(self):
        """
        GET /api/v1/account/balances — raw API response.
        """
        return self._send_request('GET', '/api/v1/account/balances')

    def get_balance(self, coin: str = None):
        """
        Backwards-compatible balance helper.

        - With no argument: returns the full raw response.
        - With a coin: returns the *free* balance for that coin as a string,
          or 0 if the coin is not held.
        """
        if coin is None:
            return self.get_balances_raw()
        balances = self.get_balances_raw()['data']['balances']
        return next(
            (b['free'] for b in balances if b['coin'] == coin),
            0,
        )

    def get_balance_dict(self, include_zero: bool = False) -> dict:
        """
        Convenience helper: {coin: {'free': float, 'frozen': float, 'total': float}}.
        """
        balances = self.get_balances_raw()['data']['balances']
        out = {}
        for b in balances:
            free = float(b.get('free', 0) or 0)
            frozen = float(b.get('frozen', 0) or 0)
            total = free + frozen
            if not include_zero and total == 0:
                continue
            out[b['coin']] = {'free': free, 'frozen': frozen, 'total': total}
        return out

    def get_free_balance(self, coin: str) -> float:
        """Free (available) balance of a coin as a float (0 if not held)."""
        balance = self.get_balance(coin)
        return float(balance) if balance else 0.0

    def get_total_balance(self, coin: str) -> float:
        """Total (free + frozen) balance of a coin as a float."""
        b = self.get_balance_dict(include_zero=True).get(coin)
        return b['total'] if b else 0.0

    def get_held_coins(self) -> list:
        """List of coin symbols currently held with non-zero total balance."""
        return list(self.get_balance_dict(include_zero=False).keys())
