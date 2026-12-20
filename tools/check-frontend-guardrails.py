"""Stage-0 guardrails: Safari 15.8 parse guard + hash/SW manifest parity.
Read-only check; exits 1 on violation. No production behavior change."""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DENY = [(r"\(\?<[=!]", "regex lookbehind (Safari 15.8)"),
        (r"\.at\(-", "Array.at negative (check Safari)")]
# .at is Safari 15.4+ actually supported; keep only lookbehind blocking
DENY = DENY[:1]
fails = []
assets = os.path.join(ROOT, "frontend", "assets")
for name in sorted(os.listdir(assets)):
    if name != 'altcha.min.js' and name.endswith(".js") and not re.search(r"\.[0-9a-f]{12}\.js$", name):
        text = open(os.path.join(assets, name), encoding="utf-8", errors="ignore").read()
        for pat, label in DENY:
            if re.search(pat, text):
                fails.append(f"{name}: {label}")
# manifest parity: every hashed entry exists, original exists
manifest = json.load(open(os.path.join(ROOT, "tools", "asset-hashes.json")))
items = manifest.items() if isinstance(manifest, dict) else []
for orig, hashed in items:
    for rel in (orig, hashed):
        if isinstance(rel, str) and not os.path.exists(os.path.join(ROOT, 'frontend', 'assets', rel)):
            fails.append(f"manifest missing file: {rel}")
sw = open(os.path.join(ROOT, "frontend", "sw.js"), encoding="utf-8", errors="ignore").read()
if "eruda" in sw.lower():
    fails.append("sw.js contains eruda")
if fails:
    print("FAIL"); [print(" -", f) for f in fails]; sys.exit(1)
print("frontend guardrails PASS")
