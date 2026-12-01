
import MetaTrader5 as mt5
import time

from datetime import datetime, timezone

from config import POLL_INTERVAL


def connect():

    if not mt5.initialize():
        raise RuntimeError(
            f"MT5 connection failed: {mt5.last_error()}"
        )

    print("Connected to MetaTrader 5")


def disconnect():

    mt5.shutdown()


def stream_ticks(symbol):

    if not mt5.symbol_select(symbol, True):
        raise RuntimeError(
            f"Cannot select symbol: {symbol}"
        )

    start_time = datetime.now(timezone.utc)

    start_msc = int(start_time.timestamp() * 1000)

    last_time_msc = start_msc

    seen = set()

    while True:

        query_msc = max(
            start_msc,
            last_time_msc - 1000
        )

        query_time = datetime.fromtimestamp(
            query_msc / 1000,
            timezone.utc
        )

        ticks = mt5.copy_ticks_from(
            symbol,
            query_time,
            2000,
            mt5.COPY_TICKS_ALL
        )

        if ticks is not None:

            for tick in ticks:

                timestamp = int(tick["time_msc"])

                if timestamp < start_msc:
                    continue

                bid = float(tick["bid"])
                ask = float(tick["ask"])

                key = (
                    timestamp,
                    bid,
                    ask,
                    float(tick["last"]),
                    int(tick["flags"])
                )

                if key in seen:
                    continue

                seen.add(key)

                last_time_msc = max(
                    last_time_msc,
                    timestamp
                )

                if len(seen) > 10000:
                    seen.clear()
                    seen.add(key)

                if bid <= 0 or ask <= 0:
                    continue

                yield {
                    "timestamp": timestamp,
                    "bid": bid,
                    "ask": ask,
                    "price": (bid + ask) / 2
                }

        time.sleep(POLL_INTERVAL)
