# Resource maintenance

[Open the Actions runs](https://github.com/dmitryvinn/awesome-engineering-leadership/actions/workflows/check-links.yml) and choose **Run workflow** for a manual check.

- On Mondays at 08:23 UTC and after README edits on main, compare the public catalog with engleader.dev, check the homepage, all learning paths and cited answers, and look for recent material.
- On the first of the month at 07:47 UTC, also check every link in the live catalog, this list and the listed skills.
- Each run rotates the editorial focus among the learning paths. The summary and the resource-review artifact show which links to examine. An unreachable publisher or a restricted response is inconclusive. The review never removes a source.

## Reviewing updates

[Compare the proposed changes](https://github.com/dmitryvinn/awesome-engineering-leadership/compare/main...automation/reading-links) when the workflow has created a branch. The workflow refreshes counts and proposes URLs from the live library when the title and author match. New public catalog items are eligible after the publisher responds successfully. A separate directory of path sources is built from public Markdown documents. The workflow uses only public URLs and display fields. It preserves independent contributions and leaves editorial changes to reviewers. Check the publisher and edition. The job only writes that proposal branch and leaves any outstanding work alone. Open a pull request to accept changes and delete the proposal branch after merging. If you prefer to edit locally, review the latest artifact and run `git apply --check suggested-links.patch` from the root of the matching checkout first.

`report.json` includes the URLs, observed statuses and where each source appears. Feed candidates from LeadDev, Will Larson, Martin Fowler's site and The Engineering Manager cover the previous 90 days. They are suggestions for a reader to assess. Site deployment is independent. These checks use public URLs and GitHub's built-in token. No cross-repository personal access token or Cloudflare key is needed.

The published library itself has separate content checks on engleader.dev. On public GitHub repositories scheduled runs can be paused after 60 days of inactivity. Editing the catalog or re-enabling the workflow in Actions restores scheduling.

## Running locally

Use Python 3.11 or later from the root of this repository. The tests run offline.

```sh
python3 -B -m unittest discover -s maintenance
python3 -B maintenance/review.py --scope weekly
python3 -B maintenance/review.py --scope full
```
