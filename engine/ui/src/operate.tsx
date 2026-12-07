// Página "Operar": subir a stack, quadro de tarefas, despachante, modelos e custos, agentes.
// Toda ação com custo ou execução pede confirmação; chaves nunca aparecem (o backend não as envia).
import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

type Json = Record<string, any>;
type Tab = "Início" | "Quadro" | "Despachante" | "Modelos e custos" | "Agentes";
const tabs: Tab[] = ["Início", "Quadro", "Despachante", "Modelos e custos", "Agentes"];
const columns = ["novo", "pronto", "aguardando-aprovacao", "executando", "feito", "falhou", "cancelado"];
const columnLabels: Record<string, string> = {
  novo: "Novo", pronto: "Pronto", "aguardando-aprovacao": "Aguardando aprovação", executando: "Executando",
  feito: "Feito", falhou: "Falhou", cancelado: "Cancelado",
};

async function api(path: string, options: RequestInit = {}) {
  const response = await fetch(path, { credentials: "same-origin", headers: { "Content-Type": "application/json", ...(options.headers || {}) }, ...options });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || "Falha na operação");
  return body;
}
const post = (path: string, body: Json = {}) => api(path, { method: "POST", body: JSON.stringify(body) });
const money = (value: any) => `US$ ${Number(value || 0).toFixed(4)}`;

export function ApprovalsBadge({ projectId, onOpen }: { projectId: string; onOpen: () => void }) {
  const summary = useQuery({ queryKey: ["ops-summary", projectId], queryFn: () => api(`/api/v1/projects/${projectId}/ops/summary`), enabled: !!projectId, refetchInterval: 10000 });
  const count = summary.data?.approvals || 0;
  return <button className={count ? "warning-button" : ""} onClick={onOpen} title="Cartões aguardando aprovação">Aprovações: {count}</button>;
}

export function OperatePage({ projectId, data, filter, onFilter, onPlan, watch, notify }: {
  projectId: string; data: Json; filter: string; onFilter: (status: string) => void; onPlan: () => void;
  watch: (job: Json) => Promise<Json>; notify: (text: string) => void;
}) {
  const [tab, setTab] = useState<Tab>(filter ? "Quadro" : "Início");
  return <section className="page" data-tour="operate">
    <div className="page-heading"><div><p className="eyebrow">OPERAR O HARNOS</p><h1>Suba a stack, distribua trabalho e acompanhe custos.</h1><p>Ações que executam ou custam dinheiro pedem confirmação. Chaves nunca aparecem no painel.</p></div></div>
    <div className="button-group ops-tabs">{tabs.map(item => <button key={item} className={tab === item ? "primary" : ""} onClick={() => setTab(item)}>{item}</button>)}</div>
    {tab === "Início" && <StartTab projectId={projectId} data={data} onPlan={onPlan} notify={notify} />}
    {tab === "Quadro" && <BoardTab projectId={projectId} filter={filter} onFilter={onFilter} notify={notify} />}
    {tab === "Despachante" && <DispatcherTab projectId={projectId} watch={watch} notify={notify} />}
    {tab === "Modelos e custos" && <ModelsTab projectId={projectId} notify={notify} />}
    {tab === "Agentes" && <AgentsTab projectId={projectId} notify={notify} />}
  </section>;
}

function StartTab({ projectId, data, onPlan, notify }: { projectId: string; data: Json; onPlan: () => void; notify: (t: string) => void }) {
  const [checks, setChecks] = useState<Json[] | null>(null);
  const runDoctor = async () => { try { setChecks(await post(`/api/v1/projects/${projectId}/doctor`)); } catch (err: any) { notify(err.message); } };
  const fails = (checks || []).filter(item => item.status === "fail");
  const components: Json[] = (data?.components || []).filter((item: Json) => item.enabled);
  const notActive = components.filter(item => item.operationalState !== "active");
  return <div className="ops-steps">
    <section className="card"><div className="card-title"><h2>1. Diagnóstico (doctor)</h2><button className="primary" onClick={runDoctor}>Rodar doctor</button></div>
      {checks ? <>{checks.map(item => <div className="check" key={item.name}><b className={`ops-status ${item.status}`}>{item.status.toUpperCase()}</b><span>{item.name}</span><small>{item.detail}</small></div>)}<p>{fails.length ? `Falta resolver: ${fails.map(item => item.name).join(", ")}` : "Nenhuma falha. Pode gerar o plano."}</p></> : <p className="empty">Confere Docker, segredos, portas, arquivos e disco.</p>}</section>
    <section className="card"><div className="card-title"><h2>2. Plano e 3. aplicar</h2><button className="primary" onClick={onPlan}>Gerar plano</button></div><p>O plano abre na bandeja de baixo. "Confirmar e aplicar" sobe o que falta (nunca remove volumes).</p><span>{data?.plan?.summary}</span></section>
    <section className="card"><div className="card-title"><h2>4. Status</h2></div>{components.map(item => <div className="check" key={item.id}><b className={`ops-status ${item.operationalState === "active" ? "ok" : "warn"}`}>{item.operationalState}</b><span>{item.id}</span><small>{item.stateReason || item.health}</small></div>)}<p>{notActive.length ? `Ainda não ativos: ${notActive.map(item => item.id).join(", ")}` : "Tudo o que está habilitado está ativo."}</p></section>
  </div>;
}

const emptyCard = { titulo: "", objetivo: "", pronto_quando: "", insumos: "", executor: "claude-code", pasta: ".", classe_dado: "publico", teto_usd: "0.5", requer_aprovacao: true };

function BoardTab({ projectId, filter, onFilter, notify }: { projectId: string; filter: string; onFilter: (s: string) => void; notify: (t: string) => void }) {
  const query = useQueryClient();
  const tasks = useQuery({ queryKey: ["tasks", projectId], queryFn: () => api(`/api/v1/projects/${projectId}/tasks`), refetchInterval: 5000 });
  const [form, setForm] = useState<Json>(emptyCard); const [open, setOpen] = useState<Json | null>(null);
  const refresh = () => { query.invalidateQueries({ queryKey: ["tasks", projectId] }); query.invalidateQueries({ queryKey: ["ops-summary", projectId] }); };
  const create = async () => { try { const card = await post(`/api/v1/projects/${projectId}/tasks`, form); notify(`${card.id} criado.`); setForm(emptyCard); refresh(); } catch (err: any) { notify(err.message); } };
  const act = async (id: string, action: string) => {
    if (action === "cancel" && !confirm(`Cancelar o cartão ${id}?`)) return;
    try { await post(`/api/v1/projects/${projectId}/tasks/${id}/${action}`); refresh(); if (open?.id === id) setOpen(await api(`/api/v1/projects/${projectId}/tasks/${id}`)); } catch (err: any) { notify(err.message); }
  };
  const show = async (id: string) => { try { setOpen(await api(`/api/v1/projects/${projectId}/tasks/${id}`)); } catch (err: any) { notify(err.message); } };
  const cards: Json[] = tasks.data?.cards || [];
  const visible = filter ? [filter] : columns;
  const set = (key: string) => (event: any) => setForm({ ...form, [key]: event.target.type === "checkbox" ? event.target.checked : event.target.value });
  return <>
    {filter && <p className="notice-inline">Filtro: {columnLabels[filter]} <button onClick={() => onFilter("")}>Ver todas as colunas</button></p>}
    <div className="kanban">{visible.map(status => <div className="kanban-col" key={status}><h3>{columnLabels[status]} <small>{cards.filter(c => c.status === status).length}</small></h3>
      {cards.filter(card => card.status === status).map(card => <article className="kanban-card" key={card.id}>
        <button className="text-button" onClick={() => show(card.id)}><b>{card.id}</b> {card.titulo}</button>
        <small>{card.executor} · {card.classe_dado} · {money(card.custo_usd)} de {Number(card.teto_usd).toFixed(2)}</small>
        {card.motivo && <small className="warning">{card.motivo}</small>}
        <div className="button-group">
          {status === "aguardando-aprovacao" && <button className="primary" onClick={() => act(card.id, "approve")}>Aprovar</button>}
          {status === "falhou" && <button onClick={() => act(card.id, "retry")}>Voltar para pronto</button>}
          {!["feito", "cancelado", "executando"].includes(status) && <button className="danger" onClick={() => act(card.id, "cancel")}>Cancelar</button>}
        </div></article>)}
    </div>)}</div>
    <div className="split-grid">
      <section className="card"><h2>Novo cartão</h2>
        <label>Título<input value={form.titulo} onChange={set("titulo")} /></label>
        <label>Objetivo<textarea value={form.objetivo} onChange={set("objetivo")} /></label>
        <label>Pronto quando (um por linha)<textarea value={form.pronto_quando} onChange={set("pronto_quando")} /></label>
        <label>Insumos (caminhos, um por linha)<textarea value={form.insumos} onChange={set("insumos")} /></label>
        <label>Executor<select value={form.executor} onChange={set("executor")}><option>claude-code</option><option>codex</option><option>script</option></select></label>
        {form.executor === "script" && <label>Script permitido<input value={form.script || ""} onChange={set("script")} /></label>}
        <label>Pasta<input value={form.pasta} onChange={set("pasta")} /></label>
        <label>Classe do dado<select value={form.classe_dado} onChange={set("classe_dado")}><option>publico</option><option>privado</option></select></label>
        <label>Teto (US$)<input type="number" step="0.1" min="0" value={form.teto_usd} onChange={set("teto_usd")} /></label>
        <label className="checkbox"><input type="checkbox" checked={form.requer_aprovacao} onChange={set("requer_aprovacao")} />Requer aprovação antes de executar</label>
        <button className="primary" disabled={!form.titulo} onClick={create}>Criar cartão</button>
      </section>
      <section className="card"><h2>Detalhe</h2>{open ? <>
        <h3>{open.id}: {open.titulo}</h3><p>{open.objetivo}</p>
        <dl><dt>Status</dt><dd>{columnLabels[open.status]}</dd><dt>Custo</dt><dd>{money(open.custo_usd)} de US$ {Number(open.teto_usd).toFixed(2)}</dd><dt>Tentativas</dt><dd>{open.tentativas} de {open.max_tentativas}</dd><dt>Pasta</dt><dd>{open.pasta}</dd></dl>
        {(open.pronto_quando || []).length > 0 && <><b>Pronto quando</b><ul>{open.pronto_quando.map((item: string) => <li key={item}>{item}</li>)}</ul></>}
        <b>Histórico</b><ul>{(open.historico || []).map((line: string, index: number) => <li key={index}>{line}</li>)}</ul>
        {(open.execucoes || []).length > 0 && <><b>Execuções</b><table><thead><tr><th>#</th><th>Duração</th><th>Custo</th><th>Saída</th></tr></thead><tbody>{open.execucoes.map((run: Json) => <tr key={run.tentativa}><td>{run.tentativa}</td><td>{run.duracao_s}s</td><td>{run.custo_usd == null ? "não informado" : money(run.custo_usd)}</td><td>{run.codigo_saida}</td></tr>)}</tbody></table></>}
      </> : <p className="empty">Clique num cartão para ver histórico e custo.</p>}</section>
    </div>
  </>;
}

function DispatcherTab({ projectId, watch, notify }: { projectId: string; watch: (job: Json) => Promise<Json>; notify: (t: string) => void }) {
  const query = useQueryClient();
  const state = useQuery({ queryKey: ["dispatcher", projectId], queryFn: () => api(`/api/v1/projects/${projectId}/dispatcher`), refetchInterval: 5000 });
  const d = state.data || {};
  const refresh = () => { query.invalidateQueries({ queryKey: ["dispatcher", projectId] }); query.invalidateQueries({ queryKey: ["tasks", projectId] }); };
  const toggle = async () => {
    try {
      if (d.running) await post(`/api/v1/projects/${projectId}/dispatcher/stop`);
      else { if (!confirm("Ligar o despachante? Ele executa cartões prontos e pode gastar até o teto de cada cartão.")) return; await post(`/api/v1/projects/${projectId}/dispatcher/start`, { confirm: true, intervalo: 60 }); }
      refresh();
    } catch (err: any) { notify(err.message); }
  };
  const step = async () => {
    if (!confirm("Rodar um passo agora? Se houver cartão pronto, ele será executado (com custo).")) return;
    try { const job = await watch(await post(`/api/v1/projects/${projectId}/dispatcher/step`, { confirm: true })); const r = job.result || {}; notify(r.action === "idle" ? "Nenhum cartão para executar." : `${r.action} ${r.cardId || ""} ${r.detail || ""}`); refresh(); } catch (err: any) { notify(err.message); }
  };
  return <div className="split-grid">
    <section className="card"><div className="card-title"><h2>Despachante</h2><b className={`ops-status ${d.running ? "ok" : "warn"}`}>{d.running ? "LIGADO" : "DESLIGADO"}</b></div>
      <p>Modo: {d.mode || "-"}{d.pid ? ` (pid ${d.pid})` : ""}. {d.systemdInstalado ? "Usa a unidade systemd de usuário." : "Roda como processo filho do painel (para junto com ele)."}</p>
      <div className="button-group"><button className={d.running ? "danger" : "primary"} onClick={toggle}>{d.running ? "Desligar" : "Ligar"}</button><button onClick={step}>Rodar um passo agora</button></div>
      <h3>Agenda</h3>{(d.agenda || []).length ? <table><thead><tr><th>Entrada</th><th>Cron</th><th>Próxima</th></tr></thead><tbody>{d.agenda.map((item: Json) => <tr key={item.id}><td>{item.titulo || item.id}</td><td>{item.cron}</td><td>{item.proxima ? new Date(item.proxima).toLocaleString() : item.erro}</td></tr>)}</tbody></table> : <p className="empty">Sem entradas em ledger/agenda.yaml.</p>}
    </section>
    <section className="card"><h2>Últimas execuções</h2>{(d.runs || []).length ? <table><thead><tr><th>Cartão</th><th>Executor</th><th>Duração</th><th>Custo</th><th>Saída</th></tr></thead><tbody>{d.runs.map((run: Json, index: number) => <tr key={index}><td>{run.cartao}</td><td>{run.executor}</td><td>{run.duracao_s}s</td><td>{run.custo_usd == null ? "não informado" : money(run.custo_usd)}</td><td>{run.codigo_saida}{run.erro ? " (erro)" : ""}</td></tr>)}</tbody></table> : <p className="empty">Nenhuma execução ainda.</p>}</section>
  </div>;
}

function ModelsTab({ projectId, notify }: { projectId: string; notify: (t: string) => void }) {
  const models = useQuery({ queryKey: ["models", projectId], queryFn: () => api(`/api/v1/projects/${projectId}/models`) });
  const [phrase, setPhrase] = useState("Responda só: ok"); const [result, setResult] = useState<Json | null>(null); const [busy, setBusy] = useState("");
  const m = models.data || {};
  const test = async (alias: string) => {
    if (!confirm(`Chamar o apelido "${alias}" com a frase de teste?`)) return;
    setBusy(alias); try { setResult(await post(`/api/v1/projects/${projectId}/models/${alias}/test`, { confirm: true, frase: phrase })); } catch (err: any) { notify(err.message); } finally { setBusy(""); }
  };
  return <div className="split-grid">
    <section className="card"><div className="card-title"><h2>Apelidos</h2><b className={`ops-status ${m.gatewayNoAr ? "ok" : "warn"}`}>{m.gatewayNoAr ? "GATEWAY NO AR" : "GATEWAY FORA"}</b></div>
      {m.erro && <p className="warning">{m.erro} (mostrando o litellm.yaml)</p>}
      <label>Frase de teste<input value={phrase} onChange={event => setPhrase(event.target.value)} /></label>
      <table><thead><tr><th>Apelido</th><th>Modelo</th><th>Onde</th><th>Tags</th><th></th></tr></thead><tbody>{(m.apelidos || []).map((item: Json) => <tr key={item.apelido}><td>{item.apelido}</td><td>{item.modelo}</td><td>{item.local == null ? "?" : item.local ? "local" : "API"}</td><td>{(item.tags || []).join(", ")}</td><td><button disabled={!m.gatewayNoAr || !!busy} onClick={() => test(item.apelido)}>{busy === item.apelido ? "…" : "Testar"}</button></td></tr>)}</tbody></table>
      {result && <div className="recall"><b>{result.apelido}</b> <small>{result.latenciaMs} ms · chave {result.chave}</small><pre>{result.resposta}</pre></div>}
    </section>
    <section className="card"><h2>Chaves por cliente</h2>{m.erroChaves && <p className="warning">{m.erroChaves}</p>}
      {(m.chaves || []).length ? <table><thead><tr><th>Cliente</th><th>Gasto</th><th>Teto</th><th>Período</th></tr></thead><tbody>{m.chaves.map((key: Json) => <tr key={key.key_alias}><td>{key.key_alias}</td><td>{money(key.spend)}</td><td>{key.max_budget == null ? "sem teto" : `US$ ${key.max_budget}`}</td><td>{key.budget_duration || "-"}</td></tr>)}</tbody></table> : <p className="empty">{m.gatewayNoAr ? "Nenhuma chave. Crie com: harness keys create" : "Suba o gateway para ver as chaves."}</p>}
      <small>O valor das chaves nunca é exibido. No perfil local o gasto fica em zero.</small>
    </section>
  </div>;
}

function AgentsTab({ projectId, notify }: { projectId: string; notify: (t: string) => void }) {
  const agents = useQuery({ queryKey: ["agents", projectId], queryFn: () => api(`/api/v1/projects/${projectId}/agents`) });
  const enable = async (id: string) => {
    try {
      const plan = await post(`/api/v1/projects/${projectId}/plan`, { intent: "enable-component", target: id });
      if (plan.blockers?.length) { notify(`Antes de ligar ${id}: ${plan.blockers.map((b: Json) => b.name || b.detail).join("; ")}`); return; }
      if (!confirm(`Ligar ${id}? ${plan.summary}`)) return;
      await post(`/api/v1/projects/${projectId}/apply`, { planId: plan.planId });
      notify(`Aplicação de ${id} iniciada. Acompanhe em Operações.`);
    } catch (err: any) { notify(err.message); }
  };
  return <section className="card"><h2>Agentes e peças das fases 4 a 6</h2>
    <table><thead><tr><th>Componente</th><th>Estado</th><th>O que falta para ligar</th><th></th></tr></thead><tbody>{(agents.data?.agentes || []).map((item: Json) => <tr key={item.id}><td><b>{item.id}</b><br/><small>{item.papel}</small></td><td><b className={`ops-status ${item.estado === "rodando" ? "ok" : item.estado === "habilitado" ? "info" : "warn"}`}>{item.estado}</b></td><td>{item.falta?.length ? <ul>{item.falta.map((f: string) => <li key={f}>{f}</li>)}</ul> : "-"}</td><td>{item.estado === "desligado" && <button disabled={item.falta?.length > 0} title={item.falta?.length ? "Resolva o que falta primeiro" : ""} onClick={() => enable(item.id)}>Ligar</button>}</td></tr>)}</tbody></table>
    <small>Ligar usa o fluxo de sempre: plano, confirmação e aplicação. Nada é instalado sem você confirmar.</small>
  </section>;
}
