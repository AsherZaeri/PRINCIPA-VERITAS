from execution.mt5_demo_broker import MT5DemoBroker

broker = MT5DemoBroker("XAUUSD")

if broker.connect():
    print(broker.get_account_info())
    print(broker.get_current_price())
    broker.disconnect()