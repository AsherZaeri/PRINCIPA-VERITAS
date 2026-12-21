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


def opposite_direction(direction):

    return "BEARISH" if direction == "BULLISH" else "BULLISH"


def signal_for_direction(direction):

    return "LONG" if direction == "BULLISH" else "SHORT"


def stop_was_hit(position, tick, stop_price):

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

    virtual_stop = None
    previous_position = None
    baseline_initialized = False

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
            print(f"Initial stop distance: ${INITIAL_STOP_DISTANCE}")
            print(f"Trailing stop distance: ${TRAILING_STOP_DISTANCE}")
            print("Trailing rule: update only after each completed favorable Renko block")
            print("Stop event: close and immediately reverse")
            print("Renko reversal: close and reverse after confirmation")
            print("Execution restricted to MT5 demo accounts")

            print("\nWaiting for live market price...\n")

            for tick in stream_ticks(SYMBOL):

                price = tick["price"]
                timestamp = tick["timestamp"]

                if SAVE_TICKS:
                    tick_writer.writerow(tick)

                # 1. Initialize from the first live quote.
                if not baseline_initialized:

                    engine.update(price, timestamp)
                    baseline_initialized = True

                    print(
                        f"[STARTUP BASELINE] "
                        f"Live price: {price:.2f} | "
                        f"Rounded reference: {engine.anchor:.2f}"
                    )

                    print(
                        f"[WAITING FOR MOVEMENT] "
                        f"First LONG trigger: "
                        f"{engine.anchor + BRICK_SIZE:.2f} | "
                        f"First SHORT trigger: "
                        f"{engine.anchor - BRICK_SIZE:.2f}"
                    )

                    tick_file.flush()
                    continue

                # 2. Detect a stop executed by the broker between polling cycles.
                position = broker.get_strategy_position()

                if position is None:

                    if (
                        previous_position is not None
                        and broker.was_position_closed_by_stop(
                            previous_position.identifier
                        )
                    ):

                        closed_direction = position_direction(
                            previous_position
                        )
                        reverse_direction = opposite_direction(
                            closed_direction
                        )
                        reverse_signal = signal_for_direction(
                            reverse_direction
                        )

                        print(
                            "[BROKER STOP-LOSS DETECTED] "
                            f"Reversing to {reverse_signal}."
                        )

                        result = broker.open_demo_position(
                            reverse_signal,
                            INITIAL_STOP_DISTANCE
                        )

                        if result is None:
                            previous_position = None
                            virtual_stop = None
                            print(
                                "[REVERSAL ENTRY FAILED] "
                                "No position is open; waiting for the next signal."
                            )
                            continue

                        position = broker.get_strategy_position()
                        previous_position = position

                        if position is not None:
                            virtual_stop = float(position.sl)

                    else:

                        previous_position = None
                        virtual_stop = None

                else:

                    previous_position = position

                    if virtual_stop is None and position.sl > 0:
                        virtual_stop = float(position.sl)

                    # 3. Monitor the stop on every received quote.
                    if stop_was_hit(position, tick, virtual_stop):

                        closed_direction = position_direction(position)
                        reverse_direction = opposite_direction(
                            closed_direction
                        )
                        reverse_signal = signal_for_direction(
                            reverse_direction
                        )

                        print(
                            f"[TRAILING STOP HIT] {virtual_stop:.2f} | "
                            f"Closing and reversing to {reverse_signal}."
                        )

                        if not broker.close_demo_position(position):
                            continue

                        previous_position = None
                        virtual_stop = None

                        result = broker.open_demo_position(
                            reverse_signal,
                            INITIAL_STOP_DISTANCE
                        )

                        if result is None:
                            print(
                                "[REVERSAL ENTRY FAILED] "
                                "No position is open; waiting for the next signal."
                            )
                            continue

                        position = broker.get_strategy_position()
                        previous_position = position

                        if position is not None:
                            virtual_stop = float(position.sl)

                # 4. Process newly completed Renko blocks.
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
                    desired_signal = signal_for_direction(
                        desired_direction
                    )

                    position = broker.get_strategy_position()

                    # No open position: enter in the direction of this block.
                    if position is None:

                        result = broker.open_demo_position(
                            desired_signal,
                            INITIAL_STOP_DISTANCE,
                            signal_level=block.close_price
                        )

                        if result is not None:

                            position = broker.get_strategy_position()
                            previous_position = position

                            if position is not None:
                                virtual_stop = float(position.sl)

                        continue

                    current_direction = position_direction(position)

                    # Same direction: trail by exactly one brick step,
                    # but only after a completed favorable Renko block.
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

                        if is_more_protective(
                            position,
                            candidate_stop,
                            virtual_stop
                        ):

                            virtual_stop = float(candidate_stop)

                            print(
                                f"[RENKO TRAILING UPDATE] "
                                f"New stop: {virtual_stop:.2f}"
                            )

                            # If the new stop is already crossed, reverse now.
                            if stop_was_hit(
                                position,
                                tick,
                                virtual_stop
                            ):

                                reverse_direction = opposite_direction(
                                    current_direction
                                )
                                reverse_signal = signal_for_direction(
                                    reverse_direction
                                )

                                print(
                                    "[TRAILING STOP ALREADY CROSSED] "
                                    f"Reversing to {reverse_signal}."
                                )

                                if broker.close_demo_position(position):

                                    previous_position = None
                                    virtual_stop = None

                                    result = broker.open_demo_position(
                                        reverse_signal,
                                        INITIAL_STOP_DISTANCE
                                    )

                                    if result is not None:

                                        new_position = broker.get_strategy_position()
                                        previous_position = new_position

                                        if new_position is not None:
                                            virtual_stop = float(new_position.sl)

                                else:
                                    continue

                            else:

                                broker.modify_stop_loss(
                                    position,
                                    virtual_stop
                                )

                    # Opposite Renko direction: close and reverse.
                    else:

                        print(
                            "[RENKO REVERSAL CONFIRMED] "
                            f"Closing and reversing to {desired_signal}."
                        )

                        if broker.close_demo_position(position):

                            previous_position = None
                            virtual_stop = None

                            result = broker.open_demo_position(
                                desired_signal,
                                INITIAL_STOP_DISTANCE,
                                signal_level=block.close_price
                            )

                            if result is not None:

                                new_position = broker.get_strategy_position()
                                previous_position = new_position

                                if new_position is not None:
                                    virtual_stop = float(new_position.sl)

                        else:
                            continue

                # Refresh position tracking after all blocks on this tick.
                previous_position = broker.get_strategy_position()

                if previous_position is None:
                    virtual_stop = None
                elif previous_position.sl > 0:
                    # Keep the internal stop aligned with the broker stop
                    # when the broker accepted the update.
                    broker_stop = float(previous_position.sl)
                    if virtual_stop is None:
                        virtual_stop = broker_stop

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
