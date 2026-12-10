import csv
import os

from datetime import datetime, timezone

import MetaTrader5 as mt5

from config import (
    SYMBOL,
    BRICK_SIZE,
    REVERSAL_BRICKS,
    INITIAL_STOP_DISTANCE,
    TRAILING_STOP_DISTANCE,
    SAVE_TICKS,
    LOG_DIRECTORY,
)

from data.market_data import stream_ticks
from mathematics.renko_engine import RenkoEngine
from execution.mt5_demo_broker import MT5DemoBroker


def position_direction(position):

    if position.type == mt5.POSITION_TYPE_BUY:
        return "BULLISH"

    return "BEARISH"


def stop_was_hit(position, tick, stop_price):
    """
    Checks the stop on every incoming tick.
    Does not modify or move the stop.
    """

    if stop_price is None:
        return False

    if position.type == mt5.POSITION_TYPE_BUY:
        return float(tick["bid"]) <= float(stop_price)

    return float(tick["ask"]) >= float(stop_price)


def is_more_protective(position, new_stop, current_stop):

    if current_stop is None:
        return True

    if position.type == mt5.POSITION_TYPE_BUY:
        return new_stop > current_stop

    return new_stop < current_stop


def main():

    os.makedirs(LOG_DIRECTORY, exist_ok=True)

    session = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S")

    tick_path = os.path.join(
        LOG_DIRECTORY,
        f"ticks_{session}.csv"
    )

    block_path = os.path.join(
        LOG_DIRECTORY,
        f"blocks_{session}.csv"
    )

    broker = MT5DemoBroker(SYMBOL)

    engine = RenkoEngine(
        brick_size=BRICK_SIZE,
        reversal_bricks=REVERSAL_BRICKS
    )

    # Last successfully opened direction.
    # Prevents reopening the same direction after a stop-out.
    last_signal_direction = None

    # Internal trailing stop.
    # Its level changes ONLY after a completed favorable Renko block.
    virtual_stop = None

    try:

        if not broker.connect():
            raise RuntimeError(
                "Could not connect to an MT5 demo account."
            )

        existing_position = broker.get_strategy_position()

        if existing_position is not None:
            raise RuntimeError(
                f"Existing PRINCIPIA position detected: "
                f"{existing_position.ticket}. "
                "Inspect or close it before starting a new session."
            )

        with open(
            tick_path,
            "w",
            newline="",
            encoding="utf-8"
        ) as tick_file, open(
            block_path,
            "w",
            newline="",
            encoding="utf-8"
        ) as block_file:

            tick_writer = csv.DictWriter(
                tick_file,
                fieldnames=[
                    "timestamp",
                    "bid",
                    "ask",
                    "price"
                ]
            )

            block_writer = csv.DictWriter(
                block_file,
                fieldnames=[
                    "brick_size",
                    "sequence",
                    "open_price",
                    "close_price",
                    "direction",
                    "timestamp"
                ]
            )

            tick_writer.writeheader()
            block_writer.writeheader()

            print("\n===================================")
            print("PRINCIPIA VERITAS — MT5 DEMO MODE")
            print("===================================")

            print(f"Symbol: {SYMBOL}")
            print(f"Brick size: ${BRICK_SIZE}")
            print(f"Reversal confirmation: {REVERSAL_BRICKS} bricks")
            print(f"Initial stop: ${INITIAL_STOP_DISTANCE}")
            print(f"Trailing stop distance: ${TRAILING_STOP_DISTANCE}")
            print("Risk per trade: 1% of current equity")
            print("Trailing updates: completed Renko blocks only")
            print("Stop monitoring: every incoming tick")

            print("\nWaiting for market ticks...\n")

            for tick in stream_ticks(SYMBOL):

                price = tick["price"]
                timestamp = tick["timestamp"]

                if SAVE_TICKS:
                    tick_writer.writerow(tick)

                # ------------------------------------------
                # 1. CHECK THE CURRENT POSITION AND STOP
                # ------------------------------------------

                position = broker.get_strategy_position()

                if position is None:
                    virtual_stop = None

                else:

                    # Recover the server-side SL if necessary.
                    if virtual_stop is None:
                        if position.sl and position.sl > 0:
                            virtual_stop = float(position.sl)

                    # Check the existing stop on this tick.
                    if stop_was_hit(position, tick, virtual_stop):

                        print(
                            f"[TRAILING STOP HIT] "
                            f"Price crossed {virtual_stop}. "
                            "Closing position."
                        )

                        closed = broker.close_demo_position(position)

                        if closed:
                            virtual_stop = None

                # ------------------------------------------
                # 2. UPDATE RENKO ENGINE
                # ------------------------------------------

                blocks = engine.update(
                    price,
                    timestamp
                )

                for block in blocks:

                    print(
                        f"[{BRICK_SIZE}$] "
                        f"{block.direction}: "
                        f"{block.open_price:.2f} -> "
                        f"{block.close_price:.2f}"
                    )

                    block_writer.writerow({
                        "brick_size": BRICK_SIZE,
                        "sequence": block.sequence,
                        "open_price": block.open_price,
                        "close_price": block.close_price,
                        "direction": block.direction,
                        "timestamp": block.timestamp
                    })

                    desired_direction = block.direction

                    desired_signal = (
                        "LONG"
                        if desired_direction == "BULLISH"
                        else "SHORT"
                    )

                    position = broker.get_strategy_position()

                    # --------------------------------------
                    # CASE A: NO CURRENT POSITION
                    # --------------------------------------

                    if position is None:

                        # Open only on the initial signal or
                        # a confirmed direction change.
                        if (
                            last_signal_direction is None
                            or desired_direction != last_signal_direction
                        ):

                            result = broker.open_demo_position(
                                desired_signal,
                                INITIAL_STOP_DISTANCE
                            )

                            if result is not None:

                                last_signal_direction = desired_direction

                                new_position = broker.get_strategy_position()

                                if new_position is not None:
                                    virtual_stop = float(new_position.sl)

                        continue

                    # --------------------------------------
                    # CASE B: POSITION EXISTS
                    # --------------------------------------

                    current_direction = position_direction(position)

                    # --------------------------------------
                    # SAME DIRECTION: UPDATE TRAILING STOP
                    # --------------------------------------

                    if current_direction == desired_direction:

                        if current_direction == "BULLISH":

                            candidate_stop = (
                                block.close_price
                                - TRAILING_STOP_DISTANCE
                            )

                        else:

                            candidate_stop = (
                                block.close_price
                                + TRAILING_STOP_DISTANCE
                            )

                        # Only accept a more protective stop.
                        if is_more_protective(
                            position,
                            candidate_stop,
                            virtual_stop
                        ):

                            # Update the internal stop exactly once
                            # for this completed favorable Renko block.
                            virtual_stop = float(candidate_stop)

                            print(
                                f"[NEW BLOCK TRAILING LEVEL] "
                                f"{virtual_stop}"
                            )

                            # Check immediately in case price has
                            # already crossed the newly established level.
                            if stop_was_hit(
                                position,
                                tick,
                                virtual_stop
                            ):

                                print(
                                    f"[TRAILING STOP ALREADY BREACHED] "
                                    f"{virtual_stop}. Closing position."
                                )

                                if broker.close_demo_position(position):
                                    virtual_stop = None

                            else:

                                # Server-side update is attempted only
                                # once for this newly completed block.
                                # If broker restrictions reject it,
                                # virtual_stop remains active locally.
                                broker.modify_stop_loss(
                                    position,
                                    virtual_stop
                                )

                    # --------------------------------------
                    # OPPOSITE DIRECTION: REVERSAL
                    # --------------------------------------

                    else:

                        print(
                            "[REVERSAL CONFIRMED] "
                            "Closing current position."
                        )

                        closed = broker.close_demo_position(position)

                        if closed:

                            virtual_stop = None

                            result = broker.open_demo_position(
                                desired_signal,
                                INITIAL_STOP_DISTANCE
                            )

                            if result is not None:

                                last_signal_direction = desired_direction

                                new_position = broker.get_strategy_position()

                                if new_position is not None:
                                    virtual_stop = float(new_position.sl)

                tick_file.flush()
                block_file.flush()

    except KeyboardInterrupt:

        print("\nSystem stopped by user.")

    except Exception as error:

        print(f"\nSYSTEM ERROR: {error}")

    finally:

        broker.disconnect()

        print("PRINCIPIA VERITAS TERMINATED")


if __name__ == "__main__":
    main()