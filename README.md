# SUSE Observability with AI

Ask questions about your Kubernetes clusters in plain English, using a model that runs on your
own hardware. This guide shows how to:

1. Enable the MCP server in SUSE Observability
2. Serve a Nemotron model with vLLM on an NVIDIA DGX Spark
3. Configure Kit, the successor to MCPHost, on a Mac to use both

MCP (Model Context Protocol) is a standard way to give a model tools it can call. Here, the tools
query SUSE Observability.

> [!NOTE]
> **Used to MCPHost?** This guide uses [Kit](https://github.com/mark3labs/kit) instead, from the same
> author. See [Why Kit instead of MCPHost](#why-kit-instead-of-mcphost).

> [!NOTE]
> This is a personal lab project, not an official SUSE repository.

## How it fits together

```mermaid
flowchart TD
    mac["<b>Mac</b><br/>Kit"]
    spark["<b>DGX Spark</b><br/>vLLM + Nemotron<br/>:8000/v1"]
    o11y["<b>SUSE Observability</b><br/>MCP server<br/>/mcp"]
    k8s["Monitored clusters"]

    mac <-->|"prompts and tool results out,<br/>tool requests and answers back"| spark
    mac <-->|"tool calls out, data back<br/>(API token)"| o11y
    k8s -->|"metrics, events, topology"| o11y
```

Kit sits in the middle. The model never contacts SUSE Observability: it asks for a tool, and
Kit makes the call and passes the result back. The API token stays on the Mac, but the data
the tools return does go to the Spark.

One question goes like this:

```mermaid
sequenceDiagram
    actor You
    participant Kit as Kit (Mac)
    participant Spark as Nemotron (DGX Spark)
    participant MCP as MCP server (SUSE Observability)

    You->>Kit: Which namespaces are critical?
    Kit->>Spark: Question and list of tools
    Spark-->>Kit: Please run monitor_violations
    Kit->>MCP: Run monitor_violations (with API token)
    MCP-->>Kit: Monitoring data
    Kit->>Spark: Here is the result
    Spark-->>Kit: Answer
    Kit-->>You: Answer
```

The model can ask for several tools before it answers, so the middle steps often repeat.

## What you need

- A Kubernetes cluster for SUSE Observability, and a license for it
- An NVIDIA DGX Spark with Docker, and a [Hugging Face](https://huggingface.co) token
- A Mac that can reach both

Replace `observability.example.com` and `spark.example.com` below with your own hostnames.

## 1. Enable the MCP server

The homelab repo has a script that installs SUSE Observability with the MCP server turned on:
[`21_install_observability.sh`](https://github.com/cloudxabide/homelab.kubernerdes.com/blob/main/Scripts/21_install_observability.sh).
Set `O11Y_AI=mcp` to get the MCP server without the built-in AI Assistant, which needs its own LLM
provider. The script's header lists what else it needs, such as a license key.

> [!NOTE]
> The script is written for that homelab. Before running it again on an existing install, set
> `O11Y_ADMIN_PASSWORD`, or it generates a new admin password. If you installed SUSE Observability
> another way, follow the SUSE documentation below instead.

The server is then available at `https://observability.example.com/mcp`.

**Get a token.** Copy your API token from the CLI page in the SUSE Observability UI. MCP tools can
do whatever that token allows, so use an account with as little access as possible.

SUSE documentation:
[MCP server](https://documentation.suse.com/cloudnative/suse-observability/latest/en/use/ai-assistant/mcp-server.html),
[AI settings](https://documentation.suse.com/cloudnative/suse-observability/latest/en/advanced/ai-assistant.html)

## 2. Start vLLM on the DGX Spark

[`vllmctl`](https://github.com/cloudxabide/ExMachina/blob/main/bin/vllmctl), from the ExMachina
repo, runs vLLM in Docker with settings for each model. On the Spark:

```bash
git clone https://github.com/cloudxabide/ExMachina.git
cd ExMachina
export HF_TOKEN=<your-hugging-face-token>
bin/vllmctl start      # choose nemotron-lightning-30b
bin/vllmctl status
```

You can answer **N** to the LiteLLM proxy question: Kit talks to vLLM directly.

Choose `nemotron-lightning-30b` because `vllmctl` turns on tool calling for it, which MCP needs.
It does not do so for the other two large Nemotron models, `nemotron-super-120b` and
`nemotron-nano-30b`.

From the Mac, check that the model is up. It should list `nemotron-3.5-lightning`:

```bash
curl http://spark.example.com:8000/v1/models
```

> [!WARNING]
> `vllmctl` serves on all network interfaces with no password. Keep port 8000 on a trusted network.

## 3. Configure Kit on the Mac

Install version 0.101.3. Newer versions cannot currently connect (see the note below).

```bash
curl -fsSL https://raw.githubusercontent.com/mark3labs/kit/master/install.sh | bash -s -- --version v0.101.3
kit --version
```

> [!IMPORTANT]
> **Why an older version?** Newer Kit releases expect the 2026-07-28 version of MCP, and fail to fall
> back to the older versions this SUSE Observability server supports. We saw this with 0.113.0, 0.128.0,
> 0.131.1 and 0.151.0. It looks like the same fault as
> [mcp-go issue 1280](https://github.com/mark3labs/mcp-go/issues/1280). Once that is fixed, or SUSE
> Observability supports the newer version, try the latest Kit again.

Put this in `~/.kit.yml`:

```yaml
mcpServers:
  suse-observability:
    type: "remote"
    url: "https://observability.example.com/mcp"
    headers: ["X-API-Token: ${env://SUSE_OBSERVABILITY_TOKEN}"]
    noOAuth: true    # sign in with the token above, not a browser login
    # Block the tools that change things
    excludedTools: ["dashboard_create", "monitor_check_state_mute", "monitor_check_state_unmute"]

# "custom" means any OpenAI-compatible API, such as vLLM
model: "custom/nemotron-3.5-lightning"
provider-url: "http://spark.example.com:8000/v1"
provider-api-key: "none"    # placeholder: vLLM has no key here

# Kit is also a coding agent. Turn that side off (see the warning below).
no-core-tools: true
no-extensions: true
no-skills: true
no-agents: true
codemode:
  enabled: false    # only used by newer versions
```

> [!WARNING]
> Keep `no-core-tools: true`. Without it, Kit lets the model run shell commands and edit files on your
> Mac **without asking first**. This setup only needs the SUSE Observability tools.

An upgrade of SUSE Observability can add new tools that change things. Check the tool list
afterwards and extend `excludedTools` if needed.

## 4. Try it

```bash
read -rs SUSE_OBSERVABILITY_TOKEN && export SUSE_OBSERVABILITY_TOKEN    # paste the token, press Enter
kit --no-session "Use the monitors_overview tool once, then reply OK if it returned data."
```

You should see the model load, output from `monitors_overview`, and an answer. Then run `kit` on its
own to start a conversation. [Example questions](docs/example-questions.md) shows what works well and what
does not.

Kit saves conversations, including the data in them, on your Mac. Add `--no-session` to avoid that.

**Check answers that matter.** In testing, the model reported healthy nodes as critical. Compare against the tool output or the SUSE Observability UI.

## Why Kit instead of MCPHost

[MCPHost](https://github.com/mark3labs/mcphost) does this job and may be what you already use. We moved
because it is no longer maintained: its author has archived it and recommends Kit, and Homebrew plans
to disable `mcphost` on 2027-01-17. An existing install should keep working, but it gets no more fixes.

The model and MCP server are unchanged. To move a `~/.mcphost.yml` to `~/.kit.yml`:

| MCPHost | Kit |
|---|---|
| `mcpServers` | Same format, plus `noOAuth: true` for this server |
| `model: "openai:<name>"` | `model: "custom/<name>"` |
| `provider-url`, `provider-api-key` | Same |
| No built-in tools unless you add them | Shell and file tools on by default: set `no-core-tools: true` |
| `mcphost -p "question"` | `kit "question"` |

## Troubleshooting

| What you see | Likely cause |
|---|---|
| 401 error | The token is wrong or has expired |
| `SUSE_OBSERVABILITY_TOKEN not set` | Export the token in this terminal (step 4) |
| Tools load, but calls hang | The token is in the wrong header. User API tokens go in `X-API-Token` |
| `no modern version this client supports` or `unsupported protocol version` | Kit is too new for the server. Install 0.101.3 (step 3) |
| `OAuth authorization failed` | `noOAuth: true` is missing from `~/.kit.yml` |
| Kit can't reach the model | vLLM is still loading or stopped. Run `bin/vllmctl status` and `bin/vllmctl logs` on the Spark |
| The model answers but never calls a tool | Tool calling is off for that model. Use `nemotron-lightning-30b` |

To test each part by hand, see [Troubleshooting the MCP connection](docs/troubleshooting-mcp.md).

## Going further

- [Example questions](docs/example-questions.md): questions to try, with checked answers
- [Observability brief](docs/observability-brief.md): a script in this repo that uses the same MCP
  server to write a one-page local dashboard of what is failing
- [homelab.kubernerdes.com](https://github.com/cloudxabide/homelab.kubernerdes.com): the
  environment this was built in
- [ExMachina](https://github.com/cloudxabide/ExMachina): the DGX Spark setup
