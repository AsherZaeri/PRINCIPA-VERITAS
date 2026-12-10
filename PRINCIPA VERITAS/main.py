import os
from datetime import datetime, timezone

from config import (
    SYMBOL,
    BRICK_SIZES,
    REVERSAL_BRICKS,
    SAVE_TICKS,
    LOG_DIRECTORY
)

from data.market_data import connect, disconnect, stream_ticks
from mathematics.renko_engine import RenkoEngine
from strategies.renko_strategy import RenkoStrategy
from execution.paper_broker import PaperBroker
from execution.mt5_demo_broker import MT5DemoBroker

def main():

    os.makedirs(LOG_DIRECTORY, exist_ok=True)

    session = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S")

    tick_file = os.path.join(
        LOG_DIRECTORY,
        f"ticks_{session}.csv"
    )

    block_file = os.path.join(
        LOG_DIRECTORY,
        f"blocks_{session}.csv"
    )

    engines = {
        size: RenkoEngine(
            brick_size=size,
            reversal_bricks=REVERSAL_BRICKS
        )
        for size in BRICK_SIZES
    }

    strategies = {
        size: RenkoStrategy()
        for size in BRICK_SIZES
    }

    brokers = {
        size: PaperBroker()
        for size in BRICK_SIZES
    }

    try:

        connect()

        with open(tick_file, "w", newline="") as tick_output, \
             open(block_file, "w", newline="") as block_output:

            import csv

            tick_writer = csv.DictWriter(
                tick_output,
                fieldnames=[
                    "timestamp",
                    "bid",
                    "ask",
                    "price"
                ]
            )

            block_writer = csv.DictWriter(
                block_output,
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

            print("\nPRINCIPIA VERITAS STARTED")
            print(f"Symbol: {SYMBOL}")
            print(f"Brick sizes: {BRICK_SIZES}")
            print("\nWaiting for market ticks...\n")

            for tick in stream_ticks(SYMBOL):

                price = tick["price"]
                timestamp = tick["timestamp"]

                if SAVE_TICKS:
                    tick_writer.writerow(tick)

                for size, engine in engines.items():

                    new_blocks = engine.update(
                        price,
                        timestamp
                    )

                    for block in new_blocks:

                        print(
                            f"[{size}$] "
                            f"{block.direction}: "
                            f"{block.open_price:.2f} -> "
                            f"{block.close_price:.2f}"
                        )

                        block_writer.writerow({
                            "brick_size": size,
                            "sequence": block.sequence,
                            "open_price": block.open_price,
                            "close_price": block.close_price,
                            "direction": block.direction,
                            "timestamp": block.timestamp
                        })

                        signal = strategies[
                            size
                        ].generate_signal(block)

                        if signal:

                            brokers[size].execute_signal(
                                signal,
                                price,
                                timestamp
                            )

                tick_output.flush()
                block_output.flush()

    except KeyboardInterrupt:

        print("\nSystem stopped.")

    except Exception as error:

        print(f"\nSystem error: {error}")

    finally:

        disconnect()
        print("PRINCIPIA VERITAS TERMINATED")


if __name__ == "__main__":
    main()