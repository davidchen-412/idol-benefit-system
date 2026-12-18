import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st


def ensure_db_initialized(db_path="idol_benefits.db"):
    if not os.path.exists(db_path) and os.path.exists("init_db.py"):
        import init_db

        init_db.init_database(db_path)


@st.cache_data(ttl=300)
def get_db_last_updated(target_files=("idol_benefits.db", "init_db.py")):
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    tw_tz = timezone(timedelta(hours=8))

    def _git_timestamp(args):
        ts = subprocess.check_output(
            ["git", "log", "-1", "--format=%ct"] + args,
            cwd=repo_dir,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return int(ts) if ts.isdigit() else None

    try:
        # 1. 優先抓資料相關檔案的最新 Commit 時間
        ts = _git_timestamp(["--", *target_files])
        # 2. 若因雲端淺層複製查不到單檔，改抓整個 Repo 最新 Commit 時間
        if ts is None:
            ts = _git_timestamp([])
        if ts is not None:
            return datetime.fromtimestamp(ts, tz=tw_tz).strftime("%Y-%m-%d")
    except Exception:
        pass

    # 3. 最後備案：直接讀取本機檔案的最後修改時間（轉台灣時間）
    for f in target_files:
        full_path = os.path.join(repo_dir, f)
        if os.path.exists(full_path):
            mtime = os.path.getmtime(full_path)
            return datetime.fromtimestamp(mtime, tz=tw_tz).strftime("%Y-%m-%d")

    return "未知"


@st.dialog("資料與隱私")
def show_info_and_privacy_dialog():
    st.markdown(
        """
        本系統（台灣日系地下偶像拍券／特典點數使用規則資料庫查詢系統）由 **davidchen412** 整理建檔，僅供粉絲行前參考與特典點數／預算比價使用。

        **資料整理與來源說明**
        * 收錄對象名單（團體／個人）為參考 Idol Maps 等公開名單進行盤點。
        * 拍券價格、集點規則、特典兌換項目與初見優惠等資訊，皆來自各偶像團體／個人偶像官方社群公告及現場物販／實體券面核對彙整，相關名稱與規則歸各所屬團體或營運單位所有。
        * 地下偶像團體之物販與特典規則可能隨活動或營運調整而變動，實際兌換請以各團體官方最新公告及現場物販為準，本系統不保證資料之即時性與完整性。

        **隱私與使用聲明**
        * 本查詢系統無需登入帳號，亦不會蒐集或儲存您的個人身分資料與查詢紀錄。
        * 程式碼依專案 `LICENSE`（MIT License）授權釋出，歡迎作為學習與技術交流參考，使用或修改時請保留原作者標註。
        """
    )


def main():
    st.set_page_config(
        page_title="台灣日系地下偶像拍券/特典點數使用規則查詢系統",
        page_icon="🎤",
        layout="wide",
    )
    db_path = "idol_benefits.db"
    ensure_db_initialized(db_path)

    if not os.path.exists(db_path):
        st.error(
            "Database not found. Please make sure `init_db.py` has been executed."
        )
        return

    conn = sqlite3.connect(db_path)
    st.title("🎤 台灣日系地下偶像拍券/特典點數使用規則查詢系統")
    st.markdown(
        "本站資料蒐集現以人工更新為主，所有資料(實際拍券價格、特典兌換規則等)請以各偶像(團體/個人)之官方公告及物販現場為準"
    )

    df_cats = pd.read_sql("SELECT * FROM categories", conn)
    if df_cats.empty:
        st.warning("No data found in the database.")
        conn.close()
        return

    tab1, tab2, tab3 = st.tabs([
        "📋 偶像種類與清單選擇查詢",
        "🔎 特典兌換項目進階搜尋與篩選",
        "🎁 初見無料與特殊優惠查詢",
    ])

    # === Tab 1: 依分類與偶像清單選擇查詢 ===
    with tab1:
        col_nav1, col_nav2 = st.columns([1, 2])
        with col_nav1:
            st.subheader("1. 選擇偶像種類")
            cat_map = dict(zip(df_cats["category_name"], df_cats["category_id"]))
            selected_cat = st.radio("請選擇:", list(cat_map.keys()))

        df_idols = pd.read_sql(
            "SELECT * FROM idols WHERE category_id = ?",
            conn,
            params=(cat_map[selected_cat],),
        )

        with col_nav2:
            st.subheader("2. 選擇偶像名稱")
            if df_idols.empty:
                st.info("No records available in this category.")
                conn.close()
                return
            idol_map = dict(zip(df_idols["idol_name"], df_idols["idol_id"]))
            selected_idol = st.selectbox(
                f"選擇{selected_cat} (可點選進入下滑式清單or直接打字搜尋):",
                list(idol_map.keys()),
            )

        idol_row = df_idols[df_idols["idol_id"] == idol_map[selected_idol]].iloc[0]

        st.divider()
        st.subheader(f"✨ {idol_row['idol_name']}")

        if pd.notna(idol_row["remarks"]) and str(idol_row["remarks"]).strip():
            st.error(f"**⚠️備註:** {idol_row['remarks']}")

        c1, c2, c3 = st.columns(3)
        with c1:
            st.info(f"**💰拍券價格**\n\n{idol_row['base_ticket_price'] or '(N/A)'}")
        with c2:
            t_name = idol_row["ticket_name"] or "(None)"
            p_rule = idol_row["point_rule"] or "(None)"
            st.success(f"**🎟️特典券名稱: {t_name}**\n\n**兌換規則:**\n{p_rule}")
        with c3:
            offers = idol_row.get("special_offers")
            st.warning(
                f"**🎁特殊優惠**\n\n{offers if pd.notna(offers) and offers else '(None)'}"
            )

        df_items = pd.read_sql(
            """
            SELECT required_amount, unit, reward_content 
            FROM redemption_items 
            WHERE idol_id = ? 
            ORDER BY CASE WHEN required_amount IS NULL THEN 1 ELSE 0 END, required_amount ASC
            """,
            conn,
            params=(int(idol_row["idol_id"]),),
        )

        st.markdown("#### 🏆 特典券集點兌換項目")
        if df_items.empty:
            st.caption("暫無資料")
        else:
            valid_amounts = df_items["required_amount"].dropna()
            if not valid_amounts.empty and int(valid_amounts.max()) > 0:
                max_pts = int(valid_amounts.max())
                unit_label = (
                    df_items["unit"].dropna().iloc[0]
                    if not df_items["unit"].dropna().empty
                    else "pts/tickets"
                )
                user_pts = st.slider(
                    f"💡 拖曳下方紅點至您目前的特典券點數，以進行兌換項目篩選 ({unit_label}):",
                    min_value=0,
                    max_value=max_pts,
                    value=max_pts,
                )
                filtered = df_items[
                    df_items["required_amount"].isna()
                    | (df_items["required_amount"] <= user_pts)
                ].copy()
            else:
                filtered = df_items.copy()

            def format_threshold(row):
                if pd.isna(row["required_amount"]):
                    return "Special"
                return f"{int(row['required_amount'])} {row['unit'] or ''}".strip()

            filtered["Threshold"] = filtered.apply(format_threshold, axis=1)
            st.dataframe(
                filtered[["Threshold", "reward_content"]].rename(
                    columns={
                        "Threshold": "累積數量",
                        "reward_content": "兌換項目 (欄位寬度可調整，也可點選下方表格看完整內容)",
                    }
                ),
                use_container_width=True,
                hide_index=True,
            )

    # === Tab 2: 跨團進階搜尋與過濾 ===
    with tab2:
        st.subheader("🔎 特典兌換項目進階搜尋與篩選")
        st.markdown(
            "結合關鍵字、偶像種類與擁有的特典點數/張數上限，跨偶像種類(團體/個人)同步搜尋所有可兌換項目。"
        )

        col_s1, col_s2, col_s3 = st.columns([2, 1, 1])
        with col_s1:
            kw = st.text_input(
                "關鍵字搜尋 (例如：手機拍, 影片, 私物簽, 快速通關, 手寫信, OFF會):",
                "私物簽",
            )
        with col_s2:
            category_filter = st.selectbox(
                "選擇偶像種類 (團體/個人):", ["全部"] + list(cat_map.keys())
            )
        with col_s3:
            max_limit = st.number_input(
                "擁有的最大值 (pt/張) (<= N):", min_value=0, value=0, step=1
            )

        sql_join = """
            SELECT 
                c.category_name AS '偶像種類',
                i.idol_name AS '名稱',
                COALESCE(i.ticket_name, '(無)') AS '特典券名稱',
                COALESCE(i.point_rule, '(無)') AS '特典券兌換規則',
                r.required_amount AS '需求數量',
                r.unit AS '單位',
                r.reward_content AS '可兌換內容',
                i.base_ticket_price AS '基本拍券價格'
            FROM redemption_items r
            JOIN idols i ON r.idol_id = i.idol_id
            JOIN categories c ON i.category_id = c.category_id
            WHERE r.reward_content LIKE ?
        """
        params = [f"%{kw}%"]

        if category_filter != "全部":
            sql_join += " AND c.category_name = ?"
            params.append(category_filter)

        sql_join += " AND r.required_amount <= ?"
        params.append(max_limit)

        sql_join += " ORDER BY r.required_amount ASC"

        df_search = pd.read_sql(sql_join, conn, params=params)
        st.write(
            f"共找到 **{len(df_search)}** 筆符合條件的特典兌換項目"
            " (欄位可上下移動且可從最上方調整各欄位的寬度，也可點選下方表格看完整內容)："
        )
        st.dataframe(df_search, use_container_width=True, hide_index=True)

    # === Tab 3: 初見無料與特別優惠速查 ===
    with tab3:
        st.subheader("🎁 初見無料與特殊優惠查詢")
        st.markdown(
            "欄位可上下左右移動且可從最上方調整各欄位的寬度，也可點選下方表格看完整內容"
        )

        df_offers = pd.read_sql(
            """
            SELECT 
                c.category_name AS '偶像種類',
                i.idol_name AS '名稱',
                i.special_offers AS '特殊優惠',
                i.base_ticket_price AS '基本拍券價格'
            FROM idols i
            JOIN categories c ON i.category_id = c.category_id
            WHERE i.special_offers IS NOT NULL
            """,
            conn,
        )
        st.dataframe(df_offers, use_container_width=True, hide_index=True)

    conn.close()

    # === 網站最下方頁尾 ===
    st.divider()
    col_left, col_right = st.columns([4, 1], vertical_alignment="center")
    with col_left:
        st.markdown("🎤 **台灣日系地下偶像拍券／特典點數使用規則資料庫查詢系統**")
        st.caption(f"資料最後更新日期：{get_db_last_updated()}")
    with col_right:
        if st.button("資料與隱私", key="open_privacy_dialog"):
            show_info_and_privacy_dialog()


if __name__ == "__main__":
    try:
        from streamlit.web import cli as stcli
        from streamlit import runtime

        if runtime.exists():
            main()
        else:
            sys.argv = ["streamlit", "run", os.path.abspath(__file__)]
            sys.exit(stcli.main())
    except ImportError:
        print("Please install required packages: pip install streamlit pandas")
