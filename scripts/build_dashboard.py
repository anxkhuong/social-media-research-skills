"""Build a consolidated KPI control dashboard (xlsx) from everything already
scraped/stored under data/, plus the latest official Meta Business insights
for the owned page.

Reads from:
  data/competitors.json
  data/facebook/<slug>/processed/summary_<date>.json      (ScrapeCreators, public)
  data/tiktok/<slug>/processed/summary_<date>.json        (ScrapeCreators, public)
  data/facebook/binhminhviet-vn/official-insights/processed/*.json  (Meta Business, owner-only)

Usage:
    python3 scripts/build_dashboard.py <output.xlsx>
"""
import json
import glob
import sys
from pathlib import Path

import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

DATA = Path("data")


def latest_summary(platform: str, slug: str) -> dict | None:
    files = sorted(glob.glob(str(DATA / platform / slug / "processed" / "summary_*.json")))
    if not files:
        return None
    return json.load(open(files[-1], encoding="utf-8"))


def style_sheet(ws, widths, header_rows=1):
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=1, max_row=header_rows):
        for cell in row:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="2F5496")
            cell.alignment = Alignment(wrap_text=True, vertical="center")
    for row in ws.iter_rows(min_row=header_rows + 1):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    ws.freeze_panes = f"A{header_rows + 1}"


def main():
    out_path = sys.argv[1] if len(sys.argv) > 1 else "dashboard.xlsx"
    competitors = json.load(open(DATA / "competitors.json", encoding="utf-8"))

    official_dir = DATA / "facebook/binhminhviet-vn/official-insights/processed"
    official_summary_files = sorted(glob.glob(str(official_dir / "summary_*.json")))
    official = json.load(open(official_summary_files[-1], encoding="utf-8")) if official_summary_files else {}
    official_posts_files = sorted(glob.glob(str(official_dir / "posts_*.csv")))
    official_posts = pd.read_csv(official_posts_files[-1]) if official_posts_files else pd.DataFrame()

    fb_rows = []
    for p in competitors["own_pages"] + competitors["competitors"]:
        if p["platform"] != "facebook":
            continue
        s = latest_summary("facebook", p["slug"])
        if not s:
            continue
        fb_rows.append({
            "Trang": s.get("page_name"),
            "Vai trò": "Của tôi" if p.get("role") == "own" else "Đối thủ",
            "Followers": s.get("followers"),
            "Số bài phân tích": s.get("posts_analyzed"),
            "Engagement TB/bài": s.get("avg_engagement"),
            "ER theo follower (%)": s.get("avg_engagement_rate_pct"),
            "Nguồn": "ScrapeCreators (public)",
        })
    fb_df = pd.DataFrame(fb_rows).sort_values("Engagement TB/bài", ascending=False)

    tt_rows = []
    for p in competitors["own_pages"] + competitors["competitors"]:
        if p["platform"] != "tiktok":
            continue
        s = latest_summary("tiktok", p["slug"])
        if not s:
            continue
        tt_rows.append({
            "Kênh": s.get("nickname"),
            "Vai trò": "Của tôi" if p.get("role") == "own" else "Đối thủ",
            "Followers": s.get("followers"),
            "Số video phân tích": s.get("videos_analyzed"),
            "Views TB/video": s.get("avg_plays"),
            "VTR - tương tác/view (%)": s.get("avg_view_through_rate_pct"),
            "Nguồn": "ScrapeCreators (public)",
        })
    tt_df = pd.DataFrame(tt_rows).sort_values("Views TB/video", ascending=False)

    overview_rows = [
        ["Tổng followers", official.get("total_followers")],
        ["Thay đổi follower ròng (kỳ)", official.get("net_follower_change")],
        ["Follower mới", official.get("new_followers")],
        ["Bỏ theo dõi", official.get("unfollows")],
        ["Tỷ lệ bỏ theo dõi / follower mới", official.get("unfollow_to_new_follow_ratio")],
        ["Tổng lượt xem (kỳ)", official.get("total_views")],
        ["Tổng tương tác (kỳ)", official.get("total_engagement")],
        ["% tương tác dồn vào 1 bài cao nhất", official.get("engagement_concentration_top_post_pct")],
        ["ER trung bình theo reach (%) - bài trong kỳ", official.get("avg_er_by_reach_pct")],
        ["Thay đổi thời gian xem video (%)", official.get("watch_time_change_pct")],
        ["Tỷ lệ phản hồi tin nhắn (%)", official.get("response_rate_pct")],
        ["Khách hàng tiềm năng ghi nhận từ Messenger", official.get("leads_recorded")],
    ]
    overview_df = pd.DataFrame(overview_rows, columns=["Chỉ số (nguồn: Meta Business, chỉ chủ trang xem được)", "Giá trị"])

    alerts = [
        ["🔴 Cao", "Mất follower ròng", f"Bỏ theo dõi ({official.get('unfollows')}) gấp {official.get('unfollow_to_new_follow_ratio')}x follower mới ({official.get('new_followers')}) trong kỳ.", "Rà lại tần suất đăng + chất lượng nội dung đang đẩy người xem rời đi."],
        ["🔴 Cao", "Phụ thuộc 1 bài", f"{official.get('engagement_concentration_top_post_pct')}% tổng tương tác đến từ 1 bài (27/11).", "Không được tính đây là 'bình thường mới' — cần tái tạo công thức bài này có chủ đích, không chỉ chờ may mắn."],
        ["🟡 Trung bình", "Video yếu đi", f"Thời gian xem giảm {official.get('watch_time_change_pct')}%.", "Giảm hoặc cải thiện chất lượng hook 3 giây đầu của video/reel."],
        ["🟡 Trung bình", "Phản hồi tin nhắn chậm", f"Tỷ lệ phản hồi {official.get('response_rate_pct')}%, thời gian phản hồi 2h52p.", "Đặt mục tiêu phản hồi trong 1h, đặc biệt giờ hành chính."],
        ["🟡 Trung bình", "0 khách hàng tiềm năng", "6 cuộc trò chuyện trong kỳ nhưng 0 lead được ghi nhận.", "Thiết lập quy trình ghi nhận lead thủ công hoặc CTA dẫn về form/Zalo."],
    ]
    alerts_df = pd.DataFrame(alerts, columns=["Mức độ", "Vấn đề", "Bằng chứng", "Hành động đề xuất"])

    audience_rows = [
        ["Độ tuổi", "25-34", "34.4%"], ["Độ tuổi", "35-44", "23.3%"], ["Độ tuổi", "18-24", "19.9%"],
        ["Độ tuổi", "45-54", "12.6%"], ["Độ tuổi", "55-64", "6.2%"], ["Độ tuổi", "65+", "3.6%"],
        ["Giới tính (ước lượng)", "Nam", "~67%"], ["Giới tính (ước lượng)", "Nữ", "~33%"],
        ["Quốc gia", "Việt Nam", "84.1%"], ["Quốc gia", "Qatar", "5.4%"], ["Quốc gia", "Philippines", "3.6%"],
        ["Thành phố", "TP.HCM", "62.3%"], ["Thành phố", "Hà Nội", "11.2%"], ["Thành phố", "Đà Nẵng", "6.6%"],
    ]
    audience_df = pd.DataFrame(audience_rows, columns=["Nhóm", "Giá trị", "Tỷ lệ"])

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        overview_df.to_excel(writer, sheet_name="1. Tong quan BVG", index=False)
        style_sheet(writer.sheets["1. Tong quan BVG"], [55, 20])

        if not official_posts.empty:
            cols = ["date", "title", "views", "reach", "engagement", "new_follows", "er_by_reach_pct"]
            official_posts[cols].rename(columns={
                "date": "Ngày", "title": "Bài viết", "views": "Lượt xem", "reach": "Lượt tiếp cận",
                "engagement": "Tương tác", "new_follows": "Follower mới", "er_by_reach_pct": "ER theo reach (%)",
            }).to_excel(writer, sheet_name="2. Bai dang ky nay (official)", index=False)
            style_sheet(writer.sheets["2. Bai dang ky nay (official)"], [14, 35, 12, 14, 12, 14, 16])

        alerts_df.to_excel(writer, sheet_name="3. Canh bao - Hanh dong", index=False)
        style_sheet(writer.sheets["3. Canh bao - Hanh dong"], [14, 22, 50, 50])

        fb_df.to_excel(writer, sheet_name="4. So sanh Facebook", index=False)
        style_sheet(writer.sheets["4. So sanh Facebook"], [30, 12, 12, 16, 16, 18, 22])

        tt_df.to_excel(writer, sheet_name="5. So sanh TikTok", index=False)
        style_sheet(writer.sheets["5. So sanh TikTok"], [25, 12, 12, 18, 16, 20, 22])

        audience_df.to_excel(writer, sheet_name="6. Doi tuong BVG", index=False)
        style_sheet(writer.sheets["6. Doi tuong BVG"], [22, 18, 12])

    print(f"Dashboard written to {out_path}")


if __name__ == "__main__":
    main()
