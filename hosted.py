"""Many Oracle career sites in one call, or only the jobs that are new since yesterday, through the hosted Actor.

Python 3.9+, standard library only. Set APIFY_TOKEN (Apify Console > Settings > API & Integrations).

    python hosted.py read sites.txt --keyword data --days 7 --per-site 50 --max-cost 1
    python hosted.py new  sites.txt --name my-watchlist --max-cost 2          # skips jobs an earlier run has sent
    python hosted.py reread DATASET_ID                                        # a finished run again, no charge

sites.txt holds one career-site URL per line. $0.005 a job with all details and $0.001 a run (Free and Starter plans).
"""
import argparse
import json
import os
import pathlib
import sys
import urllib.parse
import urllib.request

API = "https://api.apify.com/v2"
ACTOR = "data_daemon~oracle-hcm-jobs-scraper"


def api(method, path, body=None, **query):
    token = os.environ.get("APIFY_TOKEN") or sys.exit("Set APIFY_TOKEN first.")
    url = f"{API}{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
    request = urllib.request.Request(url, None if body is None else json.dumps(body).encode(),
                                     {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(request, timeout=120) as answer:
        return json.load(answer)


def run(actor_input, max_cost):
    job = api("POST", f"/acts/{ACTOR}/runs", actor_input, maxTotalChargeUsd=max_cost)["data"]
    while job["status"] in ("READY", "RUNNING", "TIMING-OUT", "ABORTING"):
        job = api("GET", f"/actor-runs/{job['id']}", waitForFinish=60)["data"]
    print(job["status"], job.get("statusMessage") or "", "dataset", job["defaultDatasetId"], file=sys.stderr)
    return api("GET", f"/datasets/{job['defaultDatasetId']}/items", clean=1, format="json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job", choices=["read", "new", "reread"])
    ap.add_argument("source", help="file with career-site URLs, or a dataset id for reread")
    ap.add_argument("--keyword")
    ap.add_argument("--location", help="country, state or city, for example \"United Kingdom\"")
    ap.add_argument("--days", type=int, help="7 or 30: Oracle knows only these two")
    ap.add_argument("--per-site", type=int, default=50, help="jobs per career site, 0 = all")
    ap.add_argument("--name", default="oracle-watchlist", help="new: name of the memory")
    ap.add_argument("--max-cost", type=float, default=1.0, help="most the run may cost, in USD")
    ap.add_argument("--out", default="oracle-jobs.json")
    a = ap.parse_args()
    if a.job == "reread":
        rows = api("GET", f"/datasets/{a.source}/items", clean=1, format="json")
    else:
        urls = [line.strip() for line in pathlib.Path(a.source).read_text(encoding="utf-8").splitlines() if line.strip()]
        job = {"careerSiteUrls": urls, "maxJobsPerSite": a.per_site}
        job.update({k: v for k, v in (("keyword", a.keyword), ("location", a.location), ("postedWithinDays", a.days)) if v})
        if a.job == "new":
            job.update({"onlyNewSinceLastRun": True, "stateName": a.name, "maxJobsPerSite": 0})
        rows = run(job, a.max_cost)
    pathlib.Path(a.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows):,} jobs -> {a.out}")


if __name__ == "__main__":
    main()
