"""Print the posts of t.me/stoxchart newer than the last call in calls.csv (public web preview, no login).

The posts are free-form ("Centum Electronic@4380 Target Potential 4500"), so new calls are added to
calls.csv by hand: one row per call, first post only, reposts skipped.

Usage: python3 papertrade/fetch_channel.py [--since POST_ID]
"""
import argparse, html, os, re
import pandas as pd, requests

CHANNEL = "stoxchart"
HERE = os.path.dirname(os.path.abspath(__file__))


def page(before=None):
    url = f"https://t.me/s/{CHANNEL}" + (f"?before={before}" if before else "")
    s = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"}).text
    out = []
    for b in s.split('class="tgme_widget_message_wrap')[1:]:
        p = re.search(rf'data-post="{CHANNEL}/(\d+)"', b)
        d = re.search(r'datetime="([^"]+)"', b)
        m = re.search(r'tgme_widget_message_text[^>]*>(.*?)</div>', b, re.S)
        if not p:
            continue
        t = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br/?>", " | ", m.group(1)))) if m else "[media]"
        out.append((int(p.group(1)), d.group(1)[:16] if d else "", t.strip()))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", type=int, default=int(pd.read_csv(os.path.join(HERE, "calls.csv")).post_id.max()))
    a = ap.parse_args()
    posts, before = {}, None
    for _ in range(20):
        got = page(before)
        if not got:
            break
        posts.update({p: (d, t) for p, d, t in got})
        before = min(p for p, _, _ in got)
        if before <= a.since:
            break
    for p in sorted(k for k in posts if k > a.since):
        d, t = posts[p]
        ist = pd.Timestamp(d) + pd.Timedelta(hours=5, minutes=30) if d else None
        print(p, d, f"(IST {ist:%H:%M})" if ist is not None else "", t[:300])


if __name__ == "__main__":
    main()
