
import MetaTrader5 as mt5


class MT5DemoBroker:

    def __init__(self, symbol="XAUUSD"):
        self.symbol = symbol
        self.connected = False
        self.account = None

    # --------------------------------------------------
    # CONNECTION
    # --------------------------------------------------

    def connect(self):

        if not mt5.initialize():
            print("[MT5 ERROR]", mt5.last_error())
            return False

        account = mt5.account_info()

        if account is None:
            print("[MT5 ERROR] Could not retrieve account information.")
            mt5.shutdown()
            return False

        # DEMO ACCOUNT PROTECTION
        if account.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
            print("[SECURITY] Connection rejected: account is not a demo account.")
            mt5.shutdown()
            return False

        self.account = account
        self.connected = True

        print("[MT5] Connected successfully.")
        print("[MT5] Account:", account.login)
        print("[MT5] Server:", account.server)
        print("[MT5] Balance:", account.balance)

        if not mt5.symbol_select(self.symbol, True):
            print(f"[MT5 ERROR] Symbol unavailable: {self.symbol}")
            self.disconnect()
            return False

        print(f"[MT5] Symbol selected: {self.symbol}")

        return True

    # --------------------------------------------------
    # DISCONNECTION
    # --------------------------------------------------

    def disconnect(self):

        if self.connected:
            mt5.shutdown()
            self.connected = False
            self.account = None
            print("[MT5] Disconnected.")

    # --------------------------------------------------
    # ACCOUNT INFORMATION
    # --------------------------------------------------

    def get_account_info(self):

        if not self.connected:
            return None

        account = mt5.account_info()

        if account is None:
            print("[MT5 ERROR]", mt5.last_error())
            return None

        return {
            "login": account.login,
            "server": account.server,
            "balance": account.balance,
            "equity": account.equity,
            "profit": account.profit,
            "currency": account.currency
        }

    # --------------------------------------------------
    # MARKET DATA
    # --------------------------------------------------

    def get_current_price(self):

        if not self.connected:
            return None

        tick = mt5.symbol_info_tick(self.symbol)

        if tick is None:
            print("[MT5 ERROR] Could not retrieve market price.")
            return None

        return {
            "bid": tick.bid,
            "ask": tick.ask,
            "mid": (tick.bid + tick.ask) / 2,
            "timestamp": tick.time
        }

    # --------------------------------------------------
    # DEMO MARKET ORDER
    # --------------------------------------------------

    def send_demo_order(self, signal, volume):

        if not self.connected:
            print("[ERROR] MT5 is not connected.")
            return None

        # Verify demo account
        account = mt5.account_info()

        if account is None:
            print("[ERROR] Account verification failed.")
            return None

        if account.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
            print("[SECURITY] Order rejected: not a demo account.")
            return None

        # Validate signal
        if signal not in ("LONG", "SHORT"):
            print("[ERROR] Invalid signal.")
            return None

        if volume <= 0:
            print("[ERROR] Invalid volume.")
            return None

        # Check existing positions
        positions = mt5.positions_get(symbol=self.symbol)

        if positions is None:
            print("[ERROR] Could not check existing positions.")
            return None

        if len(positions) > 0:
            print("[ORDER BLOCKED] An open position already exists.")
            return None

        # Get symbol information
        symbol_info = mt5.symbol_info(self.symbol)
        tick = mt5.symbol_info_tick(self.symbol)

        if symbol_info is None or tick is None:
            print("[ERROR] Symbol or price unavailable.")
            return None

        if not symbol_info.visible:
            if not mt5.symbol_select(self.symbol, True):
                print("[ERROR] Could not select symbol.")
                return None

        # Validate volume
        if volume < symbol_info.volume_min or volume > symbol_info.volume_max:
            print("[ERROR] Volume outside broker limits.")
            return None

        volume_step = symbol_info.volume_step
        steps = round(volume / volume_step)

        if abs(volume - steps * volume_step) > 1e-8:
            print("[ERROR] Volume does not match broker volume step.")
            return None

        # Determine order direction
        if signal == "LONG":
            order_type = mt5.ORDER_TYPE_BUY
            price = tick.ask
        else:
            order_type = mt5.ORDER_TYPE_SELL
            price = tick.bid

        # Construct request
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self.symbol,
            "volume": volume,
            "type": order_type,
            "price": price,
            "deviation": 20,
            "magic": 20261201,
            "comment": "PRINCIPIA_VERITAS_DEMO",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC
        }

        # Validate request
        check = mt5.order_check(request)

        if check is None or check.retcode != 0:
            print("[ORDER CHECK FAILED]", check)
            return None

        # Submit order
        result = mt5.order_send(request)

        if result is None:
            print("[ORDER ERROR]", mt5.last_error())
            return None

        if result.retcode != mt5.TRADE_RETCODE_DONE:
            print("[ORDER REJECTED]", result.retcode, result.comment)
            return result

        print(
            f"[DEMO ORDER EXECUTED] {signal} "
            f"{self.symbol} at {result.price}"
        )

        return result
