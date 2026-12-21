//+------------------------------------------------------------------+
//| RenkoEngine.mqh  -  port of mathematics/renko_engine.py          |
//+------------------------------------------------------------------+
#ifndef PV_RENKO_ENGINE_MQH
#define PV_RENKO_ENGINE_MQH

#define PV_BULLISH  1
#define PV_BEARISH -1

struct RenkoBlock
  {
   int    sequence;
   double open_price;
   double close_price;
   int    direction;
   long   time_msc;
  };

class CRenkoEngine
  {
private:
   double m_brick;
   int    m_rev;
   bool   m_ready;
   double m_lastClose;
   int    m_dir;
   int    m_seq;

   void Add(RenkoBlock &out[], double o, double c, int d, long t)
     {
      m_seq++;
      int n = ArraySize(out);
      ArrayResize(out, n + 1);
      out[n].sequence    = m_seq;
      out[n].open_price  = o;
      out[n].close_price = c;
      out[n].direction   = d;
      out[n].time_msc    = t;
      m_lastClose = c;
     }

public:
   double anchor;

   bool Init(double brick, int reversal)
     {
      if(brick <= 0.0 || (reversal != 1 && reversal != 2))
         return false;
      m_brick = brick;  m_rev = reversal;
      m_ready = false;  m_dir = 0;  m_seq = 0;
      anchor = 0.0;     m_lastClose = 0.0;
      return true;
     }

   //--- returns number of new blocks written to out[]
   int Update(double price, long time_msc, RenkoBlock &out[])
     {
      ArrayResize(out, 0);
      if(!m_ready)
        {
         anchor = MathFloor(price);
         m_lastClose = anchor;
         m_ready = true;
         return 0;
        }
      const double b  = m_brick;
      const double rv = m_rev * b;
      while(true)
        {
         if(m_dir == 0)
           {
            if(price >= m_lastClose + b) { Add(out, m_lastClose, m_lastClose + b, PV_BULLISH, time_msc); m_dir = PV_BULLISH; continue; }
            if(price <= m_lastClose - b) { Add(out, m_lastClose, m_lastClose - b, PV_BEARISH, time_msc); m_dir = PV_BEARISH; continue; }
            break;
           }
         if(m_dir == PV_BULLISH)
           {
            if(price >= m_lastClose + b)  { Add(out, m_lastClose, m_lastClose + b, PV_BULLISH, time_msc); continue; }
            if(price <= m_lastClose - rv) { Add(out, m_lastClose - b, m_lastClose - rv, PV_BEARISH, time_msc); m_dir = PV_BEARISH; continue; }
           }
         else
           {
            if(price <= m_lastClose - b)  { Add(out, m_lastClose, m_lastClose - b, PV_BEARISH, time_msc); continue; }
            if(price >= m_lastClose + rv) { Add(out, m_lastClose + b, m_lastClose + rv, PV_BULLISH, time_msc); m_dir = PV_BULLISH; continue; }
           }
         break;
        }
      return ArraySize(out);
     }
  };

#endif
