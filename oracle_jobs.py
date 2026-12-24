"""Jobs from any Oracle Recruiting Cloud (Oracle HCM) career site, through the JSON API the site itself uses.

Python 3.9+, standard library only, no key.

    python oracle_jobs.py sites https://careers.oracle.com/jobs            # which career sites does this employer have?
    python oracle_jobs.py facts https://efds.fa.em5.oraclecloud.com         # open jobs, new this week, by place and field
    python oracle_jobs.py jobs  https://careers.oracle.com/jobs --keyword python --days 3 --csv jobs.csv
    python oracle_jobs.py jobs  URL --location Germany --limit 20 --details --json jobs.json

URL is any page of the career site: the list, one job, the bare host, or the employer's own address in front of it.
"""
import argparse
import csv
import datetime as dt
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request

HEADERS = {"Accept": "application/json", "User-Agent": "oracle-recruiting-cloud-jobs-api (Python urllib)"}
PAUSE = 1.0


def fetch(url):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=90) as answer:
                return answer.read().decode("utf-8", "replace"), answer.url
        except OSError as error:
            if attempt == 3 or getattr(error, "code", 500) in (400, 401, 404):
                outage = "outage" in str((getattr(error, "headers", None) or {}).get("x-oracle-rats-data"))
                raise SystemExit(f"{url.split('?')[0]}: {error}" + (" (Oracle reports an outage on this host, try later)" if outage else ""))
            time.sleep(4 * (attempt + 1))


def rest(origin, resource, **query):
    text, _ = fetch(f"{origin}/hcmRestApi/resources/latest/{resource}?{urllib.parse.urlencode({'onlyData': 'true', **query})}")
    return json.loads(text)["items"]


def sites(origin):
    return [{"siteNumber": s["SiteNumber"], "name": s["SiteName"], "active": s["StatusCode"] == "ORA_ACTIVE", "alias": s.get("SiteURLName")}
            for s in rest(origin, "recruitingCESites", limit=100)]


def find_site(url):
    """Origin and site number for a URL. Oracle answers a wrong site number with another site's jobs, so it is checked here."""
    if "://" not in url:
        url = "https://" + url
    origin = re.match(r"https?://([^/]+)", url)[1].lower()
    wanted = re.search(r"/sites/([^/?#]+)", url)
    wanted = wanted and wanted[1]
    if not origin.endswith("oraclecloud.com"):               # the employer's own domain: the page names the Oracle host
        page, _ = fetch(url)
        host = re.search(r"https://([a-z0-9.-]+\.oraclecloud\.com)", page)
        if not host:
            raise SystemExit("This page does not name an oraclecloud.com host. Probably another system (Workday, Taleo ...).")
        number = re.search(r"siteNumber=(CX\w*)", page)
        origin, wanted = host[1], number[1] if number else wanted
    origin = f"https://{origin}"
    known = sites(origin)
    if wanted:
        hit = [s for s in known if wanted in (s["siteNumber"], s["alias"])]
        if not hit:
            raise SystemExit(f"{origin} has no site {wanted!r}. Sites: " + ", ".join(f"{s['siteNumber']} ({s['name']})" for s in known))
        if not hit[0]["active"]:
            print(f"Note: {wanted} is switched off, Oracle may answer with the jobs of another site.", file=sys.stderr)
        return origin, hit[0]["siteNumber"]
    active = [s for s in known if s["active"]]
    if len(active) != 1:
        raise SystemExit("Several career sites, add one to the URL as /sites/NUMBER: " + ", ".join(f"{s['siteNumber']} ({s['name']})" for s in active))
    return origin, active[0]["siteNumber"]


def quoted(text):
    return '"' + str(text).replace('"', "") + '"'


def search(origin, site, limit, offset=0, keyword=None, location=None, days=None, remote=False, facets=""):
    """One request. `expand` is needed: without it the answer has the count but no jobs."""
    finder = [f"siteNumber={site}"]
    if facets:
        finder.append(f"facetsList={facets}")
    finder += [f"limit={limit}", f"offset={offset}", "sortBy=POSTING_DATES_DESC"]
    if keyword:
        finder.append(f"keyword={quoted(keyword)}")
    if location:
        finder.append(f"location={quoted(location)}")
    if days:                                             # only two buckets exist: 7 and 30
        finder.append(f"selectedPostingDatesFacet={quoted(7 if days <= 7 else 30)}")
    if remote:
        finder.append(f"selectedWorkplaceTypesFacet={quoted('ORA_REMOTE')}")
    return rest(origin, "recruitingCEJobRequisitions", expand="requisitionList.secondaryLocations", finder="findReqs;" + ",".join(finder))[0]


def text(markup):
    """HTML of a description as plain text."""
    markup = re.sub(r"(?i)<(br|/p|/li|/div|/h\d)[^>]*>", "\n", markup or "")
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\xa0]+", " ", html.unescape(re.sub(r"<[^>]+>", "", markup)))).strip() or None


def tidy(job, origin, site):
    """List fields, with the names the hosted Actor uses."""
    return {"id": job["Id"], "title": job["Title"], "postedDate": job["PostedDate"], "primaryLocation": job["PrimaryLocation"],
            "country": job.get("PrimaryLocationCountry"),
            "locations": "; ".join([job["PrimaryLocation"] or ""] + [x["Name"] for x in job.get("secondaryLocations") or [] if x.get("Name")]),
            "workplaceType": job.get("WorkplaceType") or None, "jobFunction": job.get("JobFunction"), "jobFamily": job.get("JobFamily"),
            "url": f"{origin}/hcmUI/CandidateExperience/en/sites/{site}/job/{job['Id']}", "shortDescription": text(job.get("ShortDescriptionStr"))}


def jobs(origin, site, limit=0, days=None, **filters):
    seen, offset, size = set(), 0, 100
    oldest = (dt.date.today() - dt.timedelta(days=days)).isoformat() if days else ""
    while True:
        block = search(origin, site, size, offset, days=days, **filters)
        for job in block.get("requisitionList") or []:
            if job["Id"] in seen or job["PostedDate"] < oldest:      # a new job moves the others to the next page
                continue
            seen.add(job["Id"])
            yield tidy(job, origin, site)
            if limit and len(seen) >= limit:
                return
        offset += size
        if offset >= block["TotalJobsCount"]:
            return
        time.sleep(PAUSE)


def details(origin, site, job_id):
    """The full record. A closed job answers with an empty list, not with an error."""
    items = rest(origin, "recruitingCEJobRequisitionDetails", expand="all", finder=f"ById;Id={quoted(job_id)},siteNumber={site}")
    if not items:
        return {"closed": True}
    d = items[0]                       # some sites also give the recruiter's name (HiringManager); it is left out on purpose
    more = {"closed": False, "category": d.get("Category"), "requisitionType": d.get("RequisitionType"), "schedule": d.get("JobSchedule"),
            "studyLevel": d.get("StudyLevel"), "postedAt": d.get("ExternalPostedStartDate"), "closesAt": d.get("ExternalPostedEndDate"),
            "description": text(d.get("ExternalDescriptionStr")), "responsibilities": text(d.get("ExternalResponsibilitiesStr")),
            "qualifications": text(d.get("ExternalQualificationsStr")),
            "flexFields": {f["Prompt"]: f["Value"] for f in d.get("requisitionFlexFields") or [] if f.get("Prompt") and f.get("Value")}}
    if d.get("JobFunction"):           # empty in the list of most employers
        more["jobFunction"] = d["JobFunction"]
    return more


def main():
    ap = argparse.ArgumentParser(description="Oracle Recruiting Cloud jobs")
    ap.add_argument("what", choices=["sites", "facts", "jobs"])
    ap.add_argument("url")
    ap.add_argument("--keyword")
    ap.add_argument("--location", help="as in the site's location box, for example Germany or \"Austin, TX\"")
    ap.add_argument("--days", type=int, help="posted in the last N days, 1 to 30")
    ap.add_argument("--remote", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--details", action="store_true", help="one more request per job: full texts and custom fields")
    ap.add_argument("--csv")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.days and not 1 <= a.days <= 30:
        sys.exit("--days goes from 1 to 30. Without it you get all open jobs.")
    if a.what == "sites":
        origin = find_site(a.url)[0] if "oraclecloud.com" not in a.url else "https://" + re.search(r"([a-z0-9.-]+\.oraclecloud\.com)", a.url.lower())[1]
        for s in sites(origin):
            print(f"{s['siteNumber']:<10} {'active' if s['active'] else 'off   '} {s['name']}" + (f"  (in the URL: {s['alias']})" if s["alias"] else ""))
        return
    origin, site = find_site(a.url)
    filters = {"keyword": a.keyword, "location": a.location, "remote": a.remote}
    if a.what == "facts":
        f = search(origin, site, 1, days=a.days, facets="POSTING_DATES;WORKPLACE_TYPES;CATEGORIES;LOCATIONS", **filters)
        print(f"{origin} {site}: {f['TotalJobsCount']:,} open jobs")
        for name in ("postingDatesFacet", "workplaceTypesFacet", "categoriesFacet", "locationsFacet"):
            top = sorted(f.get(name) or [], key=lambda x: -x["TotalCount"])[:6]
            if top:
                print(f"  {name[:-5]:<15}", " · ".join(f"{x['Name']} {x['TotalCount']:,}" for x in top))
        return
    rows = []
    for row in jobs(origin, site, a.limit, a.days, **filters):
        if a.details:
            row.update(details(origin, site, row["id"]))
            time.sleep(PAUSE)
        rows.append(row)
    print(f"{len(rows):,} jobs from {origin} {site}")
    for r in rows[:5]:
        print(f"{r['postedDate']}  {r['title']}  |  {r['primaryLocation']}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)
    if a.csv and rows:
        with open(a.csv, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, max(rows, key=len))
            w.writeheader()
            w.writerows({k: "; ".join(f"{p}: {x}" for p, x in v.items()) if isinstance(v, dict) else v for k, v in r.items()} for r in rows)


if __name__ == "__main__":
    main()
