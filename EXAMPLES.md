# Pionex-py — Examples

End-to-end snippets for every module. Public endpoints work without
credentials; private and bot endpoints require an API key + secret.

```python
import os
API_KEY    = os.environ['PIONEX_KEY']
API_SECRET = os.environ['PIONEX_SECRET']
```

> **Tip.** Generate keys at <https://www.pionex.com/en/apiKey>. For a daily
> rebalancer create a key with **Read** + **Trade** permissions and lock it to
> your server's IP. *Never* enable withdraw permissions on a bot key.

---

## 1. Common — symbols & metadata

```python
from pionex_python import Common

common = Common()

# All SPOT symbol names
print(common.list_symbols(market_type='SPOT')[:5])
# ['1INCH_USDT', 'AAVE_USDT', 'ACA_USDT', ...]

# Metadata for one symbol — useful for precision / minimums
info = common.get_symbol_info('BTC_USDT')
print(info['basePrecision'], info['quotePrecision'], info['minAmount'])

# Raw response (full envelope)
print(common.market_data(symbols=['BTC_USDT', 'ETH_USDT']))
```

---

## 2. Markets — prices, depth, klines

```python
from pionex_python import Markets

markets = Markets()

# Mid-price (best bid + ask) / 2
print(markets.get_price('BTC_USDT'))               # -> 76710.5

# Order book
depth = markets.get_depth('BTC_USDT', limit=20)['data']
print('best bid', depth['bids'][0], 'best ask', depth['asks'][0])

# 24h ticker (no symbol = all SPOT)
tickers = markets.get_24hr_ticker(type='SPOT')['data']['tickers']
print('symbols with > 1M USDT volume:',
      sum(1 for t in tickers if float(t['amount']) > 1_000_000))

# Recent trades (taker side)
print(markets.get_trades('BTC_USDT', limit=5)['data']['trades'])

# Candlesticks. Valid intervals: 1M 5M 15M 30M 60M 4H 8H 12H 1D
candles = markets.get_klines('BTC_USDT', '60M', limit=100)['data']['klines']

# Pull more than 500 candles by paging
history = markets.get_klines_history('BTC_USDT', '1D', total=2000)
print('first day:', history[0]['time'], 'last day:', history[-1]['time'])
```

---

## 3. Account — balances

```python
from pionex_python import Account

account = Account(API_KEY, API_SECRET)

# Free USDT balance as a string (legacy signature)
print(account.get_balance('USDT'))                 # '12345.67890000'

# Same value as a float
print(account.get_free_balance('USDT'))            # 12345.6789

# Full per-coin map: {coin: {free, frozen, total}}
print(account.get_balance_dict())

# Just the coin tickers we currently hold
print(account.get_held_coins())                    # ['USDT', 'BTC', 'ETH']

# Raw API envelope
print(account.get_balances_raw())
```

---

## 4. Orders — single, multiple, cancel, follow-up

```python
from pionex_python import Orders

orders = Orders(API_KEY, API_SECRET)

# Convenience wrappers (recommended for everyday use)
orders.market_buy('BTC_USDT', amount=20)           # spend 20 USDT on BTC
orders.market_sell('BTC_USDT', size=0.0002)        # sell 0.0002 BTC at market
orders.limit_buy('BTC_USDT', price=70000, size=0.0002)
orders.limit_sell('BTC_USDT', price=80000, size=0.0002)

# Generic new_order — keyword form
res = orders.new_order(
    symbol='BTC_USDT', side='BUY', type='LIMIT',
    price='70000', size='0.0002',
    clientOrderId='my-rebalance-2026-04-28-001',
)

# Generic new_order — dict form (matches docs example)
orders.new_order(order={
    'symbol': 'BTC_USDT', 'side': 'BUY',
    'type': 'MARKET', 'amount': '20',
})

# Mass orders (LIMIT only, max 20 per call)
orders.new_multiple_order(symbol='BTC_USDT', orders=[
    {'side': 'BUY',  'type': 'LIMIT', 'price': '70000', 'size': '0.0002'},
    {'side': 'SELL', 'type': 'LIMIT', 'price': '80000', 'size': '0.0002'},
])

# Lookup
print(orders.get_order(orderId=res['data']['orderId']))
print(orders.get_order_by_client_order_id('my-rebalance-2026-04-28-001'))
print(orders.get_open_orders('BTC_USDT'))
print(orders.get_all_orders('BTC_USDT', limit=50))

# Fills
print(orders.get_fills('BTC_USDT'))
print(orders.get_fills_by_order_id(res['data']['orderId']))

# Cancel
orders.cancel_order('BTC_USDT', res['data']['orderId'])
orders.cancel_orders('BTC_USDT', orderIds=[1, 2, 3])    # iterates per-id
orders.cancel_all_orders('BTC_USDT')

# Wait until a market order has filled
final = orders.wait_for_order(orderId=res['data']['orderId'], timeout=15)
print('final status:', final['status'], 'filledSize:', final['filledSize'])
```

---

## 5. Trade — portfolio & rebalancing (the rebalancer's home)

```python
from pionex_python import Trade

trade = Trade(API_KEY, API_SECRET, quote='USDT')

# ---- snapshot ------------------------------------------------------
print(trade.get_portfolio_value())              # 1234.56 USDT
print(trade.get_portfolio_weights())            # {'BTC': .42, 'ETH': .31, 'USDT': .27}
print(trade.get_portfolio_stats())              # detailed per-position view

# ---- target allocation --------------------------------------------
# In production this comes from your TA + sentiment pipeline.
target = {
    'BTC':  0.50,
    'ETH':  0.30,
    'USDT': 0.20,    # cash buffer
}

# Compute the orders required (1% threshold suppresses micro-trades)
plan = trade.compute_rebalance_orders(target, threshold=0.01)
for order in plan:
    print(order)

# ---- ALWAYS dry-run first -----------------------------------------
preview = trade.execute_rebalance(plan, dry_run=True)
for r in preview:
    print(r)

# ---- live execution ------------------------------------------------
# results = trade.execute_rebalance(plan, dry_run=False)
```

What the rebalancer does for you automatically:

- Sells overweight positions **before** buying underweight ones (so quote
  cash is available).
- Rounds sizes / amounts to each symbol's `basePrecision` / `quotePrecision`.
- Skips orders that fall below `minNotional` / `minTradeSize`.
- Treats the quote currency as a passthrough (no self-trade).

---

## 6. Bot — Spot Grid

The Bot module covers Pionex's flagship grid bots. Use it when you want a
running market-making strategy rather than a daily rebalance.

```python
from pionex_python import Bot, Markets

bot = Bot(API_KEY, API_SECRET)

# 6.1 - Pionex's AI strategy suggestion for a pair
ai = bot.get_spot_grid_ai_strategy(base='BTC', quote='USDT')['data']
print(ai)   # {'top': '...', 'bottom': '...', 'row': 50, ...}

# 6.2 - Build buOrderData manually with the helper
spot_grid = Bot.spot_grid_data(
    top=80000, bottom=70000, row=50,
    quoteTotalInvestment=200,
    gridType='arithmetic',
    profitStop=82000, profitStopType='price',
    lossStop=68000,   lossStopType='price',
)

# 6.3 - Validate before paying real fees
print(bot.check_spot_grid_params('BTC', 'USDT', spot_grid))

# 6.4 - Create the bot
created = bot.create_spot_grid('BTC', 'USDT', spot_grid, note='daily-grid')
buOrderId = created['data']['buOrderId']

# 6.5 - Manage it
print(bot.list_orders(status='RUNNING', buOrderTypes=['SPOT_GRID']))
print(bot.get_spot_grid_order(buOrderId))
bot.invest_in_spot_grid(buOrderId, quoteInvest=50)            # add capital
bot.adjust_spot_grid_params(buOrderId, top='82000', row=80)   # widen + densify
bot.extract_spot_grid_profit(buOrderId, amount=10)            # withdraw 10 USDT
bot.cancel_spot_grid(buOrderId, closeSellModel='NOT_SELL')    # close, keep coins
```

### Bot — Futures Grid

```python
from pionex_python import Bot

bot = Bot(API_KEY, API_SECRET)

futures_grid = Bot.futures_grid_data(
    top=85000, bottom=70000, row=40,
    quoteInvestment=500,
    leverage=3, trend='no_trend',
    grid_type='arithmetic',
)

# `base` must end with `.PERP` for futures
print(bot.check_futures_grid_params('BTC.PERP', 'USDT', futures_grid))
created = bot.create_futures_grid('BTC.PERP', 'USDT', futures_grid)
buOrderId = created['data']['buOrderId']

bot.adjust_futures_grid(
    buOrderId=buOrderId, type='invest_in',
    openPrice='76000', extraMargin=False,
    quoteInvestment='100',
)
bot.reduce_futures_grid(buOrderId=buOrderId, openPrice='76000', reduceNum=10)
bot.cancel_futures_grid(buOrderId=buOrderId, closeSellModel='TO_USDT', immediate=True)
```

### Bot — Smart Copy + custom signal

The smart-copy bot listens for signals you push from your own strategy. This
is the recommended path for plugging *external* TA / sentiment models into
Pionex.

```python
from pionex_python import Bot

bot = Bot(API_KEY, API_SECRET)

bu_order_data = {
    'quote_total_investment': '500',
    'compound': True,
    'portfolio': [
        {
            'base': 'BTC',
            'signal_type': 'my_ta_signal',
            'leverage': 2,
            'percent': '0.6',
            'profit_stop_ratio': '0.5',
            'loss_stop_ratio':   '-0.2',
        },
        {
            'base': 'ETH',
            'signal_type': 'my_ta_signal',
            'leverage': 2,
            'percent': '0.4',
        },
    ],
}

bot.check_smart_copy_params(
    base='BTC', quote='USDT',
    leverage=2, quote_investment='500',
    signal_type='my_ta_signal',
)

created = bot.create_smart_copy('BTC', 'USDT', bu_order_data, note='ta+sentiment')
bu_order_id = created['data']['bu_order_id']

# Push a signal from your own strategy
bot.push_signal(
    signalType='my_ta_signal',
    signalParam='{"strategy":"rsi+sentiment"}',
    base='BTC', quote='USDT',
    time='2026-04-28T12:00:00Z',
    price='76500.0',
    data={'action': 'buy', 'position_size': '1', 'contracts': '1',
          'direction': 'long'},
)

# Cancel
bot.cancel_smart_copy(bu_order_id=bu_order_id, close_note='daily-reset',
                      convert_into_earn_coin=False)
```

---

## 7. Earn Dual — yield on idle balances

```python
from pionex_python import EarnDual

# Public — no credentials needed
public = EarnDual()
print(public.list_symbols(base='BTC'))
print(public.get_index(base='BTC',  quote='USDXO'))      # underlying index
print(public.get_delivery_prices(base='BTC'))            # historical

# Open products (DUAL_BASE = invest in BTC, DUAL_CURRENCY = invest in USDT)
products = public.list_open_products(
    base='BTC', quote='USDXO', type='DUAL_BASE',
)['data']
sample_id = products['products'][0]['productId']
print(public.get_prices(base='BTC', quote='USDXO',
                        productIds=[sample_id]))

# Authenticated — you can wire the cash buffer of the rebalancer here
private = EarnDual(API_KEY, API_SECRET)
print(private.get_balances(merge=True))

# Subscribe with a clientDualId for idempotency
res = private.invest(
    base='BTC',
    productId=sample_id,
    currencyAmount='100',                # invest 100 USDXO
    profit='0.0008',                     # must match get_prices
    clientDualId='2026-04-28-rebal-1',
)
print(res)

# Revoke an unsettled order
# private.revoke_invest(base='BTC', productId=sample_id,
#                       clientDualId='2026-04-28-rebal-1')

# Batch query several at once
print(private.batch_query_invests(
    base='BTC',
    clientDualIds=['2026-04-28-rebal-1', '2026-04-28-rebal-2'],
))

# History + collection
import time
end_ms = int(time.time() * 1000)
print(private.get_records(base='BTC', endTime=end_ms, limit=100))

# Once a product has settled, claim the earnings
# private.collect(base='BTC', productId=sample_id,
#                 clientDualId='2026-04-28-rebal-1')
```

---

## 8. WebSocket streams

```python
from pionex_python.websocket.PublicStream import PublicStream
from pionex_python.websocket.PrivateStream import PrivateStream
from time import sleep

# Public ----------------------------------------------------------------
pub = PublicStream()

def on_msg(payload):
    print(payload)

pub.subscribe(callback=on_msg, topic='TRADE', symbol='BTC_USDT')
pub.subscribe(callback=on_msg, topic='DEPTH', symbol='BTC_USDT', limit=20)
sleep(5)
pub.unsubscribe(topic='TRADE', symbol='BTC_USDT')

# Private (account-level streams) --------------------------------------
priv = PrivateStream(API_KEY, API_SECRET)
priv.subscribe(callback=on_msg, topic='ORDER',   symbol='BTC_USDT')
priv.subscribe(callback=on_msg, topic='FILL',    symbol='BTC_USDT')
priv.subscribe(callback=on_msg, topic='BALANCE')   # all balance changes
sleep(5)
```

---

## 9. Putting it together — a daily rebalancer skeleton

This is the shape of the rebalancer we'll build out next. Replace the
`my_strategy.target_weights()` stub with your TA + sentiment pipeline.

```python
import os, datetime, json, logging
from pionex_python import Trade

log = logging.getLogger('rebalancer')

def daily_rebalance(target_weights, dry_run=True):
    trade = Trade(os.environ['PIONEX_KEY'], os.environ['PIONEX_SECRET'],
                  quote='USDT')

    log.info('value before: %.2f USDT', trade.get_portfolio_value())
    log.info('weights before: %s', trade.get_portfolio_weights())

    plan = trade.compute_rebalance_orders(target_weights, threshold=0.01)
    log.info('plan: %s', json.dumps(plan, indent=2, default=str))

    results = trade.execute_rebalance(plan, dry_run=dry_run)
    for r in results:
        if 'skipped' in r:
            log.warning('skipped %s: %s', r['symbol'], r['skipped'])
        else:
            log.info('%s %s -> %s', r['side'], r['symbol'],
                     r.get('response'))

    log.info('value after: %.2f USDT', trade.get_portfolio_value())
    return results


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    today = datetime.date.today().isoformat()

    # Stub — replace with your real pipeline
    target = {'BTC': 0.5, 'ETH': 0.3, 'USDT': 0.2}

    daily_rebalance(target, dry_run=True)   # flip to False once happy
```
