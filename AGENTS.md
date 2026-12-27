# Instructions for agents

The task is usually "list the jobs of company X". Steps:

1. Find the careers page of X. Run `python oracle_jobs.py sites URL`. If it ends with "does not name an oraclecloud.com host", X does not use Oracle Recruiting Cloud; stop here.
2. `python oracle_jobs.py facts URL` gives counts in one request. Often that is the whole answer.
3. `python oracle_jobs.py jobs URL --keyword K --location L --days N --json out.json`. Read the file, do not print thousands of rows.
4. Add `--details` only with a `--limit`. It is one request per job, one second apart.

Do not guess site numbers: Oracle answers a wrong one with other jobs and HTTP 200. Do not read `workplaceType` as the truth about remote work.

`hosted.py read` and `new` cost money ($0.005 a job). Ask first and pass `--max-cost`. `reread` is free.

Keep `hosted.py` and `apify_export.py` together. Use a different `--out` for each new paid order. Keep the receipt private. If a download breaks, retry the same command with the same receipt. For an uncertain start, check Console first. Recover with `python hosted.py reread DATASET_ID --out recovered.json`. Never treat a nonzero exit or `.partial.json` as a complete delivery.
