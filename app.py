import streamlit as st
import requests
import time
from datetime import datetime
import pytz

# -----------------------------------------------------------------------------
# 1. 页面基础配置
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Bitcoin Price Tracker",
    page_icon="₿",
    layout="centered"
)

# -----------------------------------------------------------------------------
# 2. 状态初始化 (Session State)
# -----------------------------------------------------------------------------
if "last_refresh_time" not in st.session_state:
    st.session_state.last_refresh_time = time.time()

if "data_cache" not in st.session_state:
    st.session_state.data_cache = None

if "api_call_count" not in st.session_state:
    st.session_state.api_call_count = 0

if "last_api_call_ts" not in st.session_state:
    st.session_state.last_api_call_ts = 0

# -----------------------------------------------------------------------------
# 3. CSS 样式美化
# -----------------------------------------------------------------------------
st.markdown("""
<style>
    .main-header {
        font-size: 3rem !important;
        font-weight: 700 !important;
        color: #F7931A !important;
        text-align: center;
        margin-bottom: 0.5rem;
    }
    .price-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border-radius: 20px;
        padding: 2rem;
        margin: 1.5rem 0;
        box-shadow: 0 10px 30px rgba(0,0,0,0.2);
        text-align: center;
        color: white;
    }
    .price-val { font-size: 4rem; font-weight: 800; margin: 0; text-shadow: 2px 2px 4px rgba(0,0,0,0.3); }
    .price-lbl { font-size: 1.2rem; opacity: 0.9; margin-top: 0.5rem; }
    .footer { font-size: 0.8rem; color: #888; text-align: center; margin-top: 2rem; }
    .stButton button { width: 100%; border-radius: 10px; font-weight: bold; }
</style>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 4. 核心功能函数
# -----------------------------------------------------------------------------
COINGECKO_API_URL = "https://api.coingecko.com/api/v3/simple/price"
PARAMS = {
    "ids": "bitcoin",
    "vs_currencies": "usd",
    "include_24hr_change": "true"
}


def get_bitcoin_price():
    """获取比特币价格，带简单的缓存和频率限制保护"""
    current_time = time.time()

    # 频率保护：如果距离上次 API 调用不足 5 秒，直接返回缓存（防止被 API 封锁）
    time_since_last_call = current_time - st.session_state.last_api_call_ts
    if time_since_last_call < 5 and st.session_state.data_cache:
        return st.session_state.data_cache, None

    try:
        response = requests.get(COINGECKO_API_URL, params=PARAMS, timeout=5)

        # 处理 429 Too Many Requests
        if response.status_code == 429:
            return None, "API 调用过于频繁 (429)，请稍后"

        response.raise_for_status()
        data = response.json()

        if "bitcoin" not in data:
            return None, "API 返回数据异常"

        bitcoin_data = data["bitcoin"]
        result = {
            "price": bitcoin_data["usd"],
            "change_24h": bitcoin_data.get("usd_24h_change", 0),
            "timestamp": current_time
        }

        # 更新缓存和计数器
        st.session_state.data_cache = result
        st.session_state.last_api_call_ts = current_time
        st.session_state.api_call_count += 1

        return result, None

    except Exception as e:
        return None, f"网络或API错误: {str(e)}"


# -----------------------------------------------------------------------------
# 5. 侧边栏设置
# -----------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ 设置")

    # 自动刷新开关
    auto_refresh = st.toggle("开启自动刷新", value=True)

    # 刷新间隔滑块
    refresh_rate = st.slider("刷新间隔 (秒)", 10, 60, 30)

    # 时区选择
    timezone_option = st.selectbox(
        "选择时区",
        ["UTC", "Asia/Shanghai", "US/Eastern", "Europe/London", "Asia/Tokyo"]
    )

    st.divider()
    st.metric("API 调用次数", st.session_state.api_call_count)
    st.caption("数据来源: CoinGecko (免费版 API 有速率限制)")

# -----------------------------------------------------------------------------
# 6. 主界面逻辑
# -----------------------------------------------------------------------------
st.markdown('<h1 class="main-header">₿ Bitcoin Tracker</h1>', unsafe_allow_html=True)

col1, col2, col3 = st.columns([1, 6, 1])
with col2:
    # --- 获取数据 ---
    # 如果是手动点击刷新，或者缓存为空，或者自动刷新时间到了，尝试获取数据
    # 这里我们主要依赖自动刷新逻辑来驱动，但首次加载需要获取
    if st.session_state.data_cache is None:
        data, error = get_bitcoin_price()
    else:
        # 默认使用缓存，由下面的自动刷新逻辑决定何时更新缓存
        data = st.session_state.data_cache
        error = None

    # --- 显示逻辑 ---
    if error:
        st.error(f"⚠️ {error}")
        # 如果有缓存，降级显示缓存
        if st.session_state.data_cache:
            st.warning("正在显示历史缓存数据...")
            data = st.session_state.data_cache

    if data:
        # 格式化数据
        price_str = f"${data['price']:,.2f}"
        change = data['change_24h']
        change_color = "#00FF00" if change >= 0 else "#FF4444"
        arrow = "📈" if change >= 0 else "📉"

        # 显示卡片
        st.markdown(f"""
        <div class="price-card">
            <div class="price-val">{price_str}</div>
            <div class="price-lbl" style="color:{change_color}">
                {arrow} 24h: {change:+.2f}%
            </div>
        </div>
        """, unsafe_allow_html=True)

        # 显示更新时间
        utc_time = datetime.fromtimestamp(data['timestamp'], pytz.UTC)
        local_time = utc_time.astimezone(pytz.timezone(timezone_option))
        st.markdown(f"<div style='text-align:center; color:#666'>最后更新: {local_time.strftime('%H:%M:%S')}</div>",
                    unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 7. 自动刷新控制中心 (修复无限循环的关键)
# -----------------------------------------------------------------------------
if auto_refresh:
    # 计算流逝时间
    time_now = time.time()
    time_elapsed = time_now - st.session_state.last_refresh_time
    time_left = max(0, refresh_rate - time_elapsed)

    # 1. 显示倒计时条 (视觉反馈)
    progress_val = min(1.0, time_elapsed / refresh_rate)
    st.progress(progress_val)
    st.caption(f"⏱️ 下次更新: {int(time_left)} 秒后")

    # 2. 检查是否到达刷新时间
    if time_elapsed > refresh_rate:
        # 时间到：更新数据并重置计时器
        new_data, new_error = get_bitcoin_price()
        st.session_state.last_refresh_time = time_now
        st.rerun()  # 重新运行脚本以更新界面
    else:
        # 时间没到：等待 1 秒后重新运行脚本，实现动态倒计时
        # 注意：这会每秒刷新一次页面来更新倒计时，这是 Streamlit 的标准做法
        time.sleep(1)
        st.rerun()

else:
    # 手动模式
    if st.button("🔄 立即刷新", type="primary"):
        get_bitcoin_price()  # 强制获取一次
        st.session_state.last_refresh_time = time.time()
        st.rerun()

# 页脚
st.markdown('<div class="footer">Built with AutoGen & Streamlit</div>', unsafe_allow_html=True)