
from datetime import date


class RiskManager:

    def __init__(
        self,
        max_daily_loss=0.005,
        daily_profit_target=0.02
    ):

        self.max_daily_loss = max_daily_loss
        self.daily_profit_target = daily_profit_target

        self.starting_equity = None
        self.current_day = date.today()

        self.locked = False
        self.target_reached = False

    def initialize(self, equity):

        if equity <= 0:
            raise ValueError("Equity must be positive")

        self.starting_equity = equity

    def check_daily_status(self, current_equity):

        if self.starting_equity is None:
            raise RuntimeError("Not initialized")

        if date.today() != self.current_day:

            self.current_day = date.today()
            self.starting_equity = current_equity

            self.locked = False
            self.target_reached = False

        daily_return = (
            current_equity - self.starting_equity
        ) / self.starting_equity

        if daily_return <= -self.max_daily_loss:
            self.locked = True

        if daily_return >= self.daily_profit_target:
            self.target_reached = True

        return {
            "daily_return": daily_return,
            "locked": self.locked,
            "target_reached": self.target_reached
        }
