# QA Job Finder

A phone-friendly page listing software QA, testing, test automation and smart-metering validation jobs from
LinkedIn's public job listings in Egypt, the Gulf and remote (EMEA). A second side links to LinkedIn post
searches for openings announced only in posts, and to LinkedIn's own Remote job filter.

- `index.html`: the page.
- `update_jobs.py`: fetches the jobs (countries, search queries, role types and skills are at the top of the file).
- `job_finder.py`: reads LinkedIn's public job listings.
- `.github/workflows/update.yml`: runs the update every morning and publishes the page with GitHub Pages.

To update right away: **Actions** tab → **Update jobs** → **Run workflow**.
