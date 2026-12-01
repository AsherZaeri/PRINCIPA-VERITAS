
class RenkoStrategy:

    def __init__(self):

        self.current_direction = None

    def generate_signal(self, block):

        if block.direction == self.current_direction:
            return None

        self.current_direction = block.direction

        if block.direction == "BULLISH":
            return "LONG"

        elif block.direction == "BEARISH":
            return "SHORT"

        return None
