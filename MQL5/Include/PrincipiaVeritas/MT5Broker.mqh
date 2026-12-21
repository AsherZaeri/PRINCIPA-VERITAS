//+------------------------------------------------------------------+
//| MT5Broker.mqh  -  port of execution/mt5_demo_broker.py           |
//+------------------------------------------------------------------+
#ifndef PV_MT5_BROKER_MQH
#define PV_MT5_BROKER_MQH

#include <Trade/Trade.mqh>
#include "RenkoEngine.mqh"

struct PVPosition
  {
   ulong  ticket;
   ulong  id;          // POSITION_IDENTIFIER
   int    dir;         // PV_BULLISH / PV_BEARISH
   double sl;
   double tp;
   double volume;
   double price_open;
  };

class CPVBroker
  {
private:
   CTrade m_trade;
   long   m_magic;
   double m_riskPerTrade;
   int    m_deviation;

   int VolumeDecimals(double step)
     {
      int d = 0;
      while(d < 8 && MathAbs(step * MathPow(10, d) - MathRound(step * MathPow(10, d))) > 1e-9) d++;
      return d;
     }

public:
   void Init(long magic, double risk, int deviation)
     {
      m_magic = magic; m_riskPerTrade = risk; m_deviation = deviation;
      m_trade.SetExpertMagicNumber(magic);
      m_trade.SetDeviationInPoints(deviation);
      m_trade.SetTypeFillingBySymbol(_Symbol);
      m_trade.SetAsyncMode(false);
     }

   //--- get_strategy_position()
   bool GetPosition(PVPosition &p)
     {
      int found = 0;
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         ulong tk = PositionGetTicket(i);
         if(tk == 0) continue;
         if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
         if(PositionGetInteger(POSITION_MAGIC) != m_magic) continue;
         found++;
         p.ticket     = tk;
         p.id         = (ulong)PositionGetInteger(POSITION_IDENTIFIER);
         p.dir        = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY) ? PV_BULLISH : PV_BEARISH;
         p.sl         = PositionGetDouble(POSITION_SL);
         p.tp         = PositionGetDouble(POSITION_TP);
         p.volume     = PositionGetDouble(POSITION_VOLUME);
         p.price_open = PositionGetDouble(POSITION_PRICE_OPEN);
        }
      if(found > 1) Print("[WARNING] Multiple strategy positions found.");
      return found > 0;
     }

   //--- calculate_volume(): risk RISK_PER_TRADE of equity between entry and stop
   double CalculateVolume(int dir, double entry, double stop)
     {
      ENUM_ORDER_TYPE ot = (dir == PV_BULLISH) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
      double profit = 0.0;
      if(!OrderCalcProfit(ot, _Symbol, 1.0, entry, stop, profit)) return 0.0;
      double lossPerLot = MathAbs(profit);
      if(lossPerLot <= 0.0 || !MathIsValidNumber(lossPerLot)) return 0.0;

      double raw  = AccountInfoDouble(ACCOUNT_EQUITY) * m_riskPerTrade / lossPerLot;
      double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
      double vmin = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
      double vmax = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
      double vol  = MathFloor((raw + 1e-12) / step) * step;
      vol = MathMin(vol, vmax);
      vol = NormalizeDouble(vol, VolumeDecimals(step));
      if(vol < vmin)
        {
         PrintFormat("[RISK] Volume %.4f below minimum %.4f. Trade skipped.", vol, vmin);
         return 0.0;
        }
      return vol;
     }

   //--- modify_stop_loss()
   bool ModifyStopLoss(const PVPosition &p, double newStop)
     {
      newStop = NormalizeDouble(newStop, _Digits);
      double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      double minDist = (double)MathMax(SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL),
                                       SymbolInfoInteger(_Symbol, SYMBOL_TRADE_FREEZE_LEVEL)) * _Point + _Point;
      if(p.dir == PV_BULLISH)
        {
         if(p.sl > 0 && newStop <= p.sl) return true;
         if(newStop >= bid - minDist) return false;   // too close: internal stop keeps watching
        }
      else
        {
         if(p.sl > 0 && newStop >= p.sl) return true;
         if(newStop <= ask + minDist) return false;
        }
      if(!m_trade.PositionModify(p.ticket, newStop, p.tp))
        {
         PrintFormat("[SL UPDATE FAILED] %u %s", m_trade.ResultRetcode(), m_trade.ResultComment());
         return false;
        }
      return true;
     }

   //--- close_demo_position()
   bool ClosePosition(const PVPosition &p)
     {
      if(!m_trade.PositionClose(p.ticket, m_deviation)) return false;
      uint rc = m_trade.ResultRetcode();
      if(rc != TRADE_RETCODE_DONE && rc != TRADE_RETCODE_DONE_PARTIAL) return false;
      PVPosition rem;
      if(GetPosition(rem)) { Print("[CLOSE INCOMPLETE] Position remains open."); return false; }
      return true;
     }

   //--- open_demo_position(); signalLevel<=0 means "no delayed-signal check"
   bool OpenPosition(int dir, double stopDist, double signalLevel = 0.0)
     {
      PVPosition ex;
      if(GetPosition(ex)) return false;

      double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      double mid = (bid + ask) / 2.0;

      if(signalLevel > 0.0)
        {
         if(dir == PV_BULLISH && mid < signalLevel) { Print("[SIGNAL REJECTED] Price moved back below trigger."); return false; }
         if(dir == PV_BEARISH && mid > signalLevel) { Print("[SIGNAL REJECTED] Price moved back above trigger."); return false; }
        }

      double entry = (dir == PV_BULLISH) ? ask : bid;
      double stop  = NormalizeDouble((dir == PV_BULLISH) ? entry - stopDist : entry + stopDist, _Digits);
      double vol   = CalculateVolume(dir, entry, stop);
      if(vol <= 0.0) return false;

      double px = NormalizeDouble(entry, _Digits);
      bool ok = (dir == PV_BULLISH) ? m_trade.Buy(vol, _Symbol, px, stop, 0.0, "PRINCIPIA_VERITAS")
                                    : m_trade.Sell(vol, _Symbol, px, stop, 0.0, "PRINCIPIA_VERITAS");
      if(!ok) { PrintFormat("[ORDER FAILED] %u %s", m_trade.ResultRetcode(), m_trade.ResultComment()); return false; }
      uint rc = m_trade.ResultRetcode();
      if(rc != TRADE_RETCODE_DONE && rc != TRADE_RETCODE_DONE_PARTIAL) return false;

      //--- verify stop; re-anchor it to the actual fill price
      PVPosition p;
      if(!GetPosition(p)) return true;
      if(p.sl <= 0.0) { ClosePosition(p); return false; }
      double expected = NormalizeDouble((dir == PV_BULLISH) ? p.price_open - stopDist : p.price_open + stopDist, _Digits);
      if(MathAbs(p.sl - expected) >= _Point)
        {
         ModifyStopLoss(p, expected);
         if(!GetPosition(p) || p.sl <= 0.0)
           {
            if(GetPosition(p)) ClosePosition(p);
            return false;
           }
        }
      return true;
     }

   //--- was_position_closed_by_stop(position_identifier)
   bool WasClosedByStop(ulong positionId)
     {
      if(!HistorySelectByPosition(positionId)) return false;
      bool found = false;
      long bestMsc = -1, bestReason = -1;
      for(int i = 0; i < HistoryDealsTotal(); i++)
        {
         ulong d = HistoryDealGetTicket(i);
         if(d == 0) continue;
         if(HistoryDealGetInteger(d, DEAL_ENTRY) != DEAL_ENTRY_OUT) continue;
         long msc = HistoryDealGetInteger(d, DEAL_TIME_MSC);
         if(!found || msc >= bestMsc)
           {
            found = true;
            bestMsc = msc;
            bestReason = HistoryDealGetInteger(d, DEAL_REASON);
           }
        }
      return found && bestReason == DEAL_REASON_SL;
     }
  };

#endif
