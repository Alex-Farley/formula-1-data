/**
 * The last thirty refreshes that moved data, newest first (SD-23, #412).
 *
 * WRITTEN BY A TOOL. refresh.yml runs tools/refresh_log.py once a refreshed
 * database has passed every check, and it puts one line on top and drops the
 * oldest past the window. Nobody edits the list: the workflow refuses to land
 * this file if anything but the top line, and the oldest one leaving a full
 * window, has changed, and a second refresh on one day may only add to the
 * first's. So a line stays as it was written once its day is over. A
 * change to the text around it is a pull request like any other. A refresh
 * landed by hand runs the same tool.
 *
 * Each line is what that refresh moved, read from the two databases either
 * side of it: `results`, the races whose result arrived, and `moved`, by
 * table, the rows added, changed or removed for races that had one already.
 * The words a reader is given for them are lib/changes.js's.
 *
 * Tagged releases are not here. They are kept for good, in lib/changes.js.
 */
export const REFRESHES = [
  {"built": "2026-12-07", "version": "2.27", "f1db": "v2026.23.0", "results": ["2026 Abu Dhabi Grand Prix"], "moved": {"race_entries": 55}},
  {"built": "2026-11-30", "version": "2.27", "f1db": "v2026.22.0", "results": ["2026 Qatar Grand Prix"], "moved": {"race_entries": 1}},
  {"built": "2026-11-22", "version": "2.26", "f1db": "v2026.21.0", "results": ["2026 Las Vegas Grand Prix"], "moved": {"race_entries": 1, "qualifying": 1, "pit_stops": 21}},
  {"built": "2026-11-09", "version": "2.26", "f1db": "v2026.20.0", "results": ["2026 Sao Paulo Grand Prix"], "moved": {}},
  {"built": "2026-11-02", "version": "2.26", "f1db": "v2026.19.0", "results": ["2026 Mexico City Grand Prix"], "moved": {}},
  {"built": "2026-10-26", "version": "2.26", "f1db": "v2026.18.0", "results": ["2026 United States Grand Prix"], "moved": {}},
  {"built": "2026-10-14", "version": "2.25", "f1db": "v2026.17.0", "results": ["2026 Singapore Grand Prix"], "moved": {}},
  {"built": "2026-10-09", "version": "2.25", "f1db": "v2026.16.1", "results": [], "moved": {"qualifying": 1, "pit_stops": 72, "standings": 23}},
  {"built": "2026-10-05", "version": "2.25", "f1db": "v2026.16.0", "results": ["2026 Bahrain Grand Prix"], "moved": {}},
  {"built": "2026-09-28", "version": "2.24", "f1db": "v2026.15.1", "results": ["2026 Azerbaijan Grand Prix"], "moved": {"race_entries": 1}},
  {"built": "2026-09-14", "version": "2.23", "f1db": "v2026.14.0", "results": ["2026 Madrid Grand Prix"], "moved": {}},
]
