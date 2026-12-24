# Troubleshooting the MCP connection

When Kit misbehaves, the cause could be the network, MCP, your token, the Spark or the model. These steps
test one part at a time with `curl`, so each result rules something out. None of them change anything.

| Step | Rules out |
|---|---|
| 1. Reach the server | DNS, network, TLS |
| 2. Handshake and tool list | MCP not enabled |
| 3. Tools with and without data | Tells an MCP fault from a login fault |
| 4. Your real token | A bad token or header |
| 5. The Spark on its own | Model down, or tool calling off |
| 6. Check the answer | The model misreading good data |

Use one terminal window throughout, because later steps use variables from earlier ones. Replace the
`example.com` hostnames with your own.

## 1. Reach the server

```bash
dig +short observability.example.com
curl -sS -o /dev/null -w '%{http_code}\n' https://observability.example.com
curl -sS -i https://observability.example.com/mcp
```

Expect an IP address, then `200`, then a `400` that says `GET requires an Mcp-Session-Id header`.

That `400` is good news: only an MCP server would ask for a session ID. A `404` or an ordinary web page
suggests that MCP is not enabled.

## 2. Handshake and tool list

No token yet. Set some shortcuts, then introduce yourself:

```bash
U=https://observability.example.com/mcp
J='Content-Type: application/json'
A='Accept: application/json, text/event-stream'
curl -sS -i $U -H "$J" -H "$A" -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"my-test","version":"1"}}}' | cut -c1-300
```

Expect `200` and an `mcp-session-id` line. Save that ID, then finish the handshake (expect `202`):

```bash
SID=<your-session-id>
curl -sS -o /dev/null -w '%{http_code}\n' $U -H "$J" -H "$A" -H "Mcp-Session-Id: $SID" -d '{"jsonrpc":"2.0","method":"notifications/initialized"}'
```

List the tools. We saw 39:

```bash
curl -sS $U -H "$J" -H "$A" -H "Mcp-Session-Id: $SID" -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | sed -n 's/^data: //p' | python3 -c 'import json,sys; t=json.load(sys.stdin)["result"]["tools"]; print(len(t),"tools"); print(*[x["name"] for x in t],sep="\n")'
```

**This worked without a token.** A client that says it is connected, with all its tools loaded, has not
proved that your login works.

## 3. Tools with and without data

Compare a tool that needs no data with one that does. First, `validate_stql`, which only checks a query:

```bash
curl -sS -m 10 $U -H "$J" -H "$A" -H "Mcp-Session-Id: $SID" -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"validate_stql","arguments":{"query":"type = \"pod\""}}}'
```

Then `monitors_overview`, which needs real data, with no token and with a made-up one:

```bash
curl -sS -m 10 $U -H "$J" -H "$A" -H "Mcp-Session-Id: $SID" -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"monitors_overview","arguments":{}}}'
curl -sS -m 10 $U -H "$J" -H "$A" -H "Mcp-Session-Id: $SID" -H "X-API-Token: wrong" -d '{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"monitors_overview","arguments":{}}}'
```

| Call | Result | Meaning |
|---|---|---|
| `validate_stql`, no token | `valid: true` | MCP can run tools |
| `monitors_overview`, no token | Hangs, then times out | The login never arrived |
| `monitors_overview`, wrong token | Quick `401` | The login arrived and was refused |

The hang is misleading: it looks like a slow server, but the token is missing or in a header the server
does not recognize. **If it hangs, check the header. If you get a 401, check the token.**

The `401` arrives inside a normal reply marked `"isError":true`, so a script that only looks for HTTP
errors can miss it.

## 4. Your real token

Paste your token after the first command. Nothing shows as you paste, and it stays out of your shell
history:

```bash
read -rs SUSE_OBSERVABILITY_TOKEN && export SUSE_OBSERVABILITY_TOKEN
echo "${#SUSE_OBSERVABILITY_TOKEN} characters"
curl -sS -m 10 $U -H "$J" -H "$A" -H "Mcp-Session-Id: $SID" -H "X-API-Token: $SUSE_OBSERVABILITY_TOKEN" -d '{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"monitors_overview","arguments":{}}}' | cut -c1-600
```

Expect a `monitorCount` and the start of a table. If it hangs, the variable is probably empty: `curl` drops
a header that has no value.

## 5. The Spark on its own

These commands only talk to the Spark. Check that the model is up:

```bash
S=http://spark.example.com:8000/v1
curl -sS -m 10 $S/models | python3 -c 'import json,sys; [print(m["id"], m["max_model_len"]) for m in json.load(sys.stdin)["data"]]'
```

Expect `nemotron-3.5-lightning 65536`. The name must match the one in `~/.kit.yml`. Then check that it can
ask for a tool:

```bash
curl -sS -m 60 $S/chat/completions -H 'Content-Type: application/json' -d '{"model":"nemotron-3.5-lightning","messages":[{"role":"user","content":"Which monitors are critical?"}],"tools":[{"type":"function","function":{"name":"monitors_overview","description":"List all monitors and their health","parameters":{"type":"object","properties":{}}}}]}' | python3 -c 'import json,sys; c=json.load(sys.stdin)["choices"][0]; print("finish_reason:",c["finish_reason"]); print("tool_calls:",json.dumps(c["message"].get("tool_calls"),indent=1))'
```

Expect `finish_reason: tool_calls` and a request for `monitors_overview`. If you get `stop` instead, the
model answered without the tool, or tool calling is off in vLLM.

**The model did not run anything.** It only asked for the tool. In step 4 you made that call yourself.
Asking the model, making the call and handing back the result is Kit's job.

## 6. Check the answer

Now use Kit, which joins the two halves:

```bash
kit --no-session "List the monitors that are firing. Are any of them about nodes?"
```

Compare its answer with the raw data:

```bash
curl -sS -m 10 $U -H "$J" -H "$A" -H "Mcp-Session-Id: $SID" -H "X-API-Token: $SUSE_OBSERVABILITY_TOKEN" -d '{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"monitors_overview","arguments":{}}}' | sed -n 's/^data: //p' | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["content"][0]["text"])' | grep -E 'clearCount|:node-|unschedulable'
```

The first number in each row is `clearCount`, the number of **healthy** checks. In our testing, the model
read it as critical and reported healthy nodes as failing. See [example questions](example-questions.md)
for wording that works better.

If you get a session error, repeat step 2 for a new session ID.
