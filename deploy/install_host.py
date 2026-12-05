#!/usr/bin/env python3
import json, os, shutil, subprocess, time, urllib.request

HOME = os.path.expanduser("~")
runtime = os.path.join(HOME, ".local", "share", "texpad")
deploy = os.path.join(runtime, "deploy")
bin_dir = os.path.join(runtime, "bin")
os.makedirs(bin_dir, exist_ok=True)

# A. Install LaunchAgent plist
plist_dst = os.path.join(HOME, "Library", "LaunchAgents", "local.texpad.server.plist")
os.makedirs(os.path.dirname(plist_dst), exist_ok=True)
shutil.copy2(os.path.join(deploy, "local.texpad.server.plist"), plist_dst)

# Clear old error log before bootstrapping
log_path = os.path.join(HOME, "Library", "Logs", "texpad-server.log")
if os.path.exists(log_path):
    open(log_path, "w").close()

# B. Sync ~/Applications/TeXPad and ~/Downloads/TeXPad and install ~/Applications/TeXPad.app
for target_dir in [os.path.join(HOME, "Applications", "TeXPad"), os.path.join(HOME, "Downloads", "TeXPad")]:
    if os.path.exists(target_dir):
        subprocess.run(["xattr", "-cr", target_dir], check=False)
        for item in ["server.py", "mcp_server.py", "templates.py", "config.json", "static", "bin"]:
            dst = os.path.join(target_dir, item)
            src = os.path.join(runtime, item)
            if os.path.islink(dst):
                os.unlink(dst)
            elif os.path.isdir(dst):
                shutil.rmtree(dst)
            elif os.path.exists(dst):
                os.unlink(dst)
            if target_dir.endswith("Applications/TeXPad"):
                os.symlink(src, dst)
            else:
                if os.path.isdir(src):
                    shutil.copytree(src, dst)
                else:
                    shutil.copy2(src, dst)

app_dst = os.path.join(HOME, "Applications", "TeXPad.app")
if os.path.exists(app_dst):
    shutil.rmtree(app_dst)
shutil.copytree(os.path.join(deploy, "TeXPad.app"), app_dst)
subprocess.run(["xattr", "-cr", app_dst], check=False)

# C. Configure Antigravity Global MCP & Skill
mcp_dst = os.path.join(HOME, ".gemini", "config", "mcp_config.json")
os.makedirs(os.path.dirname(mcp_dst), exist_ok=True)
existing = {}
if os.path.exists(mcp_dst):
    try:
        raw = open(mcp_dst, encoding="utf-8").read().strip()
        if raw:
            existing = json.loads(raw)
    except Exception:
        existing = {}
existing.setdefault("mcpServers", {})["texpad"] = {
    "command": "/Library/Developer/CommandLineTools/usr/bin/python3",
    "args": [os.path.join(runtime, "mcp_server.py")],
    "env": {"PYTHONUNBUFFERED": "1"}
}
with open(mcp_dst, "w", encoding="utf-8") as f:
    json.dump(existing, f, indent=2)

skill_dst = os.path.join(HOME, ".gemini", "config", "skills", "texpad", "SKILL.md")
os.makedirs(os.path.dirname(skill_dst), exist_ok=True)
shutil.copy2(os.path.join(HOME, "TeXPad Projects", ".agents", "skills", "texpad", "SKILL.md"), skill_dst)

# D. Install optional TeX Live tools (texcount, glossaries) in usermode if missing
tlmgr = "/usr/local/texlive/2026basic/bin/universal-darwin/tlmgr"
if os.path.exists(tlmgr):
    usertree = os.path.expanduser("~/Library/texlive/2026basic/texmf-var")
    texmf_home = os.path.expanduser("~/Library/texmf")
    if not os.path.exists(os.path.join(texmf_home, "tlpkg")):
        subprocess.run([tlmgr, "init-usertree"], capture_output=True, text=True)
    r_tl = subprocess.run([tlmgr, "--usermode", "install", "texcount", "glossaries"], capture_output=True, text=True, timeout=120)
    print("tlmgr install rc:", r_tl.returncode, r_tl.stdout.strip()[-300:], r_tl.stderr.strip()[-300:])
    for root, _, files in os.walk(texmf_home):
        for fn in files:
            if fn in ("texcount.pl", "texcount"):
                p = os.path.join(root, fn)
                os.chmod(p, 0o755)
                link = os.path.join(bin_dir, "texcount")
                if os.path.exists(link) or os.path.islink(link):
                    os.unlink(link)
                os.symlink(p, link)
            elif fn in ("makeglossaries", "makeglossaries.pl"):
                p = os.path.join(root, fn)
                os.chmod(p, 0o755)
                link = os.path.join(bin_dir, "makeglossaries")
                if os.path.exists(link) or os.path.islink(link):
                    os.unlink(link)
                os.symlink(p, link)

# E. Ensure Ollama is running if installed
ollama_ok = False
try:
    urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2).read()
    ollama_ok = True
except Exception:
    if os.path.exists("/Applications/Ollama.app"):
        subprocess.run(["open", "-g", "-a", "/Applications/Ollama.app"], check=False)
    elif os.path.exists("/usr/local/bin/ollama"):
        subprocess.Popen(["/usr/local/bin/ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(10):
        time.sleep(0.5)
        try:
            urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2).read()
            ollama_ok = True
            break
        except Exception:
            pass
print("Ollama online:", ollama_ok)

# F. Reload launchd service local.texpad.server and verify HTTP 127.0.0.1:8765
uid = os.getuid()
subprocess.run(["launchctl", "bootout", f"gui/{uid}", plist_dst], capture_output=True)
time.sleep(0.4)
r_boot = subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", plist_dst], capture_output=True, text=True)
subprocess.run(["launchctl", "kickstart", "-k", f"gui/{uid}/local.texpad.server"], capture_output=True)
print("launchctl bootstrap rc:", r_boot.returncode, r_boot.stderr.strip())

server_ok = False
for _ in range(20):
    time.sleep(0.3)
    try:
        sys_data = json.loads(urllib.request.urlopen("http://127.0.0.1:8765/api/system", timeout=3).read().decode("utf-8"))
        server_ok = True
        print("TeXPad HTTP server ONLINE:", json.dumps(sys_data))
        break
    except Exception:
        pass
if not server_ok and os.path.exists(log_path):
    print("Server log:", open(log_path).read())
