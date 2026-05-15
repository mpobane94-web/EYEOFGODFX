# EYEOFGODFX - Enhanced Trading Bot

A production-ready Flask + MetaTrader5 trading bot with advanced position management, risk control, and trade logging.

## Features

### 🎯 Core Trading
- Webhook-based trade signal reception
- Automated BUY/SELL order execution
- Dynamic lot sizing based on account equity
- Configurable stop-loss and take-profit levels

### 🛡️ Risk Management
- **Daily Loss Limits**: Cap max daily losses (default 2% of balance)
- **Position Limits**: Max open positions (default 5)
- **Consecutive Loss Threshold**: Auto halt after N consecutive losses (default 3)
- **Max Position Size**: Per-trade size cap (default 1.0 lot)
- **Risk Per Trade**: Configurable risk allocation (default 1% of equity)

### 📊 Position Management
- Real-time position tracking with P&L
- Close individual positions by ticket
- Emergency close-all functionality
- Position exposure calculation

### 📈 Trade Logging & Analytics
- Persistent JSON-based trade history
- Trade statistics (win rate, total trades, today's trades)
- Timestamp logging for all trades
- Entry/exit price tracking

### 📡 API Endpoints

#### Trading
- `POST /webhook` - Execute trade signal (requires API key)
- `POST /close-position/<ticket>` - Close specific position
- `POST /close-all` - Close all open positions

#### Analytics
- `GET /positions` - List all open positions
- `GET /account` - Account balance/margin info
- `GET /stats` - Trading statistics
- `GET /health` - Bot health status

## Setup

### Installation
```bash
pip install -r requirements.txt
```

### Configuration

Set your API key:
```bash
export TRADING_BOT_API_KEY="your-secret-key-here"
```

Edit `RiskConfig()` in the code to customize risk limits:
```python
risk_config = RiskConfig(
    max_daily_loss_percent=2.0,      # Daily loss cap
    max_position_size=1.0,           # Max lot per trade
    max_open_positions=5,            # Concurrent positions
    risk_per_trade_percent=1.0,      # Risk % of equity
    max_consecutive_losses=3         # Consecutive loss threshold
)
```

### Running
```bash
python trading_bot_enhanced.py
```

The bot will:
1. Initialize MT5 connection
2. Start Flask API on `127.0.0.1:5000`
3. Log all activity to `trading_bot.log`
4. Persist trades to `trades_history.json`

## Usage Examples

### Execute Trade
```bash
curl -X POST http://127.0.0.1:5000/webhook \
  -H "Authorization: Bearer your-secret-key-here" \
  -H "Content-Type: application/json" \
  -d '{"action": "BUY"}'
```

### Get Open Positions
```bash
curl -X GET http://127.0.0.1:5000/positions \
  -H "Authorization: Bearer your-secret-key-here"
```

### Close Specific Position
```bash
curl -X POST http://127.0.0.1:5000/close-position/123456 \
  -H "Authorization: Bearer your-secret-key-here"
```

### Get Account Info
```bash
curl -X GET http://127.0.0.1:5000/account \
  -H "Authorization: Bearer your-secret-key-here"
```

### Get Trading Stats
```bash
curl -X GET http://127.0.0.1:5000/stats \
  -H "Authorization: Bearer your-secret-key-here"
```

### Emergency Close All
```bash
curl -X POST http://127.0.0.1:5000/close-all \
  -H "Authorization: Bearer your-secret-key-here" \
  -H "Content-Type: application/json" \
  -d '{"reason": "Risk limit exceeded"}'
```

## Logging

All activity is logged to:
- **Console**: Real-time output
- **File**: `trading_bot.log` (persistent)

Trade history saved to: `trades_history.json`

## Security

- ✅ API key authentication on all endpoints
- ✅ Localhost binding by default (edit host in `__main__`)
- ✅ Environment variable for API key
- ✅ Comprehensive audit logging

## Architecture

### Classes

**TradeLogger**: Manages persistent trade records
- `save_trade()` - Log executed trade
- `get_today_trades()` - Daily trade filter
- `get_stats()` - Win rate & statistics

**PositionManager**: Real-time position control
- `get_open_positions()` - List all positions
- `close_position()` - Close by ticket
- `close_all_positions()` - Emergency close
- `can_open_position()` - Check position limits

**RiskManager**: Risk constraint enforcement
- `check_daily_loss_limit()` - Validate daily loss cap
- `check_consecutive_losses()` - Validate loss threshold
- `can_trade()` - Comprehensive risk check
- `calculate_lot_size()` - Dynamic sizing

## Customization

### Adjust Risk Parameters
Edit `RiskConfig` initialization in `__main__`

### Change Stop-Loss/Take-Profit
Modify SL/TP calculation in `send_order()`:
```python
sl = price - 300*0.01  # -300 pips for BUY
tp = price + 600*0.01  # +600 pips for BUY
```

### Symbol
Change `SYMBOL = "XAUUSD"` at the top of the file

## Monitoring

Watch logs in real-time:
```bash
tail -f trading_bot.log
```

View trade history:
```bash
cat trades_history.json | jq '.'
```

## Error Handling

- MT5 connection errors logged and handled
- Invalid trades rejected with descriptive messages
- All exceptions caught and logged
- Graceful shutdown on SIGTERM

## Production Recommendations

1. **Use reverse proxy** (nginx/Caddy) with SSL
2. **Deploy on VPS** with stable connection
3. **Monitor bot health** with `GET /health`
4. **Set up alerts** on consecutive losses
5. **Regular backups** of `trades_history.json`
6. **Rate limit** webhook endpoint
7. **Use strong API keys** (min 32 characters)

## Troubleshooting

**MT5 fails to initialize**
- Check MetaTrader5 app is running
- Verify account credentials
- Check broker connection

**Orders not executing**
- Check API key is correct
- Verify symbol exists on broker
- Check account has sufficient margin
- Review `trading_bot.log` for errors

**Position manager returns empty**
- Confirm positions opened with magic `10001`
- Check symbol matches `SYMBOL` variable
- Verify MT5 connection is active

## License

Proprietary - EYEOFGODFX Trading Bot
