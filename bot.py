import requests
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
import json
from polygon import RESTClient  # Pre-configured

# OANDA Config (your demo details)
OANDA_API_URL = "https://api-fxpractice.oanda.com/v3"
OANDA_TOKEN = "6e8df9573fbf58812dcf19f6ea813dc9-69174c896a8b6606c2cf9eb74f826350"
ACCOUNT_ID = "101-001-31867145-001"
HEADERS = {
    "Authorization": f"Bearer {OANDA_TOKEN}",
    "Content-Type": "application/json"
}

# Pairs to scan
PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"]

# Balance (update manually or fetch)
BALANCE = 93700
RISK_PCT = 0.01

# Polygon client
client = RESTClient()

def fetch_data(pair, days=60):
    ticker = f"C:{pair[:3]}-{pair[3:]}"
    to_ = datetime.now()
    from_ = to_ - timedelta(days=days)
    df = pd.DataFrame(client.list_forex_ticks(ticker, from_.timestamp() * 1000, to_.timestamp() * 1000, limit=50000))
    if df.empty:
        return None
    df['time'] = pd.to_datetime(df['timestamp'], unit='ms')
    df = df[['time', 'ask_price', 'bid_price', 'volume']]
    df['close'] = (df['ask_price'] + df['bid_price']) / 2
    return df.set_index('time')

def detect_setups(df):
    if df is None:
        return []
    df['vol_mean'] = df['volume'].rolling(20).mean()
    df['range'] = df['close'].rolling(5).std()  # Low std = base
    df['break_up'] = (df['close'] > df['close'].shift(1).rolling(5).max()) & (df['volume'] > df['vol_mean'] * 1.5)
    setups = []
    for i in df[df['break_up']].index:
        base_low = df.loc[:i, 'close'].rolling(20).min()[-1]
        base_high = df.loc[:i, 'close'].rolling(20).max()[-1]
        if (base_high - base_low) / base_low < 0.005:  # Tight base ~0.5%
            setups.append({
                'type': 'DBR Long',  # Or RBR if in uptrend
                'entry': df.loc[i, 'close'],
                'sl': base_low - 0.001,  # Below zone
                'tp1': df.loc[i, 'close'] + 0.005,  # 1:1 approx
                'tp2': df.loc[i, 'close'] + 0.01
            })
    return setups

def check_fundamentals(pair):
    # Simple news check for confluence
    query = f"{pair} interest rate inflation news"
    # Simulate web_search_with_snippets (use requests to a search API if allowed, but placeholder)
    # For now, assume bullish if 'rate cut' not in news
    return True  # Placeholder; expand with actual search

def place_order(pair, units, sl, tp):
    instrument = f"{pair[:3]}_{pair[3:]}"
    body = {
        "order": {
            "units": str(units),
            "instrument": instrument,
            "timeInForce": "FOK",
            "type": "MARKET",
            "positionFill": "DEFAULT"
        }
    }
    url = f"{OANDA_API_URL}/accounts/{ACCOUNT_ID}/orders"
    resp = requests.post(url, headers=HEADERS, json=body)
    return resp.json()

def manage_trades():
    url = f"{OANDA_API_URL}/accounts/{ACCOUNT_ID}/openTrades"
    resp = requests.get(url, headers=HEADERS).json()
    for trade in resp.get('trades', []):
        current = get_price(trade['instrument'].replace('_', ''))
        if current <= float(trade['stopLossOrder']['price']):
            print(f"Stopped out {trade['instrument']}")
        # Add TP/trail logic

def get_price(pair):
    instrument = f"{pair[:3]}_{pair[3:]}"
    url = f"{OANDA_API_URL}/accounts/{ACCOUNT_ID}/pricing?instruments={instrument}"
    resp = requests.get(url, headers=HEADERS).json()
    return float(resp['prices'][0]['closeoutBid'])

# Main loop
while True:
    for pair in PAIRS:
        df = fetch_data(pair)
        setups = detect_setups(df)
        if check_fundamentals(pair):
            for setup in setups:
                risk_amount = BALANCE * RISK_PCT
                pip_risk = setup['entry'] - setup['sl']
                units = int(risk_amount / (pip_risk * 0.0001))  # Approx for most pairs
                result = place_order(pair, units, setup['sl'], setup['tp1'])
                print(f"Entered {setup['type']} on {pair}: {result}")
        manage_trades()
    time.sleep(3600)  # Hourly
