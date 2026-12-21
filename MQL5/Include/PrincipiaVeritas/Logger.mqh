//+------------------------------------------------------------------+
//| Logger.mqh  -  tick / block CSV logs (main.py logging)           |
//| Files go to MQL5/Files (tester: the agent's MQL5/Files folder).  |
//+------------------------------------------------------------------+
#ifndef PV_LOGGER_MQH
#define PV_LOGGER_MQH

#include "RenkoEngine.mqh"

class CPVLogger
  {
private:
   int m_tick;
   int m_block;

public:
   CPVLogger() : m_tick(INVALID_HANDLE), m_block(INVALID_HANDLE) {}
   ~CPVLogger() { Close(); }

   void Open(bool saveTicks, bool saveBlocks, string tag)
     {
      if(saveTicks)
        {
         m_tick = FileOpen("PV_ticks_" + tag + ".csv", FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
         if(m_tick != INVALID_HANDLE) FileWrite(m_tick, "timestamp", "bid", "ask", "price");
        }
      if(saveBlocks)
        {
         m_block = FileOpen("PV_blocks_" + tag + ".csv", FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
         if(m_block != INVALID_HANDLE)
            FileWrite(m_block, "brick_size", "sequence", "open_price", "close_price", "direction", "timestamp");
        }
     }

   void Tick(const MqlTick &t, double price)
     {
      if(m_tick == INVALID_HANDLE) return;
      FileWrite(m_tick, (string)t.time_msc, DoubleToString(t.bid, _Digits),
                DoubleToString(t.ask, _Digits), DoubleToString(price, _Digits + 1));
     }

   void Block(double brick, const RenkoBlock &b)
     {
      if(m_block == INVALID_HANDLE) return;
      FileWrite(m_block, DoubleToString(brick, 2), b.sequence, DoubleToString(b.open_price, _Digits),
                DoubleToString(b.close_price, _Digits), b.direction == PV_BULLISH ? "BULLISH" : "BEARISH",
                (string)b.time_msc);
     }

   void Close()
     {
      if(m_tick  != INVALID_HANDLE) { FileClose(m_tick);  m_tick  = INVALID_HANDLE; }
      if(m_block != INVALID_HANDLE) { FileClose(m_block); m_block = INVALID_HANDLE; }
     }
  };

#endif
