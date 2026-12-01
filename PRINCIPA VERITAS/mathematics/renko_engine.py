
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class RenkoBlock:

    sequence: int
    open_price: float
    close_price: float
    direction: str
    timestamp: int


class RenkoEngine:

    def __init__(self, brick_size, reversal_bricks=2):

        self.brick_size = float(brick_size)
        self.reversal_bricks = reversal_bricks

        if self.brick_size <= 0:
            raise ValueError("Invalid brick size")

        if reversal_bricks not in (1, 2):
            raise ValueError("Invalid reversal setting")

        self.anchor = None
        self.last_close = None
        self.direction = None

        self.blocks = []
        self.sequence = 0

    def initialize(self, first_price):

        self.anchor = math.floor(first_price)
        self.last_close = float(self.anchor)

    def update(self, price, timestamp):

        if self.anchor is None:
            self.initialize(price)
            return []

        new_blocks = []

        brick = self.brick_size

        while True:

            if self.direction is None:

                if price >= self.last_close + brick:

                    new_blocks.append(
                        self._create_block(
                            self.last_close,
                            self.last_close + brick,
                            "BULLISH",
                            timestamp
                        )
                    )

                    self.direction = "BULLISH"
                    continue

                if price <= self.last_close - brick:

                    new_blocks.append(
                        self._create_block(
                            self.last_close,
                            self.last_close - brick,
                            "BEARISH",
                            timestamp
                        )
                    )

                    self.direction = "BEARISH"
                    continue

                break

            if self.direction == "BULLISH":

                if price >= self.last_close + brick:

                    new_blocks.append(
                        self._create_block(
                            self.last_close,
                            self.last_close + brick,
                            "BULLISH",
                            timestamp
                        )
                    )

                    continue

                reversal = self.reversal_bricks * brick

                if price <= self.last_close - reversal:

                    new_blocks.append(
                        self._create_block(
                            self.last_close - brick,
                            self.last_close - reversal,
                            "BEARISH",
                            timestamp
                        )
                    )

                    self.direction = "BEARISH"
                    continue

            elif self.direction == "BEARISH":

                if price <= self.last_close - brick:

                    new_blocks.append(
                        self._create_block(
                            self.last_close,
                            self.last_close - brick,
                            "BEARISH",
                            timestamp
                        )
                    )

                    continue

                reversal = self.reversal_bricks * brick

                if price >= self.last_close + reversal:

                    new_blocks.append(
                        self._create_block(
                            self.last_close + brick,
                            self.last_close + reversal,
                            "BULLISH",
                            timestamp
                        )
                    )

                    self.direction = "BULLISH"
                    continue

            break

        return new_blocks

    def _create_block(
        self,
        open_price,
        close_price,
        direction,
        timestamp
    ):

        self.sequence += 1

        block = RenkoBlock(
            sequence=self.sequence,
            open_price=open_price,
            close_price=close_price,
            direction=direction,
            timestamp=timestamp
        )

        self.last_close = close_price
        self.blocks.append(block)

        return block
