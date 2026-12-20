# Homeline

Talk to Claude Code on your computer from any Claude chat, including on your phone.

```
Claude chat  →  connector  →  this program on your computer  →  Claude Code
```

Ask a chat to list your Claude Code sessions, read one, continue one, message one
that's open in a terminal, or start a new one. You run your own copy, on your own
computer. The chat and Claude Code can be signed in to different Claude accounts.

This is an independent project, not made or endorsed by Anthropic.

## Read this first

**This gives remote access to your computer.** Anyone who can use your connected
Claude account can run Claude Code on it.

- Never click Approve on a sign-in page you didn't open yourself.
- `--root` limits where sessions start and which ones are listed. It is not a sandbox.
- A chat that also reads web pages or email could be tricked by hidden text in them.
  Keep approval turned on for `ask_claude_code`.
- Whatever the chat reads from your sessions ends up in that chat's history. On a
  work computer, ask your employer first.

## Set up

You need [uv](https://docs.astral.sh/uv/), [Tailscale](https://tailscale.com/download)
(signed in), and an up-to-date [Claude Code](https://code.claude.com/docs) (signed in).
It's made for macOS, Linux and Windows. Windows is the newest and least tested.

1. Get the program:

   ```bash
   git clone https://github.com/ArunJoseph19/homeline
   cd homeline
   ```

2. Set it up, using your own code folder in place of `~/code`. This opens a public
   address with Tailscale Funnel and prints a connector URL:

   ```bash
   uv run claude_bridge.py setup --root ~/code --mode plan
   uv run claude_bridge.py doctor
   ```

3. Run it in the background, now and at every login:

   ```bash
   uv run claude_bridge.py install
   ```

   On a Mac, click **Allow** if it asks for access to a folder. To try it in one
   window instead, use `serve`.

4. In Claude, open [Customize > Connectors](https://claude.ai/customize/connectors),
   click **+**, then **Add custom connector**. Paste the URL, connect, and click
   **Approve**. There's no password or code. On Team and Enterprise plans, an Owner has to add it.

5. In a chat, say: "List my Claude Code sessions."

## Who can connect

Strangers can find the address, but it gives them nothing:

- **Only you can approve.** The Approve button appears only on the computer running the
  bridge, or on a device signed in to the same Tailscale account. Everyone else is refused,
  including other people on your Tailscale network.
- **Sign-in is closed by default.** It opens when you run `setup` or `pair`, and closes after
  one connection or 15 minutes. While it's closed, nobody can even start to sign in.
- **There's nothing to leak.** No password or code exists.
- **Every request needs a token** that only a connected Claude account has. Tokens last
  an hour and are renewed automatically. Only claude.ai and claude.com can receive one.
- **You can check and cut access** with `connections` and `revoke`. `revoke` works at once.

Traffic is encrypted with HTTPS all the way to your computer, and Tailscale's relays
can't read it. Claude itself does read the messages, because the chat needs them.

## Research in chat, build on your computer

A chat can hand work over and bring results back:

- `send_file` saves a plan, notes, data or code on your computer for Claude Code to use.
- `get_file` brings back results, logs, code or charts.

For example: "Write this up as a brief, send it to my thesis repo, and have Claude Code
build it. Then show me the chart it makes."

Files are only shared in your default folder. Hidden files, key files and system folders
are off limits, and existing files are kept unless the chat asks to replace one. Saving is
turned off in `plan` mode.

## Hidden passwords and keys

Replies, session text and titles are checked before they leave your computer, and
things that look like passwords, API keys, tokens and private keys become `[HIDDEN]`.
It knows common patterns, not every secret, so don't rely on it alone.

## Phone alerts

```bash
uv run claude_bridge.py alerts on
```

This uses the free [ntfy](https://ntfy.sh) app. You get an alert when a session
finishes or is waiting for you, when a long task from a chat ends, and when a new
Claude account connects. Alerts go through ntfy.sh and leave out session names unless
you add `--names`.

## Permission modes

`--mode` decides what new and closed sessions may do without asking you:

| Mode | What Claude Code may do |
|---|---|
| `plan` | Look and plan only. Best for a first try |
| `dontAsk` | Only what your Claude Code settings already allow |
| `acceptEdits` | Also edit files |
| `auto` | Work on its own, with Claude Code's automatic checks (the default) |

A session that's open in a terminal keeps its own mode. "Bypass permissions" is never used.

## Commands

| Command | What it does |
|---|---|
| `setup` | Create the settings and open sign-in. Signs everyone out |
| `doctor` | Check Claude Code, your folders and the public address |
| `install` / `uninstall` | Start or stop running in the background |
| `serve` | Run in this window instead |
| `pair` | Let one more Claude account connect |
| `connections` | Show who is connected |
| `revoke` | Sign everyone out at once. Add `--old` to keep only the newest connection |
| `alerts on` / `alerts off` | Phone alerts |
| `default FOLDER` | Choose where new sessions start |

To reach another computer over SSH, add `--host spark=me@spark --host-root spark=~/code`
to `setup`. SSH has to work with a key, and that computer needs bash and python3.

Anyone else who uses the computer running the bridge could approve a connection from it,
so don't run this on a shared computer.

## Turn it off

```bash
uv run claude_bridge.py uninstall
tailscale funnel reset
```

The second line closes all your Tailscale funnels. On a Mac, if `tailscale` isn't found,
use `/Applications/Tailscale.app/Contents/MacOS/Tailscale`.

Settings and the log of messages sent are in `~/.claude-bridge`.

## Tests

```bash
uv run tests/test_bridge.py
```

They use a stand-in for Claude Code. GitHub also runs them on macOS, Linux and Windows.

## Similar projects

[claude-bridge](https://github.com/nasiridrishi/claude-bridge),
[claude-voice](https://github.com/kelno/claude-voice),
[Happy](https://github.com/slopus/happy), and Anthropic's own
[Remote Control](https://code.claude.com/docs/en/remote-control).

## License

MIT
