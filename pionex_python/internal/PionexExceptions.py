class PionexException(Exception):
    pass

class WebsocketError(PionexException):
    def __init__(self, error_message):
        self.error_message = error_message

    def __str__(self):
        return self.error_message

class REST_Exception(PionexException):
    def __init__(self, response):
        self.code = response['code']
        self.message = response['message']
        # Failed dry-run checks still carry partial estimates in `data`.
        self.response = response

    def __str__(self):
        return f"{self.code} \n[!] {self.message}"


def assert_valid_market_type(type_str):
    if type_str:
        assert type_str in ['SPOT', 'PERP'], f"unknown market type: {type_str!r}"


def assert_valid_kline_interval(interval):
    valid = {'1M', '5M', '15M', '30M', '60M', '4H', '8H', '12H', '1D'}
    assert interval in valid, f"unknown kline interval: {interval!r} (valid: {sorted(valid)})"
