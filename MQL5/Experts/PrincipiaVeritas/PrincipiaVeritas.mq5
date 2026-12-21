//+------------------------------------------------------------------+
//| PrincipiaVeritas.mq5                                             |
//| MQL5 port of PRINCIPA-VERITAS (main.py, config.py, Renko engine, |
//| MT5 broker, market data, logging) for the MT5 Strategy Tester.   |
//| Daily risk manager intentionally NOT ported.                     |
//+------------------------------------------------------------------+
#property strict
#property version "1.10"

#include <PrincipiaVeritas/RenkoEngine.mqh>
#include <PrincipiaVeritas/MT5Broker.mqh>
#include <PrincipiaVeritas/Logger.mqh>

//--- config.py
input double InpBrickSize        = 3.0;       // BRICK_SIZE
input int    InpReversalBricks   = 2;          // REVERSAL_BRICKS (1 or 2)
input double InpInitialStopDist  = 6.0;       // INITIAL_STOP_DISTANCE
input double InpTrailingStopDist = 6.0;       // TRAILING_STOP_DISTANCE
input double InpRiskPerTrade     = 0.01;      // RISK_PER_TRADE (fraction of equity)
input long   InpMagic            = 20261210;  // MAGIC_NUMBER
input int    InpDeviationPoints  = 20;        // ORDER_DEVIATION_POINTS
input bool   InpSaveTicks        = false;     // SAVE_TICKS (huge in tester)
input bool   InpSaveBlocks       = true;      // Save Renko blocks CSV
input bool   InpVerbose          = false;     // Print each Renko block

CRenkoEngine engine;
CPVBroker    broker;
CPVLogger    logger;

double       virtualStop    = 0.0;   // 0 = none
bool         prevValid      = false;
PVPosition   prevPos;
bool         baselineReady  = false;

//--- helpers from main.py
bool StopWasHit(int dir, const MqlTick &t, double stop)
  {
   if(stop <= 0.0) return false;
   return (dir == PV_BULLISH) ? (t.bid <= stop) : (t.ask >= stop);
  }

bool IsMoreProtective(int dir, double newStop, double curStop)
  {
   if(curStop <= 0.0) return true;
   return (dir == PV_BULLISH) ? (newStop > curStop) : (newStop < curStop);
  }

// refresh prevPos / virtualStop after an entry attempt
void SyncAfterOpen()
  {
   PVPosition p;
   if(broker.GetPosition(p))
     {
      prevPos = p; prevValid = true;
      virtualStop = p.sl;
     }
   else
     {
      prevValid = false; virtualStop = 0.0;
     }
  }

//+------------------------------------------------------------------+
int OnInit()
  {
   if(!engine.Init(InpBrickSize, InpReversalBricks))
     {
      Print("Invalid brick size / reversal setting");
      return INIT_PARAMETERS_INCORRECT;
     }
   broker.Init(InpMagic, InpRiskPerTrade, InpDeviationPoints);

   PVPosition ex;
   if(broker.GetPosition(ex))
     {
      PrintFormat("Existing PRINCIPIA position %I64u detected. Close it first.", ex.ticket);
      return INIT_FAILED;
     }

   logger.Open(InpSaveTicks, InpSaveBlocks, TimeToString(TimeLocal(), TIME_DATE) + "_" + (string)GetTickCount());

   virtualStop = 0.0; prevValid = false; baselineReady = false;
   PrintFormat("PRINCIPIA VERITAS | %s | brick %.2f | reversal %d | initial stop %.2f | trail %.2f",
               _Symbol, InpBrickSize, InpReversalBricks, InpInitialStopDist, InpTrailingStopDist);
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   logger.Close();
   Print("PRINCIPIA VERITAS TERMINATED");
  }

//+------------------------------------------------------------------+
void OnTick()
  {
   MqlTick tick;
   if(!SymbolInfoTick(_Symbol, tick)) return;
   if(tick.bid <= 0.0 || tick.ask <= 0.0) return;

   const double price = (tick.bid + tick.ask) / 2.0;
   logger.Tick(tick, price);

   RenkoBlock blocks[];

   //--- 1. startup baseline from first quote
   if(!baselineReady)
     {
      engine.Update(price, tick.time_msc, blocks);
      baselineReady = true;
      PrintFormat("[STARTUP BASELINE] price %.2f | anchor %.2f | first LONG %.2f | first SHORT %.2f",
                  price, engine.anchor, engine.anchor + InpBrickSize, engine.anchor - InpBrickSize);
      return;
     }

   //--- 2. position / stop monitoring
   PVPosition pos;
   bool has = broker.GetPosition(pos);

   if(!has)
     {
      if(prevValid && broker.WasClosedByStop(prevPos.id))
        {
         int revDir = -prevPos.dir;
         Print("[BROKER STOP-LOSS DETECTED] Reversing.");
         if(!broker.OpenPosition(revDir, InpInitialStopDist))
           {
            prevValid = false; virtualStop = 0.0;
            Print("[REVERSAL ENTRY FAILED] Waiting for the next signal.");
            return;
           }
         SyncAfterOpen();
         has = broker.GetPosition(pos);
        }
      else
        {
         prevValid = false; virtualStop = 0.0;
        }
     }
   else
     {
      prevPos = pos; prevValid = true;
      if(virtualStop <= 0.0 && pos.sl > 0.0) virtualStop = pos.sl;

      if(StopWasHit(pos.dir, tick, virtualStop))
        {
         int revDir = -pos.dir;
         PrintFormat("[TRAILING STOP HIT] %.2f | closing and reversing", virtualStop);
         if(!broker.ClosePosition(pos)) return;
         prevValid = false; virtualStop = 0.0;
         if(!broker.OpenPosition(revDir, InpInitialStopDist))
           {
            Print("[REVERSAL ENTRY FAILED] Waiting for the next signal.");
            return;
           }
         SyncAfterOpen();
         has = broker.GetPosition(pos);
        }
     }

   //--- 3. Renko update
   int n = engine.Update(price, tick.time_msc, blocks);
   for(int i = 0; i < n; i++)
     {
      const RenkoBlock b = blocks[i];
      if(InpVerbose)
         PrintFormat("[%.1f$] %s: %.2f -> %.2f", InpBrickSize,
                     b.direction == PV_BULLISH ? "BULLISH" : "BEARISH", b.open_price, b.close_price);
      logger.Block(InpBrickSize, b);

      const int desired = b.direction;
      has = broker.GetPosition(pos);

      //--- no position: enter
      if(!has)
        {
         if(broker.OpenPosition(desired, InpInitialStopDist, b.close_price))
            SyncAfterOpen();
         continue;
        }

      //--- same direction: brick-by-brick trailing
      if(pos.dir == desired)
        {
         double cand = (pos.dir == PV_BULLISH) ? b.close_price - InpTrailingStopDist
                                               : b.close_price + InpTrailingStopDist;
         if(IsMoreProtective(pos.dir, cand, virtualStop))
           {
            virtualStop = cand;
            if(InpVerbose) PrintFormat("[RENKO TRAILING UPDATE] new stop %.2f", virtualStop);

            if(StopWasHit(pos.dir, tick, virtualStop))
              {
               int revDir = -pos.dir;
               Print("[TRAILING STOP ALREADY CROSSED] Reversing.");
               if(broker.ClosePosition(pos))
                 {
                  prevValid = false; virtualStop = 0.0;
                  if(broker.OpenPosition(revDir, InpInitialStopDist))
                     SyncAfterOpen();
                 }
               else
                  continue;
              }
            else
               broker.ModifyStopLoss(pos, virtualStop);
           }
        }
      //--- opposite direction: Renko reversal
      else
        {
         Print("[RENKO REVERSAL CONFIRMED] Closing and reversing.");
         if(broker.ClosePosition(pos))
           {
            prevValid = false; virtualStop = 0.0;
            if(broker.OpenPosition(desired, InpInitialStopDist, b.close_price))
               SyncAfterOpen();
           }
         else
            continue;
        }
     }

   //--- refresh tracking after all blocks on this tick
   has = broker.GetPosition(pos);
   if(!has)
     {
      prevValid = false; virtualStop = 0.0;
     }
   else
     {
      prevPos = pos; prevValid = true;
      if(pos.sl > 0.0 && virtualStop <= 0.0) virtualStop = pos.sl;
     }
  }
//+------------------------------------------------------------------+
