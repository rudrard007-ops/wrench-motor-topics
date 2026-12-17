import streamlit as st
import requests
import pandas as pd
from datetime import datetime, timedelta, timezone

st.set_page_config(page_title="Wrench Motor - Viral Topic Finder", layout="wide")
st.title("Wrench Motor: 2027/2028 Concept & Luxury SUV/Truck Finder")

# Sidebar filters
st.sidebar.header("Settings")

default_key = ""
try:
    default_key = st.secrets.get("YOUTUBE_API_KEY", "")
except Exception:
    pass

api_key = st.sidebar.text_input(
    "YouTube API Key",
    value=default_key,
    type="password",
    help="Streamlit Cloud -> Settings -> Secrets-e YOUTUBE_API_KEY diye rakhun."
)

days = st.sidebar.slider("Last X Days (Published)", min_value=1, max_value=30, value=7)
max_subs = st.sidebar.number_input("Max Subscribers", min_value=500, max_value=200000, value=30000, step=1000)
min_views = st.sidebar.number_input("Min Views", min_value=100, max_value=500000, value=5000, step=500)
max_results_per_kw = st.sidebar.slider("Videos per Keyword", min_value=5, max_value=25, value=15)

# Long-form only (4-20 min) to match 5-15 min competitor videos & skip Shorts
duration_filter = st.sidebar.selectbox(
    "Video Length",
    options=["medium", "long", "any"],
    index=0,
    format_func=lambda x: {
        "medium": "4–20 min (Best / No Shorts)",
        "long": "Over 20 min",
        "any": "Any Length"
    }[x]
)

# Exact niche keywords (editable right inside the app)
default_keywords = "\n".join([
    "2027 luxury SUV revealed",
    "2027 SUV changed the game",
    "2027 SUV first look",
    "2027 monster pickup truck",
    "2027 pickup truck revealed",
    "2028 SUV revealed",
    "2027 Maybach SUV pickup",
    "2027 Toyota Land Cruiser revealed",
    "2027 Lexus SUV luxury",
    "2027 Ford Expedition F-450"
])

keywords_text = st.text_area(
    "Keywords (proti line-e ekta kore — jekono notun model ekhanei add korte parben):",
    value=default_keywords,
    height=200
)
keywords = [k.strip() for k in keywords_text.splitlines() if k.strip()]

def fetch_viral_topics(key, kw_list, days_back, sub_limit, view_floor, per_kw, vid_duration):
    published_after = (datetime.now(timezone.utc) - timedelta(days=days_back)).isoformat().replace("+00:00", "Z")
    seen_videos = set()
    results = []

    for kw in kw_list:
        search_params = {
            "part": "snippet",
            "q": kw,
            "type": "video",
            "order": "viewCount",
            "regionCode": "US",
            "relevanceLanguage": "en",
            "publishedAfter": published_after,
            "maxResults": per_kw,
            "key": key
        }
        if vid_duration != "any":
            search_params["videoDuration"] = vid_duration

        s_res = requests.get("https://www.googleapis.com/youtube/v3/search", params=search_params, timeout=15).json()
        if "error" in s_res:
            st.error(f"API Error ({kw}): {s_res['error'].get('message', 'Unknown error')}")
            break
        if "items" not in s_res:
            continue

        video_ids = [
            item["id"]["videoId"]
            for item in s_res["items"]
            if "videoId" in item.get("id", {}) and item["id"]["videoId"] not in seen_videos
        ]
        if not video_ids:
            continue
        seen_videos.update(video_ids)

        channel_ids = list({item["snippet"]["channelId"] for item in s_res["items"]})

        vid_res = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "snippet,statistics", "id": ",".join(video_ids), "key": key},
            timeout=15
        ).json()

        ch_res = requests.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "statistics", "id": ",".join(channel_ids), "key": key},
            timeout=15
        ).json()

        sub_map = {}
        for ch in ch_res.get("items", []):
            stats = ch.get("statistics", {})
            sub_map[ch["id"]] = None if stats.get("hiddenSubscriberCount") else int(stats.get("subscriberCount", 0))

        for v in vid_res.get("items", []):
            ch_id = v["snippet"]["channelId"]
            subs = sub_map.get(ch_id)
            if subs is None:
                continue
            views = int(v["statistics"].get("viewCount", 0))

            if subs <= sub_limit and views >= view_floor:
                score = round(views / max(subs, 1), 2)
                results.append({
                    "Outlier Score": score,
                    "Views": views,
                    "Subscribers": subs,
                    "Title": v["snippet"]["title"],
                    "Channel": v["snippet"]["channelTitle"],
                    "Keyword": kw,
                    "Published": v["snippet"]["publishedAt"][:10],
                    "Link": f"https://www.youtube.com/watch?v={v['id']}"
                })

    if not results:
        return pd.DataFrame()
    return pd.DataFrame(results).sort_values(by="Outlier Score", ascending=False).reset_index(drop=True)

if st.button("Fetch Viral Topics", type="primary"):
    if not api_key:
        st.error("Sidebar-e apnar YouTube API Key din (ba Streamlit Secrets-e save korun).")
    elif not keywords:
        st.warning("Kompokkhe ekta keyword likhun.")
    else:
        with st.spinner("2027/2028 luxury & concept SUV/truck outlier video khoja hochche..."):
            df = fetch_viral_topics(api_key, keywords, days, max_subs, min_views, max_results_per_kw, duration_filter)
            if df.empty:
                st.warning("Ei filter-e kono video paoa jayni. Days baran (14-30), Max Subscribers baran, ba Min Views koman.")
            else:
                st.success(f"Mote {len(df)} ta viral topic paoa geche!")
                st.dataframe(
                    df,
                    use_container_width=True,
                    column_config={
                        "Link": st.column_config.LinkColumn("Video Link", display_text="Watch")
                    }
                )
                csv = df.to_csv(index=False).encode("utf-8")
                st.download_button(
                    "Download CSV (Excel check-er jonno)",
                    data=csv,
                    file_name="wrench_motor_outliers.csv",
                    mime="text/csv"
                )
