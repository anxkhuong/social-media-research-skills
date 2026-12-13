"""Process raw ScrapeCreators Facebook profile+posts JSON into a clean CSV with engagement metrics.

Usage:
    python3 scripts/process_facebook_page.py <page_slug> <analysis_date YYYY-MM-DD>

Reads data/facebook/<page_slug>/raw/profile_<date>.json and posts_<date>_page*.json,
writes data/facebook/<page_slug>/processed/posts_<date>.csv and summary_<date>.json,
and updates data/facebook/<page_slug>/index.json.
"""
import json
import sys
import glob
from pathlib import Path

import pandas as pd

VI_WEEKDAYS = ["Thu Hai", "Thu Ba", "Thu Tu", "Thu Nam", "Thu Sau", "Thu Bay", "Chu Nhat"]


def classify_format(post: dict) -> str:
    video = post.get("videoDetails") or {}
    images = post.get("images") or []
    if video:
        return "video_reel"
    if len(images) > 1:
        return "multi_photo"
    if len(images) == 1:
        return "single_photo"
    return "text"


def load_posts(raw_dir: Path, date: str) -> list:
    posts = []
    seen_ids = set()
    for fp in sorted(glob.glob(str(raw_dir / f"posts_{date}_page*.json"))):
        data = json.load(open(fp, encoding="utf-8"))
        for p in data.get("posts", []):
            if p["id"] in seen_ids:
                continue
            seen_ids.add(p["id"])
            posts.append(p)
    return posts


def main():
    page_slug, date = sys.argv[1], sys.argv[2]
    base = Path("data/facebook") / page_slug
    raw_dir = base / "raw"
    processed_dir = base / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    profile = json.load(open(raw_dir / f"profile_{date}.json", encoding="utf-8"))
    followers = profile.get("followerCount") or profile.get("likeCount") or 0

    posts = load_posts(raw_dir, date)

    rows = []
    for p in posts:
        likes = p.get("reactionCount", 0) or 0
        comments = p.get("commentCount", 0) or 0
        shares = p.get("share_count", 0) or 0
        total_engagement = likes + comments + shares
        ts = pd.to_datetime(p.get("parent_publication_time"))
        if pd.notna(ts):
            ts = ts.tz_convert("Asia/Ho_Chi_Minh")
        rows.append({
            "post_id": p["id"],
            "url": p.get("url"),
            "published_at": ts,
            "weekday": VI_WEEKDAYS[ts.weekday()] if pd.notna(ts) else None,
            "hour": ts.hour if pd.notna(ts) else None,
            "format": classify_format(p),
            "likes": likes,
            "comments": comments,
            "shares": shares,
            "total_engagement": total_engagement,
            "engagement_rate_pct": round(total_engagement / followers * 100, 4) if followers else None,
            "text_excerpt": (p.get("text") or "")[:120].replace("\n", " "),
        })

    df = pd.DataFrame(rows).sort_values("published_at", ascending=False)
    out_csv = processed_dir / f"posts_{date}.csv"
    df.to_csv(out_csv, index=False, encoding="utf-8-sig")

    by_format = (
        df.groupby("format")["total_engagement"]
        .agg(["mean", "count"])
        .round(1)
        .reset_index()
        .to_dict(orient="records")
    )
    by_hour = (
        df.groupby("hour")["total_engagement"].mean().round(1).sort_values(ascending=False).to_dict()
    )
    by_weekday = (
        df.groupby("weekday")["total_engagement"].mean().round(1).sort_values(ascending=False).to_dict()
    )

    summary = {
        "page_slug": page_slug,
        "page_name": profile.get("name"),
        "date": date,
        "followers": followers,
        "posts_analyzed": len(df),
        "avg_engagement": round(df["total_engagement"].mean(), 1) if len(df) else None,
        "avg_engagement_rate_pct": round(df["engagement_rate_pct"].mean(), 4) if len(df) else None,
        "top_posts": df.nlargest(3, "total_engagement")[
            ["post_id", "url", "format", "total_engagement", "likes", "comments", "shares", "text_excerpt"]
        ].to_dict(orient="records"),
        "by_format": by_format,
        "by_hour": by_hour,
        "by_weekday": by_weekday,
    }
    out_summary = processed_dir / f"summary_{date}.json"
    json.dump(summary, open(out_summary, "w", encoding="utf-8"), indent=2, ensure_ascii=False)

    # Update index.json for fast future lookups without rescanning raw data.
    index_path = base / "index.json"
    index = json.load(open(index_path, encoding="utf-8")) if index_path.exists() else {"page_slug": page_slug, "runs": []}
    index["page_name"] = profile.get("name")
    index["runs"] = [r for r in index["runs"] if r["date"] != date]
    index["runs"].append({
        "date": date,
        "followers": followers,
        "posts_analyzed": len(df),
        "avg_engagement": summary["avg_engagement"],
        "processed_csv": str(out_csv),
        "summary_json": str(out_summary),
    })
    index["runs"].sort(key=lambda r: r["date"])
    json.dump(index, open(index_path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)

    print(f"Processed {len(df)} posts for {page_slug} ({date})")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
