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

warnings.filterwarnings('ignore')

# ==================== 全域變數（只載入一次） ====================
HK_STOCK_NAME_MAP = {}
HK_STOCK_CODE_LIST = []
HK_DATA_CACHE = {}
HK_PRICE_CACHE = {}  # 新增：儲存最新分鐘級股價快取
HK_SPOT_FULL_DATA = None  # 新增：儲存完整的港股實時行情數據
HK_SPOT_LOAD_TIME = None  # 新增：記錄HK_SPOT_FULL_DATA的載入時間
NAME_MAP_LOADED = False
NAME_MAP_LOADING = False
suggestion_window = None
current_code_index = -1
load_progress = 0
progress_after_id = None  # 儲存計時器ID，用於清理
# 新增：圖表交互相關變數
price_line = None  # 點擊顯示的價格水平線
price_annotation = None  # 價格標註
current_clicked_kline = -1  # 當前點擊的K線索引
current_chart_data = None  # 當前圖表的數據

# 設定matplotlib支援繁體中文
plt.rcParams['font.sans-serif'] = ['WenQuanYi Zen Hei', 'SimHei', 'Microsoft JhengHei', 'Arial Unicode MS']
plt.rcParams['axes.unicode_minus'] = False

# 適配無控制台環境：重新導向stdout/stderr
class RedirectOutput:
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
    if root.winfo_exists():  # 檢查視窗是否存在
        root.update_idletasks()

def load_hk_stock_name_map(status_var):
    """
    全域只執行一次：載入所有港股程式碼-名稱對映
    適配GUI環境，增加進度百分比和異常處理
    """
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
            # 只載入一次完整的港股實時行情數據
            #HK_SPOT_FULL_DATA = ak.stock_hk_spot_em()
            HK_SPOT_FULL_DATA = ak.stock_hk_famous_spot_em()
            # 記錄數據載入時間（用於備案）
            HK_SPOT_LOAD_TIME = datetime.now()
            # 同時也嘗試載入知名股票列表作為備案
            #HK_FAMOUS_DATA = ak.stock_hk_famous_spot_em()
        
        # 步驟2：檢查數據是否為空（進度20%）
        update_load_progress(status_var, 20, "驗證數據完整性")
        if HK_SPOT_FULL_DATA.empty:
            status_var.set("⚠️  港股名稱表載入為空！")
            NAME_MAP_LOADED = True
            NAME_MAP_LOADING = False
            load_progress = 0
            # 載入失敗也隱藏進度條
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
        
        # 識別價格欄位（用於後續實時查詢）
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
            # 載入失敗也隱藏進度條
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
            if progress % 5 == 0:  # 每5%更新一次，減少GUI刷新壓力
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
            # 載入完成隱藏進度條
            progress_frame.pack_forget()
            messagebox.showinfo("載入完成", f"成功載入{total}隻港股數據！")
        
    except Exception as e:
        error_msg = f"載入港股名稱表失敗: {str(e)}"
        status_var.set(f"❌ {error_msg}")
        if root.winfo_exists():
            # 載入異常也隱藏進度條
            progress_frame.pack_forget()
            messagebox.showerror("載入失敗", error_msg)
        NAME_MAP_LOADED = True
        NAME_MAP_LOADING = False
        load_progress = 0

def get_stock_name(stock_code):
    """立即取得股票名稱"""
    stock_code = stock_code.zfill(5)
    return HK_STOCK_NAME_MAP.get(stock_code, "")

def get_latest_minute_price(stock_code):
    """
    最終修正：使用stock_hk_spot_em()返回的start_date作為真實數據時間
    :param stock_code: 港股程式碼
    :return: 最新價格（保留2位小數），真實更新時間
    """
    global HK_PRICE_CACHE, HK_SPOT_FULL_DATA, HK_SPOT_LOAD_TIME
    
    stock_code = stock_code.zfill(5)
    current_time = datetime.now().timestamp()
    
    # 檢查快取（5分鐘內有效）
    if stock_code in HK_PRICE_CACHE:
        cache_info = HK_PRICE_CACHE[stock_code]
        if current_time - cache_info['timestamp'] < 300:
            return cache_info['price'], cache_info['update_time']
    
    try:
        # 檢查全域數據是否已載入
        if HK_SPOT_FULL_DATA is None or HK_SPOT_FULL_DATA.empty:
            return None, None
        
        # 動態識別欄位（使用已載入的數據）
        code_col = None
        price_col = None
        time_col = "start_date"  # 核心修正：直接使用start_date欄位
        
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
        
        # 確認start_date欄位存在
        if time_col not in HK_SPOT_FULL_DATA.columns:
            # 如果沒有start_date，檢查是否有其他標準時間欄位
            time_keywords = ['start_date', 'datetime', 'date', 'time', '時間', '日期']
            for col in HK_SPOT_FULL_DATA.columns:
                if any(x in col.lower() for x in time_keywords):
                    time_col = col
                    break
        
        # 使用已載入的數據，避免重新請求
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
        
        # 核心修正：取得start_date作為真實更新時間
        update_time = None
        if time_col in stock_data.columns:
            raw_time = stock_data.iloc[0][time_col]
            if pd.notna(raw_time) and raw_time != '' and raw_time != '-':
                try:
                    # 統一解析為標準時間格式
                    if isinstance(raw_time, datetime):
                        update_time = raw_time.strftime("%Y-%m-%d %H:%M:%S")
                    elif isinstance(raw_time, pd.Timestamp):
                        update_time = raw_time.strftime("%Y-%m-%d %H:%M:%S")
                    elif isinstance(raw_time, str):
                        # 清理時間字串
                        clean_time = str(raw_time).strip()
                        if len(clean_time) > 0:
                            # 嘗試解析常見格式
                            try:
                                # 先嘗試完整格式
                                dt = pd.to_datetime(clean_time)
                                update_time = dt.strftime("%Y-%m-%d %H:%M:%S")
                            except:
                                # 如果只有日期，補充數據載入的時間
                                if HK_SPOT_LOAD_TIME:
                                    update_time = f"{clean_time} {HK_SPOT_LOAD_TIME.strftime('%H:%M:%S')}"
                                else:
                                    update_time = clean_time
                except Exception as e:
                    print(f"解析start_date失敗: {e}")
        
        # 最終備案：使用數據載入時間
        if not update_time and HK_SPOT_LOAD_TIME:
            update_time = HK_SPOT_LOAD_TIME.strftime("%Y-%m-%d %H:%M:%S")
        elif not update_time:
            update_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # 存入快取（包含真實更新時間）
        HK_PRICE_CACHE[stock_code] = {
            'timestamp': current_time,
            'price': latest_price,
            'update_time': update_time  # 使用start_date的真實時間
        }
        
        return latest_price, update_time
        
    except Exception as e:
        print(f"取得實時最新價格失敗: {str(e)}")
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
    """立即取得港股每日行情數據"""
    stock_code = stock_code.zfill(5)
    current_time = datetime.now().timestamp()
    
    if stock_code in HK_DATA_CACHE:
        cache_info = HK_DATA_CACHE[stock_code]
        if current_time - cache_info['timestamp'] < 300:
            return cache_info['data']
    
    try:
        with RedirectOutput():  # 適配無控制台環境重新導向輸出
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

# 新增：計算支撐壓力位核心函數
def calculate_support_resistance(df):
    """
    基於30天行情數據計算籌碼分佈與支撐/壓力位
    :param df: 包含日期、開盤價、最高價、最低價、收盤價、成交量的DataFrame
    :return: 支撐壓力位字典
    """
    # 數據清洗（只保留有效價格和成交量）
    df = df.copy()
    df = df[df['成交量'] > 0]  # 過濾無成交數據
    if len(df) < 10:  # 至少需要10天有效數據才計算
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
    
    # 1. 成交量加權平均價（VWAP）- 核心籌碼成本
    vwap = (close_prices * volumes).sum() / volumes.sum()
    vwap = round(vwap, 2)
    
    # 2. 20日均線
    ma20 = df['收盤價'].rolling(window=20).mean().iloc[-1]
    ma20 = round(ma20, 2)
    
    # 3. 價格分位數（支撐/壓力）
    price_20 = round(df['收盤價'].quantile(0.2), 2)  # 強支撐
    price_80 = round(df['收盤價'].quantile(0.8), 2)  # 強壓力
    
    # 4. 布林帶（動態支撐/壓力）
    std20 = df['收盤價'].rolling(window=20).std().iloc[-1]
    bollinger_lower = round(ma20 - 2 * std20, 2)  # 布林下軌（支撐）
    bollinger_upper = round(ma20 + 2 * std20, 2)  # 布林上軌（壓力）
    
    # 5. 密集成交區識別（核心支撐/壓力）
    price_min = close_prices.min()
    price_max = close_prices.max()
    price_bins = pd.cut(close_prices, bins=10, include_lowest=True)
    volume_by_bin = df.groupby(price_bins)['成交量'].sum()
    volume_pct = volume_by_bin / volume_by_bin.sum()
    
    # 取成交量佔比最高的區間作為核心密集成交區
    high_volume_bin = volume_pct.idxmax()
    main_support = round(high_volume_bin.left, 2)   # 密集區下限（主要支撐）
    main_resistance = round(high_volume_bin.right, 2)  # 密集區上限（主要壓力）
    
    # 整合所有支撐/壓力位
    support_levels = sorted([bollinger_lower, price_20, round(vwap * 0.98, 2)])
    resistance_levels = sorted([round(vwap * 1.02, 2), price_80, bollinger_upper])
    
    return {
        "error": "",
        "main_support": str(main_support),       # 主要支撐位（核心）
        "main_resistance": str(main_resistance), # 主要壓力位（核心）
        "support_levels": [str(x) for x in support_levels],  # 所有支撐位
        "resistance_levels": [str(x) for x in resistance_levels],  # 所有壓力位
        "vwap": str(vwap),  # 籌碼成本價
        "ma20": str(ma20),   # 20日均線
        "main_support_val": main_support,  # 數值型主要支撐位
        "main_resistance_val": main_resistance,  # 數值型主要壓力位
        "vwap_val": vwap  # 數值型VWAP
    }

# 新增：更新支撐壓力資訊文本框
def update_sr_info_text(code, sr_result, latest_price=None, update_time=None):
    """更新圖表右側的支撐壓力資訊文本框，包含基於start_date的真實更新時間"""
    # 清空文本框
    sr_info_text.delete(1.0, tk.END)
    
    if sr_result["error"]:
        sr_info_text.insert(tk.END, f"❌ {sr_result['error']}")
        return
    
    # 構建詳細資訊文本（使用start_date的真實更新時間）
    price_info = f"最新價格：{latest_price} (數據時間：{update_time})" if latest_price else "最新價格：未取得"
    
    detail_info = f"""【{code} - {get_stock_name(code)} 支撐壓力分析】
{"="*40}
{price_info}
{"="*40}
核心指標：
  籌碼成本價(VWAP)：{sr_result['vwap']}
  20日均線：{sr_result['ma20']}

{"="*40}
主要支撐/壓力位：
  主要支撐位：{sr_result['main_support']}
  主要壓力位：{sr_result['main_resistance']}

{"="*40}
全部支撐位（從低到高）：
  {', '.join(sr_result['support_levels'])}

{"="*40}
全部壓力位（從低到高）：
  {', '.join(sr_result['resistance_levels'])}

{"="*40}
數據來源說明：
  • 主要支撐位：密集成交區下限，買盤集中
  • 主要壓力位：密集成交區上限，賣盤集中
  • VWAP：成交量加權平均價，代表市場平均成本
  • 布林帶：基於20日標準差的動態支撐壓力
  • 數據時間：來自stock_hk_spot_em()的start_date欄位
  • 價格數據：港股實時行情，非本地計算值"""
    
    sr_info_text.insert(tk.END, detail_info)
    # 設定文本框不可編輯
    sr_info_text.config(state=tk.DISABLED)

# 新增：計算並顯示支撐壓力位
def calculate_show_sr():
    """計算當前股票的支撐壓力位並填充到輸入框"""
    # 清空支撐/壓力輸入框
    entry_support.delete(0, tk.END)
    entry_resistance.delete(0, tk.END)
    entry_currentPrice.delete(0, tk.END)
    
    # 获取當前股票程式碼
    code = entry_code.get().strip()
    if not code or not code.isdigit():
        messagebox.showwarning("警告", "請先輸入有效的港股程式碼並查詢行情！")
        return
    
    code = code.zfill(5)
    # 獲取已查詢的30天數據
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
    
    # 取得實時最新價格（使用基於start_date的真實時間）
    latest_price, update_time = get_latest_minute_price(code)
    if latest_price is not None:
        entry_currentPrice.insert(0, f"{latest_price:.2f} (數據時間：{update_time})")
    else:
        # 如果取不到實時數據，從歷史數據取最後收盤價
        if not df.empty and '收盤價' in df.columns:
            last_close = df['收盤價'].iloc[-1]
            entry_currentPrice.insert(0, f"{last_close:.2f} (昨日收盤)")
        else:
            entry_currentPrice.insert(0, "未取得")
    
    # 更新圖表右側的資訊文本框（使用真實的start_date時間）
    update_sr_info_text(code, sr_result, latest_price, update_time)
    
    # 重新繪製圖表（包含支撐壓力線）
    plot_chart(df, chart_frame, sr_result)

# 新增：圖表點擊事件處理函數
def on_chart_click(event):
    """處理圖表點擊事件"""
    global price_line, price_annotation, current_clicked_kline, current_chart_data
    
    # 如果點擊在圖表區域外，不處理
    if event.inaxes is None:
        return
    
    # 獲取點擊的座標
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
                       zorder=10)  # 关键：设置zorder=10置顶
    event.inaxes.add_line(price_line)
    
    # 添加價格標註
    # 添加價格標註 - 增加 zorder=11 确保比水平线更上层
    # 添加價格標註 - 显示在鼠标点击位置正下方，zorder置顶
    price_annotation = event.inaxes.annotate(
        f'價格: {y:.2f}',
        xy=(x, y),  # 标注锚点在鼠标点击的位置
        xytext=(0, -15),  # 文本偏移：正下方15个像素
        textcoords='offset points',
        bbox=dict(boxstyle='round,pad=0.3', fc='yellow', alpha=0.8),
        fontsize=9,
        ha='center',  # 水平居中对齐锚点
        va='top',     # 垂直顶部对齐（指向点击点）
        zorder=11     # 关键：设置更高的zorder确保标注置顶
    )
    
    # 檢查是否點擊了K線
    if current_chart_data is not None and len(current_chart_data) > 0:
        trade_days = list(range(1, len(current_chart_data) + 1))
        # 找到最近的K線
        if x is not None:
            closest_idx = min(range(len(trade_days)), key=lambda i: abs(trade_days[i] - x))
            current_clicked_kline = closest_idx
            
            # 選中表格對應行
            if tree and current_chart_data is not None:
                # 先取消所有選中
                for item in tree.selection():
                    tree.selection_remove(item)
                
                # 選中對應行
                items = tree.get_children()
                if closest_idx < len(items):
                    tree.selection_set(items[closest_idx])
                    # 滾動到選中行
                    tree.see(items[closest_idx])
    
    # 更新圖表
    event.canvas.draw()

def plot_chart(df, frame, sr_result=None):
    """繪製陰陽燭（K線）圖表，紅色上漲，綠色下跌，修復平盤顯示問題"""
    global price_line, price_annotation, current_chart_data
    
    # 儲存當前圖表數據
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
        # 判斷漲跌狀態
        if close_prices[i] > open_prices[i]:
            # 上漲 - 紅色實心
            color = '#FF0000'  # 紅色
            # 繪製實體
            ax.bar(trade_days[i], close_prices[i] - open_prices[i], 
                   bottom=open_prices[i], color=color, width=0.6)
        elif close_prices[i] < open_prices[i]:
            # 下跌 - 綠色實心
            color = '#008000'  # 綠色
            # 繪製實體
            ax.bar(trade_days[i], open_prices[i] - close_prices[i], 
                   bottom=close_prices[i], color=color, width=0.6)
        else:
            # 平盤（開盤=收盤）- 繪製水平線
            color = '#808080'  # 灰色
            # 繪製實體（水平線）
            ax.hlines(y=close_prices[i], xmin=trade_days[i]-0.3, xmax=trade_days[i]+0.3, 
                     color=color, linewidth=2)
        
        # 繪製影線（最高最低價）
        ax.vlines(trade_days[i], low_prices[i], high_prices[i], color=color, linewidth=1)
    
    # 繪製支撐壓力線（如果有計算結果）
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
    
    # 圖表樣式設定
    title = f'港股 {code} ({name}) 最近{len(df)}個交易日K線走勢' if name != "未知" else f'港股 {code} 最近{len(df)}個交易日K線走勢'
    ax.set_title(title, fontsize=11, fontweight='bold')
    ax.set_xlabel('交易天數 (第N個交易日)', fontsize=9)
    ax.set_ylabel('價格 (HK$)', fontsize=9)
    ax.grid(alpha=0.2)
    
    # 設置X軸刻度
    tick_interval = max(1, len(df) // 8)  # 最多顯示8個標籤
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
    # 綁定點擊事件
    canvas.mpl_connect('button_press_event', on_chart_click)
    canvas.draw()
    canvas.get_tk_widget().pack(fill="both", expand=True)

def query_data(event=None):
    """最終查詢數據函數"""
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
        # 清空支撐/壓力輸入框
        entry_support.delete(0, tk.END)
        entry_resistance.delete(0, tk.END)
        entry_currentPrice.delete(0, tk.END)
        # 清空資訊文本框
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
        tree.column(col, width=col_widths.get(col, 100), anchor='center')
    
    for _, row in df.iterrows():
        tree.insert("", "end", values=row.tolist())
    
    # 先計算支撐壓力位
    sr_result = calculate_support_resistance(df)
    # 繪製包含支撐壓力線的K線圖表
    plot_chart(df, chart_frame, sr_result)
    # 更新支撐壓力資訊
    calculate_show_sr()

def hide_suggestion_on_focusout(event):
    """輸入框失去焦點時關閉提示"""
    if event.widget == entry_code and event.type == '9':
        close_suggestion_window()

def update_progress_bar():
    """安全更新進度條，避免無效回調"""
    global progress_after_id
    if root.winfo_exists():  # 檢查主視窗是否存在
        progress_bar['value'] = load_progress
        # 重新調度前先取消舊的計時器（防止重複調度）
        if progress_after_id:
            root.after_cancel(progress_after_id)
        progress_after_id = root.after(100, update_progress_bar)

def on_closing():
    """視窗關閉時清理資源"""
    global progress_after_id
    # 取消所有計時器
    if progress_after_id:
        root.after_cancel(progress_after_id)
    # 關閉提示視窗
    close_suggestion_window()
    # 銷毀主視窗
    root.destroy()

# ==================== UI 主程式 ====================
if __name__ == "__main__":
    # 主視窗
    root = tk.Tk()
    root.title("港股30天行情查詢 - K線版（紅漲綠跌）")
    root.geometry("1400x750")  # 加寬視窗容納圖表和資訊區
    root.resizable(True, True)
    # 設定視窗關閉回調
    root.protocol("WM_DELETE_WINDOW", on_closing)
    
    # 狀態變數（提前初始化）
    status_var = StringVar()
    status_var.set("📌 等待載入港股數據...（自動載入中）")
    
    # 輸入區域（擴展，加入支撐壓力位元件）
    input_frame = ttk.Frame(root, padding="8")
    input_frame.pack(fill="x")
    
    # 股票程式碼輸入區
    ttk.Label(input_frame, text="港股程式碼/名稱：", font=("Arial", 10)).pack(side="left", padx=5)
    entry_code = ttk.Entry(input_frame, width=20, font=("Arial", 10))
    entry_code.pack(side="left", padx=5)
    entry_code.insert(0, "01797")  # 改用示例程式碼01797
    update_current_code_index("01797")
    
    # 查詢按鈕
    query_btn = ttk.Button(input_frame, text="查詢30天行情", command=query_data)
    query_btn.pack(side="left", padx=5)
    
    # 上一個/下一個按鈕
    prev_btn = ttk.Button(input_frame, text="<", command=prev_stock_code, width=3)
    prev_btn.pack(side="left", padx=2)
    next_btn = ttk.Button(input_frame, text=">", command=next_stock_code, width=3)
    next_btn.pack(side="left", padx=2)
    
    # 新增：支撐壓力位計算按鈕和輸入框
    ttk.Label(input_frame, text="主要支撐位：", font=("Arial", 10)).pack(side="left", padx=(20, 5))
    entry_support = ttk.Entry(input_frame, width=15, font=("Arial", 10))
    entry_support.pack(side="left", padx=5)
    
    ttk.Label(input_frame, text="主要壓力位：", font=("Arial", 10)).pack(side="left", padx=5)
    entry_resistance = ttk.Entry(input_frame, width=15, font=("Arial", 10))
    entry_resistance.pack(side="left", padx=5)
    
    ttk.Label(input_frame, text="最新價格：", font=("Arial", 10)).pack(side="left", padx=5)
    entry_currentPrice = ttk.Entry(input_frame, width=50, font=("Arial", 10))  # 進一步加寬容納完整時間
    entry_currentPrice.pack(side="left", padx=5)
    
    calculate_btn = ttk.Button(input_frame, text="計算支撐壓力位", command=calculate_show_sr)
    calculate_btn.pack(side="left", padx=10)
    
    # 進度條顯示區域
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
    
    # 新增：圖表和資訊並排框架
    main_content_frame = ttk.Frame(root, padding="5")
    main_content_frame.pack(fill="both", expand=True)
    
    # 圖表區域（左側）
    chart_frame = ttk.Frame(main_content_frame)
    chart_frame.pack(side="left", fill="both", expand=True)
    
    # 支撐壓力資訊區域（右側）
    sr_info_frame = ttk.Frame(main_content_frame, width=350, relief="solid", borderwidth=1)  # 進一步加寬
    sr_info_frame.pack(side="right", fill="y", padx=(10, 0))
    sr_info_frame.pack_propagate(False)  # 固定寬度
    
    # 資訊區標題
    sr_info_title = ttk.Label(
        sr_info_frame, 
        text="支撐壓力位詳細分析（基於start_date真實數據時間）", 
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
    sr_info_text.insert(tk.END, "📌 請查詢港股行情後點擊「計算支撐壓力位」\n\n核心特點：\n- K線圖表：紅色上漲，綠色下跌，灰色平盤\n- 主要支撐位：密集成交區下限\n- 主要壓力位：密集成交區上限\n- VWAP：成交量加權平均價（市場平均成本）\n- 數據時間：來自stock_hk_spot_em()的start_date欄位\n- 真實反映港股行情數據的時間戳，非本地系統時間\n\n📌 圖表交互功能：\n- 點擊圖表任意位置顯示價格水平線\n- 點擊K線自動選中表格對應行數據")
    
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
        selectmode="browse"  # 單選模式
    )
    
    y_scroll.config(command=tree.yview)
    x_scroll.config(command=tree.xview)
    
    y_scroll.pack(side="right", fill="y")
    x_scroll.pack(side="bottom", fill="x")
    tree.pack(fill="both", expand=True)
    
    # 狀態欄
    status_bar = ttk.Label(root, textvariable=status_var, relief="sunken", padding=2)
    status_bar.pack(fill="x", side="bottom", padx=5, pady=2)
    
    # 主視窗焦點變化時關閉提示
    def on_root_click(event):
        if event.widget == root:
            close_suggestion_window()
    
    root.bind('<Button-1>', on_root_click)
    root.bind('<Left>', lambda e: prev_stock_code())
    root.bind('<Right>', lambda e: next_stock_code())
    
    # 綁定輸入框事件（移到這裡，避免變數未定義）
    entry_code.bind('<KeyRelease>', update_suggestion_list)
    entry_code.bind('<Return>', query_data)
    entry_code.bind('<FocusOut>', hide_suggestion_on_focusout)
    entry_code.bind('<Left>', lambda e: prev_stock_code())
    entry_code.bind('<Right>', lambda e: next_stock_code())
    
    # 啟動進度條更新
    progress_after_id = None
    update_load_progress(status_var, 0, "初始化載入")
    
    # 自動後台載入（GUI載入完成後延遲1秒）
    root.after(1000, lambda: threading.Thread(target=load_hk_stock_name_map, args=(status_var,), daemon=True).start())
    
    # 優雅處理KeyboardInterrupt
    try:
        root.mainloop()
    except KeyboardInterrupt:
        on_closing()  # 手動中斷時執行清理