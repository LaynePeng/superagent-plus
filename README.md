# superagent-plus

**Superagent Plus** is a bundle for [DeepSeek Harness](https://www.deepseek.com/en/harness/) (DSH) that lets a team hand work to coding agents and follow each piece of work from the request to the result. Work can arrive from GitHub, Feishu, or a **local Chat box** that needs no external service. A Policy decides who may ask for work, the main Session routes each request, and every Ticket runs in its own worker Session and directory, where long commands move to the background so the worker keeps thinking and running sub-agents in parallel.

It grows out of the `dsh-superagent` research prototype and keeps its model and documents. It is still research code: review it before relying on it.

## Quick start

```sh
git clone https://github.com/LaynePeng/superagent-plus.git && cd superagent-plus
./install.sh                     # builds the bundle, creates the DSH profile and links the bundle into it
scripts/superagent-plus start    # runs DSH in a tmux session and prints the panel address
scripts/superagent-plus setup-test   # turns Chat on and lets the identity "tester" ask for work
scripts/superagent-plus chat send "Create notes.md in the ticket directory with a one-sentence introduction to this repository, then report ready. Do not open a pull request." --wait
```

You need DSH `0.4.0-rc.2` or a later `0.4.x` (the range is `engines.dsh` in `package.json`), Node.js 22.19+ or 24+, pnpm, tmux and Python 3. The DSH profile needs a model provider; configure one in DSH if you have not run it with a model before.

DSH 0.4 only admits scripts to the management API after they exchange the service's launch token. `scripts/superagent-plus` finds that token in the startup log of a service it started. If you run DSH another way, set `SUPERAGENT_PLUS_TOKEN` to the token of its `dsh web` address before calling the script.

What each step does:

- `install` builds this repository, creates the profile `superagent-plus` from DSH's web template (keeping an existing profile's configuration untouched) and links the bundle into it. `--profile`, `--port` and `--state-dir` choose other values; the defaults are port `3082` and `~/.dsh/state/superagent-plus`.
- `start` waits until the service answers. Open the address that `scripts/superagent-plus url` prints and choose **Superagent** in the sidebar.
- `setup-test` saves two settings through the management API: the Chat Source is switched on, and `tester` is added to the identities that may originate work on it.
- `chat send` submits a request. It returns as soon as the message is stored, with the Thread it belongs to; `--wait` then polls until the agent's first reply is sent.

Without a GitHub repository the worker has no pull request to open, so ask for a local result, such as a file in the Ticket's directory. The **Chat** tab of the panel shows the same Thread: your messages, the agent's replies and the Tickets they created.

## Chat from scripts and tests

Chat is a first-class Source. Its messages take the same path as a GitHub comment or a Feishu message: the Policy's allowed list, the gate, routing, the Ticket and its worker, and the reply. Nothing bypasses the Policy. Scripts call the local management API, which only answers on the loopback address:

| Request | Answer |
| --- | --- |
| `POST /orchestrator/api/chat/messages` with `{"conversation_id": "default", "text": "...", "sender": "tester"}` | `trigger_id`, `thread_key` and `result`; `ticket_id` when a live Ticket already follows the Thread |
| `GET /orchestrator/api/chat/threads/<thread key>` | The Thread's messages and the agent's replies in time order, with the decisions and the Tickets |

Send `x-orchestrator-request: 1` with every request. A `message_id` makes a submission idempotent; a `root_message_id` places a message on an existing Thread, where it goes to that Thread's Ticket without a new assessment. The full contract, including the other routes, is in [docs/006-deployment.md](docs/006-deployment.md).

## GitHub and Feishu

GitHub is optional. While its Source names neither a repository nor a CLI it stays off, and Chat and Feishu keep working; when it names an account that setup cannot use, only the GitHub Source pauses and the panel shows why. To take work from GitHub or Feishu, follow [SETUP.md](SETUP.md) or the Settings chapter of the deployment guide. GitHub can also push its events to the Source through a webhook instead of waiting for the next poll; the deployment guide's *GitHub webhook* section describes the settings and the reverse proxy or tunnel that GitHub needs to reach the receiver.

## What is implemented, and what is designed

| Area | State |
| --- | --- |
| Local Chat Source, its management routes and the Chat page | Implemented |
| Source-level readiness: an unconfigured or failing GitHub Source pauses GitHub alone | Implemented |
| A GitHub webhook receiver that delivers events as they happen, with polling kept as the fallback | Implemented |
| DSH 0.4 compatibility: bundle names, launch-token authentication for scripts, and the subagent interface used when work stops | Implemented and verified against DSH 0.4.0-rc.2 with a Chat task from submission to reply |
| Worker runtime as a replaceable adapter, with DSH native and DSH SDK peer modes | Designed, not built; see [docs/010-enterprise-worker-and-storage.md](docs/010-enterprise-worker-and-storage.md) |
| Configurable storage: SQLite by default, PostgreSQL behind the same ports | Designed, not built |
| Speed: background execution, routing economy, budgets and optional accelerations | The prototype's execution policy is kept and measured; the further items are designs |

The research behind these choices, with the alternatives that were set aside, is in [docs/009-enterprise-worker-research-log.md](docs/009-enterprise-worker-research-log.md).

## Documentation

Read the numbered documents in order; each builds on the ones before it.

- [000 Philosophy](docs/000-philosophy.md)
- [001 Domain model](docs/001-domain.md)
- [002 Authorization](docs/002-authorization.md)
- [003 Execution](docs/003-execution.md)
- [004 Prompts](docs/004-prompts.md)
- [005 Panel](docs/005-panel.md)
- [006 Deployment](docs/006-deployment.md): setup, configuration, the management API, upgrades and troubleshooting
- [007 Architecture](docs/007-architecture.md)
- [008 Cookbook](docs/008-cookbook.md): adding a Source
- [009 Research and decisions](docs/009-enterprise-worker-research-log.md)
- [010 Design: worker runtime, Chat and storage](docs/010-enterprise-worker-and-storage.md)

## Development

`pnpm check` runs the typecheck, the tests and the build. `scripts/superagent-plus status` reports the service's health, and `scripts/superagent-plus restart` restarts it after a change to the linked bundle.

## License

[MIT](LICENSE). The documents, prompts and most of the code come from the dsh-superagent prototype by the DeepSeek Harness Team.
