import akshare as ak
import pandas as pd
from datetime import datetime, timedelta
import tkinter as tk
from tkinter import ttk, messagebox
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.dates as mdates

# 設定matplotlib支援繁體中文
plt.rcParams['font.sans-serif'] = ['WenQuanYi Zen Hei', 'SimHei', 'Microsoft JhengHei']
plt.rcParams['axes.unicode_minus'] = False  # 解決負號顯示問題

def get_hk_stock_last_30_trading_days(stock_code: str) -> pd.DataFrame:
    """
    取得港股「最近30個交易日」的完整行情數據
    :param stock_code: 港股數字代碼，如 "01024"
    :return: 最新30個交易日的行情數據DataFrame
    """
    try:
        # 取得所有歷史日線數據
        daily_df = ak.stock_hk_daily(symbol=stock_code)
       
        if daily_df.empty:
            return pd.DataFrame()
        
        # 欄位映射（自適應可用欄位）
        core_cols = {
            'date': '日期',
            'open': '開盤價',
            'high': '最高價',
            'low': '最低價',
            'close': '收盤價',
            'volume': '成交量'
        }
        optional_cols = {'amount': '成交額'}
        
        # 過濾可用欄位
        available_core_cols = [col for col in core_cols.keys() if col in daily_df.columns]
        available_optional_cols = [col for col in optional_cols.keys() if col in daily_df.columns]
        all_available_cols = available_core_cols + available_optional_cols
        
        if not available_core_cols:
            return pd.DataFrame()
        
        # 改名並處理日期
        col_mapping = {k: v for k, v in {**core_cols, **optional_cols}.items() if k in all_available_cols}
        daily_df = daily_df[all_available_cols].rename(columns=col_mapping)
        daily_df['日期'] = pd.to_datetime(daily_df['日期'])
        
        # 取最新的30個交易日
        latest_30_trading_days = daily_df.sort_values('日期', ascending=False).head(30).sort_values('日期').reset_index(drop=True)
        
        # 補充股票代碼並調整欄位
        latest_30_trading_days['股票代碼'] = stock_code
        final_cols = ['股票代碼', '日期', '開盤價', '最高價', '最低價', '收盤價', '成交量']
        if '成交額' in latest_30_trading_days.columns:
            final_cols.append('成交額')
        result_df = latest_30_trading_days[final_cols]
        
        # 格式化
        result_df['日期'] = result_df['日期'].dt.strftime('%Y-%m-%d')
        price_cols = ['開盤價', '最高價', '最低價', '收盤價']
        for col in price_cols:
            if col in result_df.columns:
                result_df[col] = result_df[col].round(2)
        
        return result_df
        
    except Exception as e:
        print(f"取得數據失敗：{str(e)}")
        return pd.DataFrame()

def plot_stock_chart(stock_df, frame_chart):
    """繪製股票收盤價折線圖"""
    # 清空之前的圖表
    for widget in frame_chart.winfo_children():
        widget.destroy()
    
    # 準備繪圖數據
    dates = pd.to_datetime(stock_df['日期'])
    close_prices = stock_df['收盤價']
    stock_code = stock_df['股票代碼'].iloc[0]
    
    # 建立圖表
    fig, ax = plt.subplots(figsize=(10, 4), dpi=100)
    ax.plot(dates, close_prices, marker='o', markersize=4, linewidth=2, color='#1f77b4', label='收盤價')
    
    # 設定圖表樣式
    ax.set_title(f'港股 {stock_code} 最近30個交易日收盤價走勢', fontsize=12, fontweight='bold')
    ax.set_xlabel('日期', fontsize=10)
    ax.set_ylabel('收盤價 (HK$)', fontsize=10)
    ax.grid(True, alpha=0.3)
    ax.legend(loc='best')
    
    # 格式化x軸日期
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=3))  # 每3天顯示一個日期標籤
    plt.xticks(rotation=45, ha='right')
    
    # 調整佈局
    plt.tight_layout()
    
    # 嵌入到tkinter視窗
    canvas = FigureCanvasTkAgg(fig, master=frame_chart)
    canvas.draw()
    canvas.get_tk_widget().pack(fill="both", expand=True)

def query_stock_data():
    """查詢股票數據並顯示表格和圖表"""
    # 清空之前的表格數據
    for item in tree.get_children():
        tree.delete(item)
    
    # 取得輸入的股票代碼
    stock_code = entry_stock_code.get().strip()
    if not stock_code:
        messagebox.showwarning("警告", "請輸入港股代碼（如：01024）！")
        return
    
    # 驗證股票代碼格式（數字）
    if not stock_code.isdigit():
        messagebox.showwarning("警告", "股票代碼只能是數字（如：01024）！")
        return
    
    # 補齊5位數（如輸入1024自動補為01024）
    stock_code = stock_code.zfill(5)
    
    # 查詢數據
    stock_df = get_hk_stock_last_30_trading_days(stock_code)
    
    if stock_df.empty:
        messagebox.showinfo("提示", f"未取得{stock_code}的數據，請檢查代碼或稍後再試！")
        # 清空圖表
        for widget in frame_chart.winfo_children():
            widget.destroy()
        status_var.set("📌 請輸入港股代碼並點擊查詢按鈕")
        return
    
    # 更新狀態欄
    status_var.set(f"✅ 已取得 {stock_code} 最近30個交易日數據（實際筆數：{len(stock_df)}）")
    
    # 設定表格欄位
    columns = list(stock_df.columns)
    tree["columns"] = columns
    tree["show"] = "headings"  # 隱藏首列的空白欄位
    
    # 設定欄位標題和寬度
    col_widths = {
        '股票代碼': 80,
        '日期': 100,
        '開盤價': 80,
        '最高價': 80,
        '最低價': 80,
        '收盤價': 80,
        '成交量': 120,
        '成交額': 120
    }
    for col in columns:
        tree.heading(col, text=col)
        tree.column(col, width=col_widths.get(col, 100), anchor='center')
    
    # 插入數據到表格
    for _, row in stock_df.iterrows():
        tree.insert("", "end", values=list(row))
    
    # 繪製折線圖
    plot_stock_chart(stock_df, frame_chart)

# 建立主視窗
root = tk.Tk()
root.title("港股30個交易日行情查詢工具（含走勢圖）")
root.geometry("1000x800")  # 擴大視窗以容納圖表
root.resizable(True, True)

# 建立輸入區域
frame_input = ttk.Frame(root, padding="10")
frame_input.pack(fill="x")

# 標籤 + 輸入框
label_stock_code = ttk.Label(frame_input, text="港股代碼：")
label_stock_code.pack(side="left", padx=5)

entry_stock_code = ttk.Entry(frame_input, width=20)
entry_stock_code.pack(side="left", padx=5)
entry_stock_code.insert(0, "01024")  # 默認值

# 查詢按鈕
btn_query = ttk.Button(frame_input, text="查詢30個交易日數據", command=query_stock_data)
btn_query.pack(side="left", padx=10)

# 建立圖表區域
frame_chart = ttk.Frame(root, padding="10")
frame_chart.pack(fill="x", expand=False)

# 建立表格區域（帶滾動條）
frame_table = ttk.Frame(root, padding="10")
frame_table.pack(fill="both", expand=True)

# 滾動條
scrollbar_y = ttk.Scrollbar(frame_table, orient="vertical")
scrollbar_x = ttk.Scrollbar(frame_table, orient="horizontal")

# 表格
tree = ttk.Treeview(
    frame_table,
    yscrollcommand=scrollbar_y.set,
    xscrollcommand=scrollbar_x.set
)

scrollbar_y.config(command=tree.yview)
scrollbar_x.config(command=tree.xview)

# 布局表格和滾動條
scrollbar_y.pack(side="right", fill="y")
scrollbar_x.pack(side="bottom", fill="x")
tree.pack(fill="both", expand=True)

# 狀態欄
status_var = tk.StringVar()
status_var.set("📌 請輸入港股代碼並點擊查詢按鈕")
status_bar = ttk.Label(root, textvariable=status_var, relief="sunken")
status_bar.pack(fill="x", side="bottom", padx=5, pady=5)

# 啟動主迴圈
if __name__ == "__main__":
    # 安裝matplotlib（若未安裝）
    try:
        import matplotlib
    except ImportError:
        messagebox.showinfo("提示", "正在安裝matplotlib套件...")
        import subprocess
        import sys
        subprocess.check_call([sys.executable, "-m", "pip", "install", "matplotlib"])
        import matplotlib
    
    root.mainloop()