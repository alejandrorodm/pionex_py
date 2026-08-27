"""
High-level trading helpers built on top of Account + Markets + Orders.

This module provides convenience methods for portfolio analysis and
rebalancing — the kind of operation a daily portfolio rebalancer needs:

    - look up the current price of a symbol
    - value the entire portfolio in a quote currency (default USDT)
    - compute current weight allocations
    - compute the diff between current and target weights
    - execute that diff as a series of MARKET orders (with dry_run support)

All sizing is rounded down to the symbol's ``basePrecision`` and
``amountPrecision`` so the API doesn't reject the order. Trades that fall
below ``minNotional`` / ``minTradeSize`` are skipped.
"""

from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP

from pionex_python.restful.Account import Account
from pionex_python.restful.Common import Common
from pionex_python.restful.Markets import Markets
from pionex_python.restful.Orders import Orders


class Trade:
    """
    Façade combining Account, Common, Markets and Orders for portfolio-level
    operations. Construct once and reuse — each call hits the network.

    Example:
        client = Trade(api_key, api_secret, quote='USDT')
        weights = client.get_portfolio_weights()
        plan = client.compute_rebalance_orders({'BTC': 0.5, 'ETH': 0.3, 'USDT': 0.2})
        client.execute_rebalance(plan, dry_run=True)
    """

    def __init__(self, key: str, secret: str, quote: str = 'USDT',
                 market_type: str = 'SPOT'):
        self.quote = quote
        self.market_type = market_type
        self.account = Account(key, secret)
        self.orders = Orders(key, secret)
        self.markets = Markets()
        self.common = Common()
        self._symbol_info_cache = {}

    # ---- discovery -----------------------------------------------------------

    def symbol_info(self, symbol: str) -> dict:
        """Cached symbol metadata (precision, min sizes)."""
        if symbol not in self._symbol_info_cache:
            info = self.common.get_symbol_info(symbol, market_type=self.market_type)
            if info is None:
                raise ValueError(f'Symbol not found: {symbol}')
            self._symbol_info_cache[symbol] = info
        return self._symbol_info_cache[symbol]

    def symbol_for(self, coin: str) -> str:
        """e.g. 'BTC' -> 'BTC_USDT' for a quote='USDT' client."""
        if coin == self.quote:
            return None
        return f'{coin}_{self.quote}'

    def get_price(self, coin_or_symbol: str) -> float:
        """
        Mid-price for a coin (paired against ``self.quote``) or for a full
        ``BASE_QUOTE`` symbol. Returns 1.0 if asked for the quote itself.
        """
        if coin_or_symbol == self.quote:
            return 1.0
        symbol = (coin_or_symbol if '_' in coin_or_symbol
                  else self.symbol_for(coin_or_symbol))
        return self.markets.get_price(symbol, market_type=self.market_type)

    # ---- portfolio analysis --------------------------------------------------

    def get_portfolio(self, include_zero: bool = False) -> dict:
        """
        Full per-coin portfolio view valued in ``self.quote``.

        Returns:
            dict[coin] -> {
                'free': float, 'frozen': float, 'total': float,
                'price': float,            # in quote currency
                'value': float,            # total * price
            }
        """
        balances = self.account.get_balance_dict(include_zero=include_zero)
        out = {}
        for coin, bal in balances.items():
            try:
                price = self.get_price(coin)
            except Exception:
                # No tradeable pair against `self.quote` — value as 0 rather
                # than aborting the whole portfolio fetch.
                price = 0.0
            out[coin] = {
                **bal,
                'price': price,
                'value': bal['total'] * price,
            }
        return out

    def get_portfolio_value(self) -> float:
        """Total portfolio value in ``self.quote``."""
        return sum(c['value'] for c in self.get_portfolio().values())

    def get_portfolio_weights(self) -> dict:
        """Current allocation as {coin: fraction_of_total}. Sums to 1.0."""
        portfolio = self.get_portfolio()
        total = sum(c['value'] for c in portfolio.values())
        if total <= 0:
            return {}
        return {coin: c['value'] / total for coin, c in portfolio.items()}

    def get_portfolio_stats(self) -> dict:
        """
        Human-friendly summary of the portfolio.

        Returns: {
            'quote': str,
            'total_value': float,
            'positions': [
                {'coin', 'total', 'price', 'value', 'weight'} ...sorted by value desc
            ],
        }
        """
        portfolio = self.get_portfolio()
        total = sum(c['value'] for c in portfolio.values())
        positions = [
            {
                'coin': coin,
                'total': c['total'],
                'free': c['free'],
                'frozen': c['frozen'],
                'price': c['price'],
                'value': c['value'],
                'weight': (c['value'] / total) if total > 0 else 0.0,
            }
            for coin, c in portfolio.items()
        ]
        positions.sort(key=lambda p: p['value'], reverse=True)
        return {'quote': self.quote, 'total_value': total, 'positions': positions}

    # ---- rebalancing ---------------------------------------------------------

    def compute_rebalance_orders(self, target_weights: dict,
                                 threshold: float = 0.01) -> list:
        """
        Compare current weights to target weights and emit a list of orders to
        bring the portfolio into alignment.

        Args:
            target_weights: {coin: fraction}. Must sum (approximately) to 1.0.
                The quote currency is included naturally; cash positions need
                to be expressed too if you don't want to be fully invested.
            threshold: Minimum absolute weight difference (e.g. 0.01 = 1%)
                before an order is generated. Below this the asset is left
                alone — keeps churn down.

        Returns:
            list of dicts, each: {
                'coin', 'symbol', 'side', 'type', 'amount' (BUY) or 'size' (SELL),
                'delta_value', 'reason'
            }
        """
        weight_sum = sum(target_weights.values())
        if not (0.99 <= weight_sum <= 1.01):
            raise ValueError(
                f'target_weights must sum to ~1.0, got {weight_sum:.4f}'
            )

        portfolio = self.get_portfolio(include_zero=True)
        # Make sure every target coin shows up even if not currently held
        for coin in target_weights:
            if coin not in portfolio:
                price = self.get_price(coin) if coin != self.quote else 1.0
                portfolio[coin] = {
                    'free': 0.0, 'frozen': 0.0, 'total': 0.0,
                    'price': price, 'value': 0.0,
                }

        total_value = sum(c['value'] for c in portfolio.values())
        if total_value <= 0:
            raise ValueError('Empty portfolio — nothing to rebalance')

        plan = []
        # First pass: SELL overweight coins so we have quote cash to spend.
        # Second pass: BUY underweight coins.
        deltas = []
        for coin, info in portfolio.items():
            target = target_weights.get(coin, 0.0)
            current_weight = info['value'] / total_value
            delta_weight = target - current_weight
            if abs(delta_weight) < threshold:
                continue
            delta_value = delta_weight * total_value
            deltas.append((coin, delta_value, info))

        # Process sells first (negative delta = overweight).
        deltas.sort(key=lambda x: x[1])  # most-negative first

        for coin, delta_value, info in deltas:
            if coin == self.quote:
                # Quote-currency drift is absorbed by the other coins' trades.
                continue
            symbol = self.symbol_for(coin)
            if delta_value < 0:
                # Sell: reduce position by |delta_value| / price worth of base.
                size = abs(delta_value) / info['price'] if info['price'] > 0 else 0
                order = {
                    'coin': coin,
                    'symbol': symbol,
                    'side': 'SELL',
                    'type': 'MARKET',
                    'size': size,
                    'delta_value': delta_value,
                    'reason': f'overweight by {-delta_value:.2f} {self.quote}',
                }
            else:
                # Buy: spend `delta_value` quote on this coin.
                order = {
                    'coin': coin,
                    'symbol': symbol,
                    'side': 'BUY',
                    'type': 'MARKET',
                    'amount': delta_value,
                    'delta_value': delta_value,
                    'reason': f'underweight by {delta_value:.2f} {self.quote}',
                }
            plan.append(order)

        return plan

    def execute_rebalance(self, plan_or_target,
                          threshold: float = 0.01,
                          dry_run: bool = True) -> list:
        """
        Execute a rebalance plan.

        Args:
            plan_or_target: Either a precomputed plan (list returned by
                ``compute_rebalance_orders``) or a target_weights dict — in the
                latter case ``compute_rebalance_orders`` is called for you.
            threshold: only used when ``plan_or_target`` is a target dict.
            dry_run: If True, returns the rounded plan without sending any
                orders. Always start with True.

        Returns:
            list of dicts mirroring the plan, with 'response' (live response)
            or 'skipped' (if below min size) attached.
        """
        if isinstance(plan_or_target, dict):
            plan = self.compute_rebalance_orders(plan_or_target, threshold=threshold)
        else:
            plan = list(plan_or_target)

        results = []
        for order in plan:
            symbol = order['symbol']
            info = self.symbol_info(symbol)
            entry = dict(order)

            if order['side'] == 'SELL':
                size = self._round_down(order['size'], info.get('basePrecision'))
                min_size = float(info.get('minTradeSize') or info.get('minAmount') or 0)
                if size <= 0 or size < min_size:
                    entry['skipped'] = f'size {size} below min {min_size}'
                    results.append(entry)
                    continue
                entry['size'] = size
                if dry_run:
                    entry['response'] = {'dry_run': True}
                else:
                    entry['response'] = self.orders.market_sell(symbol, size)
            else:  # BUY
                amount = self._round_down(order['amount'], info.get('quotePrecision'))
                min_notional = float(info.get('minNotional') or 0)
                if amount <= 0 or amount < min_notional:
                    entry['skipped'] = f'amount {amount} below min {min_notional}'
                    results.append(entry)
                    continue
                entry['amount'] = amount
                if dry_run:
                    entry['response'] = {'dry_run': True}
                else:
                    entry['response'] = self.orders.market_buy(symbol, amount)
            results.append(entry)

        return results

    # ---- internal helpers ----------------------------------------------------

    @staticmethod
    def _round_down(value, precision):
        """
        Round ``value`` down to ``precision`` decimal places. Returns a float.
        Pionex symbol metadata expresses precision as an integer count.
        """
        if value is None:
            return 0.0
        if precision is None:
            return float(value)
        try:
            digits = int(precision)
        except (TypeError, ValueError):
            return float(value)
        quant = Decimal(1).scaleb(-digits) if digits > 0 else Decimal(1)
        return float(Decimal(str(value)).quantize(quant, rounding=ROUND_DOWN))
