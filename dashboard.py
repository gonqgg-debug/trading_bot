import streamlit as st
import pandas as pd
import json
import plotly.express as px
import plotly.graph_objects as go
import time
import os
from datetime import datetime

st.set_page_config(
    page_title="Funding Arbitrage Bot",
    page_icon="📈",
    layout="wide",
)

# Function to load data
def load_data():
    filepath = "data/paper_trading_results.json"
    if not os.path.exists(filepath):
        return None
    try:
        with open(filepath, 'r') as f:
            return json.load(f)
    except Exception as e:
        st.error(f"Error reading data: {e}")
        return None

# Auto-refresh
if st.checkbox("Auto-refresh data (5s)", value=True):
    time.sleep(5)
    st.rerun()

st.title("💸 Funding Rate Arbitrage Bot")

data = load_data()

if not data:
    st.warning("No data found. Start the bot to generate results.")
else:
    perf = data.get('performance', {})
    trades = data.get('trades', [])
    funding_history = data.get('funding_history', [])

    # Top Metrics
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Equity", f"${perf.get('total_equity', 0):.2f}", 
                f"{perf.get('total_return_pct', 0):.2f}%")
    col2.metric("Active Positions", perf.get('active_positions', 0))
    col3.metric("Win Rate", f"{perf.get('win_rate_pct', 0):.1f}%")
    col4.metric("Max Drawdown", f"{perf.get('max_drawdown_pct', 0):.2f}%")

    # Tabs
    tab1, tab2, tab3 = st.tabs(["Dashboard", "Trades", "Raw Data"])

    with tab1:
        # Charts
        st.subheader("Performance Over Time")
        
        # Create equity curve from trades and funding
        # Simplified: just plotting trade history timestamps vs balance if available
        # or reconstructing from funding history + trade history
        
        # Using funding history to show balance growth
        if funding_history:
            df_fund = pd.DataFrame(funding_history)
            df_fund['timestamp'] = pd.to_datetime(df_fund['timestamp'])
            
            fig = px.line(df_fund, x='timestamp', y='balance_after', title='Balance Growth (Funding Events)')
            st.plotly_chart(fig, use_container_width=True)
            
            # Funding Rate Heatmap or Scatter
            st.subheader("Funding Rate Distribution")
            fig2 = px.scatter(df_fund, x='timestamp', y='funding_rate', color='symbol', 
                              title="Funding Payments Collected", size='payment')
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("No funding payments collected yet.")

    with tab2:
        st.subheader("Trade History")
        if trades:
            df_trades = pd.DataFrame(trades)
            df_trades['timestamp'] = pd.to_datetime(df_trades['timestamp'])
            st.dataframe(df_trades.sort_values('timestamp', ascending=False), use_container_width=True)
        else:
            st.info("No trades executed yet.")

    with tab3:
        st.subheader("Raw JSON Data")
        st.json(data)

st.caption(f"Last updated: {datetime.now().strftime('%H:%M:%S')}")
