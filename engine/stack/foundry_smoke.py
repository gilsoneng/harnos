#!/usr/bin/env python3
"""Smoke test do Foundry — confirma que a chave, o endpoint e os deployments
respondem. Rode na SUA máquina (a rede do sandbox do Cowork não alcança o Azure).

Uso:
    cd harness-arquitetura/engine/stack
    python foundry_smoke.py            # lê a .env desta pasta
    python foundry_smoke.py caminho/da/.env

Não imprime a chave. Faz 1 chamada mínima por alias (fast, smart, embed).
"""
import json, os, sys, time, urllib.request, urllib.error, ssl

def find_env():
    if len(sys.argv) > 1:
        return sys.argv[1]
    here = os.path.dirname(os.path.abspath(__file__))
    for c in (os.path.join(here, ".env"), os.path.join(os.getcwd(), ".env")):
        if os.path.exists(c):
            return c
    sys.exit("Não achei a .env — passe o caminho como argumento.")

cfg = {}
for line in open(find_env(), encoding="utf-8", errors="replace"):
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    k, v = line.split("=", 1)
    cfg[k.strip()] = v.strip()

key = cfg.get("FOUNDRY_API_KEY", "")
ep = cfg.get("FOUNDRY_PROJECT_ENDPOINT", "").rstrip("/")
fast = cfg.get("FOUNDRY_FAST_MODEL"); smart = cfg.get("FOUNDRY_SMART_MODEL"); embed = cfg.get("FOUNDRY_EMBED_MODEL")
if not (key and ep and fast and smart and embed):
    sys.exit("Faltam variáveis FOUNDRY_* na .env.")
base = ep + "/openai/v1"
ctx = ssl.create_default_context()

def post(path, payload, timeout=45, header="Authorization"):
    url = path if path.startswith("http") else base + path
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST")
    req.add_header(header, ("Bearer " + key) if header == "Authorization" else key)
    req.add_header("Content-Type", "application/json")
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return {"ok": True, "status": r.status, "ms": int((time.time()-t)*1000), "body": json.loads(r.read().decode())}
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": e.code, "ms": int((time.time()-t)*1000), "err": e.read().decode()[:600]}
    except Exception as e:
        return {"ok": False, "status": None, "ms": int((time.time()-t)*1000), "err": repr(e)[:300]}

def chat(model):
    r = post("/chat/completions", {"model": model, "messages": [{"role": "user", "content": "Responda só: OK"}], "max_completion_tokens": 16})
    if not r["ok"] and r.get("status") == 400:
        r = post("/chat/completions", {"model": model, "messages": [{"role": "user", "content": "Responda só: OK"}]})
    return r

print("endpoint base:", base)
print("=" * 70)
for label, model in [("fast", fast), ("smart", smart)]:
    r = chat(model)
    if r["ok"]:
        msg = r["body"]["choices"][0]["message"]["content"][:60]
        print(f"[{label}:{model}] OK {r['status']} {r['ms']}ms | resp={msg!r} | tokens={r['body'].get('usage',{}).get('total_tokens')}")
    else:
        print(f"[{label}:{model}] FALHOU status={r['status']} {r['ms']}ms | {r['err']}")

r = post("/embeddings", {"model": embed, "input": "harness smoke test"})
if r["ok"]:
    print(f"[embed:{embed}] OK {r['status']} {r['ms']}ms | dims={len(r['body']['data'][0]['embedding'])}")
else:
    print(f"[embed:{embed}] rota /openai/v1/embeddings FALHOU status={r['status']} | {r['err'][:250]}")
    res_base = ep.split("/api/projects/")[0]
    for apiver in ("2024-05-01-preview", "2023-05-15"):
        rr = post(res_base + "/models/embeddings?api-version=" + apiver, {"model": embed, "input": "harness smoke test"}, header="api-key")
        if rr["ok"]:
            print(f"[embed:{embed}] rota alternativa {apiver} OK | dims={len(rr['body']['data'][0]['embedding'])}")
            break
        else:
            print(f"[embed:{embed}] alt {apiver} status={rr['status']} | {rr['err'][:150]}")
