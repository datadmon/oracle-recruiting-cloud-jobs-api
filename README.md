# Oracle Recruiting Cloud jobs API: read any Oracle HCM career site as JSON

Yes, there is a public API: every career site on Oracle Recruiting Cloud (addresses with `oraclecloud.com/hcmUI/CandidateExperience`) loads its jobs from a JSON REST service on the same host, and that service answers without login or key. The API that Oracle supports for customers is a different one, the Fusion HCM API for the employer's own systems, and it needs credentials. Oracle's REST reference lists the career-site service as internal, so nobody promises that its field names stay the same.

`oracle_jobs.py` lists all open jobs of one employer, filters them, and fetches the full text. Standard library only, Python 3.9 or newer.

```bash
python oracle_jobs.py facts https://efds.fa.em5.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1
```

```
https://efds.fa.em5.oraclecloud.com CX_1: 778 open jobs
  postingDates    Less than 30 days 420 · Greater than 30 days 358 · Less than 7 days 89
  workplaceTypes  Hybrid 496 · On-site 262 · Remote 20
  categories      PD Operations and Quality 275 · Manufacturing 154 · Enterprise Technology 73 · Marketing & Sales 47 · Supply Chain 29 · Finance 28
  locations       United States 611 · MI, United States 359 · Dearborn, MI, United States 251 · CA, United States 116 · Long Beach, CA, United States 66 · Palo Alto, CA, United States 62
```

That is Ford, in one request on 24 December 2026.

## Start from the careers page you know

You do not need to know the Oracle address. Give the script the employer's own page and it finds the host and the site number in it:

```bash
python oracle_jobs.py sites https://careers.oracle.com/jobs
python oracle_jobs.py jobs  https://careers.oracle.com/jobs --keyword python --days 3 --csv jobs.csv      # 23 jobs
python oracle_jobs.py jobs  https://efds.fa.em5.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1 --location Germany --limit 20 --details --json ford-de.json
```

If the page names no `oraclecloud.com` host, the employer uses something else (Workday, Greenhouse, Taleo) and the script says so.

Seven career sites to try, with their open jobs on 24 December 2026 (JPMorgan Chase's host was down for part of that day; the script then says so):

| Employer | Host | Site | Open jobs | New in 7 days |
|---|---|---|---|---|
| Kotak Mahindra Bank | hcbt.fa.em2.oraclecloud.com | CX | 13,857 | 981 |
| Marriott International | ejwl.fa.us2.oraclecloud.com | CX | 11,640 | 1,989 |
| JPMorgan Chase | jpmc.fa.oraclecloud.com | CX_1001 | 6,310 | 828 |
| Oracle | eeho.fa.us2.oraclecloud.com | CX_45001 | 3,340 | 270 |
| Macy's | ebwh.fa.us2.oraclecloud.com | CX_1001 | 2,550 | 480 |
| Ford | efds.fa.em5.oraclecloud.com | CX_1 | 778 | 89 |
| DTCC | ebxr.fa.us2.oraclecloud.com | CX_1 | 371 | 20 |

## The three requests

```bash
H=https://efds.fa.em5.oraclecloud.com/hcmRestApi/resources/latest

# 1. the career sites of this employer
curl -s "$H/recruitingCESites?onlyData=true"

# 2. a page of jobs, newest first
curl -s "$H/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber=CX_1,limit=5,offset=0,sortBy=POSTING_DATES_DESC"

# 3. one job in full: put an Id from request 2 between the %22
curl -s "$H/recruitingCEJobRequisitionDetails?onlyData=true&expand=all&finder=ById;Id=%22JOB_ID%22,siteNumber=CX_1"
```

The `finder` value is one string: a name, a semicolon, then `key=value` pairs with commas between them. Text values stand in double quotes. Further keys are `keyword`, `location`, `selectedPostingDatesFacet` and `selectedWorkplaceTypesFacet`.

## Why a wrong result looks like a right one

- **A site number that does not exist is answered with other jobs.** Macy's has 2,550 jobs on `CX_1001`. Ask for `CX_999` and you get HTTP 200 and 3,524 jobs. `oracle_jobs.py` reads the site list first and stops when the number is not on it.
- **Sites that are switched off stay in the list.** Of the nine sites on DTCC's host one has the status `ORA_ACTIVE`. The others are backups.
- **Without `expand` there is a count but no jobs.** Ford's site then answers `TotalJobsCount: 778` and leaves out `requisitionList`.
- **There is no "last 3 days".** Oracle knows 7 and 30 days. The 30-day number includes the 7-day one. For `--days 3` the script takes the 7-day list and cuts it by `PostedDate`.
- **"On-site 6,310" does not mean that nobody works from home.** Six of the seven employers above show all or nearly all jobs as on-site, because they do not fill the field. Only Ford's numbers look maintained (496 hybrid, 262 on-site, 20 remote).
- **A closed job gives HTTP 200 and an empty list.** `--details` marks it `closed`.

## Where the salary is

There is no salary field. Employers who publish pay put it in custom fields, each under a name of its own. `--details` returns them as `flexFields`. From the sample of 24 December 2026:

| Employer | Custom field | Value |
|---|---|---|
| JPMorgan Chase | `Base Pay/Salary` | San Francisco,CA $156,750.00-$215,000.00 |
| DTCC | `Salary Range` | Associate Director-95,000-180,000-USD |
| Macy's | `Salary Range Minimum`, `Salary Range Maximum`, `Pay Basis` | 18.50, 31.58, Hourly Rate* |
| Oracle | none; the range is a sentence in `qualifications` | US: Hiring Range in USD from: $102,300 to $209,500 per annum |

## Fields

List: `id`, `title`, `postedDate`, `primaryLocation`, `country`, `locations`, `workplaceType`, `jobFunction`, `jobFamily`, `url`, `shortDescription`.

With `--details`, one more request per job: `category`, `requisitionType`, `schedule`, `studyLevel`, `postedAt`, `closesAt`, `description`, `responsibilities`, `qualifications`, `flexFields`, `closed`. Which of them are filled depends on the employer. Some sites also publish the hiring manager's name. The script leaves it out.

[`sample/`](sample): the six newest jobs of each of the seven employers, 42 rows, CSV and JSON, long texts left out.

## One employer or two hundred

For one employer, or ten, use the script. It pauses one second between requests. Oracle's 3,338 jobs took three minutes as a list; with details, one request per job, plan a few hours for a site of that size.

For long lists of employers and a daily "what is new", I keep a hosted version running: [Oracle Jobs Scraper on Apify](https://apify.com/data_daemon/oracle-hcm-jobs-scraper). It costs **$0.005 per job with all details, plus $0.001 per run** (Free and Starter plans, 24 December 2026; Scale 15% and Business 30% lower), remembers the jobs it has sent and reads several sites in one run. The following command limits the order to $2.

```bash
python hosted.py new sites.txt --name my-watchlist --max-cost 2 --out first-jobs.json
```

The `read` command defaults to 50 jobs per site. The `new` command defaults to all unseen jobs within your budget. Both honor `--per-site` when supplied. For the next delivery, keep the same `--name` and sites and change `--out`. Keep any partial file because the feed may already remember those jobs.

Keep `apify_export.py` next to `hosted.py`. Set `APIFY_TOKEN` in the environment. Each paid order needs an explicit `--max-cost` in USD. Use a fresh `--out` file for **each new order**. Keep its `.receipt.json` private. It contains your inputs and the run and dataset IDs once confirmed.

If the connection breaks, repeat the exact command from the same folder with its receipt intact. It can finish downloading the same run. If the start was unconfirmed, check Apify Console before ordering again. To recover a known dataset, use `python hosted.py reread DATASET_ID --out recovered.json`. This starts no Actor.

Existing files are preserved. A failed run, a charge limit or an unverified count gives a nonzero exit. If rows were recovered, look for `.partial.json` and check the run message before using them.

Agents can call it over MCP at `https://mcp.apify.com/?tools=data_daemon/oracle-hcm-jobs-scraper`. Send an Apify token as bearer token.

Background with more examples: [Oracle Recruiting Cloud jobs API, the endpoints behind every Oracle HCM career site](https://dev.to/daemondata/oracle-recruiting-cloud-jobs-api-the-public-json-endpoints-behind-every-oracle-hcm-career-site-5eal). For Workday, Greenhouse, Lever, Ashby and SmartRecruiters there is [career-site-jobs-scraper](https://github.com/datadmon/career-site-jobs-scraper).

MIT licence. Not connected with Oracle or the employers named here. Found a site that behaves differently? Open an issue with its host.
