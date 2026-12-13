"""Process raw ScrapeCreators TikTok profile+videos JSON into a clean CSV with engagement metrics.

Usage:
    python3 scripts/process_tiktok_profile.py <handle> <analysis_date YYYY-MM-DD>

Reads data/tiktok/<handle>/raw/profile_<date>.json and videos_<date>_page*.json,
writes data/tiktok/<handle>/processed/videos_<date>.csv and summary_<date>.json,
and updates data/tiktok/<handle>/index.json.
"""
import json
import sys
import glob
from pathlib import Path

import pandas as pd

VI_WEEKDAYS = ["Thu Hai", "Thu Ba", "Thu Tu", "Thu Nam", "Thu Sau", "Thu Bay", "Chu Nhat"]


def load_videos(raw_dir: Path, date: str) -> list:
    videos = []
    seen_ids = set()
    for fp in sorted(glob.glob(str(raw_dir / f"videos_{date}_page*.json"))):
        data = json.load(open(fp, encoding="utf-8"))
        for v in data.get("aweme_list", []):
            if v["aweme_id"] in seen_ids:
                continue
            seen_ids.add(v["aweme_id"])
            videos.append(v)
    return videos


def main():
    handle, date = sys.argv[1], sys.argv[2]
    base = Path("data/tiktok") / handle
    raw_dir = base / "raw"
    processed_dir = base / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    profile = json.load(open(raw_dir / f"profile_{date}.json", encoding="utf-8"))
    stats = profile.get("stats", {})
    followers = stats.get("followerCount", 0)

    videos = load_videos(raw_dir, date)

    rows = []
    for v in videos:
        s = v.get("statistics", {})
        plays = s.get("play_count", 0) or 0
        likes = s.get("digg_count", 0) or 0
        comments = s.get("comment_count", 0) or 0
        shares = s.get("share_count", 0) or 0
        total_engagement = likes + comments + shares
        ts = pd.to_datetime(v.get("create_time_utc"))
        if pd.notna(ts):
            ts = ts.tz_convert("Asia/Ho_Chi_Minh")
        rows.append({
            "video_id": v["aweme_id"],
            "url": v.get("url"),
            "published_at": ts,
            "weekday": VI_WEEKDAYS[ts.weekday()] if pd.notna(ts) else None,
            "hour": ts.hour if pd.notna(ts) else None,
            "duration_sec": round((v.get("video", {}).get("duration", 0) or 0) / 1000, 1) if isinstance(v.get("video", {}).get("duration"), (int, float)) else None,
            "plays": plays,
            "likes": likes,
            "comments": comments,
            "shares": shares,
            "total_engagement": total_engagement,
            "engagement_rate_pct": round(total_engagement / followers * 100, 4) if followers else None,
            "view_through_rate_pct": round(total_engagement / plays * 100, 4) if plays else None,
            "desc_excerpt": (v.get("desc") or "")[:120].replace("\n", " "),
        })

    df = pd.DataFrame(rows).sort_values("published_at", ascending=False)
    out_csv = processed_dir / f"videos_{date}.csv"
    df.to_csv(out_csv, index=False, encoding="utf-8-sig")

    by_hour = df.groupby("hour")["total_engagement"].mean().round(1).sort_values(ascending=False).to_dict()
    by_weekday = df.groupby("weekday")["total_engagement"].mean().round(1).sort_values(ascending=False).to_dict()

    summary = {
        "handle": handle,
        "nickname": profile.get("user", {}).get("nickname"),
        "date": date,
        "followers": followers,
        "total_videos_on_profile": stats.get("videoCount"),
        "total_hearts_all_time": stats.get("heartCount"),
        "videos_analyzed": len(df),
        "avg_plays": round(df["plays"].mean(), 1) if len(df) else None,
        "avg_engagement": round(df["total_engagement"].mean(), 1) if len(df) else None,
        "avg_engagement_rate_pct": round(df["engagement_rate_pct"].mean(), 4) if len(df) else None,
        "avg_view_through_rate_pct": round(df["view_through_rate_pct"].mean(), 4) if len(df) else None,
        "top_videos": df.nlargest(3, "plays")[
            ["video_id", "url", "plays", "likes", "comments", "shares", "desc_excerpt"]
        ].to_dict(orient="records"),
        "by_hour": by_hour,
        "by_weekday": by_weekday,
    }
    out_summary = processed_dir / f"summary_{date}.json"
    json.dump(summary, open(out_summary, "w", encoding="utf-8"), indent=2, ensure_ascii=False)

    index_path = base / "index.json"
    index = json.load(open(index_path, encoding="utf-8")) if index_path.exists() else {"handle": handle, "runs": []}
    index["nickname"] = profile.get("user", {}).get("nickname")
    index["runs"] = [r for r in index["runs"] if r["date"] != date]
    index["runs"].append({
        "date": date,
        "followers": followers,
        "videos_analyzed": len(df),
        "avg_plays": summary["avg_plays"],
        "avg_engagement": summary["avg_engagement"],
        "processed_csv": str(out_csv),
        "summary_json": str(out_summary),
    })
    index["runs"].sort(key=lambda r: r["date"])
    json.dump(index, open(index_path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)

    print(f"Processed {len(df)} videos for {handle} ({date})")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
