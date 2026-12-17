import streamlit as st
import requests
import pandas as pd
import re
from datetime import datetime, timedelta, timezone

st.set_page_config(page_title="Wrench Motor - Viral Topic & Channel Finder", layout="wide")
st.title("Wrench Motor: Competitor Tracker + New Channel Discovery")

# Sidebar settings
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
min_views = st.sidebar.number_input("Min Views", min_value=0, max_value=500000, value=1000, step=500)
sort_by = st.sidebar.selectbox("Sort By", ["Outlier Score", "Views", "Published"])

# Active car-related channels (12 unique)
ACTIVE_CHANNELS = [
    "https://www.youtube.com/@itscarcollective",
    "https://www.youtube.com/@RevNation786-n2w",
    "https://www.youtube.com/channel/UCpme3B7U4vGbVeTDPYFq9Rw",
    "https://www.youtube.com/@THECARREVIEWS",
    "https://www.youtube.com/@AUTOGarage786",
    "https://www.youtube.com/@TheCarAnalyst-s2v",
    "https://www.youtube.com/@DRIVEINSIGHTPRO",
    "https://www.youtube.com/@ClassicCarSecrets786",
    "https://www.youtube.com/@mbaautocars",
    "https://www.youtube.com/@Drivee2050",
    "https://www.youtube.com/@AutoClassicGarage-j9y",
    "https://www.youtube.com/@efcauto",
]

# Other car-related channels (20 unique)
OTHER_CHANNELS = [
    "https://www.youtube.com/@DRIVEDYNASTYy7",
    "https://www.youtube.com/@Carreviews20",
    "https://www.youtube.com/@DriveInsight-s3r",
    "https://www.youtube.com/@CarCrazeTV-l3o",
    "https://www.youtube.com/channel/UCJVZDWK0pXOYp1s_Vf4oXIw",
    "https://www.youtube.com/@RevReview.07",
    "https://www.youtube.com/@Newcarvision-ob2ic",
    "https://www.youtube.com/@carreviewtoday",
    "https://www.youtube.com/@Evocarz",
    "https://www.youtube.com/@tubecars1107",
    "https://www.youtube.com/@DriveNova-1M",
    "https://www.youtube.com/channel/UC1QycsEKebMlQ5I5wjaYYEg",
    "https://www.youtube.com/@fourwheel5394",
    "https://www.youtube.com/channel/UCHnAh12HaHoS2I_EIs35x2Q",
    "https://www.youtube.com/@RaffaCars",
    "https://www.youtube.com/@TsAutoreview-g8z",
    "https://www.youtube.com/@RZNAuto",
    "https://www.youtube.com/@CARSVIEW01",
    "https://www.youtube.com/@motorfuture2026",
    "https://www.youtube.com/@NoirVelocity1",
]

ALL_KNOWN_CHANNELS = ACTIVE_CHANNELS + OTHER_CHANNELS

NON_US_WORDS = [
    "fortuner", "innova", "scorpio", "thar", "xuv", "bolero", "mahindra",
    "tata", "maruti", "suzuki", "creta", "swift", "alto", "baleno", "ertiga",
    "byd", "india", "indian", "hindi", "urdu", "tamil", "telugu", "bangla",
    "bengali", "malayalam", "pakistan", "bangladesh", "lakh", "crore", "rs ",
    "inr", "philippines", "indonesia", "malaysia", "datang"
]


def parse_channel_identifier(url):
    clean = url.split("?")[0].rstrip("/")
    if clean.endswith("/videos"):
        clean = clean[:-7]
    if "/channel/" in clean:
        ch_id = clean.split("/channel/")[-1].split("/")[0]
        return ("id", ch_id)
    if "/@" in clean:
        handle = clean.split("/@")[-1].split("/")[0]
        return ("handle", handle)
    if clean.startswith("@"):
        return ("handle", clean[1:])
    if clean.startswith("UC"):
        return ("id", clean)
    return (None, None)


def is_non_us_title(title):
    t = title.lower()
    if re.search(r"[\u0900-\u0DFF\u0600-\u06FF\u4E00-\u9FFF]", title):
        return True
    return any(word in t for word in NON_US_WORDS)


@st.cache_data(ttl=3600, show_spinner=False)
def resolve_channel_info(api_key, urls_tuple):
    ids, handles = [], []
    for u in urls_tuple:
        kind, val = parse_channel_identifier(u)
        if kind == "id":
            ids.append(val)
        elif kind == "handle":
            handles.append(val)

    info = {}
    for i in range(0, len(ids), 50):
        batch = ids[i:i + 50]
        res = requests.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "snippet,statistics,contentDetails", "id": ",".join(batch), "key": api_key},
            timeout=15,
        ).json()
        for ch in res.get("items", []):
            stats = ch.get("statistics", {})
            uploads = ch.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
            if uploads:
                info[ch["id"]] = {
                    "title": ch["snippet"]["title"],
                    "subs": int(stats.get("subscriberCount", 0)) if not stats.get("hiddenSubscriberCount") else 0,
                    "uploads": uploads,
                }

    for h in handles:
        res = requests.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "snippet,statistics,contentDetails", "forHandle": h, "key": api_key},
            timeout=15,
        ).json()
        for ch in res.get("items", []):
            stats = ch.get("statistics", {})
            uploads = ch.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
            if uploads:
                info[ch["id"]] = {
                    "title": ch["snippet"]["title"],
                    "subs": int(stats.get("subscriberCount", 0)) if not stats.get("hiddenSubscriberCount") else 0,
                    "uploads": uploads,
                }
    return info


def fetch_competitor_outliers(api_key, urls, days_back, view_floor, per_ch):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days_back)
    ch_map = resolve_channel_info(api_key, tuple(urls))
    if not ch_map:
        return pd.DataFrame(), 0

    video_meta = {}
    for ch_id, cinfo in ch_map.items():
        res = requests.get(
            "https://www.googleapis.com/youtube/v3/playlistItems",
            params={"part": "contentDetails", "playlistId": cinfo["uploads"], "maxResults": per_ch, "key": api_key},
            timeout=15,
        ).json()
        for item in res.get("items", []):
            cd = item.get("contentDetails", {})
            vid_id = cd.get("videoId")
            pub_str = cd.get("videoPublishedAt")
            if not vid_id or not pub_str:
                continue
            if datetime.fromisoformat(pub_str.replace("Z", "+00:00")) >= cutoff:
                video_meta[vid_id] = (ch_id, cinfo["title"], cinfo["subs"], pub_str[:10])

    if not video_meta:
        return pd.DataFrame(), len(ch_map)

    all_vid_ids = list(video_meta.keys())
    results = []
    for i in range(0, len(all_vid_ids), 50):
        batch = all_vid_ids[i:i + 50]
        v_res = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "snippet,statistics", "id": ",".join(batch), "key": api_key},
            timeout=15,
        ).json()
        for v in v_res.get("items", []):
            vid_id = v["id"]
            views = int(v.get("statistics", {}).get("viewCount", 0))
            if views < view_floor:
                continue
            ch_id, ch_title, subs, pub_date = video_meta[vid_id]
            score = round(views / max(subs, 1), 2) if subs > 0 else 0.0
            results.append({
                "Outlier Score": score,
                "Views": views,
                "Subscribers": subs,
                "Title": v["snippet"]["title"],
                "Channel": ch_title,
                "Published": pub_date,
                "Link": f"https://www.youtube.com/watch?v={vid_id}",
            })
    return (pd.DataFrame(results), len(ch_map)) if results else (pd.DataFrame(), len(ch_map))


def discover_new_channels(api_key, kw_list, days_back, sub_limit, view_floor, per_kw, drop_non_us, hide_known, known_ids):
    published_after = (datetime.now(timezone.utc) - timedelta(days=days_back)).isoformat().replace("+00:00", "Z")
    seen_videos = set()
    results = []

    for kw in kw_list:
        s_res = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "q": kw,
                "type": "video",
                "order": "viewCount",
                "videoDuration": "medium",
                "regionCode": "US",
                "relevanceLanguage": "en",
                "publishedAfter": published_after,
                "maxResults": per_kw,
                "key": api_key,
            },
            timeout=15,
        ).json()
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
            params={"part": "snippet,statistics", "id": ",".join(video_ids), "key": api_key},
            timeout=15,
        ).json()
        ch_res = requests.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "snippet,statistics", "id": ",".join(channel_ids), "key": api_key},
            timeout=15,
        ).json()

        ch_map = {}
        for ch in ch_res.get("items", []):
            stats = ch.get("statistics", {})
            subs = None if stats.get("hiddenSubscriberCount") else int(stats.get("subscriberCount", 0))
            ch_map[ch["id"]] = subs

        for v in vid_res.get("items", []):
            ch_id = v["snippet"]["channelId"]
            if hide_known and ch_id in known_ids:
                continue
            title = v["snippet"]["title"]
            if drop_non_us and is_non_us_title(title):
                continue
            subs = ch_map.get(ch_id)
            if subs is None or subs > sub_limit:
                continue
            views = int(v.get("statistics", {}).get("viewCount", 0))
            if views < view_floor:
                continue
            score = round(views / max(subs, 1), 2)
            results.append({
                "Outlier Score": score,
                "Views": views,
                "Subscribers": subs,
                "Title": title,
                "Channel": v["snippet"]["title"] if False else v["snippet"]["channelTitle"],
                "Keyword": kw,
                "Published": v["snippet"]["publishedAt"][:10],
                "Channel Link": f"https://www.youtube.com/channel/{ch_id}",
                "Link": f"https://www.youtube.com/watch?v={v['id']}",
            })

    return pd.DataFrame(results) if results else pd.DataFrame()


tab1, tab2 = st.tabs(["1. Competitor Tracker (32 Channels)", "2. Discover New Channels"])

with tab1:
    c1, c2 = st.columns([2, 1])
    with c1:
        only_active = st.checkbox("Shudhu Active Marked Channels (12 ta)", value=False)
    with c2:
        videos_per_ch = st.slider("Videos per Channel", 3, 20, 8)

    default_list = ACTIVE_CHANNELS if only_active else ALL_KNOWN_CHANNELS
    channels_text = st.text_area(
        f"Competitor Channels ({len(default_list)} ta):",
        value="\n".join(default_list),
        height=180,
    )
    channel_urls = [c.strip() for c in channels_text.splitlines() if c.strip()]

    if st.button("Fetch Competitor Viral Topics", type="primary"):
        if not api_key:
            st.error("Sidebar-e apnar YouTube API Key din.")
        elif not channel_urls:
            st.warning("Kompokkhe ekta channel link din.")
        else:
            with st.spinner("Competitor channel scan hochche..."):
                df, count = fetch_competitor_outliers(api_key, channel_urls, days, min_views, videos_per_ch)
                if df.empty:
                    st.warning(f"{count} ta channel scan kora hoyeche, kintu kono video paoa jayni. Days baran ba Min Views koman.")
                else:
                    df = df.sort_values(by=sort_by, ascending=False).reset_index(drop=True)
                    st.success(f"{count} ta channel theke mote {len(df)} ta viral video paoa geche!")
                    st.dataframe(
                        df,
                        use_container_width=True,
                        column_config={"Link": st.column_config.LinkColumn("Video", display_text="Watch")},
                    )
                    st.download_button(
                        "Download Competitor CSV",
                        data=df.to_csv(index=False).encode("utf-8"),
                        file_name="wrench_motor_competitors.csv",
                        mime="text/csv",
                    )

with tab2:
    col1, col2, col3 = st.columns(3)
    with col1:
        max_subs = st.number_input("Max Subscribers (New Channel)", 100, 100000, 25000, step=1000)
    with col2:
        per_kw = st.slider("Videos per Keyword", 5, 25, 15)
    with col3:
        hide_known = st.checkbox("Hide My 32 Known Channels", value=True)
        drop_non_us = st.checkbox("Exclude Non-US Cars/Languages", value=True)

    default_keywords = "\n".join([
        "2027 luxury SUV revealed",
        "2027 concept SUV",
        "2027 Ford F-450",
        "2027 Chevy Suburban",
        "2027 Maybach SUV",
        "2027 Lexus GX",
    ])
    kw_text = st.text_area(
        "Short Hook Keywords (proti line-e ekta — quota bachate 4-6 ta rakhun):",
        value=default_keywords,
        height=150,
    )
    kw_list = [k.strip() for k in kw_text.splitlines() if k.strip()]

    if st.button("Discover New Channels", type="primary"):
        if not api_key:
            st.error("Sidebar-e apnar YouTube API Key din.")
        elif not kw_list:
            st.warning("Kompokkhe ekta keyword likhun.")
        else:
            with st.spinner("Notun USA SUV/Truck channel khoja hochche..."):
                known_ids = set(resolve_channel_info(api_key, tuple(ALL_KNOWN_CHANNELS)).keys()) if hide_known else set()
                df_new = discover_new_channels(
                    api_key, kw_list, days, max_subs, min_views, per_kw, drop_non_us, hide_known, known_ids
                )
                if df_new.empty:
                    st.warning("Ei filter-e kono notun channel paoa jayni. Days baran (14-30) ba Min Views koman.")
                else:
                    df_new = df_new.sort_values(by=sort_by, ascending=False).reset_index(drop=True)
                    st.success(f"Mote {len(df_new)} ta notun channel-er viral video paoa geche!")
                    st.dataframe(
                        df_new,
                        use_container_width=True,
                        column_config={
                            "Link": st.column_config.LinkColumn("Video", display_text="Watch"),
                            "Channel Link": st.column_config.LinkColumn("Channel", display_text="Open"),
                        },
                    )
                    st.download_button(
                        "Download New Channels CSV",
                        data=df_new.to_csv(index=False).encode("utf-8"),
                        file_name="wrench_motor_new_channels.csv",
                        mime="text/csv",
                    )
