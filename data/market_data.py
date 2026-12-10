import time
import MetaTrader5 as mt5

from config import POLL_INTERVAL


def _format_tick(tick):

    bid = float(tick.bid)
    ask = float(tick.ask)

    if bid <= 0 or ask <= 0:
        return None

    return {
        "timestamp": int(tick.time_msc),
        "bid": bid,
        "ask": ask,
        "price": (bid + ask) / 2
    }


def _tick_signature(tick):

    return (
        int(tick.time_msc),
        float(tick.bid),
        float(tick.ask),
        float(tick.last),
        int(tick.flags)
    )


def stream_ticks(symbol):

    if not mt5.symbol_select(symbol, True):
        raise RuntimeError(
            f"Cannot select symbol: {symbol}"
        )

    # Wait for one valid CURRENT quote.
    first_tick = None

    while first_tick is None:

        raw_tick = mt5.symbol_info_tick(symbol)

        if raw_tick is not None:
            first_tick = _format_tick(raw_tick)

        if first_tick is None:
            time.sleep(POLL_INTERVAL)

    # This is the startup reference.
    # No historical ticks are replayed.
    raw_initial_tick = mt5.symbol_info_tick(symbol)
    last_signature = _tick_signature(raw_initial_tick)

    yield first_tick

    while True:

        raw_tick = mt5.symbol_info_tick(symbol)

        if raw_tick is not None:

            signature = _tick_signature(raw_tick)

            if signature != last_signature:

                current_tick = _format_tick(raw_tick)

                if current_tick is not None:

                    last_signature = signature
                    yield current_tick

        time.sleep(POLL_INTERVAL)