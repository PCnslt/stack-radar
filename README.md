# Stack Radar

New stable releases of the tools I build with: Java and Spring, test automation, AI, AWS, web, market data, and robotics.

A GitHub Actions job checks the official registries (Maven Central, PyPI, npm and GitHub Releases) four times a day. **The updates in this repository are automated.** Each one records a real release, with one commit per updated project, and a check that finds nothing new commits nothing.

<!-- radar:start -->
<!-- radar:end -->

## How it works

| Path | What it holds |
| --- | --- |
| [`watchlist.json`](watchlist.json) | The projects to watch, by topic |
| [`data/`](data) | The 10 highest stable versions of each project, with dates and links |
| [`digests/`](digests) | A summary of each finished week, grouped by size of update |
| [`radar/`](radar) | The Python code, standard library only |

Pre-releases, yanked packages and deprecated versions are skipped. Only a new highest version triggers an update, so a patch to an older release line does not.

## Run it yourself

```sh
python -m unittest          # tests
python -m radar             # update the files
python -m radar --commit    # update, with one commit per updated project
```

To watch another project, add a line to `watchlist.json`. The next check picks it up.
