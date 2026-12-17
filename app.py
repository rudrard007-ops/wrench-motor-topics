import streamlit as st
import requests
import pandas as pd
import re
from datetime import datetime, timedelta, timezone

st.set_page_config(page_title="Wrench Motor - Viral Topic Finder", layout="wide")
st.title("Wrench Motor: USA 2027/2028 SUV & Truck Finder")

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

st.sidebar.subheader("USA Audience Filter")
exclude_non_us = st.sidebar.checkbox("Exclude Non-US Cars & Languages", value=True)
strict_us_channel = st.sidebar.checkbox(
    "Strict: Shudhu US Channel (Country = US)",
    value=False,
    help="ON korle shudhu jegulo channel location US deoa ache seguloi asbe."
)

# Non-US brands/models/regions to filter out when exclude_non_us is ON
NON_US_WORDS = [
    "fortuner", "innova", "scorpio", "thar", "xuv", "bolero", "mahindra",
    "tata", "maruti", "suzuki", "creta", "seltos india", "swift", "alto",
    "baleno", "ertiga", "byd", "india", "indian", "hindi", "urdu", "tamil",
    "telugu", "bangla", "bengali", "malayalam", "pakistan", "bangladesh",
    "lakh", "crore", "rs ", "inr", "philippines", "indonesia", "malaysia",
    "australian", "uk only", "datang"
]

# USA-focused keywords (editable right inside the app)
default_keywords = "\n".join([
    "2027 Ford F-150 F-450 revealed",
    "2027 Chevy Suburban Tahoe",
    "2027 GMC Sierra Yukon Denali",
    "2027 Ram 2500 Power Wagon",
    "2027 Cadillac Escalade Lincoln Navigator",
    "2027 Toyota Tundra 4Runner Sequoia",
    "2027 Lexus GX LX RX luxury SUV",
    "2027 Jeep Grand Cherokee Gladiator",
    "2027 luxury SUV revealed USA",
    "2028 American pickup truck revealed"
])

keywords_text = st.text_area(
    "Keywords (proti line-e ekta kore — jekono notun US model ekhanei add korte parben):",
    value=default_keywords,
    height=210
)
keywords = [k.strip() for k in keywords_text.splitlines() if k.strip()]

def is_non_us_title(title):
    t = title.lower()
    # Non-ASCII script check (filters out Hindi/Arabic/Cyrillic/etc. titles)
    if re.search(r"[\u0900-\u0DFF\u0600-\u06FF\u4E00-\u9FFF]", title):
        return True
    return any(word in t for word in NON_US_WORDS)

def fetch_viral_topics(key, kw_list, days_back, sub_limit, view_floor, per_kw, vid_duration, drop_non_us, only_us_ch):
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
            params={"part": "snippet,statistics", "id": ",".join(channel_ids), "key": key},
            timeout=15
        ).json()

        ch_map = {}
        for ch in ch_res.get("items", []):
            stats = ch.get("statistics", {})
            snip = ch.get("snippet", {})
            subs = None if stats.get("hiddenSubscriberCount") else int(stats.get("subscriberCount", 0))
            country = snip.get("country", "Unknown")
            ch_map[ch["id"]] = (subs, country)

        for v in vid_res.get("items", []):
            title = v["snippet"]["title"]
            if drop_non_us and is_non_us_title(title):
                continue

            ch_id = v["snippet"]["channelId"]
            subs, country = ch_map.get(ch_id, (None, "Unknown"))
            if subs is None:
                continue
            if only_us_ch and country != "US":
                continue

            views = int(v["statistics"].get("viewCount", 0))
            if subs <= sub_limit and views >= view_floor:
                score = round(views / max(subs, 1), 2)
                results.append({
                    "Outlier Score": score,
                    "Views": views,
                    "Subscribers": subs,
                    "Country": country,
                    "Title": title,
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
        with st.spinner("USA 2027/2028 SUV & truck outlier video khoja hochche..."):
            df = fetch_viral_topics(
                api_key, keywords, days, max_subs, min_views,
                max_results_per_kw, duration_filter, exclude_non_us, strict_us_channel
            )
            if df.empty:
                st.warning("Ei filter-e kono video paoa jayni. Days baran (14-30), Max Subscribers baran, ba Strict US Channel OFF kore dekhun.")
            else:
                st.success(f"Mote {len(df)} ta USA-focused viral topic paoa geche!")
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
                    file_name="wrench_motor_usa_outliers.csv",
                    mime="text/csv"
                )
