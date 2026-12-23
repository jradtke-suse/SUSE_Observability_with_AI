# Observability brief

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

Options: `--no-llm` skips the summary; `--config` and `--output` change the paths.
Tests run offline: `python3 -m unittest`

## Token

The script uses `SUSE_OBSERVABILITY_TOKEN` if set, otherwise the `X-API-Token` header in
`~/.mcphost.yml`. Keep the token out of this folder. A wrong token gives a 401 error. With no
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

## MCPHost

To ask questions interactively instead, add the same server to `~/.mcphost.yml`:

    mcpServers:
      suse-observability:
        type: "remote"
        url: "https://observability.example.com/mcp"
        headers: ["X-API-Token: ${env://SUSE_OBSERVABILITY_TOKEN}"]
        excludedTools: ["dashboard_create", "monitor_check_state_mute", "monitor_check_state_unmute"]
