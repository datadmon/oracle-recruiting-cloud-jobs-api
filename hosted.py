"""Many Oracle career sites in one call, or only the jobs that are new since yesterday, through the hosted Actor.

Python 3.9+, standard library only. Set APIFY_TOKEN (Apify Console > Settings > API & Integrations).

    python hosted.py read sites.txt --keyword data --days 7 --per-site 50 --max-cost 1
    python hosted.py new  sites.txt --name my-watchlist --max-cost 2          # skips jobs an earlier run has sent
    python hosted.py reread DATASET_ID                                        # a finished run again, no charge

sites.txt holds one career-site URL per line. $0.005 a job with all details and $0.001 a run (Free and Starter plans).
"""
import argparse
import pathlib
import re

from apify_export import add_options, execute, main_guard, record

ACTOR = "data_daemon~oracle-hcm-jobs-scraper"
ACTOR_ID = "ADeJJ5VJCcUqYI87X"
EVENTS = ("job",)

def complete(run, count, job):
    report = record(run)
    totals = report["totals"]
    sites = report["sites"]
    return (report["status"] == "SUCCEEDED" and totals["jobsDelivered"] == count
            and totals["sitesRequested"] == totals["sitesRead"] == len(sites) > 0
            and not any(s.get("error") for s in sites)
            and not (report.get("warnings") or report.get("unsavedJobIds"))
            and not re.search(r"stopped|not reached|only \d+ of \d+ jobs|without description|could not|failed",
                              report["statusMessage"], re.I))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job", choices=["read", "new", "reread"])
    ap.add_argument("source", help="file with career-site URLs, or a dataset id for reread")
    ap.add_argument("--keyword")
    ap.add_argument("--location", help="country, state or city, for example \"United Kingdom\"")
    ap.add_argument("--days", type=int, choices=(7, 30), help="7 or 30: Oracle knows only these two")
    ap.add_argument("--per-site", type=int, help="jobs per career site, 0 = all")
    ap.add_argument("--name", default="oracle-watchlist", help="new: name of the memory")
    add_options(ap)
    a = ap.parse_args()
    order = (a, ACTOR, ACTOR_ID, "oracle-jobs", EVENTS, complete)
    if a.job == "reread":
        return execute(*order, dataset=a.source)
    if a.per_site is not None and a.per_site < 0:
        ap.error("--per-site must be 0 or a positive number")
    if a.per_site is None:
        a.per_site = 0 if a.job == "new" else 50
    urls = [line.strip() for line in pathlib.Path(a.source).read_text(encoding="utf-8").splitlines() if line.strip()]
    if not urls:
        ap.error("the sites file is empty")
    job = {"careerSiteUrls": urls, "maxJobsPerSite": a.per_site}
    job.update({k: v for k, v in (("keyword", a.keyword), ("location", a.location), ("postedWithinDays", a.days)) if v})
    if a.job == "new":
        job.update({"onlyNewSinceLastRun": True, "stateName": a.name})
    execute(*order, job=job)


if __name__ == "__main__":
    main_guard(main)
