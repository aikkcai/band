import akshare as ak
import pandas as pd
from datetime import datetime, timedelta
import tkinter as tk
from tkinter import ttk, messagebox, Listbox, Scrollbar, StringVar
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.lines import Line2D
import warnings
import sys
import io
import threading
import time
import numpy as np

# 忽略警告
warnings.filterwarnings('ignore')

# ==================== 全域變數定義 ====================
HK_STOCK_NAME_MAP = {}  # 港股程式碼-名稱映射
HK_STOCK_CODE_LIST = []  # 港股程式碼列表
HK_DATA_CACHE = {}  # 行情數據快取
HK_PRICE_CACHE = {}  # 分鐘級股價快取
HK_SPOT_FULL_DATA = None  # 完整港股實時行情數據
HK_SPOT_LOAD_TIME = None  # 行情數據載入時間
NAME_MAP_LOADED = False  # 名稱映射載入標誌
NAME_MAP_LOADING = False  # 名稱映射載入中標誌
suggestion_window = None  # 自動提示視窗
current_code_index = -1  # 當前程式碼索引
load_progress = 0  # 載入進度
progress_after_id = None  # 進度計時器ID
# 圖表交互相關
price_line = None  # 點擊價格水平線
price_annotation = None  # 價格標註
current_clicked_kline = -1  # 當前點擊K線索引
current_chart_data = None  # 當前圖表數據

# 設定matplotlib支援繁體中文
plt.rcParams['font.sans-serif'] = ['WenQuanYi Zen Hei', 'SimHei', 'Microsoft JhengHei', 'Arial Unicode MS']
plt.rcParams['axes.unicode_minus'] = False

# ==================== 工具類函數 ====================
class RedirectOutput:
    """重新導向stdout/stderr，適配無控制台環境"""
    def __init__(self):
        self.buffer = io.StringIO()
        self.stdout = sys.stdout
        self.stderr = sys.stderr

    def write(self, msg):
        self.buffer.write(msg)

    def flush(self):
        pass

    def __enter__(self):
        sys.stdout = self
        sys.stderr = self
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        sys.stdout = self.stdout
        sys.stderr = self.stderr

def update_load_progress(status_var, progress, step_desc):
    """更新載入進度顯示"""
    global load_progress
    load_progress = progress
    status_var.set(f"🔄 正在載入港股名稱表 [{progress}%] - {step_desc}（載入可能需要10-20秒）")
    if root.winfo_exists():
        root.update_idletasks()

def load_hk_stock_name_map(status_var):
    """全域只執行一次：載入所有港股程式碼-名稱對映"""
    global HK_STOCK_NAME_MAP, HK_STOCK_CODE_LIST, NAME_MAP_LOADED, NAME_MAP_LOADING, load_progress, HK_SPOT_FULL_DATA, HK_SPOT_LOAD_TIME
    
    if NAME_MAP_LOADED or NAME_MAP_LOADING:
        return
    
    NAME_MAP_LOADING = True
    load_progress = 0
    update_load_progress(status_var, 0, "初始化載入")
    
    try:
        # 步驟1：取得港股列表數據（進度10%）
        update_load_progress(status_var, 10, "取得港股基礎數據")
        with RedirectOutput():
            HK_SPOT_FULL_DATA = ak.stock_hk_famous_spot_em()
            HK_SPOT_LOAD_TIME = datetime.now()
        
        # 步驟2：檢查數據是否為空（進度20%）
        update_load_progress(status_var, 20, "驗證數據完整性")
        if HK_SPOT_FULL_DATA.empty:
            status_var.set("⚠️  港股名稱表載入為空！")
            NAME_MAP_LOADED = True
            NAME_MAP_LOADING = False
            load_progress = 0
            if root.winfo_exists():
                progress_frame.pack_forget()
            return
        
        # 步驟3：動態識別欄位（進度30%）
        update_load_progress(status_var, 30, "識別程式碼/名稱欄位")
        code_col = None
        name_col = None
        price_col = None
        
        # 識別程式碼欄位
        for col in HK_SPOT_FULL_DATA.columns:
            if any(x in col for x in ['代碼', '代码', 'code', 'symbol']):
                code_col = col
                break
        
        # 識別名稱欄位
        for col in HK_SPOT_FULL_DATA.columns:
            if any(x in col for x in ['名稱', '名称', 'name']):
                name_col = col
                break
        
        # 識別價格欄位
        for col in HK_SPOT_FULL_DATA.columns:
            lcol = col.lower()
            if any(x in lcol for x in ['最新价', '最新價', '现价', '現價', 'price', '最新']):
                price_col = col
                break
        
        if not code_col or not name_col:
            status_var.set("⚠️  無法識別港股程式碼/名稱欄位！")
            NAME_MAP_LOADED = True
            NAME_MAP_LOADING = False
            load_progress = 0
            if root.winfo_exists():
                progress_frame.pack_forget()
            return
        
        # 步驟4：前置處理程式碼格式（進度40%）
        update_load_progress(status_var, 40, "格式化股票程式碼")
        HK_SPOT_FULL_DATA[code_col] = HK_SPOT_FULL_DATA[code_col].astype(str).str.zfill(5)
        
        # 步驟5：遍歷生成對映表（進度50%-90%）
        update_load_progress(status_var, 50, "建構程式碼-名稱對映表")
        temp_map = {}
        total_rows = len(HK_SPOT_FULL_DATA)
        processed_rows = 0
        
        for _, row in HK_SPOT_FULL_DATA.iterrows():
            code = str(row[code_col]).zfill(5)
            name = str(row[name_col]).strip().split('(')[0]
            if code and name and name.lower() != 'nan':
                temp_map[code] = name
            
            # 即時更新進度（50%-90%）
            processed_rows += 1
            progress = 50 + int((processed_rows / total_rows) * 40)
            if progress % 5 == 0:
                update_load_progress(status_var, progress, f"處理第{processed_rows}/{total_rows}筆數據")
        
        # 步驟6：排序並儲存（進度95%）
        update_load_progress(status_var, 95, "排序並儲存數據")
        HK_STOCK_NAME_MAP = temp_map
        HK_STOCK_CODE_LIST = sorted(HK_STOCK_NAME_MAP.keys())
        
        # 步驟7：載入完成（進度100%）
        load_progress = 100
        NAME_MAP_LOADED = True
        NAME_MAP_LOADING = False
        
        total = len(HK_STOCK_NAME_MAP)
        status_var.set(f"✅ 已載入{total}隻港股 | 輸入程式碼/名稱自動提示 | 支援< >按鈕切換程式碼")
        if root.winfo_exists():
            progress_frame.pack_forget()
            messagebox.showinfo("載入完成", f"成功載入{total}隻港股數據！")
        
    except Exception as e:
        error_msg = f"載入港股名稱表失敗: {str(e)}"
        status_var.set(f"❌ {error_msg}")
        if root.winfo_exists():
            progress_frame.pack_forget()
            messagebox.showerror("載入失敗", error_msg)
        NAME_MAP_LOADED = True
        NAME_MAP_LOADING = False
        load_progress = 0

def get_stock_name(stock_code):
    """取得股票名稱"""
    stock_code = stock_code.zfill(5)
    return HK_STOCK_NAME_MAP.get(stock_code, "")

def get_latest_minute_price(stock_code):
    """取得最新分鐘級股價和更新時間"""
    global HK_PRICE_CACHE, HK_SPOT_FULL_DATA, HK_SPOT_LOAD_TIME
    
    stock_code = stock_code.zfill(5)
    current_time = datetime.now().timestamp()
    
    # 檢查快取（5分鐘內有效）
    if stock_code in HK_PRICE_CACHE:
        cache_info = HK_PRICE_CACHE[stock_code]
        if current_time - cache_info['timestamp'] < 300:
            return cache_info['price'], cache_info['update_time']
    
    try:
        if HK_SPOT_FULL_DATA is None or HK_SPOT_FULL_DATA.empty:
            return None, None
        
        # 動態識別欄位
        code_col = None
        price_col = None
        time_col = "start_date"
        
        # 尋找程式碼欄位
        for col in HK_SPOT_FULL_DATA.columns:
            lcol = col.lower()
            if any(x in lcol for x in ['代碼', '代码', 'code', 'symbol', '代號']):
                code_col = col
                break
        
        # 尋找最新價格欄位
        for col in HK_SPOT_FULL_DATA.columns:
            lcol = col.lower()
            if any(x in lcol for x in ['最新价', '最新價', '现价', '現價', 'price', '最新']):
                price_col = col
                break
        
        if not code_col or not price_col:
            return None, None
        
        # 確認時間欄位
        if time_col not in HK_SPOT_FULL_DATA.columns:
            time_keywords = ['start_date', 'datetime', 'date', 'time', '時間', '日期']
            for col in HK_SPOT_FULL_DATA.columns:
                if any(x in col.lower() for x in time_keywords):
                    time_col = col
                    break
        
        # 使用已載入的數據
        spot_df = HK_SPOT_FULL_DATA.copy()
        spot_df[code_col] = spot_df[code_col].astype(str).str.zfill(5)
        
        # 查找指定股票的數據
        stock_data = spot_df[spot_df[code_col] == stock_code]
        
        if stock_data.empty:
            return None, None
        
        # 取得最新價格
        latest_price = stock_data.iloc[0][price_col]
        
        # 價格數據清洗
        if pd.isna(latest_price) or latest_price == '' or latest_price == '-':
            return None, None
        
        # 轉換為浮點數
        try:
            latest_price = float(latest_price)
            latest_price = round(latest_price, 2)
        except:
            return None, None
        
        # 取得更新時間
        update_time = None
        if time_col in stock_data.columns:
            raw_time = stock_data.iloc[0][time_col]
            if pd.notna(raw_time) and raw_time != '' and raw_time != '-':
                try:
                    if isinstance(raw_time, datetime):
                        update_time = raw_time.strftime("%Y-%m-%d %H:%M:%S")
                    elif isinstance(raw_time, pd.Timestamp):
                        update_time = raw_time.strftime("%Y-%m-%d %H:%M:%S")
                    elif isinstance(raw_time, str):
                        clean_time = str(raw_time).strip()
                        if len(clean_time) > 0:
                            try:
                                dt = pd.to_datetime(clean_time)
                                update_time = dt.strftime("%Y-%m-%d %H:%M:%S")
                            except:
                                if HK_SPOT_LOAD_TIME:
                                    update_time = f"{clean_time} {HK_SPOT_LOAD_TIME.strftime('%H:%M:%S')}"
                                else:
                                    update_time = clean_time
                except Exception as e:
                    print(f"解析時間失敗: {e}")
        
        # 最終備案
        if not update_time and HK_SPOT_LOAD_TIME:
            update_time = HK_SPOT_LOAD_TIME.strftime("%Y-%m-%d %H:%M:%S")
        elif not update_time:
            update_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # 存入快取
        HK_PRICE_CACHE[stock_code] = {
            'timestamp': current_time,
            'price': latest_price,
            'update_time': update_time
        }
        
        return latest_price, update_time
        
    except Exception as e:
        print(f"取得實時價格失敗: {str(e)}")
        return None, None

def search_stock(input_text):
    """根據輸入文字搜尋匹配的股票"""
    matches = []
    input_text = input_text.strip().lower()
    
    if not input_text or not NAME_MAP_LOADED:
        return matches
    
    for code, name in HK_STOCK_NAME_MAP.items():
        if (input_text in code.lower()) or (input_text in name.lower()):
            matches.append(f"{code} - {name}")
    
    return matches[:50]

def close_suggestion_window():
    """關閉提示視窗"""
    global suggestion_window
    if suggestion_window and suggestion_window.winfo_exists():
        suggestion_window.destroy()
        suggestion_window = None

def update_suggestion_list(event):
    """即時更新提示列表"""
    global suggestion_window
    
    ignore_keys = ['Shift_L', 'Shift_R', 'Control_L', 'Control_R', 'Alt_L', 'Alt_R', 'Caps_Lock', 'Tab']
    if event.keysym in ignore_keys:
        return
    
    input_text = entry_code.get()
    suggestions = search_stock(input_text)
    
    close_suggestion_window()
    
    if not suggestions or not input_text or not NAME_MAP_LOADED:
        return
    
    suggestion_window = tk.Toplevel(root)
    suggestion_window.overrideredirect(True)
    suggestion_window.attributes('-topmost', True)
    
    x = entry_code.winfo_rootx()
    y = entry_code.winfo_rooty() + entry_code.winfo_height()
    width = entry_code.winfo_width() + 350
    height = min(len(suggestions)*25, 500)
    
    suggestion_window.geometry(f"{width}x{height}+{x}+{y}")
    
    listbox = Listbox(
        suggestion_window,
        font=("Arial", 10),
        bg="#f8f9fa",
        selectbackground="#1f77b4",
        selectforeground="white",
        bd=1,
        relief="solid"
    )
    
    scrollbar = Scrollbar(suggestion_window, orient="vertical", command=listbox.yview)
    listbox.config(yscrollcommand=scrollbar.set)
    
    for item in suggestions:
        listbox.insert(tk.END, item)
    
    scrollbar.pack(side="right", fill="y")
    listbox.pack(side="left", fill="both", expand=True)
    
    def on_select(event):
        try:
            selected = listbox.get(listbox.curselection())
            if selected:
                code = selected.split(' - ')[0].strip()
                entry_code.delete(0, tk.END)
                entry_code.insert(0, code)
                update_current_code_index(code)
                close_suggestion_window()
                query_data()
        except:
            pass
    
    listbox.bind('<<ListboxSelect>>', on_select)
    listbox.bind('<Double-Button-1>', on_select)
    listbox.bind('<Return>', on_select)
    
    def on_click_outside(event):
        if event.widget == suggestion_window:
            close_suggestion_window()
    
    suggestion_window.bind('<Button-1>', on_click_outside)

def update_current_code_index(code):
    """更新目前程式碼的索引"""
    global current_code_index
    code = code.zfill(5)
    if code in HK_STOCK_CODE_LIST:
        current_code_index = HK_STOCK_CODE_LIST.index(code)
    else:
        current_code_index = -1

def prev_stock_code():
    """上一檔股票程式碼"""
    global current_code_index
    
    if not HK_STOCK_CODE_LIST:
        messagebox.showinfo("提示", "未載入到港股程式碼列表！")
        return
    
    current_code = entry_code.get().strip().zfill(5)
    
    if current_code_index == -1 and current_code in HK_STOCK_CODE_LIST:
        current_code_index = HK_STOCK_CODE_LIST.index(current_code)
    elif current_code_index == -1:
        current_code_index = len(HK_STOCK_CODE_LIST)
    
    current_code_index = (current_code_index - 1) % len(HK_STOCK_CODE_LIST)
    new_code = HK_STOCK_CODE_LIST[current_code_index]
    
    entry_code.delete(0, tk.END)
    entry_code.insert(0, new_code)
    query_data()

def next_stock_code():
    """下一檔股票程式碼"""
    global current_code_index
    
    if not HK_STOCK_CODE_LIST:
        messagebox.showinfo("提示", "未載入到港股程式碼列表！")
        return
    
    current_code = entry_code.get().strip().zfill(5)
    
    if current_code_index == -1 and current_code in HK_STOCK_CODE_LIST:
        current_code_index = HK_STOCK_CODE_LIST.index(current_code)
    
    current_code_index = (current_code_index + 1) % len(HK_STOCK_CODE_LIST)
    new_code = HK_STOCK_CODE_LIST[current_code_index]
    
    entry_code.delete(0, tk.END)
    entry_code.insert(0, new_code)
    query_data()

def get_hk_daily_data(stock_code):
    """取得港股每日行情數據"""
    stock_code = stock_code.zfill(5)
    current_time = datetime.now().timestamp()
    
    if stock_code in HK_DATA_CACHE:
        cache_info = HK_DATA_CACHE[stock_code]
        if current_time - cache_info['timestamp'] < 300:
            return cache_info['data']
    
    try:
        with RedirectOutput():
            df = ak.stock_hk_daily(symbol=stock_code)
        
        if df.empty:
            return pd.DataFrame()
        
        col_map = {}
        for col in df.columns:
            lcol = col.lower()
            if 'date' in lcol or '時間' in col or '时间' in col:
                col_map[col] = '日期'
            elif 'open' in lcol or '開盤' in col or '开盘' in col:
                col_map[col] = '開盤價'
            elif 'high' in lcol or '最高' in col:
                col_map[col] = '最高價'
            elif 'low' in lcol or '最低' in col:
                col_map[col] = '最低價'
            elif 'close' in lcol or '收盤' in col or '收盘' in col:
                col_map[col] = '收盤價'
            elif 'volume' in lcol or '成交量' in col:
                col_map[col] = '成交量'
            elif 'amount' in lcol or '成交額' in col or '成交额' in col:
                col_map[col] = '成交額'
        
        df.rename(columns=col_map, inplace=True)
        
        if '日期' not in df.columns or '收盤價' not in df.columns:
            return pd.DataFrame()
        
        df['日期'] = pd.to_datetime(df['日期'])
        df = df.sort_values('日期', ascending=False).head(30).sort_values('日期').reset_index(drop=True)
        
        stock_name = get_stock_name(stock_code)
        df['股票程式碼'] = stock_code
        df['股票名稱'] = stock_name if stock_name else "未知"
        
        df['日期'] = df['日期'].dt.strftime('%Y-%m-%d')
        price_cols = ['開盤價', '最高價', '最低價', '收盤價']
        for col in price_cols:
            if col in df.columns:
                df[col] = df[col].round(2)
        
        HK_DATA_CACHE[stock_code] = {
            'timestamp': current_time,
            'data': df
        }
        return df
    
    except Exception as e:
        print(f"取得行情失敗: {str(e)}")
        return pd.DataFrame()

# ==================== 核心分析函數 ====================
def calculate_support_resistance(df):
    """計算支撐壓力位"""
    df = df.copy()
    df = df[df['成交量'] > 0]
    if len(df) < 10:
        return {
            "error": "數據不足（需至少10天有效成交數據）",
            "main_support": "",
            "main_resistance": "",
            "support_levels": [],
            "resistance_levels": [],
            "vwap": "",
            "ma20": "",
            "main_support_val": 0,
            "main_resistance_val": 0,
            "vwap_val": 0
        }
    
    # 核心指標計算
    close_prices = df['收盤價'].values
    volumes = df['成交量'].values
    
    # 1. 成交量加權平均價（VWAP）
    vwap = (close_prices * volumes).sum() / volumes.sum()
    vwap = round(vwap, 2)
    
    # 2. 20日均線
    ma20 = df['收盤價'].rolling(window=20).mean().iloc[-1]
    ma20 = round(ma20, 2)
    
    # 3. 價格分位數
    price_20 = round(df['收盤價'].quantile(0.2), 2)
    price_80 = round(df['收盤價'].quantile(0.8), 2)
    
    # 4. 布林帶
    std20 = df['收盤價'].rolling(window=20).std().iloc[-1]
    bollinger_lower = round(ma20 - 2 * std20, 2)
    bollinger_upper = round(ma20 + 2 * std20, 2)
    
    # 5. 密集成交區識別
    price_min = close_prices.min()
    price_max = close_prices.max()
    price_bins = pd.cut(close_prices, bins=10, include_lowest=True)
    volume_by_bin = df.groupby(price_bins)['成交量'].sum()
    volume_pct = volume_by_bin / volume_by_bin.sum()
    
    # 取成交量佔比最高的區間
    high_volume_bin = volume_pct.idxmax()
    main_support = round(high_volume_bin.left, 2)
    main_resistance = round(high_volume_bin.right, 2)
    
    # 整合所有支撐/壓力位
    support_levels = sorted([bollinger_lower, price_20, round(vwap * 0.98, 2)])
    resistance_levels = sorted([round(vwap * 1.02, 2), price_80, bollinger_upper])
    
    return {
        "error": "",
        "main_support": str(main_support),
        "main_resistance": str(main_resistance),
        "support_levels": [str(x) for x in support_levels],
        "resistance_levels": [str(x) for x in resistance_levels],
        "vwap": str(vwap),
        "ma20": str(ma20),
        "main_support_val": main_support,
        "main_resistance_val": main_resistance,
        "vwap_val": vwap
    }

def detect_w_bottom_pattern(df):
    """識別W底（雙底）反轉形態"""
    df = df.copy()
    df = df[df['成交量'] > 0]
    
    # 至少需要20天數據
    if len(df) < 20:
        return {
            "is_w_bottom": False,
            "confidence": 0,
            "pattern_info": "數據不足（需至少20天有效數據）",
            "bottom1_price": "",
            "bottom2_price": "",
            "neckline_price": "",
            "confirmation": "",
            "trend_signal": "",
            "volume_analysis": ""
        }
    
    # 取得價格數據
    lows = df['最低價'].values
    closes = df['收盤價'].values
    highs = df['最高價'].values
    
    # 1. 找出最近的兩個低點
    recent_lows = lows[-15:]
    recent_closes = closes[-15:]
    recent_highs = highs[-15:]
    
    # 找出局部低點
    local_bottoms = []
    for i in range(1, len(recent_lows)-1):
        if recent_lows[i] < recent_lows[i-1] and recent_lows[i] < recent_lows[i+1]:
            local_bottoms.append((i, recent_lows[i]))
    
    # 至少需要兩個局部低點
    if len(local_bottoms) < 2:
        return {
            "is_w_bottom": False,
            "confidence": 0,
            "pattern_info": "未識別到兩個明顯的局部低點",
            "bottom1_price": "",
            "bottom2_price": "",
            "neckline_price": "",
            "confirmation": "",
            "trend_signal": "",
            "volume_analysis": ""
        }
    
    # 取最後兩個低點
    bottom1_idx, bottom1_price = local_bottoms[-2]
    bottom2_idx, bottom2_price = local_bottoms[-1]
    
    # W底條件1：兩個低點價格相近（誤差在3%以內）
    price_diff_pct = abs(bottom1_price - bottom2_price) / min(bottom1_price, bottom2_price) * 100
    if price_diff_pct > 3:
        return {
            "is_w_bottom": False,
            "confidence": 0,
            "pattern_info": f"兩個低點價格差異過大（{price_diff_pct:.1f}% > 3%）",
            "bottom1_price": f"{bottom1_price:.2f}",
            "bottom2_price": f"{bottom2_price:.2f}",
            "neckline_price": "",
            "confirmation": "",
            "trend_signal": "",
            "volume_analysis": ""
        }
    
    # W底條件2：第二個底點成交量萎縮
    bottom1_volume = df.iloc[-15:]['成交量'].iloc[bottom1_idx]
    bottom2_volume = df.iloc[-15:]['成交量'].iloc[bottom2_idx]
    volume_diff_pct = (bottom1_volume - bottom2_volume) / bottom1_volume * 100
    
    # W底條件3：頸線位突破確認
    neckline_idx = max(bottom1_idx, bottom2_idx) if bottom1_idx < bottom2_idx else max(bottom2_idx, bottom1_idx)
    neckline_price = max(recent_highs[min(bottom1_idx, bottom2_idx):max(bottom1_idx, bottom2_idx)+1])
    
    # 檢查是否突破頸線位
    latest_close = recent_closes[-1]
    breakout_confirmation = latest_close > neckline_price
    
    # 計算置信度
    confidence = 0
    if price_diff_pct <= 3:
        confidence += 40
    if volume_diff_pct > 10:
        confidence += 30
    if breakout_confirmation:
        confidence += 30
    
    # 多空轉折判斷
    trend_signal = ""
    if breakout_confirmation:
        trend_signal = "看多（W底形態確認，突破頸線位）"
    elif latest_close > (bottom1_price + bottom2_price) / 2:
        trend_signal = "偏多（W底形態形成中，未突破頸線）"
    else:
        trend_signal = "觀望（W底形態未確認）"
    
    # 確認是否為W底
    is_w_bottom = confidence >= 70
    
    return {
        "is_w_bottom": is_w_bottom,
        "confidence": confidence,
        "pattern_info": "識別到W底（雙底）反轉形態" if is_w_bottom else "W底形態特徵不足",
        "bottom1_price": f"{bottom1_price:.2f}",
        "bottom2_price": f"{bottom2_price:.2f}",
        "neckline_price": f"{neckline_price:.2f}",
        "confirmation": "已突破頸線位" if breakout_confirmation else "未突破頸線位",
        "trend_signal": trend_signal,
        "volume_analysis": f"第二個底成交量較第一個底減少{volume_diff_pct:.1f}%" if volume_diff_pct > 0 else f"第二個底成交量較第一個底增加{abs(volume_diff_pct):.1f}%"
    }

def analyze_bull_bear_turn(df, sr_result, latest_price):
    """綜合分析多空轉折"""
    if sr_result["error"] or latest_price is None:
        return {
            "overall_signal": "無法判斷",
            "analysis": "數據不足，無法進行多空分析",
            "key_levels": "",
            "trend_strength": "",
            "trading_strategy": "",
            "w_pattern": {}
        }
    
    # 轉換為數值
    latest_price = float(latest_price)
    main_support = float(sr_result["main_support_val"])
    main_resistance = float(sr_result["main_resistance_val"])
    vwap = float(sr_result["vwap_val"])
    
    # 1. 價格位置分析
    price_position = ""
    if latest_price > main_resistance:
        price_position = "強勢區間（突破主要壓力位）"
    elif latest_price > vwap:
        price_position = "偏多區間（在平均成本上方）"
    elif latest_price > main_support:
        price_position = "震盪區間（在支撐壓力之間）"
    else:
        price_position = "弱勢區間（跌破主要支撐位）"
    
    # 2. W底形態分析
    w_pattern = detect_w_bottom_pattern(df)
    
    # 3. 趨勢強度分析
    trend_strength = ""
    if w_pattern["is_w_bottom"] and price_position in ["強勢區間", "偏多區間"]:
        trend_strength = "強多頭趨勢"
    elif price_position == "強勢區間":
        trend_strength = "多頭趨勢"
    elif price_position == "弱勢區間":
        trend_strength = "空頭趨勢"
    else:
        trend_strength = "震盪趨勢"
    
    # 4. 整體信號
    overall_signal = ""
    if trend_strength == "強多頭趨勢":
        overall_signal = "買入（強多頭信號）"
    elif trend_strength == "多頭趨勢":
        overall_signal = "增持（多頭信號）"
    elif trend_strength == "空頭趨勢":
        overall_signal = "賣出（空頭信號）"
    else:
        overall_signal = "觀望（震盪行情）"
    
    # 5. 交易策略建議
    trading_strategy = ""
    if overall_signal == "買入":
        target_price = float(w_pattern['neckline_price']) + (float(w_pattern['neckline_price']) - float(w_pattern['bottom2_price']))
        trading_strategy = f"""
1. 進場時機：回踩頸線位（{w_pattern['neckline_price']}）或主要支撐位（{sr_result['main_support']}）進場
2. 止損位置：設在W底第二個低點（{w_pattern['bottom2_price']}）下方3%
3. 獲利目標：第一目標位={target_price:.2f}
4. 加倉時機：突破壓力位（{sr_result['main_resistance']}）後回踩確認
        """
    elif overall_signal == "增持":
        trading_strategy = f"""
1. 進場時機：回踩VWAP（{sr_result['vwap']}）進場
2. 止損位置：設在主要支撐位（{sr_result['main_support']}）下方2%
3. 獲利目標：第一目標位={sr_result['main_resistance']}
4. 注意事項：若跌破VWAP需減倉
        """
    elif overall_signal == "賣出":
        trading_strategy = f"""
1. 出場時機：反彈至主要壓力位（{sr_result['main_resistance']}）減倉
2. 空單進場：反彈至VWAP（{sr_result['vwap']}）可佈局空單
3. 止損位置：設在壓力位上方2%
4. 獲利目標：第一目標位={sr_result['main_support']}
        """
    else:
        trading_strategy = f"""
1. 操作策略：區間交易，支撐位（{sr_result['main_support']}）買，壓力位（{sr_result['main_resistance']}）賣
2. 止損位置：突破區間上下沿2%止損
3. 注意事項：等待明確突破信號再跟進
4. 觀察重點：成交量變化和W底形態確認
        """
    
    # 6. 關鍵價位總結
    key_levels = f"""
支撐位：{sr_result['main_support']}（強支撐）
壓力位：{sr_result['main_resistance']}（強壓力）
均線位：{sr_result['ma20']}（20日均線）
成本價：{sr_result['vwap']}（市場平均成本）
頸線位：{w_pattern['neckline_price']}（W底頸線）
    """
    
    # 7. 綜合分析
    analysis = f"""
【W底形態分析】
形態識別：{w_pattern['pattern_info']}
置信度：{w_pattern['confidence']}%
第一底價：{w_pattern['bottom1_price']}
第二底價：{w_pattern['bottom2_price']}
突破確認：{w_pattern['confirmation']}
成交量分析：{w_pattern['volume_analysis']}

【價格位置分析】
當前價格：{latest_price:.2f}
價格區間：{price_position}
相對VWAP：{'高於' if latest_price > vwap else '低於'}市場平均成本

【多空轉折判斷】
趨勢強度：{trend_strength}
轉折信號：{w_pattern['trend_signal']}
整體判斷：{overall_signal}
    """
    
    return {
        "overall_signal": overall_signal,
        "analysis": analysis,
        "key_levels": key_levels,
        "trend_strength": trend_strength,
        "trading_strategy": trading_strategy,
        "w_pattern": w_pattern
    }

# ==================== UI交互函數 ====================
def update_sr_info_text(code, sr_result, latest_price=None, update_time=None, bull_bear_result=None):
    """更新支撐壓力資訊文本框"""
    sr_info_text.config(state=tk.NORMAL)
    sr_info_text.delete(1.0, tk.END)
    
    if sr_result["error"]:
        sr_info_text.insert(tk.END, f"❌ {sr_result['error']}")
        sr_info_text.config(state=tk.DISABLED)
        return
    
    # 基礎資訊
    price_info = f"最新價格：{latest_price} (數據時間：{update_time})" if latest_price else "最新價格：未取得"
    
    # 構建詳細資訊文本
    detail_info = f"""【{code} - {get_stock_name(code)} 技術分析報告】
{"="*39}
{price_info}
{"="*39}
📊 核心指標：
  籌碼成本價(VWAP)：{sr_result['vwap']}
  20日均線：{sr_result['ma20']}
  主要支撐位：{sr_result['main_support']}
  主要壓力位：{sr_result['main_resistance']}

{"="*39}
🎯 支撐壓力位：
  支撐位（從低到高）：{', '.join(sr_result['support_levels'])}
  壓力位（從低到高）：{', '.join(sr_result['resistance_levels'])}

{"="*39}
🔍 W底（雙底）反轉形態分析："""
    
    # 添加W底分析
    if bull_bear_result:
        detail_info += f"""
  形態識別：{bull_bear_result['w_pattern']['pattern_info']}
  識別置信度：{bull_bear_result['w_pattern']['confidence']}%
  第一底部價：{bull_bear_result['w_pattern']['bottom1_price']}
  第二底部價：{bull_bear_result['w_pattern']['bottom2_price']}
  頸線位價格：{bull_bear_result['w_pattern']['neckline_price']}
  突破確認：{bull_bear_result['w_pattern']['confirmation']}
  成交量分析：{bull_bear_result['w_pattern']['volume_analysis']}

{"="*39}
📈 多空轉折判斷：
  趨勢強度：{bull_bear_result['trend_strength']}
  整體信號：{bull_bear_result['overall_signal']}
  轉折提示：{bull_bear_result['w_pattern']['trend_signal']}

{"="*39}
💡 交易策略建議：
{bull_bear_result['trading_strategy']}

{"="*39}
📋 關鍵價位總結：
{bull_bear_result['key_levels']}"""
    else:
        detail_info += """
  尚未進行多空轉折分析
  請點擊「分析多空轉折」按鈕"""
    
    detail_info += f"""
{"="*39}
📝 數據說明：
  • 主要支撐位：密集成交區下限，買盤集中
  • 主要壓力位：密集成交區上限，賣盤集中
  • VWAP：成交量加權平均價，代表市場平均成本
  • 布林帶：基於20日標準差的動態支撐壓力
  • W底識別：基於最近15天價格走勢和成交量分析
  • 多空判斷：結合價格位置、支撐壓力和形態特徵"""
    
    sr_info_text.insert(tk.END, detail_info)
    sr_info_text.config(state=tk.DISABLED)

def analyze_bull_bear_turn_btn():
    """分析多空轉折按鈕事件處理"""
    code = entry_code.get().strip()
    if not code or not code.isdigit():
        messagebox.showwarning("警告", "請先輸入有效的港股程式碼並查詢行情！")
        return
    
    code = code.zfill(5)
    if code not in HK_DATA_CACHE:
        messagebox.showwarning("警告", "請先點擊「查詢30天行情」獲取數據！")
        return
    
    df = HK_DATA_CACHE[code]['data']
    if df.empty:
        messagebox.showinfo("提示", f"未取得{code}的有效行情數據！")
        return
    
    # 計算支撐壓力位
    sr_result = calculate_support_resistance(df)
    if sr_result["error"]:
        messagebox.showinfo("提示", sr_result["error"])
        return
    
    # 取得實時最新價格
    latest_price, update_time = get_latest_minute_price(code)
    if latest_price is None:
        if not df.empty and '收盤價' in df.columns:
            latest_price = df['收盤價'].iloc[-1]
            update_time = "昨日收盤"
    
    # 分析多空轉折
    bull_bear_result = analyze_bull_bear_turn(df, sr_result, latest_price)
    
    # 更新資訊文本框
    update_sr_info_text(code, sr_result, latest_price, update_time, bull_bear_result)
    
    # 顯示分析結果彈窗
    messagebox.showinfo(
        "多空轉折分析結果",
        f"""
股票代碼：{code} - {get_stock_name(code)}
最新價格：{latest_price:.2f}

【核心判斷】
{bull_bear_result['overall_signal']}
趨勢強度：{bull_bear_result['trend_strength']}

【W底形態】
識別結果：{bull_bear_result['w_pattern']['pattern_info']}
置信度：{bull_bear_result['w_pattern']['confidence']}%

【關鍵價位】
支撐位：{sr_result['main_support']}
壓力位：{sr_result['main_resistance']}
頸線位：{bull_bear_result['w_pattern']['neckline_price']}

詳細分析請查看右側資訊面板！
        """
    )

def calculate_show_sr():
    """計算並顯示支撐壓力位"""
    entry_support.delete(0, tk.END)
    entry_resistance.delete(0, tk.END)
    entry_currentPrice.delete(0, tk.END)
    
    code = entry_code.get().strip()
    if not code or not code.isdigit():
        messagebox.showwarning("警告", "請先輸入有效的港股程式碼並查詢行情！")
        return
    
    code = code.zfill(5)
    if code not in HK_DATA_CACHE:
        messagebox.showwarning("警告", "請先點擊「查詢30天行情」獲取數據！")
        return
    
    df = HK_DATA_CACHE[code]['data']
    if df.empty:
        messagebox.showinfo("提示", f"未取得{code}的有效行情數據！")
        return
    
    # 計算支撐壓力位
    sr_result = calculate_support_resistance(df)
    if sr_result["error"]:
        messagebox.showinfo("提示", sr_result["error"])
        return
    
    # 填充主要支撐/壓力位到輸入框
    entry_support.insert(0, sr_result["main_support"])
    entry_resistance.insert(0, sr_result["main_resistance"])
    
    # 取得實時最新價格
    latest_price, update_time = get_latest_minute_price(code)
    if latest_price is not None:
        entry_currentPrice.insert(0, f"{latest_price:.2f} (數據時間：{update_time})")
    else:
        if not df.empty and '收盤價' in df.columns:
            last_close = df['收盤價'].iloc[-1]
            entry_currentPrice.insert(0, f"{last_close:.2f} (昨日收盤)")
        else:
            entry_currentPrice.insert(0, "未取得")
    
    # 分析W底形態和多空轉折
    bull_bear_result = analyze_bull_bear_turn(df, sr_result, latest_price if latest_price else df['收盤價'].iloc[-1])
    
    # 更新資訊文本框
    update_sr_info_text(code, sr_result, latest_price, update_time, bull_bear_result)
    
    # 重新繪製圖表
    plot_chart(df, chart_frame, sr_result, bull_bear_result['w_pattern'])

def plot_chart(df, frame, sr_result=None, w_pattern=None):
    """繪製K線圖表"""
    global price_line, price_annotation, current_chart_data
    
    current_chart_data = df.copy()
    
    for widget in frame.winfo_children():
        widget.destroy()
    
    if df.empty:
        return
    
    # 準備K線數據
    trade_days = list(range(1, len(df) + 1))
    dates = pd.to_datetime(df['日期'])
    code = df['股票程式碼'].iloc[0]
    name = df['股票名稱'].iloc[0]
    
    # 確保必要的價格欄位存在
    open_prices = df['開盤價'].values if '開盤價' in df.columns else df['收盤價'].values
    high_prices = df['最高價'].values if '最高價' in df.columns else df['收盤價'].values
    low_prices = df['最低價'].values if '最低價' in df.columns else df['收盤價'].values
    close_prices = df['收盤價'].values
    
    # 建立圖表
    fig, ax = plt.subplots(figsize=(10, 4), dpi=70)
    
    # 繪製K線
    for i in range(len(df)):
        if close_prices[i] > open_prices[i]:
            color = '#FF0000'  # 紅色上漲
            ax.bar(trade_days[i], close_prices[i] - open_prices[i], 
                   bottom=open_prices[i], color=color, width=0.6)
        elif close_prices[i] < open_prices[i]:
            color = '#008000'  # 綠色下跌
            ax.bar(trade_days[i], open_prices[i] - close_prices[i], 
                   bottom=close_prices[i], color=color, width=0.6)
        else:
            color = '#808080'  # 灰色平盤
            ax.hlines(y=close_prices[i], xmin=trade_days[i]-0.3, xmax=trade_days[i]+0.3, 
                     color=color, linewidth=2)
        
        # 繪製影線
        ax.vlines(trade_days[i], low_prices[i], high_prices[i], color=color, linewidth=1)
    
    # 繪製支撐壓力線
    if sr_result and not sr_result["error"]:
        # 主要支撐位 - 綠色虛線
        support_val = sr_result["main_support_val"]
        if support_val > 0:
            ax.axhline(y=support_val, color='green', linestyle='--', linewidth=2, alpha=0.8, 
                      label=f'主要支撐位 ({support_val})')
        
        # VWAP - 橙色實線
        vwap_val = sr_result["vwap_val"]
        if vwap_val > 0:
            ax.axhline(y=vwap_val, color='orange', linestyle='-', linewidth=2, alpha=0.8,
                      label=f'VWAP ({vwap_val})')
        
        # 主要壓力位 - 紅色虛線
        resistance_val = sr_result["main_resistance_val"]
        if resistance_val > 0:
            ax.axhline(y=resistance_val, color='red', linestyle='--', linewidth=2, alpha=0.8,
                      label=f'主要壓力位 ({resistance_val})')
    
    # 繪製W底形態標記
    if w_pattern and w_pattern.get('is_w_bottom', False):
        try:
            neckline_price = float(w_pattern['neckline_price'])
            ax.axhline(y=neckline_price, color='purple', linestyle='-.', linewidth=2.5, alpha=0.9,
                      label=f'W底頸線位 ({neckline_price})')
            
            # 標記兩個底部
            bottom1_price = float(w_pattern['bottom1_price'])
            bottom2_price = float(w_pattern['bottom2_price'])
            
            # 找出對應的X軸位置
            bottom1_idx = np.where(low_prices == bottom1_price)[0]
            bottom2_idx = np.where(low_prices == bottom2_price)[0]
            
            if len(bottom1_idx) > 0:
                ax.scatter(trade_days[bottom1_idx[0]], bottom1_price, color='blue', s=50, 
                          marker='^', label=f'W底1 ({bottom1_price})', zorder=10)
            
            if len(bottom2_idx) > 0:
                ax.scatter(trade_days[bottom2_idx[0]], bottom2_price, color='blue', s=50, 
                          marker='^', label=f'W底2 ({bottom2_price})', zorder=10)
                
        except:
            pass
    
    # 圖表樣式設定
    title = f'港股 {code} ({name}) 最近{len(df)}個交易日K線走勢' if name != "未知" else f'港股 {code} 最近{len(df)}個交易日K線走勢'
    ax.set_title(title, fontsize=11, fontweight='bold')
    ax.set_xlabel('交易天數 (第N個交易日)', fontsize=9)
    ax.set_ylabel('價格 (HK$)', fontsize=9)
    ax.grid(alpha=0.2)
    
    # 設置X軸刻度
    tick_interval = max(1, len(df) // 8)
    tick_positions = list(range(1, len(df) + 1, tick_interval))
    tick_labels = [dates[i-1].strftime('%Y-%m-%d') for i in tick_positions]
    
    ax.set_xticks(tick_positions)
    ax.set_xticklabels(tick_labels, rotation=40, ha='right', fontsize=8)
    
    # 設置X軸範圍
    ax.set_xlim(0.5, len(df) + 0.5)
    
    # 添加圖例
    ax.legend(loc='upper left', fontsize=8, framealpha=0.9)
    
    plt.tight_layout(pad=0.5)
    
    canvas = FigureCanvasTkAgg(fig, master=frame)
    canvas.mpl_connect('button_press_event', on_chart_click)
    canvas.draw()
    canvas.get_tk_widget().pack(fill="both", expand=True)

def on_chart_click(event):
    """處理圖表點擊事件"""
    global price_line, price_annotation, current_clicked_kline, current_chart_data
    
    if event.inaxes is None:
        return
    
    x = event.xdata
    y = event.ydata
    
    # 移除之前的價格線和標註
    if price_line:
        price_line.remove()
        price_line = None
    if price_annotation:
        price_annotation.remove()
        price_annotation = None
    
    # 繪製新的價格水平線
    price_line = Line2D([event.inaxes.get_xlim()[0], event.inaxes.get_xlim()[1]], 
                       [y, y], 
                       color='blue', 
                       linestyle=':', 
                       linewidth=1.5,
                       alpha=0.8,
                       zorder=10)
    event.inaxes.add_line(price_line)
    
    # 添加價格標註
    price_annotation = event.inaxes.annotate(
        f'價格: {y:.2f}',
        xy=(x, y),
        xytext=(0, -15),
        textcoords='offset points',
        bbox=dict(boxstyle='round,pad=0.3', fc='yellow', alpha=0.8),
        fontsize=9,
        ha='center',
        va='top',
        zorder=11
    )
    
    # 檢查是否點擊了K線
    if current_chart_data is not None and len(current_chart_data) > 0:
        trade_days = list(range(1, len(current_chart_data) + 1))
        if x is not None:
            closest_idx = min(range(len(trade_days)), key=lambda i: abs(trade_days[i] - x))
            current_clicked_kline = closest_idx
            
            # 選中表格對應行
            if tree and current_chart_data is not None:
                for item in tree.selection():
                    tree.selection_remove(item)
                
                items = tree.get_children()
                if closest_idx < len(items):
                    tree.selection_set(items[closest_idx])
                    tree.see(items[closest_idx])
    
    event.canvas.draw()

def query_data(event=None):
    """查詢數據主函數"""
    close_suggestion_window()
    
    for item in tree.get_children():
        tree.delete(item)
    
    code = entry_code.get().strip()
    if not code:
        messagebox.showwarning("警告", "請輸入港股程式碼！")
        return
    if not code.isdigit():
        messagebox.showwarning("警告", "程式碼只能是數字！")
        return
    
    code = code.zfill(5)
    update_current_code_index(code)
    
    df = get_hk_daily_data(code)
    
    if df.empty:
        messagebox.showinfo("提示", f"未取得{code}的數據！")
        status_var.set("📌 請輸入港股程式碼並點擊查詢按鈕")
        for widget in chart_frame.winfo_children():
            widget.destroy()
        entry_support.delete(0, tk.END)
        entry_resistance.delete(0, tk.END)
        entry_currentPrice.delete(0, tk.END)
        sr_info_text.config(state=tk.NORMAL)
        sr_info_text.delete(1.0, tk.END)
        sr_info_text.insert(tk.END, "❌ 未取得有效數據")
        sr_info_text.config(state=tk.DISABLED)
        return
    
    name = df['股票名稱'].iloc[0]
    count = len(df)
    if code in HK_STOCK_CODE_LIST:
        idx = HK_STOCK_CODE_LIST.index(code) + 1
        total = len(HK_STOCK_CODE_LIST)
        status_text = f"✅ {code} ({name}) - {count}筆數據 (第{idx}/{total}隻)" if name != "未知" else f"✅ {code} - {count}筆數據 (第{idx}/{total}隻)"
    else:
        status_text = f"✅ {code} ({name}) - {count}筆數據" if name != "未知" else f"✅ {code} - {count}筆數據"
    status_var.set(status_text)
    
    columns = df.columns.tolist()
    tree["columns"] = columns
    tree["show"] = "headings"
    
    col_widths = {'股票程式碼':80, '股票名稱':120, '日期':100, '開盤價':80, '最高價':80, '最低價':80, '收盤價':80, '成交量':120, '成交額':120}
    for col in columns:
        tree.heading(col, text=col)
        tree.column(col, width=col_widths.get(col, 100), anchor='se')
        
    numeric_cols = ['開盤價', '最高價', '最低價', '收盤價', '成交額']  
    for _, row in df.iterrows():
        formatted_row = []
        for col_name, value in zip(columns, row.tolist()):
        # 處理數值型欄位（浮點數/整數）
            if col_name in numeric_cols:
                try:
                # 轉換為浮點數並保留兩位小數
                    num_value = float(value)
                    formatted_row.append(f"{num_value:.2f}")
                except (ValueError, TypeError):
                # 無法轉換則保留原始值
                    formatted_row.append(str(value) if pd.notna(value) else "")
                # 成交量保留整數（或根據需求調整）
            elif col_name == '成交量':
                try:
                    formatted_row.append(f"{int(value):,}" if pd.notna(value) else "")
                except (ValueError, TypeError):
                    formatted_row.append(str(value) if pd.notna(value) else "")
        # 其他欄位直接保留原始值
            else:
                formatted_row.append(str(value) if pd.notna(value) else "")
    # 插入格式化後的數據到表格
        tree.insert("", "end", values=formatted_row)
    
    # 計算支撐壓力位
    sr_result = calculate_support_resistance(df)
    # 分析W底形態
    latest_price = df['收盤價'].iloc[-1]
    w_pattern = detect_w_bottom_pattern(df)
    # 繪製圖表
    plot_chart(df, chart_frame, sr_result, w_pattern)
    # 更新支撐壓力資訊
    calculate_show_sr()

def hide_suggestion_on_focusout(event):
    """輸入框失去焦點時關閉提示"""
    if event.widget == entry_code and event.type == '9':
        close_suggestion_window()

def update_progress_bar():
    """安全更新進度條"""
    global progress_after_id
    if root.winfo_exists():
        progress_bar['value'] = load_progress
        if progress_after_id:
            root.after_cancel(progress_after_id)
        progress_after_id = root.after(100, update_progress_bar)

def on_closing():
    """視窗關閉時清理資源"""
    global progress_after_id
    if progress_after_id:
        root.after_cancel(progress_after_id)
    close_suggestion_window()
    root.destroy()

# ==================== UI主程式 ====================
if __name__ == "__main__":
    # 主視窗
    root = tk.Tk()
    root.title("港股30天行情查詢 - K線版 + W底反轉分析")
    root.geometry("1500x800")
    root.resizable(True, True)
    root.protocol("WM_DELETE_WINDOW", on_closing)
    
    # 狀態變數
    status_var = StringVar()
    status_var.set("📌 等待載入港股數據...（自動載入中）")
    
    # 輸入區域
    input_frame = ttk.Frame(root, padding="8")
    input_frame.pack(fill="x")
    
    # 股票程式碼輸入區
    ttk.Label(input_frame, text="港股程式碼/名稱：", font=("Arial", 10)).pack(side="left", padx=5)
    entry_code = ttk.Entry(input_frame, width=20, font=("Arial", 10))
    entry_code.pack(side="left", padx=5)
    entry_code.insert(0, "01797")
    update_current_code_index("01797")
    
    # 查詢按鈕
    query_btn = ttk.Button(input_frame, text="查詢30天行情", command=query_data)
    query_btn.pack(side="left", padx=5)
    
    # 上一個/下一個按鈕
    prev_btn = ttk.Button(input_frame, text="<", command=prev_stock_code, width=3)
    prev_btn.pack(side="left", padx=2)
    next_btn = ttk.Button(input_frame, text=">", command=next_stock_code, width=3)
    next_btn.pack(side="left", padx=2)
    
    # 支撐壓力位輸入框
    ttk.Label(input_frame, text="主要支撐位：", font=("Arial", 10)).pack(side="left", padx=(20, 5))
    entry_support = ttk.Entry(input_frame, width=15, font=("Arial", 10))
    entry_support.pack(side="left", padx=5)
    
    ttk.Label(input_frame, text="主要壓力位：", font=("Arial", 10)).pack(side="left", padx=5)
    entry_resistance = ttk.Entry(input_frame, width=15, font=("Arial", 10))
    entry_resistance.pack(side="left", padx=5)
    
    ttk.Label(input_frame, text="最新價格：", font=("Arial", 10)).pack(side="left", padx=5)
    entry_currentPrice = ttk.Entry(input_frame, width=50, font=("Arial", 10))
    entry_currentPrice.pack(side="left", padx=5)
    
    # 按鈕
    calculate_btn = ttk.Button(input_frame, text="計算支撐壓力位", command=calculate_show_sr)
    calculate_btn.pack(side="left", padx=10)
    
    analyze_btn = ttk.Button(input_frame, text="分析多空轉折", command=analyze_bull_bear_turn_btn)
    analyze_btn.pack(side="left", padx=10)
    
    # 進度條區域
    progress_frame = ttk.Frame(root, padding="5")
    progress_frame.pack(fill="x", expand=False)
    
    progress_label = ttk.Label(progress_frame, text="載入進度：")
    progress_label.pack(side="left", padx=5)
    
    progress_bar = ttk.Progressbar(
        progress_frame,
        orient="horizontal",
        length=800,
        mode="determinate",
        maximum=100
    )
    progress_bar.pack(side="left", padx=5, fill="x", expand=True)
    
    # 主內容框架
    main_content_frame = ttk.Frame(root, padding="5")
    main_content_frame.pack(fill="both", expand=True)
    
    # 圖表區域
    chart_frame = ttk.Frame(main_content_frame)
    chart_frame.pack(side="left", fill="both", expand=True)
    
    # 支撐壓力資訊區域
    sr_info_frame = ttk.Frame(main_content_frame, width=400, relief="solid", borderwidth=1)
    sr_info_frame.pack(side="right", fill="y", padx=(10, 0))
    sr_info_frame.pack_propagate(False)
    
    # 資訊區標題
    sr_info_title = ttk.Label(
        sr_info_frame, 
        text="支撐壓力位 & W底反轉分析", 
        font=("Arial", 12, "bold"),
        padding=5
    )
    sr_info_title.pack(fill="x")
    
    # 滾動條
    sr_info_scroll = Scrollbar(sr_info_frame)
    sr_info_scroll.pack(side="right", fill="y")
    
    # 資訊文本框
    sr_info_text = tk.Text(
        sr_info_frame,
        font=("Arial", 10),
        wrap=tk.WORD,
        yscrollcommand=sr_info_scroll.set,
        padx=10,
        pady=10
    )
    sr_info_text.pack(fill="both", expand=True)
    sr_info_scroll.config(command=sr_info_text.yview)
    
    # 初始提示文本
    sr_info_text.insert(tk.END, """📌 請查詢港股行情後點擊「計算支撐壓力位」或「分析多空轉折」

核心功能：
• K線圖表：紅色上漲，綠色下跌，灰色平盤
• 支撐壓力：基於密集成交區和技術指標計算
• W底識別：自動識別雙底反轉形態（置信度評分）
• 多空判斷：結合價格位置和形態給出交易建議
• 圖表交互：點擊顯示價格線，支援K線選中

操作流程：
1. 輸入港股程式碼（如01797）
2. 點擊「查詢30天行情」獲取基礎數據
3. 點擊「計算支撐壓力位」查看關鍵價位
4. 點擊「分析多空轉折」獲取W底和交易建議""")
    sr_info_text.config(state=tk.DISABLED)
    
    # 表格區域
    table_frame = ttk.Frame(root, padding="5")
    table_frame.pack(fill="both", expand=True)
    
    # 捲動條
    y_scroll = ttk.Scrollbar(table_frame, orient="vertical")
    x_scroll = ttk.Scrollbar(table_frame, orient="horizontal")
    
    tree = ttk.Treeview(
        table_frame,
        yscrollcommand=y_scroll.set,
        xscrollcommand=x_scroll.set,
        show="headings",
        selectmode="browse"
    )
    
    y_scroll.pack(side="right", fill="y")
    x_scroll.pack(side="bottom", fill="x")
    tree.pack(fill="both", expand=True)
    
    # 狀態欄
    status_bar = ttk.Label(root, textvariable=status_var, relief="sunken", padding=2)
    status_bar.pack(fill="x", side="bottom", padx=5, pady=2)
    
    # 事件綁定
    root.bind('<Button-1>', lambda e: close_suggestion_window() if e.widget == root else None)
    root.bind('<Left>', lambda e: prev_stock_code())
    root.bind('<Right>', lambda e: next_stock_code())
    
    entry_code.bind('<KeyRelease>', update_suggestion_list)
    entry_code.bind('<Return>', query_data)
    entry_code.bind('<FocusOut>', hide_suggestion_on_focusout)
    entry_code.bind('<Left>', lambda e: prev_stock_code())
    entry_code.bind('<Right>', lambda e: next_stock_code())
    
    # 啟動進度條更新
    progress_after_id = None
    update_load_progress(status_var, 0, "初始化載入")
    
    # 自動後台載入港股數據
    root.after(1000, lambda: threading.Thread(target=load_hk_stock_name_map, args=(status_var,), daemon=True).start())
    
    # 啟動主循環
    try:
        root.mainloop()
    except KeyboardInterrupt:
        on_closing()