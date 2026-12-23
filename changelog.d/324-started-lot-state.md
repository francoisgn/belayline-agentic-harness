- **README progress: a started lot is never "to do"** (#324)
  `readme-progress.py` showed `⚪ to do` on a lot with closed sub-issues when nobody was on the remaining ones (10 of
  12 closed read as not started). Such a lot is now `🔵 in progress`, the rule milestones already followed; the
  `(n waiting)` count is kept, and in review, blocked and on hold still come first.
  **Action**: none; the next run of `readme-progress.py` may rewrite some rows, and `--check` reports them until then.
