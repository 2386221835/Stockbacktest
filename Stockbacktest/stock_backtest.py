# -*- coding: utf-8 -*-
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import akshare as ak
from datetime import datetime, timedelta

st.set_page_config(page_title="股票回测工具", layout="wide")
st.title("📈 股票回测工具（金叉/死叉策略）")

# ---------- 侧边栏：参数输入 ----------
with st.sidebar:
    st.header("参数设置")
    stock_code = st.text_input("股票代码（例如 600519 或 000977）", value="000977")
    ma1 = st.number_input("短期均线天数", min_value=1, max_value=50, value=5)
    ma2 = st.number_input("长期均线天数", min_value=1, max_value=200, value=20)
    
    end_date = datetime.now().strftime("%Y%m%d")
    start_date = (datetime.now() - timedelta(days=90)).strftime("%Y%m%d")
    
    st.caption(f"回测区间：{start_date} 至 {end_date}")
    run_btn = st.button("🚀 开始回测")

# ---------- 主区域：回测逻辑 ----------
if run_btn:
    if not stock_code:
        st.warning("请输入股票代码")
        st.stop()

    code = stock_code.strip()

    # 添加市场前缀：上证6/9开头，深证其余
    if code.startswith(('6', '9')):
        symbol = f"sh{code}"
    else:
        symbol = f"sz{code}"

    with st.spinner(f"正在获取 {code} 的历史数据..."):
        try:
            # 使用腾讯财经接口
            df = ak.stock_zh_a_hist_tx(symbol=symbol, start_date=start_date, end_date=end_date)
            
            if df.empty:
                st.error("未获取到数据，请检查股票代码或日期范围")
                st.stop()

            # 显示原始列名以便调试（可选）
            # st.write("原始列名:", df.columns.tolist())

            # 统一列名（兼容英文和中文列名）
            # 如果列名已经是英文，则保持不变；如果是中文，则映射为英文
            column_mapping = {
                "日期": "date", "开盘": "open", "收盘": "close",
                "最高": "high", "最低": "low", "成交量": "volume",
                "涨跌幅": "pct_change", "成交额": "amount"
            }
            # 只映射存在的列
            rename_dict = {old: new for old, new in column_mapping.items() if old in df.columns}
            if rename_dict:
                df.rename(columns=rename_dict, inplace=True)

            # 确保需要的列都存在，如果 'date' 列不存在则使用索引
            if 'date' not in df.columns:
                df['date'] = pd.to_datetime(df.index)
            else:
                df['date'] = pd.to_datetime(df['date'])
            
            df.set_index('date', inplace=True)
            df.sort_index(inplace=True)

            # 打印列名以便确认（后台调试用）
            print("处理后列名:", df.columns.tolist())

            # 计算均线
            df[f'MA{ma1}'] = df['close'].rolling(window=ma1).mean()
            df[f'MA{ma2}'] = df['close'].rolling(window=ma2).mean()
            
            # 计算金叉和死叉信号
            df['golden_cross'] = (df[f'MA{ma1}'] > df[f'MA{ma2}']) & (df[f'MA{ma1}'].shift(1) <= df[f'MA{ma2}'].shift(1))
            df['death_cross'] = (df[f'MA{ma1}'] < df[f'MA{ma2}']) & (df[f'MA{ma1}'].shift(1) >= df[f'MA{ma2}'].shift(1))
            
            golden_points = df[df['golden_cross']]
            death_points = df[df['death_cross']]
            
            # ---------- 绘图 ----------
            fig = make_subplots(rows=2, cols=1, shared_xaxes=True,
                                vertical_spacing=0.03,
                                row_heights=[0.7, 0.3],
                                subplot_titles=("股价与均线", "成交量"))
            
            # K线
            fig.add_trace(go.Candlestick(
                x=df.index,
                open=df['open'],
                high=df['high'],
                low=df['low'],
                close=df['close'],
                name="K线"
            ), row=1, col=1)
            
            # 均线
            fig.add_trace(go.Scatter(x=df.index, y=df[f'MA{ma1}'],
                                     mode='lines', name=f'MA{ma1}', line=dict(color='orange', width=1.5)), row=1, col=1)
            fig.add_trace(go.Scatter(x=df.index, y=df[f'MA{ma2}'],
                                     mode='lines', name=f'MA{ma2}', line=dict(color='blue', width=1.5)), row=1, col=1)
            
            # 金叉（向上红色三角形）
            fig.add_trace(go.Scatter(x=golden_points.index, y=golden_points[f'MA{ma1}'],
                                     mode='markers', name='金叉',
                                     marker=dict(symbol='triangle-up', size=12, color='red')),
                          row=1, col=1)
            
            # 死叉（向下绿色三角形）
            fig.add_trace(go.Scatter(x=death_points.index, y=death_points[f'MA{ma1}'],
                                     mode='markers', name='死叉',
                                     marker=dict(symbol='triangle-down', size=12, color='green')),
                          row=1, col=1)
            
            # 成交量柱状图（涨红色，跌绿色）
            colors = ['red' if row['close'] >= row['open'] else 'green' for idx, row in df.iterrows()]
            # 如果 volume 列不存在，尝试使用成交额列或其他列名
            volume_col = 'volume' if 'volume' in df.columns else '成交额' if '成交额' in df.columns else None
            if volume_col:
                fig.add_trace(go.Bar(x=df.index, y=df[volume_col], name='成交量', marker_color=colors), row=2, col=1)
            else:
                st.warning("未找到成交量或成交额数据，无法显示成交量图表")
            
            fig.update_layout(
                title=f"{code}  {ma1}日/{ma2}日均线策略",
                xaxis_title="日期",
                yaxis_title="价格",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                height=800,
                hovermode='x unified'
            )
            fig.update_xaxes(rangeslider_visible=False)
            fig.update_yaxes(title_text="价格", row=1, col=1)
            fig.update_yaxes(title_text="成交量", row=2, col=1)
            
            st.plotly_chart(fig, use_container_width=True)
            
            # 显示最近信号
            st.subheader("📢 最近信号")
            signals = []
            for idx in golden_points.index[-5:]:
                signals.append(f"✅ 金叉 {idx.strftime('%Y-%m-%d')} 收盘价: {df.loc[idx, 'close']:.2f}")
            for idx in death_points.index[-5:]:
                signals.append(f"❌ 死叉 {idx.strftime('%Y-%m-%d')} 收盘价: {df.loc[idx, 'close']:.2f}")
            if signals:
                for s in signals[-5:]:
                    st.write(s)
            else:
                st.write("回测期间无金叉/死叉信号")
        
        except Exception as e:
            st.error(f"出错：{e}\n请检查网络或股票代码是否正确。")
            # 添加更详细的调试信息
            import traceback
            st.code(traceback.format_exc())