# How to: run the observability brief locally

An optional extra built on the setup in the [main guide](../README.md). Run the commands from the
top folder of this repo.

Writes a one-page local HTML brief of what is failing in SUSE Observability, using its MCP
server. It shows what needs attention, what changed since the last run, and known noise.

    script -> MCP server (read-only calls) -> tables -> output/brief.html
                                                |
                                                +-> model (optional) -> summary text only

The model never supplies the tables or counts. In testing, one swapped the healthy and
critical counts, so it is not given counts, and a summary with made-up numbers is dropped.

## Use

Needs Python 3.11+ and nothing else.

    cp config.example.toml config.toml    # then edit it
    python3 brief.py --open
    # Or... a specific location
    # python3 brief.py --open --output ~/observability-briefs       # save somewhere else

Options: `--no-llm` skips the summary; `--config` and `--output` change the paths.
Tests run offline: `python3 -m unittest`

Each run saves two copies in `output/`: `brief.html`, always the latest, and a dated one such as
`brief-2026-12-23_141530.html`. Dated copies stay out of git and are never deleted for you.
`state.json` holds only the last run, for the "Since last run" section.

## Token

Set `SUSE_OBSERVABILITY_TOKEN`, as in the main guide. If it is not set, the script looks for a token in
the `X-API-Token` header of an existing MCPHost config, `~/.mcphost.yml`. Keep the token out of this folder. A wrong token gives a 401 error. With no
token, the server still connects, but data calls hang until they time out.

## Known noise

Rules in `config.toml` move alerts you have already looked into to their own section. They
are never hidden. A rule also catches future real alerts that match it, so keep the patterns
narrow and revisit them now and then.

## Before pushing to git

`config.toml` (hostnames) is git-ignored. `output/` is committed on purpose: it holds lab
cluster, namespace and component names, and which checks are failing. Ignore it if you point
this at anything that is not a lab. If the
fix for a problem is unclear, use the SUSE Observability UI: this page is only a snapshot.

## Asking questions instead

To ask questions interactively instead, see [Configure Kit](../README.md#3-configure-kit-on-the-mac).
