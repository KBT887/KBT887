from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import json
import os
import re
import subprocess

LOGIN = "KBT887"
GEN = Path(__file__).resolve().parent
LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}

CONTRIB_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      totalIssueContributions
      totalRepositoryContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""


def get_token() -> str:
    for var in ("PROFILE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        tok = os.environ.get(var, "").strip()
        if tok:
            return tok
    return subprocess.check_output(["gh", "auth", "token"], text=True).strip()


def today_toronto() -> date:
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo("America/Toronto")).date()
    except Exception:
        return datetime.now().astimezone().date()


def api_json(url: str, token: str, payload: dict | None = None) -> dict | list:
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": f"{LOGIN}-profile-updater",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = Request(url, data=data, headers=headers)
    try:
        with urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API {exc.code} for {url}: {body[:300]}") from exc


def fetch_contributions(token: str, start: date, end: date) -> dict:
    res = api_json(
        "https://api.github.com/graphql",
        token,
        {
            "query": CONTRIB_QUERY,
            "variables": {
                "login": LOGIN,
                "from": f"{start.isoformat()}T00:00:00Z",
                "to": f"{end.isoformat()}T23:59:59Z",
            },
        },
    )
    if res.get("errors"):
        raise RuntimeError(f"GraphQL error: {res['errors']}")
    return res["data"]["user"]["contributionsCollection"]


def fetch_public_profile_total(start: date, end: date) -> int | None:
    """Lightweight public HTML check to ensure restricted/private counts were not dropped."""
    url = f"https://github.com/users/{LOGIN}/contributions?from={start}&to={end}"
    req = Request(url, headers={"User-Agent": f"{LOGIN}-profile-updater"})
    try:
        with urlopen(req, timeout=25) as resp:
            html = resp.read().decode("utf-8", errors="replace")
    except Exception:
        return None
    m = re.search(r"<h2[^>]*>\s*([\d,]+)\s+contributions?", html, re.S)
    return int(m.group(1).replace(",", "")) if m else None


def extract_days_and_levels(collection: dict, start: date, end: date) -> tuple[dict[str, int], dict[str, int]]:
    days: dict[str, int] = {}
    levels: dict[str, int] = {}
    s_iso, e_iso = start.isoformat(), end.isoformat()
    for week in collection["contributionCalendar"]["weeks"]:
        for item in week["contributionDays"]:
            d = item["date"]
            if s_iso <= d <= e_iso:
                days[d] = int(item["contributionCount"])
                levels[d] = LEVEL_MAP[item["contributionLevel"]]
    return days, levels


def compute_streak(all_days: dict[str, int], end: date) -> tuple[int, str]:
    """Count consecutive active days ending today, or yesterday if today has 0 so far."""
    anchor = end
    if all_days.get(anchor.isoformat(), 0) == 0:
        anchor = end - timedelta(days=1)
    streak = 0
    cursor = anchor
    while all_days.get(cursor.isoformat(), 0) > 0:
        streak += 1
        cursor -= timedelta(days=1)
    return streak, anchor.isoformat()


def fetch_public_languages(token: str) -> tuple[int, dict[str, int]]:
    repos = []
    page = 1
    while True:
        batch = api_json(
            f"https://api.github.com/users/{LOGIN}/repos?type=owner&per_page=100&page={page}",
            token,
        )
        if not batch:
            break
        repos.extend(r for r in batch if not r.get("fork") and not r.get("private"))
        if len(batch) < 100:
            break
        page += 1

    languages: Counter[str] = Counter()
    for repo in repos:
        lang_map = api_json(f"https://api.github.com/repos/{repo['full_name']}/languages", token)
        languages.update(lang_map)
    ordered = dict(sorted(languages.items(), key=lambda p: (-p[1], p[0])))
    return len(repos), ordered


def fetch_snapshot(end: date | None = None) -> dict:
    token = get_token()
    end = end or today_toronto()
    ytd_start = end.replace(month=1, day=1)
    cal_start = end - timedelta(days=(end.weekday() + 1) % 7 + 63)

    ytd_col = fetch_contributions(token, ytd_start, end)
    ytd_total = int(ytd_col["contributionCalendar"]["totalContributions"])
    ytd_days, ytd_levels = extract_days_and_levels(ytd_col, ytd_start, end)

    if len(ytd_days) != (end - ytd_start).days + 1:
        raise RuntimeError(f"Expected {(end - ytd_start).days + 1} YTD days, got {len(ytd_days)}")
    if sum(ytd_days.values()) != ytd_total:
        raise RuntimeError(f"YTD total mismatch: calendar={ytd_total}, sum={sum(ytd_days.values())}")

    stats = {
        "totalCommitContributions": int(ytd_col["totalCommitContributions"]),
        "totalPullRequestContributions": int(ytd_col["totalPullRequestContributions"]),
        "totalPullRequestReviewContributions": int(ytd_col["totalPullRequestReviewContributions"]),
        "totalIssueContributions": int(ytd_col["totalIssueContributions"]),
        "totalRepositoryContributions": int(ytd_col["totalRepositoryContributions"]),
        "restrictedContributionsCount": int(ytd_col["restrictedContributionsCount"]),
    }

    # Guard against tokens that cannot see private/restricted contributions.
    if stats["restrictedContributionsCount"] == 0:
        public_total = fetch_public_profile_total(ytd_start, end)
        if public_total is not None and public_total > ytd_total:
            raise RuntimeError(
                f"Token returned {ytd_total} contributions, but public profile shows {public_total}. "
                "Add a PROFILE_TOKEN secret with read:user scope so private contributions are included."
            )

    # Merge previous year's tail when the 10-week calendar or streak crosses Jan 1.
    all_days = dict(ytd_days)
    all_levels = dict(ytd_levels)
    if cal_start < ytd_start or all(v > 0 for v in ytd_days.values()):
        prev_start = date(end.year - 1, 1, 1)
        prev_end = date(end.year - 1, 12, 31)
        prev_col = fetch_contributions(token, prev_start, prev_end)
        prev_days, prev_levels = extract_days_and_levels(prev_col, prev_start, prev_end)
        all_days = {**prev_days, **all_days}
        all_levels = {**prev_levels, **all_levels}

    cal_levels: dict[str, int] = {}
    cursor = cal_start
    while cursor <= end:
        iso = cursor.isoformat()
        if iso not in all_levels:
            raise RuntimeError(f"Missing calendar level for {iso}")
        cal_levels[iso] = all_levels[iso]
        cursor += timedelta(days=1)

    streak, streak_end = compute_streak(all_days, end)
    repo_count, languages = fetch_public_languages(token)

    return {
        "start": ytd_start.isoformat(),
        "end": end.isoformat(),
        "cal_start": cal_start.isoformat(),
        "total": ytd_total,
        "active_days": sum(1 for v in ytd_days.values() if v > 0),
        "streak": streak,
        "streak_end": streak_end,
        "stats": stats,
        "repos": repo_count,
        "languages": languages,
        "cal_levels": cal_levels,
        "days": ytd_days,
    }


def main() -> None:
    snap = fetch_snapshot()
    out = GEN / "snapshot.json"
    out.write_text(json.dumps(snap, indent=2) + "\n", encoding="utf-8", newline="\n")
    total_lang = sum(snap["languages"].values())
    top = [(k, round(v * 100 / total_lang, 2)) for k, v in list(snap["languages"].items())[:5]] if total_lang else []
    print(
        f"Fetched {snap['start']}..{snap['end']}: total={snap['total']} "
        f"(private={snap['stats']['restrictedContributionsCount']}), "
        f"commits={snap['stats']['totalCommitContributions']}, "
        f"prs={snap['stats']['totalPullRequestContributions']}, "
        f"issues={snap['stats']['totalIssueContributions']}, "
        f"repos_created={snap['stats']['totalRepositoryContributions']}, "
        f"streak={snap['streak']}d (through {snap['streak_end']}), "
        f"active={snap['active_days']}d, public_repos={snap['repos']}, langs={top}"
    )


if __name__ == "__main__":
    main()
