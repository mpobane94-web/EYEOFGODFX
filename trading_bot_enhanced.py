from flask import Flask, request, jsonify
from datetime import datetime
import MetaTrader5 as mt5
import logging
import json
import os
from dataclasses import dataclass, asdict
from typing import Optional, Dict, List
from enum import Enum

app = Flask(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('trading_bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ===== CONFIGURATION =====
SYMBOL = "XAUUSD"
API_KEY = os.getenv("TRADING_BOT_API_KEY", "your-secret-key")
TRADES_LOG_FILE = "trades_history.json"
CONFIG_FILE = "bot_config.json"

class RiskLevel(Enum):
    CONSERVATIVE = 0.5
    MODERATE = 1.0
    AGGRESSIVE = 2.0

@dataclass
class TradeRecord:
    """Data class for trade logging"""
    timestamp: str
    action: str
    symbol: str
    volume: float
    entry_price: float
    stop_loss: float
    take_profit: float
    order_id: int
    status: str
    comment: str

@dataclass
class RiskConfig:
    """Risk management configuration"""
    max_daily_loss_percent: float = 2.0
    max_position_size: float = 1.0
    max_open_positions: int = 5
    risk_per_trade_percent: float = 1.0
    max_consecutive_losses: int = 3

class TradeLogger:
    """Handles all trade logging and history"""
    
    def __init__(self, log_file: str):
        self.log_file = log_file
        self.load_history()
    
    def load_history(self) -> List[Dict]:
        """Load trade history from file"""
        if os.path.exists(self.log_file):
            try:
                with open(self.log_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Failed to load trade history: {str(e)}")
                return []
        return []
    
    def save_trade(self, trade: TradeRecord) -> bool:
        """Save trade to history"""
        try:
            history = self.load_history()
            history.append(asdict(trade))
            
            with open(self.log_file, 'w') as f:
                json.dump(history, f, indent=2)
            
            logger.info(f"Trade logged: {trade.action} {trade.volume} @ {trade.entry_price}")
            return True
        except Exception as e:
            logger.error(f"Failed to save trade: {str(e)}")
            return False
    
    def get_today_trades(self) -> List[Dict]:
        """Get today's trades"""
        today = datetime.now().strftime("%Y-%m-%d")
        history = self.load_history()
        return [t for t in history if t['timestamp'].startswith(today)]
    
    def get_stats(self) -> Dict:
        """Calculate trading statistics"""
        history = self.load_history()
        if not history:
            return {"total_trades": 0, "win_rate": 0, "total_pnl": 0}
        
        wins = len([t for t in history if t['status'] == 'closed_profit'])
        losses = len([t for t in history if t['status'] == 'closed_loss'])
        total = wins + losses
        
        return {
            "total_trades": total,
            "wins": wins,
            "losses": losses,
            "win_rate": (wins / total * 100) if total > 0 else 0,
            "today_trades": len(self.get_today_trades())
        }

class PositionManager:
    """Manages open positions and limits"""
    
    def __init__(self, risk_config: RiskConfig):
        self.risk_config = risk_config
    
    def get_open_positions(self) -> List[Dict]:
        """Get all open positions from MT5"""
        try:
            positions = mt5.positions_get(symbol=SYMBOL)
            if not positions:
                return []
            
            return [
                {
                    "ticket": p.ticket,
                    "symbol": p.symbol,
                    "type": "BUY" if p.type == 0 else "SELL",
                    "volume": p.volume,
                    "price_open": p.price_open,
                    "sl": p.sl,
                    "tp": p.tp,
                    "profit": p.profit,
                    "time": p.time
                }
                for p in positions
            ]
        except Exception as e:
            logger.error(f"Failed to get positions: {str(e)}")
            return []
    
    def get_position_count(self) -> int:
        """Count open positions"""
        return len(self.get_open_positions())
    
    def can_open_position(self) -> bool:
        """Check if new position can be opened"""
        count = self.get_position_count()
        if count >= self.risk_config.max_open_positions:
            logger.warning(f"Max positions reached: {count}/{self.risk_config.max_open_positions}")
            return False
        return True
    
    def get_total_exposure(self) -> float:
        """Get total volume exposure"""
        positions = self.get_open_positions()
        return sum(p['volume'] for p in positions)
    
    def close_position(self, ticket: int) -> bool:
        """Close a specific position"""
        try:
            position = mt5.positions_get(ticket=ticket)
            if not position:
                logger.warning(f"Position not found: {ticket}")
                return False
            
            pos = position[0]
            order_type = mt5.ORDER_TYPE_SELL if pos.type == 0 else mt5.ORDER_TYPE_BUY
            price = mt5.symbol_info_tick(SYMBOL).bid if pos.type == 0 else mt5.symbol_info_tick(SYMBOL).ask
            
            close_request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": SYMBOL,
                "volume": pos.volume,
                "type": order_type,
                "price": price,
                "position": ticket,
                "magic": 10001,
                "comment": "Position closed by bot"
            }
            
            result = mt5.order_send(close_request)
            
            if result.retcode == mt5.TRADE_RETCODE_DONE:
                logger.info(f"Position closed: {ticket} | P&L: {pos.profit}")
                return True
            else:
                logger.error(f"Failed to close position {ticket}: {result.comment}")
                return False
        except Exception as e:
            logger.error(f"Exception closing position: {str(e)}")
            return False
    
    def close_all_positions(self, reason: str = "Manual close") -> int:
        """Close all open positions"""
        positions = self.get_open_positions()
        closed = 0
        
        for pos in positions:
            if self.close_position(pos['ticket']):
                closed += 1
        
        logger.info(f"Closed {closed}/{len(positions)} positions - Reason: {reason}")
        return closed

class RiskManager:
    """Manages risk parameters and limits"""
    
    def __init__(self, config: RiskConfig):
        self.config = config
        self.trade_logger = TradeLogger(TRADES_LOG_FILE)
        self.position_manager = PositionManager(config)
    
    def get_account_info(self) -> Dict:
        """Get account information"""
        try:
            acc = mt5.account_info()
            return {
                "balance": acc.balance,
                "equity": acc.equity,
                "margin": acc.margin,
                "free_margin": acc.free_margin,
                "margin_level": acc.margin_level,
                "profit": acc.profit
            }
        except Exception as e:
            logger.error(f"Failed to get account info: {str(e)}")
            return {}
    
    def calculate_lot_size(self, pips_risk: float = 300) -> float:
        """Calculate lot size based on account equity and risk"""
        try:
            account = self.get_account_info()
            if not account or account['equity'] <= 0:
                logger.warning("Invalid account info for lot calculation")
                return 0.01
            
            pip_value = 10  # Adjust based on your broker
            risk_amount = (account['equity'] * self.config.risk_per_trade_percent) / 100
            lot = risk_amount / (pips_risk * pip_value)
            
            # Cap by max position size
            lot = min(lot, self.config.max_position_size)
            lot = max(0.01, round(lot, 2))
            
            logger.info(f"Calculated lot size: {lot} (risk: {risk_amount})")
            return lot
        except Exception as e:
            logger.error(f"Exception in lot calculation: {str(e)}")
            return 0.01
    
    def check_daily_loss_limit(self) -> bool:
        """Check if daily loss limit exceeded"""
        account = self.get_account_info()
        if not account or account['balance'] <= 0:
            return True
        
        today_trades = self.trade_logger.get_today_trades()
        today_loss = sum(t['entry_price'] - t['stop_loss'] for t in today_trades if t['action'] == 'BUY')
        
        max_loss = (account['balance'] * self.config.max_daily_loss_percent) / 100
        
        if today_loss >= max_loss:
            logger.warning(f"Daily loss limit reached: {today_loss} >= {max_loss}")
            return False
        return True
    
    def check_consecutive_losses(self) -> bool:
        """Check consecutive loss limit"""
        history = self.trade_logger.load_history()
        if not history:
            return True
        
        consecutive = 0
        for trade in reversed(history):
            if trade['status'] == 'closed_loss':
                consecutive += 1
            else:
                break
        
        if consecutive >= self.config.max_consecutive_losses:
            logger.warning(f"Consecutive loss limit reached: {consecutive}")
            return False
        return True
    
    def can_trade(self) -> bool:
        """Check all risk constraints"""
        checks = [
            ("Daily loss limit", self.check_daily_loss_limit()),
            ("Consecutive losses", self.check_consecutive_losses()),
            ("Position limit", self.position_manager.can_open_position()),
        ]
        
        all_ok = all(check[1] for check in checks)
        
        for check_name, result in checks:
            status = "✓" if result else "✗"
            logger.info(f"{status} {check_name}")
        
        return all_ok

# ===== MT5 INITIALIZATION =====
def init_mt5() -> bool:
    """Initialize MT5 connection"""
    try:
        if not mt5.initialize():
            logger.error("MT5 initialization failed")
            return False
        logger.info("MT5 initialized successfully")
        return True
    except Exception as e:
        logger.error(f"Exception during MT5 init: {str(e)}")
        return False

def shutdown_mt5():
    """Shutdown MT5 connection"""
    try:
        mt5.shutdown()
        logger.info("MT5 shutdown")
    except Exception as e:
        logger.error(f"Exception during MT5 shutdown: {str(e)}")

# ===== GLOBAL INSTANCES =====
risk_config = RiskConfig()
risk_manager = RiskManager(risk_config)

# ===== ORDER EXECUTION =====
def send_order(action: str) -> Dict:
    """Execute a trading order"""
    try:
        # Validate action
        if action.upper() not in ["BUY", "SELL"]:
            logger.warning(f"Invalid action: {action}")
            return {"status": "error", "message": "Invalid action"}
        
        action = action.upper()
        
        # Check risk constraints
        if not risk_manager.can_trade():
            return {
                "status": "error",
                "message": "Risk limits exceeded - trading halted",
                "limits": risk_manager.position_manager.get_open_positions()
            }
        
        # Get price
        tick = mt5.symbol_info_tick(SYMBOL)
        if not tick:
            logger.error(f"Failed to get tick for {SYMBOL}")
            return {"status": "error", "message": "Failed to get price"}
        
        price = tick.ask if action == "BUY" else tick.bid
        
        # Calculate position parameters
        lot = risk_manager.calculate_lot_size()
        sl = price - 300*0.01 if action == "BUY" else price + 300*0.01
        tp = price + 600*0.01 if action == "BUY" else price - 600*0.01
        
        # Prepare order
        order_request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": SYMBOL,
            "volume": lot,
            "type": mt5.ORDER_TYPE_BUY if action == "BUY" else mt5.ORDER_TYPE_SELL,
            "price": price,
            "sl": sl,
            "tp": tp,
            "deviation": 10,
            "magic": 10001,
            "comment": "VPS AI BOT"
        }
        
        # Send order
        result = mt5.order_send(order_request)
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.error(f"Order failed: {result.comment}")
            return {"status": "error", "message": result.comment, "retcode": result.retcode}
        
        # Log trade
        trade = TradeRecord(
            timestamp=datetime.now().isoformat(),
            action=action,
            symbol=SYMBOL,
            volume=lot,
            entry_price=price,
            stop_loss=sl,
            take_profit=tp,
            order_id=result.order,
            status="open",
            comment="Order executed"
        )
        
        risk_manager.trade_logger.save_trade(trade)
        
        logger.info(f"✓ Order executed: {action} {lot} @ {price}")
        return {
            "status": "executed",
            "order_id": result.order,
            "action": action,
            "volume": lot,
            "price": price,
            "sl": sl,
            "tp": tp
        }
        
    except Exception as e:
        logger.error(f"Exception in send_order: {str(e)}")
        return {"status": "error", "message": str(e)}

# ===== API ENDPOINTS =====
@app.route('/webhook', methods=['POST'])
def webhook():
    """Main webhook endpoint for trade signals"""
    try:
        # Validate API key
        auth_header = request.headers.get('Authorization', '')
        if auth_header != f"Bearer {API_KEY}":
            return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
        data = request.get_json()
        if not data:
            return jsonify({"status": "error", "message": "No JSON data"}), 400
        
        action = data.get("action", "").upper()
        result = send_order(action)
        
        status_code = 200 if result["status"] == "executed" else 400
        return jsonify(result), status_code
        
    except Exception as e:
        logger.error(f"Webhook error: {str(e)}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/positions', methods=['GET'])
def get_positions():
    """Get all open positions"""
    try:
        auth_header = request.headers.get('Authorization', '')
        if auth_header != f"Bearer {API_KEY}":
            return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
        positions = risk_manager.position_manager.get_open_positions()
        return jsonify({
            "status": "success",
            "count": len(positions),
            "positions": positions
        }), 200
    except Exception as e:
        logger.error(f"Get positions error: {str(e)}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/close-position/<int:ticket>', methods=['POST'])
def close_position(ticket: int):
    """Close a specific position"""
    try:
        auth_header = request.headers.get('Authorization', '')
        if auth_header != f"Bearer {API_KEY}":
            return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
        success = risk_manager.position_manager.close_position(ticket)
        return jsonify({
            "status": "success" if success else "error",
            "message": "Position closed" if success else "Failed to close position",
            "ticket": ticket
        }), 200 if success else 400
    except Exception as e:
        logger.error(f"Close position error: {str(e)}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/close-all', methods=['POST'])
def close_all():
    """Close all open positions"""
    try:
        auth_header = request.headers.get('Authorization', '')
        if auth_header != f"Bearer {API_KEY}":
            return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
        reason = request.get_json().get("reason", "Manual close")
        closed = risk_manager.position_manager.close_all_positions(reason)
        
        return jsonify({
            "status": "success",
            "message": f"Closed {closed} positions",
            "closed_count": closed
        }), 200
    except Exception as e:
        logger.error(f"Close all error: {str(e)}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/account', methods=['GET'])
def get_account():
    """Get account information"""
    try:
        auth_header = request.headers.get('Authorization', '')
        if auth_header != f"Bearer {API_KEY}":
            return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
        account = risk_manager.get_account_info()
        return jsonify({
            "status": "success",
            "account": account
        }), 200
    except Exception as e:
        logger.error(f"Get account error: {str(e)}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/stats', methods=['GET'])
def get_stats():
    """Get trading statistics"""
    try:
        auth_header = request.headers.get('Authorization', '')
        if auth_header != f"Bearer {API_KEY}":
            return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
        stats = risk_manager.trade_logger.get_stats()
        account = risk_manager.get_account_info()
        
        return jsonify({
            "status": "success",
            "statistics": stats,
            "account": account
        }), 200
    except Exception as e:
        logger.error(f"Get stats error: {str(e)}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "positions": risk_manager.position_manager.get_position_count()
    }), 200

@app.teardown_appcontext
def close_connection(exception):
    """Cleanup on app shutdown"""
    shutdown_mt5()

if __name__ == "__main__":
    if init_mt5():
        logger.info("Starting Trading Bot API")
        app.run(host="127.0.0.1", port=5000, debug=False)
    else:
        logger.error("Failed to start - MT5 initialization failed")
