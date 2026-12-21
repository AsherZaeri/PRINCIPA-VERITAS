import math
from decimal import Decimal

import MetaTrader5 as mt5

from config import (
    MAGIC_NUMBER,
    ORDER_DEVIATION_POINTS,
    RISK_PER_TRADE,
)


class MT5DemoBroker:

    def __init__(self, symbol="XAUUSD"):
        self.symbol = symbol
        self.connected = False

    def connect(self):

        if not mt5.initialize():
            print("[MT5 ERROR]", mt5.last_error())
            return False

        account = mt5.account_info()

        if account is None:
            print("[MT5 ERROR] Could not retrieve account information.")
            mt5.shutdown()
            return False

        if account.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
            print("[SECURITY] Refusing connection: account is not demo.")
            mt5.shutdown()
            return False

        if not mt5.symbol_select(self.symbol, True):
            print(f"[MT5 ERROR] Symbol unavailable: {self.symbol}")
            mt5.shutdown()
            return False

        self.connected = True

        info = mt5.symbol_info(self.symbol)

        print("[MT5] Demo account connected.")
        print(f"[MT5] Login: {account.login}")
        print(f"[MT5] Server: {account.server}")
        print(f"[MT5] Balance: {account.balance} {account.currency}")
        print(f"[MT5] Equity: {account.equity} {account.currency}")
        print(f"[MT5] Contract size: {info.trade_contract_size}")
        print(f"[MT5] Minimum lot: {info.volume_min}")
        print(f"[MT5] Lot step: {info.volume_step}")
        print(f"[MT5] Maximum lot: {info.volume_max}")

        return True

    def disconnect(self):

        if self.connected:
            mt5.shutdown()
            self.connected = False
            print("[MT5] Disconnected.")

    def _demo_account(self):

        if not self.connected:
            print("[ERROR] MT5 is not connected.")
            return None

        account = mt5.account_info()

        if account is None:
            print("[MT5 ERROR]", mt5.last_error())
            return None

        if account.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
            print("[SECURITY] Order blocked: account is not demo.")
            return None

        return account

    def get_strategy_positions(self):

        positions = mt5.positions_get(symbol=self.symbol)

        if positions is None:
            return []

        return [
            position
            for position in positions
            if int(position.magic) == MAGIC_NUMBER
        ]

    def get_strategy_position(self):

        positions = self.get_strategy_positions()

        if len(positions) > 1:
            raise RuntimeError(
                "Multiple PRINCIPIA positions found. "
                "Stop the program and inspect the demo account."
            )

        return positions[0] if positions else None


    def was_position_closed_by_stop(self, position_identifier):

        if self._demo_account() is None:
            return False

        deals = mt5.history_deals_get(position=int(position_identifier))

        if deals is None:
            print("[HISTORY ERROR]", mt5.last_error())
            return False

        exit_deals = [
            deal for deal in deals
            if deal.entry == mt5.DEAL_ENTRY_OUT
        ]

        if not exit_deals:
            return False

        latest_exit = max(exit_deals, key=lambda deal: deal.time_msc)

        return latest_exit.reason == mt5.DEAL_REASON_SL

    @staticmethod
    def _volume_decimals(step):

        return max(
            0,
            -Decimal(str(step)).normalize().as_tuple().exponent
        )

    def calculate_volume(self, signal, entry_price, stop_price):

        account = self._demo_account()

        if account is None:
            return None

        info = mt5.symbol_info(self.symbol)

        if info is None:
            print("[SIZING ERROR] Symbol information unavailable.")
            return None

        if signal == "LONG":
            order_type = mt5.ORDER_TYPE_BUY

        elif signal == "SHORT":
            order_type = mt5.ORDER_TYPE_SELL

        else:
            print("[SIZING ERROR] Invalid signal.")
            return None

        one_lot_profit = mt5.order_calc_profit(
            order_type,
            self.symbol,
            1.0,
            float(entry_price),
            float(stop_price)
        )

        if one_lot_profit is None:
            print("[SIZING ERROR]", mt5.last_error())
            return None

        loss_per_lot = abs(float(one_lot_profit))

        if not math.isfinite(loss_per_lot) or loss_per_lot <= 0:
            print("[SIZING ERROR] Invalid loss calculation.")
            return None

        risk_budget = float(account.equity) * RISK_PER_TRADE
        raw_volume = risk_budget / loss_per_lot

        step = float(info.volume_step)
        min_volume = float(info.volume_min)
        max_volume = float(info.volume_max)

        volume = math.floor((raw_volume + 1e-12) / step) * step
        volume = min(volume, max_volume)

        decimals = self._volume_decimals(step)
        volume = round(volume, decimals)

        if volume < min_volume:
            print(
                f"[SIZING REJECTED] Calculated volume {raw_volume:.4f} "
                f"is below broker minimum {min_volume}."
            )
            return None

        estimated_loss = loss_per_lot * volume

        print("\n---------- POSITION SIZING ----------")
        print(f"Account equity: {account.equity:.2f}")
        print(f"Account currency: {account.currency}")
        print(f"Risk percentage: {RISK_PER_TRADE:.2%}")
        print(f"Risk budget: {risk_budget:.2f}")
        print(f"Entry price: {entry_price}")
        print(f"Stop price: {stop_price}")
        print(f"Estimated loss per 1 lot: {loss_per_lot:.2f}")
        print(f"Calculated volume: {volume:.{decimals}f}")
        print(f"Estimated position risk: {estimated_loss:.2f}")
        print("-------------------------------------\n")

        return volume

    def open_demo_position(
        self,
        signal,
        stop_distance,
        signal_level=None
    ):

        if self._demo_account() is None:
            return None

        if self.get_strategy_position() is not None:
            print("[ORDER BLOCKED] Position already exists.")
            return None

        tick = mt5.symbol_info_tick(self.symbol)
        info = mt5.symbol_info(self.symbol)

        if tick is None or info is None:
            print("[MT5 ERROR] Market price unavailable.")
            return None

        bid = float(tick.bid)
        ask = float(tick.ask)
        current_mid = (bid + ask) / 2

        # Reject a delayed signal if price has already
        # moved back through its Renko trigger.
        if signal_level is not None:

            if signal == "LONG" and current_mid < signal_level:

                print(
                    f"[ENTRY SKIPPED] LONG trigger {signal_level:.2f} "
                    f"was invalidated. Current price: {current_mid:.2f}"
                )
                return None

            if signal == "SHORT" and current_mid > signal_level:

                print(
                    f"[ENTRY SKIPPED] SHORT trigger {signal_level:.2f} "
                    f"was invalidated. Current price: {current_mid:.2f}"
                )
                return None

        digits = int(info.digits)

        if signal == "LONG":

            order_type = mt5.ORDER_TYPE_BUY
            entry_price = ask
            stop_price = entry_price - stop_distance

        elif signal == "SHORT":

            order_type = mt5.ORDER_TYPE_SELL
            entry_price = bid
            stop_price = entry_price + stop_distance

        else:
            return None

        stop_price = round(stop_price, digits)

        volume = self.calculate_volume(
            signal,
            entry_price,
            stop_price
        )

        if volume is None:
            return None

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self.symbol,
            "volume": volume,
            "type": order_type,
            "price": round(entry_price, digits),
            "sl": stop_price,
            "tp": 0.0,
            "deviation": ORDER_DEVIATION_POINTS,
            "magic": MAGIC_NUMBER,
            "comment": "PRINCIPIA_VERITAS_DEMO",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC
        }

        check = mt5.order_check(request)

        if check is None or check.retcode != 0:
            print("[ORDER CHECK FAILED]", check, mt5.last_error())
            return None

        result = mt5.order_send(request)

        if result is None:
            print("[ORDER ERROR]", mt5.last_error())
            return None

        if result.retcode not in (
            mt5.TRADE_RETCODE_DONE,
            mt5.TRADE_RETCODE_DONE_PARTIAL
        ):
            print("[ORDER REJECTED]", result.retcode, result.comment)
            return None

        position = self.get_strategy_position()

        if position is None:
            print("[WARNING] Order filled but position not found.")
            return result

        actual_entry = float(position.price_open)
        actual_stop = float(position.sl or 0.0)

        if actual_stop <= 0:
            print("[CRITICAL] Position opened without a server-side SL.")
            self.close_demo_position(position)
            return None

        if signal == "LONG":
            expected_stop = round(actual_entry - stop_distance, digits)
        else:
            expected_stop = round(actual_entry + stop_distance, digits)

        point = float(info.point)

        if abs(actual_stop - expected_stop) >= point:

            self.modify_stop_loss(position, expected_stop)

            position = self.get_strategy_position()

            if position is None or float(position.sl or 0.0) <= 0:

                print("[CRITICAL] Initial stop could not be verified.")

                if position is not None:
                    self.close_demo_position(position)

                return None

            actual_stop = float(position.sl)

        print(
            f"[DEMO POSITION OPENED] {signal} {self.symbol} | "
            f"Volume: {volume} | "
            f"Entry: {actual_entry:.{digits}f} | "
            f"SL: {actual_stop:.{digits}f}"
        )

        return result

    def modify_stop_loss(self, position, new_stop):

        if self._demo_account() is None:
            return False

        info = mt5.symbol_info(self.symbol)
        tick = mt5.symbol_info_tick(self.symbol)

        if info is None or tick is None:
            return False

        digits = int(info.digits)
        point = float(info.point)
        new_stop = round(float(new_stop), digits)

        current_stop = float(position.sl or 0.0)

        if position.type == mt5.POSITION_TYPE_BUY:

            if current_stop > 0 and new_stop <= current_stop:
                return True

            min_distance = max(
                int(info.trade_stops_level),
                int(info.trade_freeze_level)
            ) * point + point

            if new_stop >= float(tick.bid) - min_distance:

                print(
                    f"[SERVER SL DEFERRED] Desired LONG SL {new_stop} "
                    f"is too close to bid {tick.bid}. "
                    "Internal stop monitoring remains active."
                )
                return False

        else:

            if current_stop > 0 and new_stop >= current_stop:
                return True

            min_distance = max(
                int(info.trade_stops_level),
                int(info.trade_freeze_level)
            ) * point + point

            if new_stop <= float(tick.ask) + min_distance:

                print(
                    f"[SERVER SL DEFERRED] Desired SHORT SL {new_stop} "
                    f"is too close to ask {tick.ask}. "
                    "Internal stop monitoring remains active."
                )
                return False

        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": self.symbol,
            "position": int(position.ticket),
            "sl": new_stop,
            "tp": float(position.tp or 0.0),
            "magic": MAGIC_NUMBER,
            "comment": "PRINCIPIA_TRAILING_SL"
        }

        result = mt5.order_send(request)

        if result is None:
            print("[SL UPDATE FAILED]", mt5.last_error())
            return False

        if result.retcode != mt5.TRADE_RETCODE_DONE:
            print(
                "[SL UPDATE FAILED]",
                result.retcode,
                result.comment
            )
            return False

        print(
            f"[TRAILING STOP UPDATED] "
            f"Ticket: {position.ticket} | SL: {new_stop}"
        )

        return True

    def close_demo_position(self, position):

        if self._demo_account() is None:
            return False

        tick = mt5.symbol_info_tick(self.symbol)

        if tick is None:
            print("[CLOSE ERROR] Market price unavailable.")
            return False

        if position.type == mt5.POSITION_TYPE_BUY:

            close_type = mt5.ORDER_TYPE_SELL
            close_price = float(tick.bid)

        else:

            close_type = mt5.ORDER_TYPE_BUY
            close_price = float(tick.ask)

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self.symbol,
            "position": int(position.ticket),
            "volume": float(position.volume),
            "type": close_type,
            "price": close_price,
            "deviation": ORDER_DEVIATION_POINTS,
            "magic": MAGIC_NUMBER,
            "comment": "PRINCIPIA_EXIT",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC
        }

        check = mt5.order_check(request)

        if check is None or check.retcode != 0:
            print("[CLOSE CHECK FAILED]", check, mt5.last_error())
            return False

        result = mt5.order_send(request)

        if result is None:
            print("[CLOSE ERROR]", mt5.last_error())
            return False

        if result.retcode not in (
            mt5.TRADE_RETCODE_DONE,
            mt5.TRADE_RETCODE_DONE_PARTIAL
        ):
            print("[CLOSE REJECTED]", result.retcode, result.comment)
            return False

        remaining = self.get_strategy_position()

        if remaining is not None:
            print(
                "[CLOSE INCOMPLETE] Position remains open. "
                "No opposite position will be opened."
            )
            return False

        print(
            f"[DEMO POSITION CLOSED] "
            f"Ticket: {position.ticket} | "
            f"Price: {result.price}"
        )

        return True