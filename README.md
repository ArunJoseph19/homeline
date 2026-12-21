# Homeline

**Use Claude Code on your own computer from any Claude chat, on the web, desktop or phone.**

Homeline is a small, self-hosted [MCP](https://modelcontextprotocol.io) server. You run it
on a computer where Claude Code is installed, and add it to Claude as a custom connector.
Any chat can then see that computer's Claude Code sessions, continue them, start new ones,
and pass files back and forth.

It is a single Python file with no service of its own in the middle: each person runs their
own copy, on their own machine.

> Homeline is an independent open-source project. It is not made or endorsed by Anthropic.

## Why

A Claude chat is a good place to research, plan and review. Claude Code is where work
actually happens: it has your repositories, your tools, your data and your hardware. Normally
the two don't talk to each other, so ideas get copied from one to the other by hand.

Homeline joins them up. A typical loop looks like this:

1. In a chat, you work out what to build or which experiment to run.
2. The chat saves a brief on your computer and asks Claude Code to carry it out.
3. Claude Code writes the code, runs it and saves the results.
4. The chat fetches the results, including charts, and you decide what to do next.

It is also handy away from your desk: from your phone, you can check what a long-running
session has done, or give it the next task.

## How it works

```
 Claude chat                Tailscale Funnel               your computer
(claude.ai, app)  ──HTTPS──▶  public address   ──────▶  Homeline (127.0.0.1:8787)
                                                              │
                                                              ├─▶ claude -p          new and saved sessions
                                                              ├─▶ session messaging  sessions open in a terminal
                                                              └─▶ files              your shared folder
```

- **Connection.** Homeline listens only on `127.0.0.1`. [Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel)
  gives it a public HTTPS address. TLS ends on your computer, so Tailscale's relays can't
  read the traffic.
- **Sign-in.** Claude connects with OAuth 2.1 (dynamic client registration and PKCE). A new
  connection has to be approved by you, as described under [Security](#security).
- **New and saved sessions.** Homeline runs `claude -p` in the right folder, using
  `--session-id` for a new session or `--resume` for a saved one, and returns the reply.
- **Sessions open in a terminal.** Resuming one of these would fork it, so Homeline passes the
  message on through Claude Code's own cross-session messaging, then follows the session's
  transcript until it replies.
- **Reading sessions.** Titles and messages come from Claude Code's transcripts in
  `~/.claude/projects`. Which sessions are open right now comes from `claude agents --json`.
- **Long tasks.** A call waits up to 45 seconds. If the work takes longer, the chat gets a
  task ID with the latest progress, and checks back with `check_task`.

## Tools

These are the tools a chat sees once the connector is added.

| Tool | What it does |
|---|---|
| `list_sessions` | Lists sessions, newest first, with title, folder and whether each is open in a terminal |
| `read_session` | Reads a session's latest messages without sending anything |
| `ask_claude_code` | Sends a message to an existing session, or starts a new one in a folder |
| `check_task` | Returns the reply or latest progress of a long task |
| `stop_task` | Stops a running task |
| `send_file` | Saves a file from the chat on your computer, such as a brief, data or code |
| `get_file` | Fetches a file, such as results, logs or a chart. Images appear in the chat |

## Features

- **Every session in one place.** One chat can work with all of a computer's sessions, and
  pass work between them.
- **Several computers.** Add one connector per computer, or reach other machines over SSH
  from a single connector.
- **Runs in the background.** Starts at login (launchd on macOS, systemd on Linux, the
  Startup folder on Windows) and restarts itself if it stops.
- **Look-only mode.** New and saved sessions can be limited to reading and planning.
- **Secrets hidden.** Text that looks like a password, API key, token or private key is
  replaced with `[HIDDEN]` before it leaves your computer.
- **Phone alerts.** Optional, through [ntfy](https://ntfy.sh): when a session finishes or is
  waiting for you, and when a new Claude account connects.
- **Audit log.** Every message sent and file exchanged is recorded on your computer.

## Requirements

- macOS, Linux or Windows. Windows is the least tested.
- [Claude Code](https://code.claude.com/docs), recent, installed and signed in.
- [Tailscale](https://tailscale.com/download), signed in, with Funnel allowed on your tailnet.
- [uv](https://docs.astral.sh/uv/), which the installer adds if it's missing.
- A Claude plan that allows custom connectors. On Team and Enterprise plans, an Owner adds them.

The chat and Claude Code can be signed in to different Claude accounts.

## Installation

### One command (macOS and Linux)

```bash
curl -fsSL https://raw.githubusercontent.com/ArunJoseph19/homeline/main/install.sh | sh
```

The [installer](install.sh) checks for Tailscale and Claude Code, installs uv if needed,
downloads Homeline to `~/homeline` and asks two questions: which folder holds your code, and
whether Claude Code may make changes. It then sets Homeline up to run in the background and
opens Claude with the connector already filled in. Clicking **Add**, **Connect** and
**Approve** finishes the setup.

On Linux it asks for your password once (sudo), to let your user run Tailscale Funnel and to
keep Homeline running after you log out. It never asks for or stores any other password.
Running it again updates Homeline.

### By hand, or on Windows

```bash
git clone https://github.com/ArunJoseph19/homeline
cd homeline
uv run claude_bridge.py setup --root ~/code --mode plan
uv run claude_bridge.py install
uv run claude_bridge.py doctor
```

`setup` opens the Funnel address and prints a link that adds the connector in Claude.
`doctor` checks Claude Code, the folders and the public address.

### On an always-on machine

Homeline only answers while its computer is awake, so a desktop, server or GPU machine is a
good home for it. A headless machine has no browser for the approval page, but any device
signed in to the same Tailscale account can approve it. Both computers can be connected at
once, for example as "Laptop" and "GPU box".

## Example prompts

- "List my Claude Code sessions and tell me which ones are waiting for me."
- "What did my API refactor session finish yesterday?"
- "Start a new session in `voice-redteam` and explain how the repo is organised."
- "Write up the experiment we agreed as a brief, send it to my thesis repo, have Claude Code
  run it, then show me the chart."
- "Ask the session that's open on the auth bug whether its tests pass now."

## Configuration

### Permission modes

`--mode` sets what new and saved sessions may do without asking:

| Mode | Claude Code may |
|---|---|
| `plan` | Read and plan only. Saving files from the chat is turned off |
| `dontAsk` | Do only what your Claude Code settings already allow |
| `acceptEdits` | Also edit files |
| `auto` | Work on its own, with Claude Code's automatic safety checks. The default |

A session that is open in a terminal keeps its own mode. Homeline never uses "bypass
permissions".

### Folders

- `--root` sets where sessions may start and which sessions are listed. It can be given
  more than once.
- The **default folder** is where new sessions start, and the only folder used for sharing
  files. It starts as the first `--root` and can be changed with `default FOLDER`.
- Hidden files and folders, files that look like keys or passwords, and system folders such
  as `~/Library` are never shared. Existing files are only replaced when the chat asks to.
  Text files of any length come back in parts; images and other files can be up to 1.5 MB.

### Other machines over SSH

```bash
uv run claude_bridge.py setup --root ~/code --host spark=me@spark --host-root spark=~/code
```

The chat then picks a machine by name. SSH has to work with a key, and the other machine
needs bash, python3 and Claude Code. Nothing is installed there. Unlike a separate connector,
this only works while the first computer is awake.

### Phone alerts

```bash
uv run claude_bridge.py alerts on
```

This prints a private ntfy topic to subscribe to in the ntfy app. Alerts leave out session
names unless `--names` is added.

## Commands

| Command | What it does |
|---|---|
| `setup` | Creates the settings, opens the Funnel address and opens sign-in. Signs everyone out |
| `install` / `uninstall` | Starts or stops running in the background |
| `serve` | Runs in the current terminal instead |
| `doctor` | Checks Claude Code, folders and the public address |
| `pair` | Opens sign-in for one more connection, for 15 minutes |
| `link` | Prints the link that adds the connector in Claude |
| `connections` | Lists connected Claude accounts |
| `revoke` | Signs everyone out at once. `--old` keeps only the newest connection |
| `default FOLDER` | Changes the default folder |
| `alerts on` / `alerts off` | Turns phone alerts on or off |

All commands are run as `uv run claude_bridge.py COMMAND`.

## Security

Homeline gives a Claude account the ability to run Claude Code on your computer. It is
designed so that only you can grant that, and so that you can take it back at any time.

**What protects it**

- **Sign-in is closed by default.** It opens only after `setup` or `pair`, and closes after
  one connection or 15 minutes. While it is closed, nobody can start to sign in.
- **Only you can approve.** The approval page works only on the computer running Homeline,
  or on a device signed in to the same Tailscale account. Tailscale removes identity headers
  sent by visitors and adds its own, so they can't be faked. Other people on your tailnet
  are refused.
- **There is no password to leak.** Approval is a click, not a code.
- **Tokens.** Access tokens last an hour and renew automatically. A connection that goes
  unused for 60 days has to be approved again. Only
  claude.ai and claude.com can receive them. They are stored as hashes, in files only your
  user can read.
- **Cutting access.** `revoke` takes effect immediately, without a restart.
- **No loops.** Sessions started by Homeline run with your Claude connectors turned off, so
  they can't call Homeline themselves.

**What it doesn't protect against**

- **Your Claude account.** Anyone who can use a connected Claude account can use Homeline.
- **Claude Code's own reach.** Claude Code can read almost anything your user can. The
  folder and file limits apply to Homeline's own tools; they are a safety net, not a sandbox.
- **Hidden instructions.** A chat that also reads web pages or email could be steered by text
  hidden in them. Keeping approval turned on for `ask_claude_code` in such chats helps.
- **Missed secrets.** Secret hiding recognises common formats, not every secret.
- **Chat history.** What a chat reads from your sessions is stored in that chat.
- **Shared computers.** Anyone who can use the computer running Homeline can approve a
  connection from it.

On a work computer, check your employer's policy before installing it.

## Limits

| | |
|---|---|
| Tasks running at once | 4 |
| Wait per call before returning progress | 45 seconds |
| Text per reply or file part | 60,000 characters |
| Largest image or other non-text file fetched | 1.5 MB |
| Sign-in window | 15 minutes, one connection |

## Troubleshooting

**`doctor` says Claude Code is too old or not signed in.** Run `claude update`, or run
`claude` and type `/login`.

**Tailscale Funnel won't start.** Funnel has to be allowed on your tailnet. The error
includes a link to turn it on. On Linux, `sudo tailscale set --operator=$USER` lets your
user run it.

**Connecting fails with "Couldn't register".** Sign-in is closed. Run `pair`, then connect
again within 15 minutes.

**A chat doesn't see new tools after an update.** Chats can keep an old tool list. Run
`pair`, remove the connector in Claude, add it again and approve. Existing chats then see
the new tools too.

**The chat can't reach the computer.** The computer has to be awake and logged in. Closing a
laptop's lid puts it to sleep.

**Where are the logs?** Settings, the audit log and the service log are in `~/.claude-bridge`.

## Uninstall

```bash
uv run claude_bridge.py uninstall
tailscale funnel reset
```

Then remove the connector in Claude, and delete `~/.claude-bridge` and `~/homeline`.
`tailscale funnel reset` closes every Funnel on the machine, not only Homeline's. On a Mac,
the Tailscale command is `/Applications/Tailscale.app/Contents/MacOS/Tailscale`.

## Development

```bash
uv run tests/test_bridge.py
```

The tests start a real Homeline server and go through sign-in, every tool, the security
checks, using a stand-in for Claude Code. GitHub Actions runs them
on macOS, Linux and Windows.

## Related projects

- [claude-bridge](https://github.com/nasiridrishi/claude-bridge): a similar connector with a
  hub and agents across machines, GitHub sign-in and push alerts
- [claude-voice](https://github.com/kelno/claude-voice): drives Claude Code sessions by voice
- [Happy](https://github.com/slopus/happy): a mobile and web client for Claude Code and Codex
- [Remote Control](https://code.claude.com/docs/en/remote-control): Anthropic's way to
  continue a Claude Code session from your phone or browser

## License

[MIT](LICENSE)
