# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp==2.3.0", "uvicorn", "starlette", "python-multipart", "httpx"]
# ///
"""End-to-end test: the real bridge, real sign-in and real MCP calls, with a stand-in for `claude`.

    uv run tests/test_bridge.py
"""
import asyncio
import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx

WIN = sys.platform == "win32"
BRIDGE = Path(__file__).resolve().parent.parent / "claude_bridge.py"
T = Path(tempfile.mkdtemp()).resolve()
for d in ("bin", "home", "code/app", "secret"):
    (T / d).mkdir(parents=True)
KEY = "sk-ant-" + "a1B2" * 8

TS = r'''
import sys,json
if sys.argv[1]=="status": print(json.dumps({"BackendState":"Running","Self":{"DNSName":"mac.tail.ts.net.","UserID":7,"TailscaleIPs":["100.64.0.1"]},"User":{"7":{"LoginName":"me@example.com"}}}))
'''
STUB = r'''
import sys,json,os,time,pathlib
T=pathlib.Path(os.environ["BRIDGE_TEST"]); a=sys.argv[1:]
H=T/"home"/"projects"/"x"; H.mkdir(parents=True,exist_ok=True); LV=T/"live.json"
if a[0]=="--version": print("9.9.9 (stand-in)"); sys.exit()
if a[0]=="auth": sys.exit()
if a[0]=="agents": print(LV.read_text() if LV.exists() else "[]"); sys.exit()
p=sys.stdin.buffer.read().decode()
def log(sid,role,t):
    with open(H/(sid+".jsonl"),"a") as f: f.write(json.dumps({"type":role,"cwd":os.getcwd(),"message":{"role":role,"content":[{"type":"text","text":t}]}})+"\n")
def out(r,sid=None): print(json.dumps({"result":r,"is_error":False,"session_id":sid})); sys.exit()
if "--no-session-persistence" in a:
    sid=json.loads(LV.read_text())[0]["sessionId"]; log(sid,"user","hi"); log(sid,"assistant","LIVE REPLY"); out("SENT")
sid=a[a.index("--resume" if "--resume" in a else "--session-id")+1]; old=(H/(sid+".jsonl")).exists(); log(sid,"user",p)
if "slow" in p:
    log(sid,"assistant","working on it")
    for _ in range(600): (T/"beat").write_text(str(time.time())); time.sleep(.2)
r="echo[%s %s]: %s"%("resumed" if old else "new",a[a.index("--permission-mode")+1],p); log(sid,"assistant",r); out(r,sid)
'''
(T / "stub.py").write_text(STUB)
(T / "ts.py").write_text(TS)
if WIN:
    (T / "bin/claude.cmd").write_text(f'@"{sys.executable}" "{T / "stub.py"}" %*\r\n')
    (T / "bin/fake-ts.cmd").write_text(f'@"{sys.executable}" "{T / "ts.py"}" %*\r\n')
else:
    (T / "bin/fake-ts").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{T / "ts.py"}" "$@"\n')
    (T / "bin/claude").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{T / "stub.py"}" "$@"\n')
    # stand-in for ssh: hand the one command string to a shell, as sshd does
    (T / "bin/ssh").write_text('#!/bin/bash\nwhile [ "$1" != "--" ]; do shift; done; shift; shift; export HOME="$BRIDGE_TEST/ssh"; exec sh -c "$*"\n')
    (T / "ssh").mkdir()
    (T / "ssh/.bash_profile").write_text(f'export PATH="{T / "bin"}:$PATH"\n')
    for f in ("claude", "ssh", "fake-ts"):
        (T / "bin" / f).chmod(0o755)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


ALERTS = []


class Ntfy(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        ALERTS.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *a):
        pass


ntfy = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Ntfy)
threading.Thread(target=ntfy.serve_forever, daemon=True).start()

PORT = free_port()
HOST = "mac.tail.ts.net"
B, LOCAL = f"https://{HOST}", f"127.0.0.1:{PORT}"
# What Tailscale's proxy adds for each kind of visitor
STRANGER = {"X-Forwarded-For": "203.0.113.9", "Tailscale-Funnel-Request": "?1"}
OWNER = {"X-Forwarded-For": "100.64.0.2", "Tailscale-User-Login": "me@example.com"}
FRIEND = {"X-Forwarded-For": "100.64.0.3", "Tailscale-User-Login": "friend@example.com"}
TAGGED = {"X-Forwarded-For": "100.64.0.4"}
SAME_MAC = {"X-Forwarded-For": "100.64.0.1"}
ENV = {**os.environ, "BRIDGE_TEST": str(T), "CLAUDE_BRIDGE_HOME": str(T / "cfg"), "CLAUDE_CONFIG_DIR": str(T / "home"),
       "PATH": str(T / "bin") + os.pathsep + os.environ["PATH"], "CLAUDE_BRIDGE_WATCH": "1",
       "CLAUDE_BRIDGE_TAILSCALE": str(T / "bin" / ("fake-ts.cmd" if WIN else "fake-ts")), "PYTHONUTF8": "1",
       "CLAUDE_BRIDGE_NTFY": f"http://127.0.0.1:{ntfy.server_port}/", "NO_PROXY": "localhost,127.0.0.1",
       "no_proxy": "localhost,127.0.0.1"}
failed = passed = 0


def check(name, ok):
    global failed, passed
    print("PASS" if ok else "FAIL", name, flush=True)
    passed, failed = passed + bool(ok), failed + (not ok)
    return ok


def run(*args):
    return subprocess.run([sys.executable, str(BRIDGE), *args], env=ENV, capture_output=True, encoding="utf-8")


extra = [] if WIN else ["--host", "spark=me@spark", "--host-root", f"spark={T / 'code'}"]
o = run("setup", "--root", str(T / "code"), "--port", str(PORT), *extra)

check("setup", o.returncode == 0) or print(o.stdout, o.stderr)
check("setup with an empty folder is refused", run("setup", "--root", "").returncode != 0)
d = run("doctor")
check("doctor", d.returncode == 0) or print(d.stdout, d.stderr)
check("default outside the allowed folders is refused", run("default", str(T / "secret")).returncode != 0)
check("default folder is set", run("default", str(T / "code/app")).returncode == 0)
check("alerts on", run("alerts", "on", "--names").returncode == 0 and len(ALERTS) == 1)

server = subprocess.Popen([sys.executable, str(BRIDGE), "serve"], env=ENV)
CB = "https://claude.ai/api/mcp/auth_callback"
HEAD = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
c = httpx.Client(base_url=f"http://{LOCAL}", timeout=90, trust_env=False, headers={"Host": HOST, **STRANGER})


def register(uri=CB):
    return c.post("/register", json={"client_name": "Claude", "redirect_uris": [uri], "response_types": ["code"],
                                     "grant_types": ["authorization_code", "refresh_token"],
                                     "token_endpoint_auth_method": "none"})


def start_sign_in():
    cid, v = register().json()["client_id"], secrets.token_urlsafe(48)
    ch = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
    r = c.get("/authorize", params=dict(response_type="code", client_id=cid, redirect_uri=CB, state="xyz",
                                        code_challenge=ch, code_challenge_method="S256", resource=B + "/mcp"))
    return cid, v, parse_qs(urlparse(r.headers["location"]).query)["t"][0]


def view(t, who, host=HOST):
    h = {"Host": host, **who}
    return httpx.get(f"http://{LOCAL}/approve", params={"t": t}, headers=h, trust_env=False)


def click(t, nonce, who, host=HOST, origin=None):
    h = {"Host": host, "Origin": origin or f"https://{host}", **who}
    return httpx.post(f"http://{LOCAL}/approve", data={"t": t, "nonce": nonce}, headers=h, trust_env=False)


def nonce_in(page):
    m = re.search(r'name=nonce value="([^"]+)"', page.text)
    return m and m[1]


def use(token):
    return c.post("/mcp", json=LIST, headers={**HEAD, "Authorization": "Bearer " + token}).status_code


async def calls(token):
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    try:
        import httpx2 as hx
    except ImportError:
        hx = httpx
    hc = hx.AsyncClient(headers={"Authorization": "Bearer " + token, "Host": HOST}, timeout=90, trust_env=False)
    async with hc, streamable_http_client(f"http://{LOCAL}/mcp", http_client=hc) as st, ClientSession(st[0], st[1]) as s:
        await s.initialize()
        check("7 tools", len((await s.list_tools()).tools) == 7)

        async def call(name, **kw):
            r = await s.call_tool(name, kw)
            if r.content[0].type == "image":
                return {"image": base64.b64decode(r.content[0].data)}
            text = r.content[0].text
            return {"error": text} if getattr(r, "is_error", False) else json.loads(text)

        tricky = "hi 'quotes' \"d\" $HOME %PATH% & `id` é"
        r = await call("ask_claude_code", prompt=tricky)
        sid = r.get("session_id")
        check("new session in the default folder", r.get("reply") == f"echo[new auto]: {tricky}" and r["folder"] == str(T / "code/app")) or print(r)
        r = await call("ask_claude_code", prompt="more", session_id=sid, read_only=True)
        check("continue it, read-only", r.get("reply") == "echo[resumed plan]: more")
        r = await call("list_sessions")
        check("list", [x["session_id"] for x in r["sessions"]] == [sid])
        check("read", len((await call("read_session", session_id=sid))["messages"]) == 4)

        leak = f"key {KEY} and DB_PASSWORD=hunter2hunter2 and postgres://me:s3cretpw@db"
        r = await call("ask_claude_code", prompt=leak, session_id=sid)
        m = json.dumps(await call("read_session", session_id=sid))
        check("secrets hidden in replies", "[HIDDEN]" in r["reply"] and not any(x in r["reply"] for x in (KEY, "hunter2", "s3cretpw")))
        check("secrets hidden when reading", not any(x in m for x in (KEY, "hunter2", "s3cretpw")))
        check("secrets hidden in the log", KEY not in (T / "cfg/audit.log").read_text())

        for name, folder in (("folder outside", T / "secret"), ("..", str(T / "code") + "/../secret")):
            check(f"refused: {name}", "outside" in (await call("ask_claude_code", prompt="x", folder=str(folder))).get("error", ""))
        if not WIN:
            (T / "code/link").symlink_to(T / "secret")
            check("refused: symlink", "outside" in (await call("ask_claude_code", prompt="x", folder=str(T / "code/link"))).get("error", ""))
        check("refused: bad session ID", "error" in await call("ask_claude_code", prompt="x", session_id="../../etc"))

        # files: the default folder is code/app
        app, brief = T / "code/app", "# Plan é\n" + "line 'x' \"y\" $HOME\n" * 9000
        r = await call("send_file", path="notes/plan.md", content=brief)
        check("send a file", (app / "notes/plan.md").read_bytes() == brief.encode() and r["bytes"] == len(brief.encode())) or print(r)
        check("existing file is kept", "already exists" in (await call("send_file", path="notes/plan.md", content="x")).get("error", ""))
        await call("send_file", path="notes/plan.md", content="one\n", overwrite=True)
        await call("send_file", path="notes/plan.md", content="two", append=True)
        check("replace, then add", (app / "notes/plan.md").read_bytes() == b"one\ntwo")
        png = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 200
        await call("send_file", path="chart.png", content=base64.b64encode(png).decode(), is_base64=True)
        check("send and get an image", (app / "chart.png").read_bytes() == png and (await call("get_file", path="chart.png")).get("image") == png)
        (app / "log.txt").write_text(f"token {KEY}\n" + "a" * 70000, encoding="utf-8")
        r = await call("get_file", path="log.txt")
        r2 = await call("get_file", path="log.txt", offset=r["next_offset"])
        check("get a long file in parts, secrets hidden", KEY not in r["text"] and r["text"].startswith("token [HIDDEN]")
              and "next_offset" not in r2 and (r["text"] + r2["text"]).endswith("a" * 70000))
        (app / ".env").write_text("A=1")
        (app / "server.pem").write_text("x")
        for name, path in (("outside", str(T / "secret/x")), ("..", "../x.txt"), ("hidden file", ".env"), ("git hooks", ".git/hooks/pre-commit"),
                           ("key file", "server.pem"), ("allowed for sessions, not for files", str(T / "code/x.txt"))):
            a, b = await call("send_file", path=path, content="x", overwrite=True), await call("get_file", path=path)
            check(f"files refused: {name}", all(("outside" in z.get("error", "") or "off limits" in z.get("error", "")) for z in (a, b))) or print(a, b)
        if not WIN:
            (app / "out").symlink_to(T / "secret")
            check("files refused: symlink", "outside" in (await call("send_file", path="out/x", content="x")).get("error", ""))
            r = await call("send_file", path="spark.txt", content="hi", machine="spark")
            check("send over ssh", (T / "code/spark.txt").read_text() == "hi")
        check("nothing left behind", not list(T.rglob(".homeline-*")) and not (T / "secret/x").exists())

        for machine in ["local"] + ([] if WIN else ["spark"]):
            r = await call("ask_claude_code", prompt="slow", folder=str(T / "code/app"), machine=machine)
            check(f"{machine}: long task reports progress", r.get("status") == "running" and r.get("latest_progress") == "working on it")
            r2 = await call("ask_claude_code", prompt="x", session_id=r["session_id"], machine=machine)
            check(f"{machine}: busy session is left alone", "still working" in r2.get("error", ""))
            check(f"{machine}: stop", (await call("stop_task", task_id=r["task_id"]))["status"] == "stopped")
            await asyncio.sleep(1)
            beat = (T / "beat").read_text()
            await asyncio.sleep(1)
            check(f"{machine}: it really stopped", (T / "beat").read_text() == beat)

        def live(status, **kw):
            (T / "live.json").write_text(json.dumps([{"pid": 1, "sessionId": sid, "cwd": str(T / "code/app"), "name": "demo",
                                                      "status": status, "kind": "interactive", "startedAt": 1, **kw}]))
        live("idle")
        check("message an open session", (await call("ask_claude_code", prompt="hey", session_id=sid)).get("reply") == "LIVE REPLY")
        check("open session can't be read-only", "error" in await call("ask_claude_code", prompt="x", session_id=sid, read_only=True))
        rows = json.loads((T / "live.json").read_text())
        fresh = {**rows[0], "sessionId": "00000000-0000-4000-8000-000000000000", "name": "fresh"}
        (T / "live.json").write_text(json.dumps(rows + [fresh]))
        one, many = [(await call("list_sessions", limit=k))["sessions"] for k in (1, 50)]
        check("list keeps to its limit", len(one) == 1)
        check("an open session is listed once, a brand new one too", [x["session_id"] for x in many].count(sid) == 1
              and "fresh" in [x.get("name") for x in many])
        n, n_machines = len(ALERTS), 1 if WIN else 2  # the stand-in machines share one session
        live("busy"); await asyncio.sleep(4)
        live("waiting", waitingFor="permission prompt"); await asyncio.sleep(4)
        live("busy"); await asyncio.sleep(4)
        live("idle"); await asyncio.sleep(4)
        got = [a["message"] for a in ALERTS[n:]]
        check("alerts: waiting, then finished", len(got) == n_machines * 2 and all("permission prompt" in g for g in got[:n_machines])
              and all("finished" in g for g in got[n_machines:])) or print(got)
        check("alert names the session with --names", ALERTS[-1]["title"] == "Claude Code: demo")


try:
    for _ in range(60):
        try:
            c.get("/"); break
        except httpx.HTTPError:
            time.sleep(0.5)
    r = c.post("/mcp", json=LIST, headers=HEAD)
    check("no token: refused", r.status_code == 401 and "resource_metadata" in r.headers["www-authenticate"])
    check("made-up token: refused", use("x" * 43) == 401)
    check("only claude.ai can register", register("https://evil.example/cb").status_code == 400)

    cid, v, t = start_sign_in()
    _, _, other = start_sign_in()
    for name, who, host in (("stranger", STRANGER, HOST), ("stranger faking my name", {**OWNER, **STRANGER}, HOST),
                            ("stranger faking this computer's address", {**SAME_MAC, **STRANGER}, HOST),
                            ("stranger faking a local visit", STRANGER, LOCAL), ("someone else on Tailscale", FRIEND, HOST),
                            ("unnamed Tailscale device", TAGGED, HOST), ("no sign of Tailscale", {}, HOST),
                            ("another site's name", {}, "evil.example")):
        page = view(t, who, host)
        check(f"can't approve: {name}", page.status_code == 403 and not nonce_in(page)
              and click(t, "x", who, host).status_code == 403)
    for name, who, host in (("my other device", OWNER, HOST), ("this computer, through Tailscale", SAME_MAC, HOST),
                            ("this computer, directly", {}, LOCAL)):
        page = view(t, who, host)
        check(f"can approve: {name}", page.status_code == 200 and bool(nonce_in(page)))
    check("sign-in page can't be framed", "frame-ancestors 'none'" in page.headers["content-security-policy"])
    good = nonce_in(view(t, OWNER))
    check("another website can't click Approve", click(t, good, OWNER, origin="https://evil.example").status_code == 403
          and click(t, "guess", OWNER).status_code == 400)
    good = nonce_in(view(t, OWNER))
    check("a stolen page is no use to a stranger", click(t, good, STRANGER).status_code == 403)
    r = click(t, good, OWNER)
    q = parse_qs(urlparse(r.headers["location"]).query)
    check("approving goes back to claude.ai", r.headers["location"].startswith(CB) and q["state"] == ["xyz"])
    check("pairing closes after one connection", register().status_code == 403 and c.get("/authorize").status_code == 403
          and c.get("/register/").status_code == 403 and view(other, OWNER).status_code == 403)
    body = dict(grant_type="authorization_code", code=q["code"][0], redirect_uri=CB, client_id=cid, code_verifier=v)
    check("stolen code without its verifier: refused", c.post("/token", data={**body, "code_verifier": "x" * 50}).status_code == 400)
    tok = c.post("/token", data=body).json()
    check("connected", use(tok["access_token"]) == 200)
    check("code works once", c.post("/token", data=body).status_code == 400)
    new = c.post("/token", data=dict(grant_type="refresh_token", refresh_token=tok["refresh_token"], client_id=cid)).json()
    check("renewal works while pairing is closed", use(new["access_token"]) == 200)
    r = c.post("/token", data=dict(grant_type="refresh_token", refresh_token=tok["refresh_token"], client_id=cid))
    check("old renewal token: refused", r.json().get("error") == "invalid_grant")
    check("wrong Host header: refused", c.post("/mcp", json=LIST, headers={**HEAD, "Host": "evil.example", "Authorization": "Bearer " + new["access_token"]}).status_code in (403, 421))
    out = run("connections").stdout
    check("connections", "Claude: connected" in out and "closed" in out) or print(out)

    check("pair opens it again", run("pair").returncode == 0 and register().status_code == 201)
    asyncio.run(calls(new["access_token"]))

    disk = (T / "cfg/state.json").read_text() + (T / "cfg/config.json").read_text()
    check("no raw tokens on disk", new["access_token"] not in disk)
    if not WIN:
        check("settings readable by the owner only", all((T / "cfg" / f).stat().st_mode & 0o77 == 0 for f in ("state.json", "config.json", "audit.log")))
    run("pair")
    cid2, v2, t2 = start_sign_in()
    r = click(t2, nonce_in(view(t2, OWNER)), OWNER)
    code = parse_qs(urlparse(r.headers["location"]).query)["code"][0]
    time.sleep(1.1)  # connection times are in whole seconds
    tok2 = c.post("/token", data=dict(grant_type="authorization_code", code=code, redirect_uri=CB, client_id=cid2, code_verifier=v2)).json()
    check("two connections", use(new["access_token"]) == 200 and use(tok2["access_token"]) == 200)
    run("revoke", "--old")
    check("revoke --old removes only the older one", use(new["access_token"]) == 401 and use(tok2["access_token"]) == 200)
    run("revoke")
    check("revoke works at once, without a restart", use(tok2["access_token"]) == 401)
    check("and the renewal token is dead too", c.post("/token", data=dict(grant_type="refresh_token", refresh_token=new["refresh_token"], client_id=cid)).status_code in (400, 401))
finally:
    server.terminate()
print(f"\n{passed} passed, {failed} failed")
sys.exit(bool(failed))
