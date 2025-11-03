# Live Options Trading Bot with Complete Order Management System
# Integrates with Robinhood, TradingView, Google Sheets, and Real-time Options Data

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
import json
import asyncio
import aiohttp
from decimal import Decimal
import robin_stocks.robinhood as rh
import yfinance as yf
from google.oauth2 import service_account
from googleapiclient.discovery import build
import gspread
from gspread_dataframe import set_with_dataframe, get_as_dataframe
import redis
import pickle
from collections import defaultdict
import websocket
import threading
import queue

# ==================== OPTIONS DATA STRUCTURES ====================

@dataclass
class OptionContract:
    """Detailed options contract information"""
    symbol: str
    underlying: str
    strike: float
    expiration: datetime
    contract_type: str  # 'call' or 'put'
    bid: float
    ask: float
    last: float
    volume: int
    open_interest: int
    implied_volatility: float
    delta: float
    gamma: float
    theta: float
    vega: float
    bid_size: int
    ask_size: int
    in_the_money: bool
    contract_id: str
    
    @property
    def mid_price(self) -> float:
        """Calculate mid price"""
        return (self.bid + self.ask) / 2
    
    @property
    def spread(self) -> float:
        """Calculate bid-ask spread"""
        return self.ask - self.bid
    
    @property
    def spread_percentage(self) -> float:
        """Spread as percentage of mid price"""
        if self.mid_price > 0:
            return (self.spread / self.mid_price) * 100
        return 0

@dataclass
class LiveOrder:
    """Live order tracking"""
    order_id: str
    symbol: str
    contract: OptionContract
    order_type: str  # 'BTO', 'STC', 'STO', 'BTC'
    position_type: str  # 'call' or 'put'
    quantity: int
    order_price: float
    limit_price: float
    stop_loss: Optional[float]
    take_profit_targets: List[float]
    status: str  # 'pending', 'filled', 'partial', 'cancelled', 'rejected'
    filled_quantity: int
    average_fill_price: float
    timestamp: datetime
    expiry_time: Optional[datetime]  # For time-limited orders
    setup_grade: str  # 'A', 'B', 'C'
    strategy_name: str
    risk_amount: float
    notes: str
    
    def update_status(self, new_status: str, fill_qty: int = 0, fill_price: float = 0):
        """Update order status"""
        self.status = new_status
        if fill_qty > 0:
            # Update average fill price
            total_value = (self.filled_quantity * self.average_fill_price) + (fill_qty * fill_price)
            self.filled_quantity += fill_qty
            self.average_fill_price = total_value / self.filled_quantity if self.filled_quantity > 0 else 0

@dataclass 
class Position:
    """Active position tracking"""
    position_id: str
    symbol: str
    contract: OptionContract
    quantity: int
    entry_price: float
    current_price: float
    stop_loss: float
    take_profit_targets: List[float]
    partial_exits: Dict[float, int]  # {price: quantity}
    entry_time: datetime
    setup_grade: str
    strategy_name: str
    unrealized_pnl: float
    realized_pnl: float
    max_profit: float
    max_drawdown: float
    status: str  # 'open', 'partial_close', 'closed'
    close_reason: Optional[str]  # 'target', 'stop', 'manual', 'expiry'
    
    def update_price(self, new_price: float):
        """Update current price and P&L"""
        self.current_price = new_price
        self.unrealized_pnl = (new_price - self.entry_price) * self.quantity * 100
        
        # Track max profit/drawdown
        if self.unrealized_pnl > self.max_profit:
            self.max_profit = self.unrealized_pnl
        if self.unrealized_pnl < self.max_drawdown:
            self.max_drawdown = self.unrealized_pnl

# ==================== LIVE OPTIONS DATA FEED ====================

class OptionsDataFeed:
    """Real-time options data feed manager"""
    
    def __init__(self, broker_api):
        self.broker = broker_api
        self.subscriptions = {}
        self.callbacks = defaultdict(list)
        self.ws = None
        self.data_queue = queue.Queue()
        
    async def get_option_chain(self, symbol: str, expiry_range_days: int = 45) -> Dict:
        """Get complete option chain for symbol"""
        try:
            # Using yfinance for backup/comparison
            ticker = yf.Ticker(symbol)
            expirations = ticker.options
            
            # Filter expirations within range
            today = datetime.now()
            max_expiry = today + timedelta(days=expiry_range_days)
            
            chains = {}
            for exp_date_str in expirations:
                exp_date = datetime.strptime(exp_date_str, '%Y-%m-%d')
                if exp_date <= max_expiry:
                    chain = ticker.option_chain(exp_date_str)
                    chains[exp_date_str] = {
                        'calls': self._process_option_data(chain.calls, 'call', symbol, exp_date),
                        'puts': self._process_option_data(chain.puts, 'put', symbol, exp_date)
                    }
            
            return chains
        except Exception as e:
            print(f"Error fetching option chain: {e}")
            return {}
    
    def _process_option_data(self, df: pd.DataFrame, contract_type: str, 
                            symbol: str, expiry: datetime) -> List[OptionContract]:
        """Process raw option data into OptionContract objects"""
        contracts = []
        
        for _, row in df.iterrows():
            contract = OptionContract(
                symbol=row.get('contractSymbol', ''),
                underlying=symbol,
                strike=float(row.get('strike', 0)),
                expiration=expiry,
                contract_type=contract_type,
                bid=float(row.get('bid', 0)),
                ask=float(row.get('ask', 0)),
                last=float(row.get('lastPrice', 0)),
                volume=int(row.get('volume', 0)),
                open_interest=int(row.get('openInterest', 0)),
                implied_volatility=float(row.get('impliedVolatility', 0)),
                delta=float(row.get('delta', 0) if 'delta' in row else 0),
                gamma=float(row.get('gamma', 0) if 'gamma' in row else 0),
                theta=float(row.get('theta', 0) if 'theta' in row else 0),
                vega=float(row.get('vega', 0) if 'vega' in row else 0),
                bid_size=int(row.get('bidSize', 0) if 'bidSize' in row else 0),
                ask_size=int(row.get('askSize', 0) if 'askSize' in row else 0),
                in_the_money=row.get('inTheMoney', False),
                contract_id=row.get('contractSymbol', '')
            )
            contracts.append(contract)
        
        return contracts
    
    async def find_optimal_contract(self, symbol: str, contract_type: str, 
                                   target_delta: float = 0.3, 
                                   min_volume: int = 10,
                                   max_spread_pct: float = 10) -> Optional[OptionContract]:
        """Find optimal contract based on criteria"""
        chains = await self.get_option_chain(symbol)
        
        candidates = []
        for expiry, chain_data in chains.items():
            contracts = chain_data['calls'] if contract_type == 'call' else chain_data['puts']
            
            for contract in contracts:
                # Apply filters
                if (abs(contract.delta - target_delta) < 0.1 and
                    contract.volume >= min_volume and
                    contract.spread_percentage <= max_spread_pct):
                    candidates.append(contract)
        
        # Sort by volume and tightest spread
        if candidates:
            candidates.sort(key=lambda x: (x.spread_percentage, -x.volume))
            return candidates[0]
        
        return None
    
    def subscribe_to_quotes(self, contracts: List[str], callback):
        """Subscribe to real-time quotes for contracts"""
        for contract in contracts:
            self.callbacks[contract].append(callback)
            self.subscriptions[contract] = True
        
        # Start WebSocket if not running
        if not self.ws:
            self._start_websocket()
    
    def _start_websocket(self):
        """Start WebSocket connection for real-time data"""
        # This would connect to your broker's WebSocket API
        pass

# ==================== ROBINHOOD OPTIONS INTEGRATION ====================

class RobinhoodOptionsAPI:
    """Enhanced Robinhood API for options trading"""
    
    def __init__(self, username: str, password: str):
        self.username = username
        self.password = password
        self.authenticated = False
        self.positions = {}
        self.orders = {}
        
    async def authenticate(self):
        """Authenticate with Robinhood"""
        try:
            rh.login(self.username, self.password)
            self.authenticated = True
            return True
        except Exception as e:
            print(f"Authentication failed: {e}")
            return False
    
    async def place_option_order(self, order: LiveOrder) -> Dict:
        """Place options order with Robinhood"""
        if not self.authenticated:
            await self.authenticate()
        
        try:
            # Determine order side and position effect
            if order.order_type == 'BTO':  # Buy to Open
                side = 'buy'
                position_effect = 'open'
            elif order.order_type == 'STC':  # Sell to Close
                side = 'sell'
                position_effect = 'close'
            elif order.order_type == 'STO':  # Sell to Open
                side = 'sell'
                position_effect = 'open'
            else:  # BTC - Buy to Close
                side = 'buy'
                position_effect = 'close'
            
            # Place the order
            response = rh.orders.order_option(
                symbol=order.contract.underlying,
                quantity=order.quantity,
                strike=order.contract.strike,
                expiration_date=order.contract.expiration.strftime('%Y-%m-%d'),
                option_type=order.position_type,
                order_type='limit',
                trigger='immediate',
                side=side,
                position_effect=position_effect,
                limit_price=order.limit_price,
                time_in_force='day'
            )
            
            if response:
                order.order_id = response.get('id', '')
                order.status = 'pending'
                self.orders[order.order_id] = order
                
            return response
            
        except Exception as e:
            print(f"Error placing order: {e}")
            return {'error': str(e)}
    
    async def cancel_order(self, order_id: str) -> bool:
        """Cancel an options order"""
        try:
            result = rh.orders.cancel_option_order(order_id)
            if order_id in self.orders:
                self.orders[order_id].status = 'cancelled'
            return True
        except Exception as e:
            print(f"Error cancelling order: {e}")
            return False
    
    async def modify_order(self, order_id: str, new_limit: float) -> bool:
        """Modify limit price of existing order"""
        try:
            # Cancel and replace
            if await self.cancel_order(order_id):
                if order_id in self.orders:
                    old_order = self.orders[order_id]
                    old_order.limit_price = new_limit
                    return await self.place_option_order(old_order)
            return False
        except Exception as e:
            print(f"Error modifying order: {e}")
            return False
    
    async def get_positions(self) -> List[Position]:
        """Get all open options positions"""
        try:
            positions_data = rh.options.get_open_option_positions()
            positions = []
            
            for pos_data in positions_data:
                # Create Position object from data
                position = self._parse_position_data(pos_data)
                if position:
                    positions.append(position)
                    self.positions[position.position_id] = position
            
            return positions
        except Exception as e:
            print(f"Error fetching positions: {e}")
            return []
    
    def _parse_position_data(self, data: Dict) -> Optional[Position]:
        """Parse Robinhood position data into Position object"""
        # Implementation specific to Robinhood's response format
        try:
            # Extract contract details
            contract = OptionContract(
                symbol=data.get('chain_symbol', ''),
                underlying=data.get('underlying', ''),
                strike=float(data.get('strike_price', 0)),
                expiration=datetime.strptime(data.get('expiration_date', ''), '%Y-%m-%d'),
                contract_type=data.get('type', ''),
                bid=0, ask=0, last=0, volume=0, open_interest=0,
                implied_volatility=0, delta=0, gamma=0, theta=0, vega=0,
                bid_size=0, ask_size=0, in_the_money=False,
                contract_id=data.get('id', '')
            )
            
            position = Position(
                position_id=data.get('id', ''),
                symbol=data.get('chain_symbol', ''),
                contract=contract,
                quantity=int(float(data.get('quantity', 0))),
                entry_price=float(data.get('average_price', 0)) / 100,
                current_price=0,
                stop_loss=0,
                take_profit_targets=[],
                partial_exits={},
                entry_time=datetime.now(),
                setup_grade='',
                strategy_name='',
                unrealized_pnl=0,
                realized_pnl=0,
                max_profit=0,
                max_drawdown=0,
                status='open',
                close_reason=None
            )
            
            return position
        except Exception as e:
            print(f"Error parsing position: {e}")
            return None

# ==================== GOOGLE SHEETS BACKEND ====================

class GoogleSheetsTracker:
    """Google Sheets integration for trade tracking"""
    
    def __init__(self, credentials_file: str, spreadsheet_name: str):
        self.creds = service_account.Credentials.from_service_account_file(
            credentials_file,
            scopes=['https://www.googleapis.com/auth/spreadsheets',
                   'https://www.googleapis.com/auth/drive']
        )
        self.client = gspread.authorize(self.creds)
        self.spreadsheet = self.client.open(spreadsheet_name)
        self._initialize_sheets()
    
    def _initialize_sheets(self):
        """Initialize required sheets if they don't exist"""
        required_sheets = [
            'Live_Orders',
            'Positions', 
            'Trade_History',
            'Performance',
            'Risk_Metrics',
            'Daily_Summary',
            'Strategy_Analysis'
        ]
        
        existing_sheets = [sheet.title for sheet in self.spreadsheet.worksheets()]
        
        for sheet_name in required_sheets:
            if sheet_name not in existing_sheets:
                self.spreadsheet.add_worksheet(title=sheet_name, rows=1000, cols=30)
                self._setup_sheet_headers(sheet_name)
    
    def _setup_sheet_headers(self, sheet_name: str):
        """Setup headers for each sheet"""
        headers = {
            'Live_Orders': [
                'Order_ID', 'Timestamp', 'Symbol', 'Contract', 'Type', 'Strike', 
                'Expiry', 'Quantity', 'Order_Type', 'Limit_Price', 'Status', 
                'Filled_Qty', 'Avg_Fill', 'Setup_Grade', 'Strategy', 'Risk_Amount',
                'Stop_Loss', 'Target_1', 'Target_2', 'Target_3', 'Notes'
            ],
            'Positions': [
                'Position_ID', 'Symbol', 'Contract', 'Type', 'Strike', 'Expiry',
                'Quantity', 'Entry_Price', 'Current_Price', 'Entry_Time', 
                'Unrealized_PnL', 'Realized_PnL', 'Max_Profit', 'Max_DD',
                'Stop_Loss', 'Target_1', 'Target_2', 'Target_3', 'Status',
                'Setup_Grade', 'Strategy', 'Days_Held'
            ],
            'Trade_History': [
                'Trade_ID', 'Close_Time', 'Symbol', 'Contract_Type', 'Strike',
                'Expiry', 'Quantity', 'Entry_Price', 'Exit_Price', 'Entry_Time',
                'Exit_Time', 'PnL', 'PnL_%', 'Setup_Grade', 'Strategy',
                'Exit_Reason', 'Max_Profit', 'Max_DD', 'Risk_Reward',
                'Hold_Duration', 'Commission'
            ],
            'Performance': [
                'Date', 'Total_Trades', 'Winners', 'Losers', 'Win_Rate',
                'Gross_PnL', 'Net_PnL', 'Avg_Win', 'Avg_Loss', 'Profit_Factor',
                'Sharpe', 'Max_DD', 'Recovery_Factor', 'Expectancy',
                'A_Trades', 'B_Trades', 'C_Trades', 'Best_Trade', 'Worst_Trade'
            ],
            'Risk_Metrics': [
                'Date', 'Account_Balance', 'Daily_Risk_Used', 'Open_Risk',
                'Max_Risk_Allowed', 'Positions_Open', 'Daily_PnL', 'Weekly_PnL',
                'Monthly_PnL', 'Risk_Adjusted_Return', 'Kelly_Criterion',
                'Optimal_Position_Size', 'VaR_95', 'CVaR_95'
            ],
            'Daily_Summary': [
                'Date', 'Opening_Balance', 'Closing_Balance', 'Trades_Taken',
                'Trades_Won', 'Trades_Lost', 'Gross_PnL', 'Commissions', 
                'Net_PnL', 'Best_Trade', 'Worst_Trade', 'Total_Volume',
                'Risk_Used_%', 'ROI_%', 'Notes'
            ],
            'Strategy_Analysis': [
                'Strategy', 'Total_Trades', 'Win_Rate', 'Avg_PnL', 'Total_PnL',
                'Profit_Factor', 'Avg_Hold_Time', 'Best_Trade', 'Worst_Trade',
                'Max_Consecutive_Wins', 'Max_Consecutive_Losses', 'Expectancy',
                'Sharpe_Ratio', 'Sortino_Ratio', 'Calmar_Ratio'
            ]
        }
        
        if sheet_name in headers:
            sheet = self.spreadsheet.worksheet(sheet_name)
            sheet.update('A1:AZ1', [headers[sheet_name]])
            
            # Format headers
            sheet.format('A1:AZ1', {
                'backgroundColor': {'red': 0.2, 'green': 0.2, 'blue': 0.2},
                'textFormat': {'foregroundColor': {'red': 1, 'green': 1, 'blue': 1},
                              'bold': True}
            })
    
    async def log_order(self, order: LiveOrder):
        """Log new order to Google Sheets"""
        sheet = self.spreadsheet.worksheet('Live_Orders')
        
        row_data = [
            order.order_id,
            order.timestamp.isoformat(),
            order.symbol,
            order.contract.contract_id,
            order.position_type,
            order.contract.strike,
            order.contract.expiration.strftime('%Y-%m-%d'),
            order.quantity,
            order.order_type,
            order.limit_price,
            order.status,
            order.filled_quantity,
            order.average_fill_price,
            order.setup_grade,
            order.strategy_name,
            order.risk_amount,
            order.stop_loss or '',
            order.take_profit_targets[0] if order.take_profit_targets else '',
            order.take_profit_targets[1] if len(order.take_profit_targets) > 1 else '',
            order.take_profit_targets[2] if len(order.take_profit_targets) > 2 else '',
            order.notes
        ]
        
        sheet.append_row(row_data)
    
    async def update_position(self, position: Position):
        """Update position in Google Sheets"""
        sheet = self.spreadsheet.worksheet('Positions')
        
        # Find position row
        cell = sheet.find(position.position_id)
        if cell:
            row = cell.row
            
            # Update specific cells
            updates = {
                f'I{row}': position.current_price,  # Current Price
                f'K{row}': position.unrealized_pnl,  # Unrealized P&L
                f'L{row}': position.realized_pnl,    # Realized P&L
                f'M{row}': position.max_profit,      # Max Profit
                f'N{row}': position.max_drawdown,    # Max DD
                f'S{row}': position.status,          # Status
                f'V{row}': (datetime.now() - position.entry_time).days  # Days Held
            }
            
            for cell, value in updates.items():
                sheet.update(cell, value)
        else:
            # Add new position
            await self._add_new_position(position)
    
    async def _add_new_position(self, position: Position):
        """Add new position to sheet"""
        sheet = self.spreadsheet.worksheet('Positions')
        
        row_data = [
            position.position_id,
            position.symbol,
            position.contract.contract_id,
            position.contract.contract_type,
            position.contract.strike,
            position.contract.expiration.strftime('%Y-%m-%d'),
            position.quantity,
            position.entry_price,
            position.current_price,
            position.entry_time.isoformat(),
            position.unrealized_pnl,
            position.realized_pnl,
            position.max_profit,
            position.max_drawdown,
            position.stop_loss,
            position.take_profit_targets[0] if position.take_profit_targets else '',
            position.take_profit_targets[1] if len(position.take_profit_targets) > 1 else '',
            position.take_profit_targets[2] if len(position.take_profit_targets) > 2 else '',
            position.status,
            position.setup_grade,
            position.strategy_name,
            0  # Days held
        ]
        
        sheet.append_row(row_data)
    
    async def log_closed_trade(self, position: Position, exit_price: float, exit_reason: str):
        """Log closed trade to history"""
        sheet = self.spreadsheet.worksheet('Trade_History')
        
        # Calculate metrics
        pnl = (exit_price - position.entry_price) * position.quantity * 100
        pnl_pct = (pnl / (position.entry_price * position.quantity * 100)) * 100
        hold_duration = (datetime.now() - position.entry_time).total_seconds() / 3600  # Hours
        risk_reward = abs(pnl / position.max_drawdown) if position.max_drawdown != 0 else 0
        
        row_data = [
            f"T_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            datetime.now().isoformat(),
            position.symbol,
            position.contract.contract_type,
            position.contract.strike,
            position.contract.expiration.strftime('%Y-%m-%d'),
            position.quantity,
            position.entry_price,
            exit_price,
            position.entry_time.isoformat(),
            datetime.now().isoformat(),
            pnl,
            pnl_pct,
            position.setup_grade,
            position.strategy_name,
            exit_reason,
            position.max_profit,
            position.max_drawdown,
            risk_reward,
            hold_duration,
            2.0  # Estimated commission
        ]
        
        sheet.append_row(row_data)
    
    async def update_daily_summary(self, summary_data: Dict):
        """Update daily summary sheet"""
        sheet = self.spreadsheet.worksheet('Daily_Summary')
        
        row_data = [
            summary_data['date'],
            summary_data['opening_balance'],
            summary_data['closing_balance'],
            summary_data['trades_taken'],
            summary_data['trades_won'],
            summary_data['trades_lost'],
            summary_data['gross_pnl'],
            summary_data['commissions'],
            summary_data['net_pnl'],
            summary_data['best_trade'],
            summary_data['worst_trade'],
            summary_data['total_volume'],
            summary_data['risk_used_pct'],
            summary_data['roi_pct'],
            summary_data.get('notes', '')
        ]
        
        sheet.append_row(row_data)
    
    def get_performance_metrics(self) -> pd.DataFrame:
        """Get performance metrics from sheets"""
        sheet = self.spreadsheet.worksheet('Performance')
        data = sheet.get_all_records()
        return pd.DataFrame(data)
    
    def get_open_positions(self) -> pd.DataFrame:
        """Get all open positions"""
        sheet = self.spreadsheet.worksheet('Positions')
        data = sheet.get_all_records()
        df = pd.DataFrame(data)
        return df[df['Status'] == 'open'] if not df.empty else df

# ==================== ORDER MANAGEMENT SYSTEM ====================

class OrderManagementSystem:
    """Complete order management with tracking and execution"""
    
    def __init__(self, broker_api: RobinhoodOptionsAPI, 
                 sheets_tracker: GoogleSheetsTracker,
                 redis_host: str = 'localhost'):
        self.broker = broker_api
        self.sheets = sheets_tracker
        self.redis_client = redis.Redis(host=redis_host, decode_responses=False)
        self.active_orders = {}
        self.positions = {}
        self.order_queue = asyncio.Queue()
        
    async def submit_order(self, setup: Dict) -> LiveOrder:
        """Submit new order based on setup analysis"""
        # Find optimal contract
        data_feed = OptionsDataFeed(self.broker)
        contract = await data_feed.find_optimal_contract(
            setup['symbol'],
            setup['contract_type'],
            target_delta=setup.get('target_delta', 0.3)
        )
        
        if not contract:
            raise ValueError(f"No suitable contract found for {setup['symbol']}")
        
        # Create order
        order = LiveOrder(
            order_id='',
            symbol=setup['symbol'],
            contract=contract,
            order_type=setup['order_type'],
            position_type=setup['contract_type'],
            quantity=setup['quantity'],
            order_price=contract.mid_price,
            limit_price=setup.get('limit_price', contract.ask),
            stop_loss=setup.get('stop_loss'),
            take_profit_targets=setup.get('targets', []),
            status='pending',
            filled_quantity=0,
            average_fill_price=0,
            timestamp=datetime.now(),
            expiry_time=datetime.now() + timedelta(minutes=setup.get('order_timeout', 5)),
            setup_grade=setup['grade'],
            strategy_name=setup['strategy'],
            risk_amount=setup['risk_amount'],
            notes=setup.get('notes', '')
        )
        
        # Place order with broker
        response = await self.broker.place_option_order(order)
        
        if 'error' not in response:
            # Store in active orders
            self.active_orders[order.order_id] = order
            
            # Store in Redis for persistence
            self.redis_client.set(f"order:{order.order_id}", 
                                pickle.dumps(order), ex=86400)
            
            # Log to Google Sheets
            await self.sheets.log_order(order)
            
            # Start monitoring
            asyncio.create_task(self.monitor_order(order))
        
        return order
    
    async def monitor_order(self, order: LiveOrder):
        """Monitor order for fills and expiry"""
        while order.status == 'pending':
            # Check order status with broker
            status = await self.broker.get_order_status(order.order_id)
            
            if status['state'] == 'filled':
                order.update_status('filled', 
                                  status['executed_quantity'],
                                  status['average_price'])
                
                # Create position
                await self.create_position_from_order(order)
                
            elif status['state'] == 'cancelled':
                order.update_status('cancelled')
                
            elif datetime.now() > order.expiry_time:
                # Cancel expired order
                await self.broker.cancel_order(order.order_id)
                order.update_status('expired')
            
            # Update Redis
            self.redis_client.set(f"order:{order.order_id}", 
                                pickle.dumps(order), ex=86400)
            
            await asyncio.sleep(1)
    
    async def create_position_from_order(self, order: LiveOrder):
        """Create position from filled order"""
        position = Position(
            position_id=