import requests
import csv
import base64
import asyncio
import aiohttp

HEADERS = {
    "Authorization": "Basic dGVzdDp0ZXN0",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Content-Type": "application/json",
}

REVIEWS_QUERY = """
query GetRatings($id: ID!, $cursor: String) {
  node(id: $id) {
    ... on Teacher {
      ratings(first: 100, after: $cursor) {
        edges {
          node {
            id legacyId date class qualityRating clarityRatingRounded
            difficultyRatingRounded grade isForOnlineClass isForCredit
            attendanceMandatory textbookIsUsed ratingTags comment
            thumbsUpTotal thumbsDownTotal
          }
        }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}
"""

PROFESSORS_QUERY = """
query SearchTeacher($text: String!, $schoolID: ID, $cursor: String) {
  newSearch {
    teachers(query: {text: $text, schoolID: $schoolID}, first: 1000, after: $cursor) {
      edges {
        node {
          id firstName lastName avgRating avgDifficulty numRatings
          wouldTakeAgainPercent department legacyId
          mandatoryAttendance { yes no neither total }
          takenForCredit { yes no neither total }
          ratingsDistribution { r1 r2 r3 r4 r5 total }
          teacherRatingTags { tagCount tagName }
        }
      }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""

def _encode_school_id(school_id: int) -> str:
    return base64.b64encode(f"School-{school_id}".encode()).decode()

def _encode_teacher_id(legacy_id: int) -> str:
    return base64.b64encode(f"Teacher-{legacy_id}".encode()).decode()

def _flatten_professor(node: dict) -> dict:
    dist = node.pop("ratingsDistribution", {}) or {}
    for key, api_key in {"ratings_r1": "r1", "ratings_r2": "r2", "ratings_r3": "r3", "ratings_r4": "r4", "ratings_r5": "r5", "ratings_total": "total"}.items():
        node[key] = dist.get(api_key)

    att = node.pop("mandatoryAttendance", {}) or {}
    node["attendance_yes"] = att.get("yes")
    node["attendance_no"] = att.get("no")
    node["attendance_neither"] = att.get("neither")

    credit = node.pop("takenForCredit", {}) or {}
    node["credit_yes"] = credit.get("yes")
    node["credit_no"] = credit.get("no")
    node["credit_neither"] = credit.get("neither")

    tags = sorted(node.pop("teacherRatingTags", []) or [], key=lambda t: t["tagCount"], reverse=True)
    for i in range(5):
        node[f"tag_{i+1}_name"] = tags[i]["tagName"] if i < len(tags) else None
        node[f"tag_{i+1}_count"] = tags[i]["tagCount"] if i < len(tags) else None

    return node

def _flatten_review(review: dict, legacy_id: int, professor_name: str) -> dict:
    review["professor_legacy_id"] = legacy_id
    review["professor_name"] = professor_name
    if review.get("comment"):
        review["comment"] = review["comment"].replace("\n", " ").replace("\r", " ").strip()
    if isinstance(review.get("ratingTags"), list):
        review["ratingTags"] = "; ".join(review["ratingTags"])
    return review

def fetch_professors(school_id: int) -> list:
    all_professors = []
    cursor = None
    page = 1

    while True:
        print(f"Fetching professors page {page}...")
        resp = requests.post(
            "https://www.ratemyprofessors.com/graphql",
            json={"query": PROFESSORS_QUERY, "variables": {"text": "", "schoolID": _encode_school_id(school_id), "cursor": cursor}},
            headers=HEADERS
        )
        data = resp.json()

        if data.get("data") is None:
            print("Error:", data.get("errors"))
            break

        teachers = data["data"]["newSearch"]["teachers"]
        for edge in teachers["edges"]:
            all_professors.append(_flatten_professor(edge["node"]))

        print(f"  Total so far: {len(all_professors)}")

        if not teachers["pageInfo"]["hasNextPage"]:
            break
        cursor = teachers["pageInfo"]["endCursor"]
        page += 1

    return all_professors

async def _fetch_reviews_for_professor(session, teacher_id, legacy_id, professor_name, semaphore):
    all_reviews = []
    cursor = None

    while True:
        async with semaphore:
            try:
                async with session.post(
                    "https://www.ratemyprofessors.com/graphql",
                    json={"query": REVIEWS_QUERY, "variables": {"id": teacher_id, "cursor": cursor}},
                    headers=HEADERS
                ) as resp:
                    data = await resp.json(content_type=None)
            except Exception as e:
                print(f"Error fetching {professor_name}: {e}")
                break

        if data.get("data") is None or data["data"].get("node") is None:
            break

        node = data["data"]["node"]
        if "ratings" not in node:
            break

        for edge in node["ratings"]["edges"]:
            all_reviews.append(_flatten_review(edge["node"], legacy_id, professor_name))

        if not node["ratings"]["pageInfo"]["hasNextPage"]:
            break
        cursor = node["ratings"]["pageInfo"]["endCursor"]

    return all_reviews

def fetch_reviews(professors: list, concurrency: int = 10) -> list:
    return asyncio.run(_fetch_reviews_async(professors, concurrency))

async def _fetch_reviews_async(professors: list, concurrency: int) -> list:
    semaphore = asyncio.Semaphore(concurrency)
    profs_with_ratings = [p for p in professors if p["numRatings"] > 0]
    print(f"Fetching reviews for {len(profs_with_ratings)} professors...")

    async with aiohttp.ClientSession() as session:
        tasks = [
            _fetch_reviews_for_professor(
                session,
                _encode_teacher_id(prof["legacyId"]),
                prof["legacyId"],
                f"{prof['firstName']} {prof['lastName']}",
                semaphore
            )
            for prof in profs_with_ratings
        ]

        all_reviews = []
        completed = 0
        for coro in asyncio.as_completed(tasks):
            all_reviews.extend(await coro)
            completed += 1
            if completed % 50 == 0:
                print(f"  {completed}/{len(profs_with_ratings)} professors done ({len(all_reviews)} reviews)")

    return all_reviews

def save_professors(professors: list, filename: str):
    fields = [
        "id", "legacyId", "firstName", "lastName", "department",
        "avgRating", "avgDifficulty", "numRatings", "wouldTakeAgainPercent",
        "ratings_r1", "ratings_r2", "ratings_r3", "ratings_r4", "ratings_r5", "ratings_total",
        "attendance_yes", "attendance_no", "attendance_neither",
        "credit_yes", "credit_no", "credit_neither",
        "tag_1_name", "tag_1_count", "tag_2_name", "tag_2_count",
        "tag_3_name", "tag_3_count", "tag_4_name", "tag_4_count",
        "tag_5_name", "tag_5_count",
    ]
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(professors)
    print(f"Saved {len(professors)} professors to {filename}")

def save_reviews(reviews: list, filename: str):
    fields = [
        "id", "legacyId", "professor_legacy_id", "professor_name",
        "date", "class", "qualityRating", "clarityRatingRounded", "difficultyRatingRounded",
        "grade", "isForOnlineClass", "isForCredit", "attendanceMandatory", "textbookIsUsed",
        "ratingTags", "comment", "thumbsUpTotal", "thumbsDownTotal",
    ]
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(reviews)
    print(f"Saved {len(reviews)} reviews to {filename}")