"""Fetch software QA / testing jobs (plus smart-metering validation and related roles) from LinkedIn
and build the website into the `site` folder.

Run every day by GitHub Actions (.github/workflows/update.yml).

    python3 update_jobs.py site [URL of the previous jobs.json]
"""
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request

import job_finder as jf

# ---- what to search (matches the CV: senior software tester, smart-metering validation, EE degree) ----
QA = '"QA Engineer" OR "Software Test Engineer" OR "Software Tester" OR "Test Analyst" OR "Quality Assurance Engineer"'
TEST_TYPES = '"UAT" OR "User Acceptance Testing" OR "System Integration Testing" OR "Test Engineer" OR "Validation Engineer"'
AUTOMATION = '"QA Automation" OR "Test Automation" OR "SDET" OR "Playwright" OR "Automation Tester"'
LEADS = '"QA Lead" OR "Test Lead" OR "QA Team Lead" OR "Test Manager" OR "QA Manager"'
ENERGY = '("smart meter" OR "smart metering" OR AMI OR "meter data" OR SCADA) AND (test OR testing OR validation OR QA)'
ADJACENT = '"Business Analyst" OR "Implementation Engineer" OR "Application Support Engineer" OR "Requirements Engineer"'
ELECTRICAL = '"Testing and Commissioning Engineer" OR "Electrical QA/QC" OR "QA/QC Electrical Engineer"'
LOCAL_QUERIES = [QA, TEST_TYPES, AUTOMATION, LEADS, ENERGY, ADJACENT, ELECTRICAL]
REMOTE_WORDS = '(remote OR "work from home" OR "fully remote")'
REMOTE_QUERIES = [f"({QA}) AND {REMOTE_WORDS}", f"({AUTOMATION}) AND {REMOTE_WORDS}"]

# code -> (LinkedIn geoId, queries). "RM" = remote jobs advertised across Europe, Middle East & Africa.
COUNTRIES = {
    "EG": ("106155005", LOCAL_QUERIES), "SA": ("100459316", LOCAL_QUERIES), "AE": ("104305776", LOCAL_QUERIES),
    "QA": ("104170880", LOCAL_QUERIES), "KW": ("103239229", LOCAL_QUERIES), "BH": ("100425729", LOCAL_QUERIES),
    "OM": ("103619019", LOCAL_QUERIES), "RM": ("91000007", REMOTE_QUERIES),
}
LEVELS = "3,4"            # Associate, Mid-Senior
POSTED = "r2592000"       # last month
PAGES = int(os.environ.get("PAGES", "3"))   # 10 jobs per page
MAX_NEW_DETAILS = int(os.environ.get("MAX_NEW_DETAILS", "200"))  # the rest are fetched on later days
jf.MIN_GAP = float(os.environ.get("MIN_GAP", "1.5"))

# Role types, checked in this order on the title
ROLE_TYPES = [
    ("lead", re.compile(r"(qa|test|quality|testing)\b.*\b(lead|manager|head)|\b(lead|manager|head)\b.*\b(qa|test|quality)", re.I)),
    ("automation", re.compile(r"automation|sdet|playwright|selenium|cypress", re.I)),
    ("energy", re.compile(r"smart meter|metering|\bami\b|meter data|scada|commissioning|substation|validation", re.I)),
    ("qa", re.compile(r"\bqa\b|quality assurance|\bsqa\b|test(er|ing)?\b|\buat\b|quality engineer", re.I)),
    ("analysis", re.compile(r"business analyst|requirements|implementation|support engineer|solution", re.I)),
    ("electrical", re.compile(r"electrical|qa/qc|qc engineer|cable", re.I)),
]

# Skills: id, weight, pattern (matched on title + description)
SKILLS = [
    ("manual", 6, r"\bqa\b|quality assurance|software test|test engineer|tester|test analyst|testing"),
    ("uat", 3, r"\buat\b|user acceptance|\bsit\b|system integration|end[- ]to[- ]end|regression"),
    ("automation", 3, r"automation|playwright|selenium|cypress|sdet|postman|api test"),
    ("energy", 4, r"smart meter|metering|\bami\b|meter data|scada|utilit(y|ies)|energy|power grid|substation"),
    ("validation", 3, r"validation|verification|v&v|istqb"),
    ("analysis", 2, r"business analyst|requirements|implementation|application support"),
]
EXTRA = [(1, r"senior|\bsr\b|lead")]
NOT_A_FIT = re.compile(r"intern|trainee|junior|fresh grad|graduate program|pharma|food|textile|garment|clinical|medical"
                       r"|laborator|chemical|construction|civil|mechanical|hse|safety officer|sales|accountant", re.I)
REMOTE_OK = re.compile(r"\bremote\b|work from home|wfh|anywhere|fully distributed", re.I)


def role_type(title):
    for role, pattern in ROLE_TYPES:
        if pattern.search(title):
            return role
    return "other"


def rate(job, detail):
    """Score how well a job fits the CV, and list the skills it asks for."""
    title = job["title"]
    text = title + " " + (detail or {}).get("description", "")
    score, skills = 0, []
    for skill, weight, pattern in SKILLS:
        if re.search(pattern, text, re.I):
            skills.append(skill)
            score += weight + (2 if re.search(pattern, title, re.I) else 0)
    score += sum(w for w, pattern in EXTRA if re.search(pattern, title, re.I))
    if NOT_A_FIT.search(title):
        score -= 8
    return score, skills or ["other"]


def previous_data(url):
    if not url:
        return {}
    try:
        req = urllib.request.Request(url + "?t=" + str(int(time.time())), headers={"User-Agent": jf.UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except Exception as e:  # first run, or the site is not live yet
        print("No previous jobs:", e)
        return {}


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "site"
    old = previous_data(sys.argv[2] if len(sys.argv) > 2 else "")
    old_ids = {j["id"] for j in old.get("jobs", [])}
    old_details = old.get("details", {})

    found, failed = {}, 0
    for code, (geo, queries) in COUNTRIES.items():
        for keywords in queries:
            for page in range(PAGES):
                q = {"keywords": keywords, "geoId": geo, "f_TPR": POSTED, "f_E": LEVELS, "sortBy": "DD", "start": page * 10}
                try:
                    jobs = jf.parse_search(jf.fetch(jf.SEARCH_URL + urllib.parse.urlencode(q)))
                except Exception as e:
                    print(f"  {code} search failed: {e}")
                    failed += 1
                    break
                for j in jobs:
                    if j["id"] not in found:
                        found[j["id"]] = {**j, "country": code, "ptype": role_type(j["title"]),
                                          "isNew": bool(old_ids) and j["id"] not in old_ids}
                if len(jobs) < 10:
                    break
        print(f"{code}: {sum(1 for j in found.values() if j['country'] == code)} jobs")

    if not found:
        sys.exit("LinkedIn returned no jobs, keeping yesterday's page.")

    details, fetched = {}, 0
    # remote jobs first (they need their description checked), then best title matches
    order = sorted(found.values(), key=lambda j: (j["country"] != "RM", -rate(j, None)[0]))
    for j in order:
        d = old_details.get(j["id"])
        if (not d or d.get("error")) and fetched < MAX_NEW_DETAILS:
            try:
                d = jf.parse_detail(jf.fetch(jf.DETAIL_URL + j["id"]))
                fetched += 1
            except Exception as e:
                print(f"  details for {j['id']} failed: {e}")
                d = None
        if d:
            details[j["id"]] = d
        j["score"], j["areas"] = rate(j, d)

    # keep "remote" jobs only when the ad really says remote / work from home
    for j in list(found.values()):
        if j["country"] == "RM":
            d = details.get(j["id"]) or {}
            if not REMOTE_OK.search(j["title"] + " " + j["location"] + " " + d.get("description", "")):
                del found[j["id"]]
                details.pop(j["id"], None)

    os.makedirs(out, exist_ok=True)
    for f in ("index.html", "icon.png"):
        shutil.copy(f, os.path.join(out, f))
    data = {"updated": int(time.time() * 1000), "time": POSTED, "failed": failed,
            "jobs": list(found.values()), "details": details}
    with open(os.path.join(out, "jobs.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    by_type = {}
    for j in found.values():
        by_type[j["ptype"]] = by_type.get(j["ptype"], 0) + 1
    print(f"Done: {len(found)} jobs {by_type}, {len(details)} with full details ({fetched} new), {failed} failed searches.")


if __name__ == "__main__":
    main()
