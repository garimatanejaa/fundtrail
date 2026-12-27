# FundTrail downloadable release: design

## Why

Today the app is only the window. Using it needs a Git clone, uv, Docker, the Swift toolchain and
two Terminals. Someone reviewing the project should be able to download it, open it and use it.

## Goal

On an Apple Silicon Mac with macOS 14 or newer and nothing else installed: download FundTrail, drag
it to Applications, open it, wait through a one-time setup, then use all four sections.

## Not in this release

Intel Macs, Windows, Linux, notarization, automatic updates, shipping circular text inside the
download.

## Approaches

| Approach | Trade-off |
| --- | --- |
| Install script, Docker still required | Small change, but Docker is a large thing to ask of a visitor |
| **Self-contained app (chosen)** | Most work; nothing to install first |
| Zipped app on Releases, backend run by hand | Almost no work, but not really a download |

## Design

### Storage: SQLite instead of Postgres

One SQLite file holds circulars, clauses, embeddings and the price cache. Search compares the
question with every clause in memory, which is enough for about 19,000 clauses. Postgres, pgvector
and Docker are removed everywhere, including for development, so there is one code path.

The results must not change: both evaluation sets must give the same hit@10 and MRR as in the
README.

### Where files live

Everything the app writes goes in `~/Library/Application Support/FundTrail/`: the database, the
downloaded dataset, the model, the Python environment and the logs. `data/relations.yaml` ships
inside the package. Deleting that folder and the app removes FundTrail completely.

### Backend

The app carries the `uv` program and the FundTrail package with its locked dependency list. On first
launch uv downloads Python and the libraries. A frozen single binary was the other option; bundling
the machine learning libraries that way is fragile and makes every download very large.

The app starts the backend, waits until it answers and stops it on quit. The backend takes a free
port and tells the app which one over its own output, so a statement and its password cannot go to
another program that happens to hold a fixed port. The app also gives it a random token for each
run, and requests without the token are refused.

### First launch

A setup screen shows each step and its progress: Python and libraries (over 1 GB installed), the
search model (about 500 MB), the circulars (17 MB), then indexing the clauses, which takes several
minutes. A failed or interrupted step can be retried and finished steps are not repeated.

### Model key for Ask

A settings window takes a provider address, model name and key. The key is stored in the macOS
Keychain. Without it, everything except Ask works.

### Shipping

GitHub Releases carries `FundTrail.zip` and `install.sh`, built by one script in the repo. The app is
not notarized. The one-line installer removes the quarantine mark so the app opens; someone who
downloads with a browser has to allow it in System Settings. The README says both, plainly.

The command line stays and uses the same database. The web page moves to a development-only
dependency so the app does not download it.

## Done when

- With Docker stopped and an empty application support folder, the built app sets itself up and all
  four sections work.
- Evaluation numbers match the README.
- Quitting the app leaves no backend process running.
- All tests pass.

## Risks

- Indexing time on a slower Mac is unmeasured.
- The first launch needs a working internet connection and several GB of free disk space.
- Without notarization some people will not run it. Fixing that needs a paid Apple Developer account.
- Publishing a release is a separate step that needs its own approval.
