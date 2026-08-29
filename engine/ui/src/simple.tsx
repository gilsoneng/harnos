// @ts-nocheck
// Modo simples (capacidade-primeiro) — Fase U1 do redesenho, atrás da flag
// ?simple=1. Auto-contido: consome a API de capacidade da U0 (validada em
// smoke_u0.py) e o pipeline de jobs já existente. Não reescreve o painel atual;
// o main.tsx só decide qual raiz montar. Telas A–F conforme docs 08/10.
import React, { useEffect, useMemo, useState } from "react";

type Json = Record<string, any>;

const STAGES = ["A", "B", "C", "D", "E", "F"] as const;
const STAGE_LABEL: Record<string, string> = {
  A: "Objetivo", B: "Essenciais", C: "Prévia", D: "Preparação", E: "Pronto", F: "Adicionar depois",
};
const PROFILE_HELP: Record<string, string> = {
  managed: "Tudo no provedor pago (Foundry). Mais simples, menor esforço local.",
  hybrid: "Modelo pequeno local (Ollama) + o resto no provedor. Equilíbrio de custo.",
  "local-offline": "Tudo local, sem rede externa. Custo de token zero; exige recursos locais.",
};

async function api(path: string, options: RequestInit = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || "Falha na operação");
  return body;
}

function Stepper({ stage }: { stage: string }) {
  const current = STAGES.indexOf(stage as any);
  return (
    <ol className="simple-stepper" aria-label="Etapas da configuração" style={{ display: "flex", gap: 8, listStyle: "none", padding: 0, margin: "0 0 24px" }}>
      {STAGES.map((s, index) => {
        const state = index < current ? "done" : index === current ? "current" : "todo";
        // Cada bg fixo carrega uma cor de texto explícita (contraste ≥4.5:1 nos
        // dois temas); o rótulo usa tokens do tema em vez de cinza fixo.
        const bg = state === "current" ? "#2563eb" : state === "done" ? "#15803d" : "#e5e7eb";
        const fg = state === "todo" ? "#1f2937" : "#ffffff";
        return (
          <li key={s} aria-current={state === "current" ? "step" : undefined} style={{ flex: 1 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span aria-hidden style={{ width: 26, height: 26, borderRadius: "50%", background: bg, color: fg, display: "grid", placeItems: "center", fontWeight: 700, fontSize: 13 }}>
                {state === "done" ? "✓" : index + 1}
              </span>
              <small style={{ color: state === "current" ? "var(--text, #111827)" : "var(--muted, #4b5563)", fontWeight: state === "current" ? 700 : 500 }}>
                {STAGE_LABEL[s]}{state === "done" ? <span className="sr-only"> (concluída)</span> : state === "current" ? <span className="sr-only"> (etapa atual)</span> : null}
              </small>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function Banner({ msg, kind = "error", onClose }: { msg: string; kind?: string; onClose?: () => void }) {
  if (!msg) return null;
  // O fundo é fixo (claro), então a cor do texto também precisa ser fixa e
  // escura — sem herdar do tema, que no escuro deixava texto claro sobre bg claro.
  const bg = kind === "error" ? "#fef2f2" : "#eff6ff";
  const bd = kind === "error" ? "#fecaca" : "#bfdbfe";
  const fg = kind === "error" ? "#7f1d1d" : "#1e3a8a";
  return (
    <div role={kind === "error" ? "alert" : "status"} style={{ background: bg, color: fg, border: `1px solid ${bd}`, borderRadius: 8, padding: "10px 14px", margin: "12px 0", display: "flex", justifyContent: "space-between", gap: 12 }}>
      <span>{msg}</span>
      {onClose && <button className="info-button" aria-label="Fechar aviso" onClick={onClose} style={{ color: fg, background: "transparent", borderColor: bd }}>×</button>}
    </div>
  );
}

export function SimpleApp({ onExit }: { onExit?: () => void }) {
  const exitToAdvanced = () => { if (onExit) onExit(); else { try { localStorage.removeItem("harness_mode"); } catch {} location.href = "/"; } };
  const [stage, setStage] = useState<string>("A");
  const [project, setProject] = useState<Json | null>(null);
  const [catalog, setCatalog] = useState<Json[]>([]);
  const [profiles, setProfiles] = useState<Json[]>([]);
  const [present, setPresent] = useState<Set<string>>(new Set());
  const [selected, setSelected] = useState<string[]>([]);
  const [profile, setProfile] = useState<string>("managed");
  const [settings, setSettings] = useState<Json[]>([]);
  const [plan, setPlan] = useState<Json | null>(null);
  const [job, setJob] = useState<Json | null>(null);
  const [readiness, setReadiness] = useState<Record<string, Json>>({});
  const [recall, setRecall] = useState<Json | null>(null);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [resumed, setResumed] = useState(false);

  const pid = project?.id;
  const enabledCaps = useMemo(() => new Set(selected), [selected]);
  // Componentes que a capacidade exige mas que NÃO existem no projeto atual.
  // Vazio = a capacidade é plannável aqui.
  const missingFor = (cap: Json): string[] => (cap.required_components || []).filter((c: string) => !present.has(c));

  // ---- bootstrap de dados + retomada de checkpoint -----------------------
  useEffect(() => {
    (async () => {
      try {
        const projects = await api("/api/v1/projects");
        const list = projects.projects || [];
        const active = list.find((p: Json) => p.id === projects.active) || list[0];
        if (!active) throw new Error("Nenhum projeto aberto. Abra o painel pelo comando harness ui na pasta do projeto.");
        setProject(active);
        const caps = await api("/api/v1/capabilities");
        setCatalog(caps.capabilities || []);
        setProfiles(caps.profiles || []);
        const snap = await api(`/api/v1/projects/${active.id}/snapshot`).catch(() => ({ components: [] }));
        setPresent(new Set((snap.components || []).map((c: Json) => c.id)));
        const check = await api(`/api/v1/projects/${active.id}/onboarding`).catch(() => ({}));
        if (check && (check.selectedCapabilities?.length || check.stage)) {
          setSelected(check.selectedCapabilities || []);
          setProfile(check.profile || "managed");
          setStage(check.stage && STAGES.includes(check.stage) ? check.stage : "A");
          setResumed(true);
        }
      } catch (err: any) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const persist = async (patch: Json) => {
    if (!pid) return;
    const payload = { stage, selectedCapabilities: selected, profile, completedSteps: [], ...patch };
    await api(`/api/v1/projects/${pid}/onboarding`, { method: "POST", body: JSON.stringify(payload) }).catch(() => {});
  };

  const go = async (next: string) => {
    setError(""); setInfo("");
    setStage(next);
    await persist({ stage: next });
  };

  const toggleCap = (id: string) =>
    setSelected(cur => (cur.includes(id) ? cur.filter(c => c !== id) : [...cur, id]));

  // ---- ações por tela -----------------------------------------------------
  const buildPreview = async () => {
    if (!selected.length) { setError("Escolha ao menos uma capacidade."); return; }
    setBusy(true); setError("");
    try {
      const result = await api(`/api/v1/projects/${pid}/capabilities/plan`, {
        method: "POST", body: JSON.stringify({ capabilities: selected, profile }),
      });
      setPlan(result);
      await go("C");
    } catch (err: any) { setError(err.message); } finally { setBusy(false); }
  };

  const runApply = async (planId: string) => {
    try {
      const started = await api(`/api/v1/projects/${pid}/apply`, {
        method: "POST", body: JSON.stringify({ planId }),
      });
      setJob(started);
      for (;;) {
        const current = await api(`/api/v1/jobs/${started.id}`);
        setJob(current);
        if (["completed", "failed"].includes(current.status)) {
          if (current.status === "failed") setError(current.error || "A preparação falhou.");
          else await evaluateReadiness();
          break;
        }
        await new Promise(r => setTimeout(r, 500));
      }
    } catch (err: any) { setError(err.message); } finally { setBusy(false); }
  };

  const prepare = async () => {
    if (!plan?.planId) { setError("Gere a prévia antes de preparar."); return; }
    setBusy(true); setError(""); setJob(null);
    await go("D");
    await runApply(plan.planId);
  };

  // Tentar novamente após uma falha: o apply muta o estado do projeto, então o
  // planId anterior fica obsoleto (o backend rejeita, e está certo). Regeramos
  // o plano (mesma chamada da prévia) e aplicamos com o planId novo.
  const retryPrepare = async () => {
    setBusy(true); setError(""); setJob({ id: "replan", status: "queued", events: [{ phase: "regerando o plano" }] });
    try {
      const fresh = await api(`/api/v1/projects/${pid}/capabilities/plan`, {
        method: "POST", body: JSON.stringify({ capabilities: selected, profile }),
      });
      setPlan(fresh);
      await runApply(fresh.planId);
    } catch (err: any) { setError(err.message); setBusy(false); }
  };

  const evaluateReadiness = async () => {
    const out: Record<string, Json> = {};
    for (const cap of selected) {
      out[cap] = await api(`/api/v1/projects/${pid}/capabilities/${cap}/readiness`).catch((e: any) => ({ status: "blocked", error: e.message }));
    }
    setReadiness(out);
    await go("E");
  };

  const tryRecall = async () => {
    setBusy(true);
    try {
      setRecall(await api(`/api/v1/projects/${pid}/memory/recall`, {
        method: "POST", body: JSON.stringify({ query: "o que é o Harness", kind: "auto", k: 3 }),
      }));
    } catch (err: any) { setRecall({ error: err.message }); } finally { setBusy(false); }
  };

  const loadSettings = async () => {
    try { setSettings((await api(`/api/v1/projects/${pid}/settings`)).fields || []); }
    catch (err: any) { setError(err.message); }
  };

  const saveSecret = async (name: string, value: string) => {
    if (!value) return;
    try { await api(`/api/v1/projects/${pid}/settings`, { method: "POST", body: JSON.stringify({ [name]: value }) }); await loadSettings(); setInfo(`${name} salvo.`); }
    catch (err: any) { setError(err.message); }
  };

  const generate = async (name: string) => {
    try {
      const { value } = await api(`/api/v1/projects/${pid}/secrets/generate`, { method: "POST", body: JSON.stringify({ kind: "hex64" }) });
      await api(`/api/v1/projects/${pid}/settings`, { method: "POST", body: JSON.stringify({ [name]: value }) });
      await loadSettings(); setInfo(`${name} gerado e salvo.`);
    } catch (err: any) { setError(err.message); }
  };

  useEffect(() => { if (pid && stage === "B") loadSettings(); }, [pid, stage]);

  // ---- render -------------------------------------------------------------
  if (loading) return <main className="loading"><div className="spinner" /><p>Carregando modo simples…</p></main>;

  return (
    <main className="page" style={{ maxWidth: 900, margin: "0 auto", padding: "32px 24px" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 8 }}>
        <div>
          <p className="eyebrow">HARNESS · MODO SIMPLES</p>
          <h1 style={{ margin: "4px 0" }}>{STAGE_LABEL[stage]}</h1>
        </div>
        <button type="button" className="linklike" style={{ fontSize: 13 }} onClick={exitToAdvanced}>Ir para o modo avançado →</button>
      </header>
      {project && <p style={{ color: "var(--muted, #4b5563)", marginTop: 0 }}>Projeto: <b>{project.name}</b> <small>({project.path})</small></p>}
      <Stepper stage={stage} />
      {resumed && stage !== "A" && <Banner kind="info" msg="Retomamos de onde você parou." onClose={() => setResumed(false)} />}
      <Banner msg={error} onClose={() => setError("")} />
      <Banner kind="info" msg={info} onClose={() => setInfo("")} />

      {/* A · Objetivo */}
      {stage === "A" && (
        <section>
          <p>O que você quer que o Harness faça? Escolha uma ou mais capacidades.</p>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 12 }}>
            {catalog.map(cap => {
              const on = enabledCaps.has(cap.id);
              const miss = missingFor(cap);
              const blocked = miss.length > 0;
              return (
                <button key={cap.id} onClick={() => !blocked && toggleCap(cap.id)} className="card"
                  aria-pressed={on} disabled={blocked} aria-disabled={blocked}
                  title={blocked ? `Indisponível neste projeto — falta: ${miss.join(", ")}` : ""}
                  style={{ textAlign: "left", cursor: blocked ? "not-allowed" : "pointer", opacity: blocked ? 0.55 : 1,
                           border: on ? "2px solid var(--brand, #2563eb)" : "1px solid var(--line, #d1d5db)", padding: 16 }}>
                  <b>{cap.name || cap.id}</b>
                  <p style={{ color: "var(--muted, #4b5563)", fontSize: 13, margin: "6px 0" }}>{cap.benefit || cap.description || ""}</p>
                  {blocked
                    ? <small style={{ color: "var(--red, #b91c1c)" }}>Requer componente ausente: {miss.join(", ")}</small>
                    : <small style={{ color: "var(--muted, #4b5563)" }}>{(cap.required_components || []).length} componente(s){cap.recommended ? " · recomendado" : ""}</small>}
                </button>
              );
            })}
          </div>
          <div className="button-group" style={{ marginTop: 20 }}>
            <button className="primary" disabled={!selected.length} onClick={() => go("B")}>
              Continuar ({selected.length} selecionada{selected.length === 1 ? "" : "s"})
            </button>
          </div>
        </section>
      )}

      {/* B · Essenciais */}
      {stage === "B" && (
        <section>
          <h2>Como rodar</h2>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(240px,1fr))", gap: 12 }}>
            {(profiles.length ? profiles : [{ id: "managed" }, { id: "hybrid" }, { id: "local-offline" }]).map(p => (
              <button key={p.id} onClick={() => setProfile(p.id)} className="card" aria-pressed={profile === p.id}
                style={{ textAlign: "left", cursor: "pointer", border: profile === p.id ? "2px solid var(--brand, #2563eb)" : "1px solid var(--line, #d1d5db)", padding: 14 }}>
                <b>{p.name || p.id}</b>
                <p style={{ color: "var(--muted, #4b5563)", fontSize: 13, margin: "6px 0 0" }}>{p.description || PROFILE_HELP[p.id] || ""}</p>
              </button>
            ))}
          </div>

          <h2 style={{ marginTop: 24 }}>Credenciais</h2>
          <p style={{ color: "var(--muted, #4b5563)", marginTop: 0 }}>Valores secretos nunca são exibidos — mostramos apenas se já estão configurados.</p>
          <div style={{ display: "grid", gap: 10 }}>
            {settings.filter((f: Json) => f.secret).map((f: Json) => (
              <SecretRow key={f.name} field={f} onSave={saveSecret} onGenerate={generate} />
            ))}
            {!settings.filter((f: Json) => f.secret).length && <p className="empty">Nenhum segredo requerido para este projeto.</p>}
          </div>

          <div className="button-group" style={{ marginTop: 20 }}>
            <button onClick={() => go("A")}>Voltar</button>
            <button className="primary" disabled={busy} onClick={buildPreview}>{busy ? "Gerando prévia…" : "Ver prévia"}</button>
          </div>
        </section>
      )}

      {/* C · Prévia */}
      {stage === "C" && (
        <section>
          <p>Isto é uma <b>prévia</b>. Nada é aplicado até você confirmar.</p>
          {plan && (() => {
            // O resumo precisa refletir o plano REAL: mesmo sem mudanças de estado
            // no components.yaml, a preparação pode criar/atualizar componentes.
            const actions = (plan.changes || []).filter((c: Json) => c.action !== "noop");
            const verb: Record<string, string> = { create: "Criar", update: "Atualizar", delete: "Remover" };
            return (
            <div className="card" style={{ padding: 16 }}>
              <div className="card-title"><h2 style={{ margin: 0 }}>Plano</h2></div>
              <p style={{ color: "var(--muted, #4b5563)" }}>{plan.summary || (plan.plan && plan.plan.summary) || ""}</p>
              <h3 style={{ marginBottom: 6 }}>Mudanças de estado</h3>
              {(plan.specChanges || []).length ? (
                <ul>
                  {plan.specChanges.map((c: Json, i: number) => (
                    <li key={i}>{c.action === "enable" ? "Habilitar" : "Desabilitar"} <code>{c.component}</code></li>
                  ))}
                </ul>
              ) : actions.length
                ? <p className="empty">As capacidades já estão habilitadas no projeto; falta preparar os componentes abaixo.</p>
                : <p className="empty">Nada a habilitar — as capacidades escolhidas já estão prontas.</p>}
              <h3 style={{ marginBottom: 6 }}>O que a preparação vai fazer</h3>
              {actions.length ? (
                <ul style={{ maxHeight: 220, overflow: "auto" }}>
                  {actions.map((c: Json, i: number) => (
                    <li key={i}>{verb[c.action] || c.action} <code>{c.rid}</code>{c.reason ? <small style={{ color: "var(--muted, #4b5563)" }}> — {c.reason}</small> : null}</li>
                  ))}
                </ul>
              ) : <p className="empty">Nenhuma ação necessária — o ambiente já reflete este plano.</p>}
              <h3 style={{ marginBottom: 6 }}>Componentes envolvidos</h3>
              <p><small>{(plan.components || []).join(", ")}</small></p>
            </div>
            );
          })()}
          <div className="button-group" style={{ marginTop: 20 }}>
            <button onClick={() => go("B")}>Voltar</button>
            <button className="primary" disabled={busy} onClick={prepare}>Preparar agora</button>
          </div>
        </section>
      )}

      {/* D · Preparação */}
      {stage === "D" && (
        <section>
          <p>Preparando o ambiente. Você pode fechar e retomar — o progresso fica salvo.</p>
          <div className="card" style={{ padding: 16 }}>
            <div className="card-title"><h2 style={{ margin: 0 }}>Progresso</h2><span aria-live="polite" className={`status ${job?.status || "queued"}`}>{job?.status || "iniciando"}</span></div>
            <ol style={{ maxHeight: 260, overflow: "auto", fontSize: 13, color: "var(--muted, #4b5563)" }}>
              {(job?.events || []).map((e: Json, i: number) => (
                <li key={i}>{e.phase || e.type}{e.component ? ` · ${e.component}` : ""}{e.error ? ` — ${e.error}` : ""}</li>
              ))}
              {!job?.events?.length && <li className="empty">Aguardando o primeiro evento…</li>}
            </ol>
          </div>
          {error && (
            <div className="button-group" style={{ marginTop: 16 }}>
              <button onClick={() => go("C")}>Voltar à prévia</button>
              <button className="primary" disabled={busy} onClick={retryPrepare}>Tentar novamente</button>
            </div>
          )}
        </section>
      )}

      {/* E · Pronto */}
      {stage === "E" && (
        <section>
          <p>Prontidão por capacidade:</p>
          <div style={{ display: "grid", gap: 10 }}>
            {selected.map(cap => {
              const r = readiness[cap] || {};
              const color = r.status === "ready" ? "var(--green, #15803d)" : r.degraded ? "var(--orange, #b45309)" : "var(--red, #b91c1c)";
              const label = r.status === "ready" ? (r.degraded ? "Pronto (degradado)" : "Pronto") : "Bloqueado";
              return (
                <div key={cap} className="card" style={{ padding: 14, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <div>
                    <b>{(catalog.find((c: Json) => c.id === cap) || {}).name || cap}</b>
                    {r.blockers?.length ? <p style={{ color: "var(--muted, #4b5563)", fontSize: 13, margin: "4px 0 0" }}>Falta: {r.blockers.join(", ")}</p> : null}
                  </div>
                  <span style={{ color, fontWeight: 700 }}>{label}</span>
                </div>
              );
            })}
          </div>
          <h3 style={{ marginTop: 20 }}>Primeira consulta</h3>
          <button disabled={busy} onClick={tryRecall}>Testar a memória</button>
          {recall && (
            <div className="card" style={{ padding: 14, marginTop: 10 }}>
              {recall.error ? <p className="empty">{recall.error}</p> :
                <><p style={{ margin: "0 0 6px" }}><small>via {recall.via || recall.kind}</small></p>
                  <ul>{(recall.results || recall.matches || []).slice(0, 3).map((m: Json, i: number) => <li key={i}>{m.text || m.snippet || m.source || JSON.stringify(m)}</li>)}</ul></>}
            </div>
          )}
          <div className="button-group" style={{ marginTop: 20 }}>
            <button className="primary" onClick={() => go("F")}>Adicionar mais capacidades</button>
            <button type="button" className="linklike" style={{ alignSelf: "center", fontSize: 13 }} onClick={exitToAdvanced}>Concluir e ir ao painel</button>
          </div>
        </section>
      )}

      {/* F · Adicionar depois */}
      {stage === "F" && (
        <section>
          <p>Escolha capacidades adicionais. Mostramos só o consumo incremental.</p>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px,1fr))", gap: 12 }}>
            {catalog.filter((c: Json) => !enabledCaps.has(c.id)).map(cap => {
              const miss = missingFor(cap);
              const blocked = miss.length > 0;
              const on = enabledCaps.has(cap.id);
              return (
                <button key={cap.id} onClick={() => !blocked && toggleCap(cap.id)} className="card"
                  aria-pressed={on} disabled={blocked} aria-disabled={blocked}
                  title={blocked ? `Indisponível neste projeto — falta: ${miss.join(", ")}` : ""}
                  style={{ textAlign: "left", cursor: blocked ? "not-allowed" : "pointer", opacity: blocked ? 0.55 : 1,
                           border: on ? "2px solid var(--brand, #2563eb)" : "1px solid var(--line, #d1d5db)", padding: 16 }}>
                  <b>{cap.name || cap.id}</b>
                  <p style={{ color: "var(--muted, #4b5563)", fontSize: 13, margin: "6px 0" }}>{cap.benefit || cap.description || ""}</p>
                  {blocked
                    ? <small style={{ color: "var(--red, #b91c1c)" }}>Requer componente ausente: {miss.join(", ")}</small>
                    : <small style={{ color: "var(--muted, #4b5563)" }}>+{(cap.required_components || []).length} componente(s)</small>}
                </button>
              );
            })}
          </div>
          <div className="button-group" style={{ marginTop: 20 }}>
            <button onClick={() => go("E")}>Voltar</button>
            <button className="primary" disabled={busy} onClick={buildPreview}>Ver prévia do que falta</button>
          </div>
        </section>
      )}
    </main>
  );
}

function SecretRow({ field, onSave, onGenerate }: { field: Json; onSave: (n: string, v: string) => void; onGenerate: (n: string) => void }) {
  const [value, setValue] = useState("");
  const generatable = /KEY|SECRET|SALT|ENCRYPTION/.test(field.name) && field.name.includes("LANGFUSE");
  return (
    <div className="card" style={{ padding: 12, display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
      <div style={{ flex: 1, minWidth: 180 }}>
        <b style={{ fontSize: 13 }}>{field.name}</b>
        <div><small style={{ color: field.configured ? "var(--green, #15803d)" : "var(--red, #b91c1c)" }}>{field.configured ? "configurado" : "não configurado"}</small></div>
      </div>
      <input type="password" value={value} placeholder="novo valor" onChange={e => setValue(e.target.value)}
        style={{ flex: 1, minWidth: 160 }} aria-label={`Novo valor para ${field.name}`} />
      <button onClick={() => { onSave(field.name, value); setValue(""); }} disabled={!value}>Salvar</button>
      {generatable && <button onClick={() => onGenerate(field.name)}>Gerar</button>}
    </div>
  );
}
