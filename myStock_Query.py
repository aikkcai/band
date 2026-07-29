import akshare as ak
import pandas as pd
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, Listbox, Scrollbar, StringVar
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.dates as mdates
import warnings
warnings.filterwarnings('ignore')

# ==================== 全域變數（只加載一次） ====================
# 港股代碼-名稱映射表（全域唯一，只加載一次）
HK_STOCK_NAME_MAP = {}
# 排序後的港股代碼列表（用於上下切換）
HK_STOCK_CODE_LIST = []
# 行情數據快取
HK_DATA_CACHE = {}
# 標誌：是否已加載港股名稱表
NAME_MAP_LOADED = False
# 提示視窗物件
suggestion_window = None
# 當前選中的代碼索引
current_code_index = -1

# 設定matplotlib支援繁體中文
plt.rcParams['font.sans-serif'] = ['WenQuanYi Zen Hei', 'SimHei', 'Microsoft JhengHei', 'Arial Unicode MS']
plt.rcParams['axes.unicode_minus'] = False

def load_hk_stock_name_map_once():
    """
    全域只執行一次：加載所有港股代碼-名稱映射
    """
    global HK_STOCK_NAME_MAP, HK_STOCK_CODE_LIST, NAME_MAP_LOADED
    
    if NAME_MAP_LOADED and HK_STOCK_NAME_MAP:
        return
    
    try:
        print("正在加載港股名稱表（僅一次）...")
        hk_spot_df = ak.stock_hk_spot_em()
        
        if hk_spot_df.empty:
            NAME_MAP_LOADED = True
            return
        
        # 動態識別欄位
        code_col = None
        name_col = None
        
        # 識別代碼欄位
        for col in hk_spot_df.columns:
            if any(x in col for x in ['代碼', '代码', 'code', 'symbol']):
                code_col = col
                break
        
        # 識別名稱欄位
        for col in hk_spot_df.columns:
            if any(x in col for x in ['名稱', '名称', 'name']):
                name_col = col
                break
        
        if not code_col or not name_col:
            NAME_MAP_LOADED = True
            return
        
        # 建立映射表和排序後的代碼列表
        hk_spot_df[code_col] = hk_spot_df[code_col].astype(str).str.zfill(5)
        temp_map = {}
        
        for _, row in hk_spot_df.iterrows():
            code = str(row[code_col]).zfill(5)
            name = str(row[name_col]).strip().split('(')[0]
            if code and name and name.lower() != 'nan':
                temp_map[code] = name
        
        # 排序並儲存
        HK_STOCK_NAME_MAP = temp_map
        HK_STOCK_CODE_LIST = sorted(HK_STOCK_NAME_MAP.keys())  # 按代碼排序
        NAME_MAP_LOADED = True
        print(f"港股名稱表加載完成，共{len(HK_STOCK_NAME_MAP)}只股票")
        
    except Exception as e:
        print(f"加載港股名稱表失敗: {e}")
        NAME_MAP_LOADED = True

def get_stock_name_instant(stock_code):
    """瞬間獲取股票名稱"""
    load_hk_stock_name_map_once()
    stock_code = stock_code.zfill(5)
    return HK_STOCK_NAME_MAP.get(stock_code, "")

def search_stock_by_input(input_text):
    """
    根據輸入文本搜索匹配的股票
    支援代碼包含、名稱包含
    """
    load_hk_stock_name_map_once()
    
    matches = []
    input_text = input_text.strip().lower()
    
    if not input_text:
        return matches
    
    # 搜索匹配的股票
    for code, name in HK_STOCK_NAME_MAP.items():
        if (input_text in code.lower()) or (input_text in name.lower()):
            matches.append(f"{code} - {name}")
    
    # 返回前50個匹配結果
    return matches[:50]

def close_suggestion_window():
    """關閉提示視窗"""
    global suggestion_window
    if suggestion_window and suggestion_window.winfo_exists():
        suggestion_window.destroy()
        suggestion_window = None

def update_suggestion_list(event):
    """實時更新提示列表（使用頂層視窗）"""
    global suggestion_window
    
    # 忽略無效按鍵
    ignore_keys = ['Shift_L', 'Shift_R', 'Control_L', 'Control_R', 'Alt_L', 'Alt_R', 'Caps_Lock', 'Tab']
    if event.keysym in ignore_keys:
        return
    
    input_text = entry_code.get()
    suggestions = search_stock_by_input(input_text)
    
    # 關閉舊的提示視窗
    close_suggestion_window()
    
    if not suggestions or not input_text:
        return
    
    # 建立新的頂層提示視窗（永遠在最上層）
    suggestion_window = tk.Toplevel(root)
    suggestion_window.overrideredirect(True)  # 移除視窗框架
    suggestion_window.attributes('-topmost', True)  # 置頂
    
    # 計算視窗位置（輸入框下方）
    x = entry_code.winfo_rootx()
    y = entry_code.winfo_rooty() + entry_code.winfo_height()
    width = entry_code.winfo_width() + 350
    height = min(len(suggestions)*25, 500)
    
    # 設定視窗位置和大小
    suggestion_window.geometry(f"{width}x{height}+{x}+{y}")
    
    # 建立列表框
    listbox = Listbox(
        suggestion_window,
        font=("Arial", 10),
        bg="#f8f9fa",
        selectbackground="#1f77b4",
        selectforeground="white",
        bd=1,
        relief="solid"
    )
    
    # 建立滾動條
    scrollbar = Scrollbar(suggestion_window, orient="vertical", command=listbox.yview)
    listbox.config(yscrollcommand=scrollbar.set)
    
    # 添加匹配結果
    for item in suggestions:
        listbox.insert(tk.END, item)
    
    # 布局
    scrollbar.pack(side="right", fill="y")
    listbox.pack(side="left", fill="both", expand=True)
    
    # 綁定選擇事件
    def on_select(event):
        try:
            selected = listbox.get(listbox.curselection())
            if selected:
                code = selected.split(' - ')[0].strip()
                entry_code.delete(0, tk.END)
                entry_code.insert(0, code)
                update_current_code_index(code)
                close_suggestion_window()
                query_data_instant()
        except:
            pass
    
    listbox.bind('<<ListboxSelect>>', on_select)
    listbox.bind('<Double-Button-1>', on_select)
    listbox.bind('<Return>', on_select)
    
    # 點擊視窗外關閉
    def on_click_outside(event):
        if event.widget == suggestion_window:
            close_suggestion_window()
    
    suggestion_window.bind('<Button-1>', on_click_outside)

def update_current_code_index(code):
    """更新當前代碼的索引"""
    global current_code_index
    code = code.zfill(5)
    if code in HK_STOCK_CODE_LIST:
        current_code_index = HK_STOCK_CODE_LIST.index(code)
    else:
        current_code_index = -1

def prev_stock_code():
    """上一個股票代碼"""
    global current_code_index
    
    load_hk_stock_name_map_once()
    
    if not HK_STOCK_CODE_LIST:
        messagebox.showinfo("提示", "未加載到港股代碼列表！")
        return
    
    # 獲取當前輸入的代碼
    current_code = entry_code.get().strip().zfill(5)
    
    # 如果當前索引無效，先找到當前代碼的位置
    if current_code_index == -1 and current_code in HK_STOCK_CODE_LIST:
        current_code_index = HK_STOCK_CODE_LIST.index(current_code)
    elif current_code_index == -1:
        # 如果當前代碼不在列表中，從最後一個開始
        current_code_index = len(HK_STOCK_CODE_LIST)
    
    # 切換到上一個
    current_code_index = (current_code_index - 1) % len(HK_STOCK_CODE_LIST)
    new_code = HK_STOCK_CODE_LIST[current_code_index]
    
    # 更新輸入框並查詢
    entry_code.delete(0, tk.END)
    entry_code.insert(0, new_code)
    query_data_instant()

def next_stock_code():
    """下一個股票代碼"""
    global current_code_index
    
    load_hk_stock_name_map_once()
    
    if not HK_STOCK_CODE_LIST:
        messagebox.showinfo("提示", "未加載到港股代碼列表！")
        return
    
    # 獲取當前輸入的代碼
    current_code = entry_code.get().strip().zfill(5)
    
    # 如果當前索引無效，先找到當前代碼的位置
    if current_code_index == -1 and current_code in HK_STOCK_CODE_LIST:
        current_code_index = HK_STOCK_CODE_LIST.index(current_code)
    
    # 切換到下一個
    current_code_index = (current_code_index + 1) % len(HK_STOCK_CODE_LIST)
    new_code = HK_STOCK_CODE_LIST[current_code_index]
    
    # 更新輸入框並查詢
    entry_code.delete(0, tk.END)
    entry_code.insert(0, new_code)
    query_data_instant()

def get_hk_daily_data_instant(stock_code):
    """極速獲取每日行情"""
    stock_code = stock_code.zfill(5)
    current_time = datetime.now().timestamp()
    
    # 檢查數據快取
    if stock_code in HK_DATA_CACHE:
        cache_info = HK_DATA_CACHE[stock_code]
        if current_time - cache_info['timestamp'] < 300:
            return cache_info['data']
    
    try:
        df = ak.stock_hk_daily(symbol=stock_code)
        if df.empty:
            return pd.DataFrame()
        
        # 最簡化欄位處理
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
        
        # 只取最新30條
        df['日期'] = pd.to_datetime(df['日期'])
        df = df.sort_values('日期', ascending=False).head(30).sort_values('日期').reset_index(drop=True)
        
        # 獲取名稱
        stock_name = get_stock_name_instant(stock_code)
        df['股票代碼'] = stock_code
        df['股票名稱'] = stock_name if stock_name else "未知"
        
        # 格式化
        df['日期'] = df['日期'].dt.strftime('%Y-%m-%d')
        price_cols = ['開盤價', '最高價', '最低價', '收盤價']
        for col in price_cols:
            if col in df.columns:
                df[col] = df[col].round(2)
        
        # 存入快取
        HK_DATA_CACHE[stock_code] = {
            'timestamp': current_time,
            'data': df
        }
        
        return df
    
    except Exception as e:
        print(f"獲取行情失敗: {e}")
        return pd.DataFrame()

def plot_chart_instant(df, frame):
    """瞬間繪圖"""
    for widget in frame.winfo_children():
        widget.destroy()
    
    if df.empty:
        return
    
    dates = pd.to_datetime(df['日期'])
    closes = df['收盤價']
    code = df['股票代碼'].iloc[0]
    name = df['股票名稱'].iloc[0]
    
    # 快速繪圖
    fig, ax = plt.subplots(figsize=(10, 4), dpi=70)
    ax.plot(dates, closes, '#1f77b4', linewidth=1.5, marker='o', markersize=3)
    
    title = f'港股 {code} ({name}) 最近30個交易日走勢' if name != "未知" else f'港股 {code} 最近30個交易日走勢'
    ax.set_title(title, fontsize=11, fontweight='bold')
    ax.set_xlabel('日期', fontsize=9)
    ax.set_ylabel('收盤價 (HK$)', fontsize=9)
    ax.grid(alpha=0.2)
    
    # 簡化日期格式化
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=4))
    plt.xticks(rotation=40, ha='right', fontsize=8)
    plt.tight_layout(pad=0.5)
    
    canvas = FigureCanvasTkAgg(fig, master=frame)
    canvas.draw()
    canvas.get_tk_widget().pack(fill="both", expand=True)

def query_data_instant(event=None):
    """終極極速查詢"""
    # 關閉提示視窗
    close_suggestion_window()
    
    # 清空表格
    for item in tree.get_children():
        tree.delete(item)
    
    # 獲取輸入
    code = entry_code.get().strip()
    if not code:
        messagebox.showwarning("警告", "請輸入港股代碼！")
        return
    if not code.isdigit():
        messagebox.showwarning("警告", "代碼只能是數字！")
        return
    
    code = code.zfill(5)
    # 更新當前索引
    update_current_code_index(code)
    
    # 極速獲取數據
    df = get_hk_daily_data_instant(code)
    
    if df.empty:
        messagebox.showinfo("提示", f"未獲取到 {code} 的數據！")
        status_var.set("📌 請輸入港股代碼並點擊查詢按鈕")
        for widget in chart_frame.winfo_children():
            widget.destroy()
        return
    
    # 更新狀態
    name = df['股票名稱'].iloc[0]
    count = len(df)
    # 顯示當前位置/總數
    if code in HK_STOCK_CODE_LIST:
        idx = HK_STOCK_CODE_LIST.index(code) + 1
        total = len(HK_STOCK_CODE_LIST)
        status_text = f"✅ {code} ({name}) - {count}條數據 (第{idx}/{total}只)" if name != "未知" else f"✅ {code} - {count}條數據 (第{idx}/{total}只)"
    else:
        status_text = f"✅ {code} ({name}) - {count}條數據" if name != "未知" else f"✅ {code} - {count}條數據"
    status_var.set(status_text)
    
    # 填充表格
    columns = df.columns.tolist()
    tree["columns"] = columns
    tree["show"] = "headings"
    
    # 設定欄位寬度
    col_widths = {'股票代碼':80, '股票名稱':120, '日期':100, '開盤價':80, '最高價':80, '最低價':80, '收盤價':80, '成交量':120, '成交額':120}
    for col in columns:
        tree.heading(col, text=col)
        tree.column(col, width=col_widths.get(col, 100), anchor='center')
    
    # 快速插入數據
    for row in df.values:
        tree.insert("", "end", values=row.tolist())
    
    # 瞬間繪圖
    plot_chart_instant(df, chart_frame)

def hide_suggestion_on_focusout(event):
    """輸入框失去焦點時關閉提示"""
    if event.widget == entry_code and event.type == '9':  # FocusOut事件
        close_suggestion_window()

# ==================== UI 主程序 ====================
if __name__ == "__main__":
    # 預加載港股名稱表
    load_hk_stock_name_map_once()
    
    # 主視窗
    root = tk.Tk()
    root.title("港股30天行情查詢 - 頂層提示+上下切換版")
    root.geometry("1200x700")
    root.resizable(True, True)
    
    # 輸入區域
    input_frame = ttk.Frame(root, padding="8")
    input_frame.pack(fill="x")
    
    ttk.Label(input_frame, text="港股代碼/名稱：", font=("Arial", 10)).pack(side="left", padx=5)
    
    # 輸入框
    entry_code = ttk.Entry(input_frame, width=20, font=("Arial", 10))
    entry_code.pack(side="left", padx=5)
    entry_code.insert(0, "01024")
    # 初始化當前索引
    update_current_code_index("01024")
    
    # 綁定事件
    entry_code.bind('<KeyRelease>', update_suggestion_list)
    entry_code.bind('<Return>', query_data_instant)
    entry_code.bind('<FocusOut>', hide_suggestion_on_focusout)
    # 綁定方向鍵
    entry_code.bind('<Left>', lambda e: prev_stock_code())
    entry_code.bind('<Right>', lambda e: next_stock_code())
    
    # 查詢按鈕
    query_btn = ttk.Button(input_frame, text="查詢30天行情", command=query_data_instant)
    query_btn.pack(side="left", padx=5)
    
    # 新增上一個/下一個按鈕
    prev_btn = ttk.Button(input_frame, text="<", command=prev_stock_code, width=3)
    prev_btn.pack(side="left", padx=2)
    
    next_btn = ttk.Button(input_frame, text=">", command=next_stock_code, width=3)
    next_btn.pack(side="left", padx=2)
    
    # 圖表區域
    chart_frame = ttk.Frame(root, padding="5")
    chart_frame.pack(fill="x", expand=False)
    
    # 表格區域
    table_frame = ttk.Frame(root, padding="5")
    table_frame.pack(fill="both", expand=True)
    
    # 滾動條
    y_scroll = ttk.Scrollbar(table_frame, orient="vertical")
    x_scroll = ttk.Scrollbar(table_frame, orient="horizontal")
    
    # 表格
    tree = ttk.Treeview(
        table_frame,
        yscrollcommand=y_scroll.set,
        xscrollcommand=x_scroll.set,
        show="headings"
    )
    
    y_scroll.config(command=tree.yview)
    x_scroll.config(command=tree.xview)
    
    # 布局
    y_scroll.pack(side="right", fill="y")
    x_scroll.pack(side="bottom", fill="x")
    tree.pack(fill="both", expand=True)
    
    # 狀態欄
    status_var = tk.StringVar()
    total_stocks = len(HK_STOCK_CODE_LIST)
    status_var.set(f"📌 已加載{total_stocks}只港股，輸入代碼/名稱自動提示 | 支援< >按鈕和方向鍵切換")
    status_bar = ttk.Label(root, textvariable=status_var, relief="sunken", padding=2)
    status_bar.pack(fill="x", side="bottom", padx=5, pady=2)
    
    # 主視窗焦點變化時關閉提示
    def on_root_click(event):
        if event.widget == root:
            close_suggestion_window()
    
    root.bind('<Button-1>', on_root_click)
    
    # 全域鍵盤綁定
    root.bind('<Left>', lambda e: prev_stock_code())
    root.bind('<Right>', lambda e: next_stock_code())
    
    # 啟動
    root.mainloop()