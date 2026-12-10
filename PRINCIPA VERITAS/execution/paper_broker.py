
class PaperBroker:

    def __init__(self):

        self.signals = []

    def execute_signal(self, signal, price, timestamp):

        if signal not in ("LONG", "SHORT"):
            return

        record = {
            "signal": signal,
            "price": price,
            "timestamp": timestamp
        }

        self.signals.append(record)

        print(
            f"[PAPER SIGNAL] {signal} "
            f"at {price:.2f}"
        )
