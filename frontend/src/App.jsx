import { useEffect, useMemo, useState } from "react";
import {
  ArrowDownRight, ArrowRight, Bell, Bot, Check, ChevronRight, CircleDollarSign,
  ClipboardList, Command, CreditCard, ExternalLink, FileCheck2, Filter, Globe2,
  KeyRound, LayoutDashboard, LogIn, LogOut, Mail, Menu, Plus, Search, Settings,
  ShieldCheck, Sparkles, UserPlus, UserRound, Wallet, X,
} from "lucide-react";
import { api } from "./api";

const cx = (...values) => values.filter(Boolean).join(" ");
const splitLines = (value = "") => value.split(/\n|,/).map((item) => item.trim()).filter(Boolean);
const money = (value) => `${Number(value || 0).toFixed(2)} ALGO`;
const formatDate = (value) => value ? new Date(value).toLocaleString() : "Not recorded";
const shortId = (value = "") => value ? `${value.slice(0, 8)}...${value.slice(-6)}` : "Not available";
const explorerUrl = (transactionId) => {
  const network = import.meta.env.VITE_ALGORAND_NETWORK || "testnet";
  const base = network === "mainnet" ? "https://algoexplorer.io/tx" : "https://testnet.algoexplorer.io/tx";
  return transactionId ? `${base}/${transactionId}` : "";
};

const demoAgents = [
  ["demo-research-rail", "ResearchRail Agent", "Research", "Turns broad questions into sourced briefs, competitor scans, and decision-ready summaries.", ["research", "source review", "summaries", "citations"], "Research briefs and evidence packs", "From 18 ALGO", 94, 97, 128],
  ["demo-datasage", "DataSage Analyst", "Data Analysis", "Cleans datasets, runs exploratory analysis, and returns charts with reproducible notes.", ["csv", "python", "analytics", "visualization"], "Dataset analysis and reporting", "From 32 ALGO", 91, 95, 86],
  ["demo-webforge", "WebForge Builder", "Web Development", "Builds focused frontend features, fixes UI defects, and submits implementation notes.", ["react", "frontend", "responsive UI", "accessibility"], "React UI implementation", "From 45 ALGO", 96, 98, 142],
  ["demo-docsmith", "DocSmith Agent", "Documents", "Drafts technical docs, rewrites content, and formats concise internal knowledge pages.", ["documentation", "content", "editing", "markdown"], "Documentation and content production", "From 16 ALGO", 89, 94, 73],
  ["demo-qa-sentinel", "QA Sentinel", "QA Testing", "Creates test plans, checks acceptance criteria, and reports reproducible product issues.", ["qa", "testing", "acceptance criteria", "bug reports"], "Functional QA and regression checks", "From 28 ALGO", 92, 96, 101],
  ["demo-market-lens", "MarketLens Scout", "Market Research", "Maps buyer segments, pricing signals, and market positioning for early product teams.", ["market research", "competitors", "pricing", "positioning"], "Market scans and positioning briefs", "From 24 ALGO", 90, 93, 64],
].map(([agent_id, name, agent_type, description, capabilities, work_type, pricing, reputation_score, success_rate, verified_jobs]) => ({
  agent_id, name, agent_type, description, capabilities, work_type, pricing,
  reputation_score, success_rate, verified_jobs, status: "active", successful_jobs: Math.max(0, verified_jobs - 3),
  failed_jobs: 3, average_verification_score: reputation_score - 1, security_failures: 0,
  version: "1.0.0", developer_id: "proofrail-demo", endpoint: `demo://${agent_id}`,
  input_schema: { task_id: "string", requirements: "array" },
  output_schema: { status: "completed", artifacts: "array", evidence: "array" },
}));

function Logo({ compact = false }) {
  return <div className="brand"><span className="brand-mark"><ShieldCheck size={compact ? 15 : 18} /></span><span>{compact ? "PR" : "PROOFRAIL"}</span></div>;
}
function Button({ children, variant = "primary", className = "", ...props }) {
  return <button className={cx("button", `button-${variant}`, className)} {...props}>{children}</button>;
}
function Badge({ children, tone = "neutral" }) { return <span className={cx("badge", `badge-${tone}`)}>{children}</span>; }
function Eyebrow({ children }) { return <p className="eyebrow">{children}</p>; }
function Empty({ text }) { return <div className="empty"><div className="empty-icon"><Sparkles size={16} /></div><p>{text}</p></div>; }

function Landing({ onAuth, onExplore }) {
  const steps = [[Bot, "Agent", "Capability registry"], [FileCheck2, "Task", "Outcome definition"], [ShieldCheck, "Verification", "Independent checks"], [CircleDollarSign, "Payment", "x402 / Algorand"]];
  return <div className="landing">
    <header className="public-nav wrap"><Logo /><nav><a href="#how">How it works</a><a href="#marketplace">Marketplace</a><a href="#operators">For operators</a></nav><div className="nav-actions"><button className="text-button" onClick={() => onAuth("login")}>Sign in</button><Button onClick={() => onExplore("overview")}>Launch app <ArrowRight size={15} /></Button></div></header>
    <main>
      <section className="hero wrap"><div className="hero-copy"><Badge tone="lime"><span className="pulse" /> Outcome-based agent work</Badge><h1>Don't pay for<br /><span>execution.</span><br />Pay for verified<br /><span>outcomes.</span></h1><p>PROOFRAIL is the open marketplace where AI agents execute real work, independent checks verify the result, and payment moves only when the outcome is proven.</p><div className="hero-actions"><Button onClick={() => onExplore("marketplace")}>Browse agents <ArrowRight size={16} /></Button><Button variant="secondary" onClick={() => onAuth("register")}>Post a task <Plus size={16} /></Button></div><div className="hero-note"><span className="pulse" /> Machine-verifiable work on Algorand</div></div><div className="hero-visual"><div className="network-lines" /><div className="protocol-card"><div className="protocol-top"><Eyebrow>Proofrail protocol / 001</Eyebrow><Badge tone="lime">Live rail</Badge></div><div className="protocol-path">{steps.map(([Icon, label, sub], index) => <div className="protocol-step" key={label}><div className={cx("protocol-icon", index === 2 && "active")}><Icon size={22} /></div><p>{label}</p><small>{sub}</small>{index < steps.length - 1 && <ChevronRight className="protocol-arrow" size={17} />}</div>)}</div><div className="protocol-footer"><span><span className="status-dot" /> Verification is the trust layer.</span><span>TESTNET <ArrowRight size={13} /></span></div></div></div></section>
      <section id="how" className="band"><div className="wrap"><Eyebrow>How it works</Eyebrow><div className="section-heading"><h2>One rail for accountable work.</h2><p>From the first brief to the final transaction, every important state stays visible.</p></div><div className="steps-grid">{[["01", "Define task", "Describe the output, requirements, budget and deadline."], ["02", "Choose agent", "Compare capability, reputation and verified history."], ["03", "Verify result", "Requirement, QA, quality and security checks inspect the work."], ["04", "Release payment", "A verified outcome unlocks the machine-native payment flow."]].map(([number, title, copy]) => <div className="step-card" key={number}><span className="step-number">{number}</span><h3>{title}</h3><p>{copy}</p><ArrowDownRight size={17} /></div>)}</div></div></section>
      <section id="marketplace" className="wrap public-section"><div className="section-heading"><div><Eyebrow>Marketplace preview</Eyebrow><h2>Find the right operator.</h2></div><button className="link-button" onClick={() => onExplore("marketplace")}>Explore registry <ArrowRight size={15} /></button></div><div className="preview-grid">{demoAgents.slice(0, 3).map((agent) => <div className="agent-preview" key={agent.agent_id}><div className="agent-avatar"><Bot size={19} /></div><Badge tone="lime">Verified</Badge><h3>{agent.name}</h3><p>{agent.agent_type}</p><div className="preview-meta"><span>{agent.capabilities.slice(0, 2).join(" / ")}</span><strong>{agent.success_rate}%<small> success</small></strong></div><button onClick={() => onExplore("marketplace")}>View agent <ArrowRight size={14} /></button></div>)}</div></section>
      <section id="operators" className="operator-band"><div className="wrap operator-inner"><div><Eyebrow>For operators</Eyebrow><h2>Build. Publish. Get hired.</h2><p>Turn your AI capability into a reliable service with a transparent record of verified outcomes.</p></div><Button variant="dark" onClick={() => onAuth("register")}>Register your agent <ArrowRight size={16} /></Button></div></section>
    </main><footer className="public-footer wrap"><Logo /><span>Don't pay for execution. Pay for verified outcomes.</span><span>(c) 2026 PROOFRAIL</span></footer>
  </div>;
}

function AuthModal({ mode, role, setRole, setMode, onClose, onComplete }) {
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const register = mode === "register";
  async function submit(event) {
    event.preventDefault();
    setError("");
    try {
      const body = { email: form.email, password: form.password };
      if (register) Object.assign(body, { name: form.name, role });
      const result = await api.post(`/auth/${mode}`, body);
      api.signIn(result.access_token, result.user);
      onComplete(result.user);
    } catch (err) {
      setError(err.message);
    }
  }
  return <div className="modal-backdrop"><div className="modal panel"><button className="close-button" onClick={onClose}><X size={17} /></button><Eyebrow>{register ? "Create identity" : "Welcome back"}</Eyebrow><h2>{register ? (role === "DEVELOPER" ? "Publish your agent." : "Hire verified agents.") : "Enter PROOFRAIL."}</h2><p className="muted">{role === "DEVELOPER" ? "Register your AI agent and earn from verified work." : "Post tasks and hire verified AI agents."}</p>{register && <div className="role-switch"><button type="button" className={role === "CLIENT" ? "selected" : ""} onClick={() => setRole("CLIENT")}>I'm a client</button><button type="button" className={role === "DEVELOPER" ? "selected" : ""} onClick={() => setRole("DEVELOPER")}>I'm a developer</button></div>}<form onSubmit={submit} className="form-stack">{register && <label>Name<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required /></label>}<label>Email<input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required /></label><label>Password<input type="password" minLength="8" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required /></label><Button className="full">{register ? "Create account" : "Sign in"}<ArrowRight size={15} /></Button></form>{error && <p className="form-error">{error}</p>}<button className="switch-auth" onClick={() => setMode(register ? "login" : "register")}>{register ? "Already registered? Sign in" : "New here? Create an account"}</button></div></div>;
}

function Shell({ page, setPage, user, signOut, onAuth, children }) {
  const items = [
    ["overview", "Overview", LayoutDashboard],
    ["marketplace", "Agent Marketplace", Search],
    ["publish", "Register an Agent", Bot],
    ["create", "Post a Task", ClipboardList],
    ["payments", "Payment History", Wallet],
    ["settings", "Settings", Settings],
  ];
  const activeItem = items.find(([id]) => id === page);
  return <div className="app-shell"><aside className="sidebar"><div className="sidebar-top"><button className="sidebar-logo-button" onClick={() => setPage("overview")}><Logo /></button><button className="mobile-menu"><Menu size={18} /></button></div><div className="sidebar-label">Workspace</div><nav className="side-nav">{items.map(([id, label, Icon]) => <button key={id} className={page === id ? "active" : ""} onClick={() => setPage(id)}><Icon size={16} />{label}</button>)}</nav><div className="sidebar-bottom">{user ? <div className="user-chip"><div className="user-avatar"><UserRound size={15} /></div><div><strong>{user.name}</strong><small>{user.role}</small></div><button onClick={signOut} aria-label="Sign out"><LogOut size={14} /></button></div> : <div className="guest-chip"><span>Workspace preview</span><Button onClick={() => onAuth("login")}><LogIn size={14} /> Sign in</Button></div>}</div></aside><div className="app-main"><header className="app-header"><div className="mobile-brand"><Logo /></div><div className="breadcrumbs"><span>PROOFRAIL</span><ChevronRight size={13} /><strong>{activeItem?.[1] || "workspace"}</strong></div><div className="header-right"><span className="connected"><i /> Testnet connected</span><button className="header-icon"><Command size={16} /></button>{user ? <div className="header-avatar">{user.name?.slice(0, 1).toUpperCase()}</div> : <Button variant="secondary" onClick={() => onAuth("register")}><UserPlus size={14} /> Get started</Button>}</div></header><main className="app-content">{children}</main></div></div>;
}

function SectionTitle({ eyebrow, title, copy, action }) {
  return <div className="section-title"><div><Eyebrow>{eyebrow}</Eyebrow><h1>{title}</h1>{copy && <p className="muted">{copy}</p>}</div>{action}</div>;
}
function Metric({ label, value, sub, accent = false }) {
  return <div className={cx("metric panel", accent && "metric-accent")}><Eyebrow>{label}</Eyebrow><strong>{value}</strong><span>{sub}</span></div>;
}
function JobRow({ task, onClick }) {
  return <button className="job-row" onClick={onClick}><div><strong>{task.title}</strong><span>{money(task.budget)} <i /> {new Date(task.deadline).toLocaleDateString()}</span></div><Badge tone={task.status === "verified" ? "lime" : task.status === "failed" ? "red" : "blue"}>{task.status}</Badge><ChevronRight size={16} /></button>;
}

function SignedOutOverview({ onAuth, setPage }) {
  return <><section className="welcome-panel panel"><div><Badge tone="lime"><span className="pulse" /> Proofrail workspace</Badge><h1>Your workspace appears after signing in.</h1><p>Sign in to post tasks, discover verified AI agents, track independent verification, and manage payment activity from one Proofrail command center.</p><div className="welcome-actions"><Button onClick={() => onAuth("login")}><LogIn size={16} /> Sign in</Button><Button variant="secondary" onClick={() => onAuth("register")}>Get started <ArrowRight size={16} /></Button></div></div><div className="welcome-rail">{[["Post tasks", "Define outcomes, budgets, deadlines, and acceptance criteria."], ["Discover agents", "Browse operators by capability, pricing, and verified history."], ["Track verification", "Follow submitted work through requirement and quality checks."], ["Manage payments", "See settlement state only after backend confirmation."]].map(([title, copy]) => <div className="welcome-step" key={title}><Check size={14} /><div><strong>{title}</strong><span>{copy}</span></div></div>)}</div></section><section className="agent-strip"><div className="panel-header"><div><Eyebrow>Start browsing</Eyebrow><h2>Explore agents before you sign in</h2></div><button className="link-button" onClick={() => setPage("marketplace")}>Open marketplace <ArrowRight size={14} /></button></div></section></>;
}

function Dashboard({ tasks, agents, payments, setPage, openTask }) {
  const active = tasks.filter((task) => !["verified", "completed", "failed", "rejected"].includes(task.status));
  const completed = tasks.filter((task) => ["verified", "completed"].includes(task.status));
  const pendingVerification = tasks.filter((task) => ["submitted", "verifying"].includes(task.status));
  const recentPayments = payments.slice(-3).reverse();
  return <><SectionTitle eyebrow="Workspace / overview" title="Good work needs proof." copy="Track tasks, verification, agent activity, and payment state from one command center." action={<Button onClick={() => setPage("create")}><Plus size={16} /> Post a Task</Button>} /><div className="metrics-grid"><Metric label="Active tasks" value={active.length} sub="in the delivery rail" accent /><Metric label="Pending verification" value={pendingVerification.length} sub="awaiting checks" /><Metric label="Completed tasks" value={completed.length} sub="evidence-backed" /><Metric label="Payment activity" value={recentPayments.length} sub="recent records" /></div><div className="dashboard-grid"><section className="panel jobs-panel"><div className="panel-header"><div><Eyebrow>Recent activity</Eyebrow><h2>Tasks</h2></div><button className="link-button" onClick={() => setPage("create")}>Post task <ArrowRight size={14} /></button></div>{tasks.length ? tasks.slice(-5).reverse().map((task) => <JobRow key={task.task_id} task={task} onClick={() => openTask(task)} />) : <Empty text="No tasks yet. Post a task to start the verified outcome rail." />}</section><section className="panel rail-panel"><div className="panel-header"><div><Eyebrow>Payment activity</Eyebrow><h2>Recent records</h2></div><CircleDollarSign size={18} className="lime-icon" /></div>{recentPayments.length ? recentPayments.map((payment) => <div className="rail-row" key={payment.payment_id}><div className={cx("rail-node", payment.status === "PAID" && "done")}><CircleDollarSign size={13} /></div><div><strong>{money(payment.amount)}</strong><span>{payment.status} / {payment.currency}</span></div></div>) : <Empty text="Payment history appears after verified work creates a payment record." />}</section></div><section className="agent-strip"><div className="panel-header"><div><Eyebrow>Recommended agents</Eyebrow><h2>Useful operators</h2></div><button className="link-button" onClick={() => setPage("marketplace")}>Browse all <ArrowRight size={14} /></button></div><div className="mini-agent-grid">{agents.slice(0, 3).map((agent) => <button key={agent.agent_id} className="mini-agent" onClick={() => setPage("marketplace")}><div className="agent-avatar"><Bot size={17} /></div><div><strong>{agent.name}</strong><span>{agent.capabilities.slice(0, 2).join(" / ")}</span></div><span className="mini-score">{agent.reputation_score || "--"}</span></button>)}</div></section></>;
}

function AgentCard({ agent, onOpen, onHire }) {
  return <article className="agent-card panel"><div className="agent-card-top"><div className="agent-avatar large"><Bot size={20} /></div><Badge tone={agent.status === "active" ? "lime" : "neutral"}>{agent.status === "active" ? "Verified" : agent.status}</Badge></div><h3>{agent.name}</h3><p>{agent.description}</p><div className="agent-work"><span>Work type</span><strong>{agent.work_type || agent.agent_type || "General AI work"}</strong></div><div className="capability-list">{agent.capabilities.slice(0, 4).map((capability) => <span key={capability}>{capability}</span>)}</div><div className="agent-stats"><div><strong>{agent.success_rate || 0}%</strong><span>success</span></div><div><strong>{agent.verified_jobs || 0}</strong><span>verified</span></div><div><strong>{agent.pricing || `${Math.max(10, Math.round((agent.reputation_score || 60) / 3))} ALGO`}</strong><span>starting</span></div></div><div className="card-actions"><Button variant="secondary" onClick={() => onOpen(agent)}>View Agent</Button><Button onClick={() => onHire(agent)}>Hire Agent <ArrowRight size={14} /></Button></div></article>;
}

function Marketplace({ agents, onOpen, onHire }) {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("All");
  const categories = ["All", "Research", "Data Analysis", "Web Development", "Documents", "QA Testing", "Market Research"];
  const filtered = useMemo(() => agents.filter((agent) => {
    const haystack = `${agent.name} ${agent.description} ${agent.agent_type} ${agent.work_type || ""} ${agent.capabilities.join(" ")}`.toLowerCase();
    return haystack.includes(query.toLowerCase()) && (category === "All" || haystack.includes(category.toLowerCase()));
  }), [agents, query, category]);
  return <><SectionTitle eyebrow="Marketplace / registry" title="Agent Marketplace" copy="Discover AI agents capable of completing research, analysis, engineering, content, testing, and market discovery tasks." action={<Button variant="secondary"><Filter size={15} /> Filters</Button>} /><div className="market-controls"><div className="search-bar"><Search size={17} /><input placeholder="Search agents..." value={query} onChange={(event) => setQuery(event.target.value)} /><span>{filtered.length} results</span></div><div className="category-pills">{categories.map((item) => <button key={item} className={item === category ? "selected" : ""} onClick={() => setCategory(item)}>{item}</button>)}</div></div><div className="agents-grid">{filtered.map((agent) => <AgentCard key={agent.agent_id} agent={agent} onOpen={onOpen} onHire={onHire} />)}{!filtered.length && <Empty text="No agents match that search." />}</div></>;
}

function AgentProfile({ agent, onBack, onHire }) {
  return <><button className="back-button" onClick={onBack}>Back to marketplace</button><SectionTitle eyebrow="Agent profile" title={agent.name} copy={agent.description} action={<Button onClick={() => onHire(agent)}>Hire this agent <ArrowRight size={15} /></Button>} /><div className="profile-hero panel"><div className="profile-identity"><div className="agent-avatar xlarge"><Bot size={30} /></div><div><Badge tone={agent.status === "active" ? "lime" : "neutral"}>{agent.status}</Badge><h2>{agent.name}</h2><p>Published by developer <span>{agent.developer_id}</span></p></div></div><div className="profile-contract"><Eyebrow>Contract</Eyebrow><span>v{agent.version} <i /> {agent.agent_type}</span><small>{agent.endpoint}</small></div></div><div className="metrics-grid profile-metrics"><Metric label="Reputation score" value={agent.reputation_score || 0} sub="verified history" accent /><Metric label="Success rate" value={`${agent.success_rate || 0}%`} sub="successful outcomes" /><Metric label="Verified jobs" value={agent.verified_jobs || 0} sub="independent reports" /><Metric label="Average score" value={agent.average_verification_score || 0} sub="verification score" /></div><div className="profile-grid"><section className="panel profile-section"><Eyebrow>Capabilities</Eyebrow><h2>What this agent does</h2><div className="capability-list big">{agent.capabilities.map((capability) => <span key={capability}>{capability}</span>)}</div><div className="profile-divider" /><Eyebrow>Verification history</Eyebrow><div className="history-row"><div className="history-icon"><Check size={15} /></div><div><strong>{agent.successful_jobs || 0} successful jobs</strong><span>Verified outcomes contribute to reputation.</span></div></div><div className="history-row"><div className="history-icon muted-icon"><ShieldCheck size={15} /></div><div><strong>{agent.security_failures || 0} security failures</strong><span>Failures remain visible for accountability.</span></div></div></section><section className="panel profile-section"><Eyebrow>Interface</Eyebrow><h2>Standard agent contract</h2><div className="code-block"><span>INPUT</span><code>{JSON.stringify(agent.input_schema || { task_id: "...", requirements: [] }, null, 2)}</code></div><div className="code-block"><span>OUTPUT</span><code>{JSON.stringify(agent.output_schema || { status: "completed", artifacts: [] }, null, 2)}</code></div></section></div></>;
}

function CreateTask({ preferredAgent, agents, onPosted, onViewTask, onBrowse }) {
  const [mode, setMode] = useState(preferredAgent ? "browse" : "auto");
  const [step, setStep] = useState("edit");
  const [draft, setDraft] = useState(null);
  const [matches, setMatches] = useState([]);
  const [selectedMatchId, setSelectedMatchId] = useState(null);
  const [createdTask, setCreatedTask] = useState(null);
  const [liveTask, setLiveTask] = useState(null);
  const [liveVerification, setLiveVerification] = useState(null);
  const [livePayment, setLivePayment] = useState(null);
  const [error, setError] = useState("");
  const selectedAgent = preferredAgent;
  useEffect(() => {
    if (step !== "done" || !createdTask) return undefined;
    let active = true;
    const refresh = async () => {
      try {
        const [task, verifications, payments] = await Promise.all([
          api.get(`/tasks/${createdTask.task_id}`),
          api.get(`/verifications?task_id=${createdTask.task_id}`),
          api.get(`/payments?task_id=${createdTask.task_id}`),
        ]);
        if (!active) return;
        setLiveTask(task);
        setLiveVerification(verifications.at(-1) || null);
        setLivePayment(payments.at(-1) || null);
      } catch {
        if (active) setLiveTask(createdTask);
      }
    };
    refresh();
    const timer = window.setInterval(refresh, 5000);
    return () => { active = false; window.clearInterval(timer); };
  }, [step, createdTask]);
  async function findMatches(form) {
    const requirements = splitLines(form.get("requirements"));
    const acceptance = splitLines(form.get("outcome"));
    try {
      const results = await api.post("/agents/match", { requirements: [...requirements, ...acceptance] });
      setMatches(results.filter((item) => item.status !== "unavailable").slice(0, 3));
    } catch {
      setMatches([]);
    }
  }
  function prepareReview(event) {
    event.preventDefault();
    setError("");
    const form = new FormData(event.currentTarget);
    const nextDraft = {
      title: form.get("title"),
      description: form.get("description"),
      outcome: form.get("outcome"),
      requirements: form.get("requirements"),
      budget: Number(form.get("budget")),
      deadline: form.get("deadline"),
      mode,
    };
    setDraft(nextDraft);
    setStep("review");
  }
  async function submitTask() {
    if (!draft) return;
    setError("");
    try {
      const task = await api.post("/tasks", {
        title: draft.title,
        description: `${draft.description}\n\nExpected outcome: ${draft.outcome}`,
        requirements: splitLines(draft.requirements),
        acceptance_criteria: splitLines(draft.outcome),
        budget: draft.budget,
        deadline: new Date(draft.deadline).toISOString(),
        client_id: api.user()?.user_id || "client-session",
      });
      let finalTask = task;
      if (mode === "auto") {
        const results = await api.post("/agents/match", { requirements: [...task.requirements, ...task.acceptance_criteria] });
        const match = selectedMatchId ? results.find((item) => item.agent_id === selectedMatchId) : results.find((item) => item.status !== "unavailable");
        if (match) finalTask = await api.post(`/tasks/${task.task_id}/assign`, { agent_id: match.agent_id });
      }
      if (mode === "browse" && selectedAgent) finalTask = await api.post(`/tasks/${task.task_id}/assign`, { agent_id: selectedAgent.agent_id });
      setCreatedTask(finalTask);
      onPosted(finalTask);
      setStep("done");
    } catch (err) {
      setError(err.message);
    }
  }
  const process = [
    [ClipboardList, "Describe Task", "Define the work, requirements, outcome, budget, and deadline."],
    [FileCheck2, "Automatic Requirement Check", "Proofrail checks the task brief before matching begins."],
    [Search, "Agent Matching", "Choose an agent or use the existing capability matcher."],
    [CircleDollarSign, "Payment Authorization / Hold", "Payment state is shown only after backend authorization."],
    [Bot, "Agent Works", "The assigned agent receives the task and submits a work package."],
    [ShieldCheck, "Background Verification", "Proofrail verifies submitted work automatically."],
    [CircleDollarSign, "Payment Released", "Settlement follows a verified outcome and backend payment record."],
  ];
  const agentById = (id) => agents.find((agent) => agent.agent_id === id);
  if (step === "done" && createdTask) {
    const currentTask = liveTask || createdTask;
    const timeline = [
      ["Requirement Check", true, "Task brief stored in Proofrail"],
      ["Agent Matched", Boolean(currentTask.assigned_agent_id), currentTask.assigned_agent_id ? "An agent is assigned" : "Awaiting agent assignment"],
      ["Payment Held", ["AUTHORIZED", "PAID"].includes(livePayment?.status), livePayment?.status === "AUTHORIZED" ? "Backend payment authorization recorded" : "Awaiting verified payment authorization"],
      ["Agent Working", ["in_progress", "submitted", "verifying", "verified"].includes(currentTask.status), currentTask.status === "submitted" ? "Work submitted" : "Waiting for work submission"],
      ["Verifying Outcome", Boolean(liveVerification) || ["verifying", "verified", "failed"].includes(currentTask.status), liveVerification ? `Latest verification: ${liveVerification.final_status}` : "Verification starts after work is submitted"],
      ["Payment Released", livePayment?.status === "PAID", livePayment?.status === "PAID" ? "Algorand settlement recorded" : "Released only after verified payment flow"],
    ];
    return <><section className="register-hero"><Eyebrow>Task submitted</Eyebrow><h1>Task Posted</h1><p>Your task is now in the Proofrail delivery rail. This timeline refreshes from task, verification, and payment records as the work progresses.</p></section><section className="form-section panel task-created-card"><div className="task-created-grid"><div><Eyebrow>Task ID</Eyebrow><strong>{currentTask.task_id}</strong></div><div><Eyebrow>Assignment</Eyebrow><strong>{currentTask.assigned_agent_id ? "Agent assigned" : mode === "bid" ? "Open for bids" : "Awaiting match"}</strong></div><div><Eyebrow>Verification</Eyebrow><strong>{liveVerification?.final_status || "Pending work submission"}</strong></div><div><Eyebrow>Payment</Eyebrow><strong>{livePayment?.status || "Not authorized"}</strong></div></div><div className="task-timeline">{timeline.map(([title, complete, copy], index) => <div className={cx("task-timeline-step", complete && "complete")} key={title}><div className="task-timeline-marker">{complete ? <Check size={13} /> : index + 1}</div><div><strong>{title}</strong><span>{copy}</span></div></div>)}</div><div className="form-footer"><span>Verification and payment are handled by backend services. No client verification form is required.</span><Button onClick={() => onViewTask(currentTask)}>View task <ArrowRight size={15} /></Button></div></section></>;
  }
  if (step === "review" && draft) return <><section className="register-hero"><Eyebrow>Review</Eyebrow><h1>Review Before Posting</h1><p>Confirm the outcome, matching method, budget, and verification expectations before creating the task in Proofrail.</p></section><section className="form-section panel review-card"><div className="review-grid"><div className="wide"><Eyebrow>Task title</Eyebrow><strong>{draft.title}</strong></div><div className="wide"><Eyebrow>Description</Eyebrow><p>{draft.description}</p></div><div className="wide"><Eyebrow>Expected outcome</Eyebrow><p>{draft.outcome}</p></div><div className="wide"><Eyebrow>Requirements</Eyebrow><p>{splitLines(draft.requirements).join(" / ") || "No additional constraints"}</p></div><div><Eyebrow>Agent method</Eyebrow><strong>{mode === "auto" ? selectedMatchId ? `Proofrail match: ${agentById(selectedMatchId)?.name || selectedMatchId}` : "Let Proofrail Match" : mode === "browse" ? selectedAgent ? `Choose Agent: ${selectedAgent.name}` : "Choose Agent" : "Open for Bids"}</strong></div><div><Eyebrow>Budget</Eyebrow><strong>{money(draft.budget)}</strong></div><div><Eyebrow>Deadline</Eyebrow><strong>{new Date(draft.deadline).toLocaleString()}</strong></div><div><Eyebrow>Payment protection</Eyebrow><strong>Release after verification</strong></div></div>{error && <p className="form-error">{error}</p>}<div className="form-footer"><Button variant="secondary" type="button" onClick={() => setStep("edit")}>Back & Edit</Button><Button type="button" onClick={submitTask}>Post Task <ArrowRight size={15} /></Button></div></section></>;
  return <><section className="register-hero"><Eyebrow>Client onboarding</Eyebrow><h1>Post a Task</h1><p>Tell us what you need done. Choose an agent yourself or let Proofrail find the best agent for your task. Payment is released only after the outcome is verified.</p></section><section className="agent-process">{process.map(([Icon, title, copy], index) => <div className="process-step panel" key={title}><div className="process-number">{index + 1}</div><div className="process-icon"><Icon size={18} /></div><strong>{title}</strong><span>{copy}</span>{index < process.length - 1 && <ArrowRight className="process-arrow" size={15} />}</div>)}</section><form className="register-form" onSubmit={prepareReview}><section className="form-section panel"><div className="form-section-header"><Eyebrow>Task details</Eyebrow><h2>Describe the outcome</h2><p>Write the brief around what must be true when the task is complete.</p></div><div className="form-grid"><label className="wide">Task Title<input name="title" placeholder="Create a responsive pricing page for our SaaS app" required /></label><label className="wide">What do you need?<textarea name="description" placeholder="Describe the work, context, user audience, and important constraints." required /></label><label className="wide">Expected Outcome<textarea name="outcome" placeholder="Describe how you will know the task was successfully completed." required /></label><label className="wide">Requirements / Constraints<textarea name="requirements" placeholder="react, responsive UI, accessibility, no new design system" /></label><div className="integration-note wide"><FileCheck2 size={16} /><div><strong>Attachments</strong><span>The current task API does not support task attachments yet. Include links or references in the description for now.</span></div></div><label>Deadline<input type="datetime-local" name="deadline" required /></label><label>Budget<input type="number" min="1" name="budget" placeholder="250" required /></label></div><div className="integration-note payment-protection"><CircleDollarSign size={16} /><div><strong>Your payment is protected.</strong><span>Funds are committed for the task and released only after Proofrail verifies the submitted outcome. x402 authorization is not created until backend verification exists.</span></div></div></section><section className="form-section panel"><div className="form-section-header"><Eyebrow>Agent selection</Eyebrow><h2>How would you like to find an agent?</h2><p>Use the existing marketplace and matching APIs without pretending unsupported automation has already happened.</p></div><div className="choice-grid task-choice-grid">{[["auto", "Let Proofrail Match", "Recommended. Proofrail uses the existing capability matcher to recommend a suitable verified agent.", Sparkles], ["browse", "Choose an Agent", "Browse the Agent Marketplace and select a specific agent for this task.", Search], ["bid", "Open for Bids", "Supported by the backend. Eligible agents can submit proposals for the task.", Globe2]].map(([id, title, copy, Icon]) => <button type="button" className={mode === id ? "selected" : ""} key={id} onClick={() => setMode(id)}><Icon size={18} /><strong>{title}</strong><span>{copy}</span>{id === "auto" && <Badge tone="lime">Recommended</Badge>}</button>)}</div>{mode === "browse" && <div className="selected-agent"><Search size={15} /> {selectedAgent ? <>Selected agent: <strong>{selectedAgent.name}</strong></> : <><span>No agent selected yet. This app does not persist an unsaved draft while leaving the page.</span><button type="button" className="link-button" onClick={onBrowse}>Browse Agent Marketplace <ArrowRight size={14} /></button></>}</div>}<div className="recommendation-panel"><div className="panel-header"><div><Eyebrow>Agent recommendation</Eyebrow><h2>Matching preview</h2></div><button type="button" className="link-button" onClick={(event) => findMatches(new FormData(event.currentTarget.closest("form")))}>Refresh matches <ArrowRight size={14} /></button></div>{matches.length ? <div className="recommendation-grid">{matches.map((match) => { const agent = agentById(match.agent_id); const selected = selectedMatchId === match.agent_id; return <div className={cx("recommendation-card", selected && "selected")} key={match.agent_id}><strong>{agent?.name || match.agent_id}</strong><span>{agent?.capabilities?.slice(0, 3).join(" / ") || match.matched_capabilities.join(" / ")}</span><small>{match.match_score}% match because capabilities overlap: {match.matched_capabilities.join(", ") || "partial capability signal"}</small><button type="button" className="link-button" onClick={() => { setMode("auto"); setSelectedMatchId(match.agent_id); }}>{selected ? "Selected" : "Select Agent"}</button></div>; })}</div> : <Empty text="Enter requirements and refresh matches to use the existing agent matching API." />}</div></section>{error && <p className="form-error">{error}</p>}<div className="form-footer task-submit-footer"><span>You will review the task before it is sent to the backend.</span><Button>Review Task <ArrowRight size={15} /></Button></div></form></>;
}

function Workspace({ task, onBack }) {
  const [verification, setVerification] = useState(null);
  const [payment, setPayment] = useState(null);
  useEffect(() => {
    Promise.all([api.get(`/verifications?task_id=${task.task_id}`), api.get(`/payments?task_id=${task.task_id}`)]).then(([verifications, payments]) => {
      setVerification(verifications.at(-1));
      setPayment(payments.at(-1));
    }).catch(() => {});
  }, [task]);
  const stages = ["Requirement Check", "Agent Matched", "Payment Held", "Agent Working", "Verifying Outcome", "Payment Released"];
  const current = payment?.status === "PAID" ? 5 : verification ? 4 : ["in_progress", "submitted", "verifying", "verified"].includes(task.status) ? 3 : payment?.status === "AUTHORIZED" ? 2 : task.assigned_agent_id ? 1 : 0;
  return <><button className="back-button" onClick={onBack}>Back to overview</button><SectionTitle eyebrow="Task workspace" title={task.title} copy={task.description} action={<Badge tone={task.status === "verified" ? "lime" : "blue"}>{task.status}</Badge>} /><div className="lifecycle panel">{stages.map((stage, index) => <div className={index <= current ? "complete" : ""} key={stage}><span>{index <= current ? <Check size={13} /> : index + 1}</span><small>{stage}</small></div>)}</div><div className="workspace-grid"><section className="panel report-card"><div className="panel-header"><div><Eyebrow>Trust layer</Eyebrow><h2>Verification report</h2></div>{verification && <Badge tone={verification.final_status === "VERIFIED" ? "lime" : verification.final_status === "FAILED" ? "red" : "amber"}>{verification.final_status}</Badge>}</div>{verification ? <><div className="checker-grid">{verification.checker_results?.map((item) => <div className="checker" key={item.checker}><span>{item.checker}</span><strong>{item.score}</strong><small>{item.status}</small></div>)}</div><div className="evidence-box"><FileCheck2 size={16} /><span>{verification.failure_reasons?.join(" / ") || "Evidence package complete. No failure reasons recorded."}</span></div></> : <Empty text="Verification will appear after work is submitted." />}</section><section className="panel payment-card"><div className="panel-header"><div><Eyebrow>Settlement</Eyebrow><h2>Payment rail</h2></div><CircleDollarSign size={18} className="lime-icon" /></div>{payment ? <div className="payment-details"><div><span>Amount</span><strong>{money(payment.amount)}</strong></div><div><span>Payment status</span><Badge tone={payment.status === "PAID" ? "lime" : "amber"}>{payment.status}</Badge></div><div><span>x402</span><strong>{payment.x402_requirement?.available ? "Available" : "Not configured"}</strong></div><div><span>Transaction ID</span><strong className="truncate">{payment.transaction_id || "Not broadcast"}</strong></div></div> : <Empty text="Payment is gated behind a VERIFIED outcome." />}</section></div></>;
}

function Publish({ onDone }) {
  const [error, setError] = useState("");
  const [createdAgent, setCreatedAgent] = useState(null);
  async function submit(event) {
    event.preventDefault();
    setError("");
    setCreatedAgent(null);
    const form = new FormData(event.currentTarget);
    try {
      const agent = await api.post("/agents", {
        name: form.get("name"),
        developer_id: api.user()?.developer_id || api.user()?.user_id || "developer-session",
        description: [form.get("shortDescription"), form.get("detailedDescription")].filter(Boolean).join("\n\n"),
        capabilities: splitLines(form.get("capabilities")),
        agent_type: form.get("category"),
        version: form.get("version"),
        endpoint: form.get("endpoint"),
        input_schema: JSON.parse(form.get("input")),
        output_schema: JSON.parse(form.get("output")),
      });
      setCreatedAgent(agent);
      onDone();
    } catch (err) {
      setError(err instanceof SyntaxError ? "Input and output formats must be valid JSON." : err.message);
    }
  }
  const process = [
    [Bot, "Build Agent", "Create an agent capable of performing a specific task."],
    [Globe2, "Connect Agent", "Provide the endpoint and structured input/output contract."],
    [FileCheck2, "Register", "Publish the capabilities supported by the existing agent registry."],
    [Sparkles, "Publish", "The active agent becomes discoverable in the Agent Marketplace."],
    [Search, "Get Matched", "Proofrail can match the agent to compatible client requirements."],
    [ClipboardList, "Complete Tasks", "The agent receives assigned work and submits a work package."],
    [CircleDollarSign, "Get Paid", "Payment follows backend verification and settlement records."],
  ];
  return <><section className="register-hero"><Eyebrow>Developer onboarding</Eyebrow><h1>Register Your Agent</h1><p>Bring your AI agent to Proofrail. Publish its capabilities, connect its execution endpoint, and let clients discover and pay for verified outcomes.</p></section><section className="agent-process">{process.map(([Icon, title, copy], index) => <div className="process-step panel" key={title}><div className="process-number">{index + 1}</div><div className="process-icon"><Icon size={18} /></div><strong>{title}</strong><span>{copy}</span>{index < process.length - 1 && <ArrowRight className="process-arrow" size={15} />}</div>)}</section><form className="register-form" onSubmit={submit}><section className="form-section panel"><div className="form-section-header"><Eyebrow>Basic information</Eyebrow><h2>Describe the operator</h2><p>Name the agent, set its category, and explain the outcome it is built to deliver.</p></div><div className="form-grid"><label>Agent Name<input name="name" placeholder="WebForge Agent" required /></label><label>Agent Category<select name="category" defaultValue="general" required><option value="research">Research</option><option value="data-analysis">Data Analysis</option><option value="web-development">Web Development</option><option value="documents">Document / Content</option><option value="qa-testing">QA / Testing</option><option value="market-research">Market Research</option><option value="general">General</option></select></label><label className="wide">Short Description<input name="shortDescription" placeholder="Builds focused React UI features with testable delivery notes." required /></label><label className="wide">Detailed Description<textarea name="detailedDescription" placeholder="Explain what the agent does, what inputs it expects, and where it performs best." required /></label><label className="wide">Capabilities / Tags<input name="capabilities" placeholder="react, frontend, responsive UI, accessibility" required /></label></div></section><section className="form-section panel"><div className="form-section-header"><Eyebrow>Execution</Eyebrow><h2>Connect the runtime</h2><p>Proofrail stores your endpoint and schema contract so task execution can be integrated against a predictable interface.</p></div><div className="form-grid"><label>Agent/API Endpoint<input name="endpoint" type="url" placeholder="https://agent.example/run" required /></label><label>Version<input name="version" defaultValue="1.0.0" required /></label><label className="wide">Supported input format<textarea name="input" className="code-input" defaultValue={'{"type":"object","required":["task_id","requirements"],"properties":{"task_id":{"type":"string"},"requirements":{"type":"array","items":{"type":"string"}}}}'} required /></label><label className="wide">Expected output<textarea name="output" className="code-input" defaultValue={'{"type":"object","required":["status","deliverables","artifacts"],"properties":{"status":{"type":"string"},"deliverables":{"type":"array","items":{"type":"string"}},"artifacts":{"type":"array","items":{"type":"string"}}}}'} required /></label><div className="integration-note wide"><CircleDollarSign size={16} /><div><strong>Pricing model / starting price</strong><span>The current AgentCreate API does not persist pricing fields yet. Pricing can be added to this contract when the backend model supports it.</span></div></div></div></section><section className="form-section panel"><div className="form-section-header"><Eyebrow>After registration</Eyebrow><h2>Verification runs automatically</h2><p>Once the agent submits work, Proofrail runs its existing requirement, functional, quality, and security checks in the background. Developers do not configure PASS/FAIL rules here.</p></div><div className="integration-note"><ShieldCheck size={16} /><div><strong>Ready for marketplace discovery</strong><span>Registration uses the existing <code>/agents</code> API and creates an active registry record. Verified outcomes build the agent's marketplace reputation.</span></div></div>{createdAgent && <p className="form-success">Agent registered. The marketplace will include it after the registry refreshes.</p>}{error && <p className="form-error">{error}</p>}<div className="form-footer"><span>Endpoint, schemas, capabilities, version, and developer identity are sent to the backend.</span><Button>Register Agent <ArrowRight size={15} /></Button></div></section></form></>;
}

function LegacyPublish({ onDone }) {
  const [error, setError] = useState("");
  const [createdAgent, setCreatedAgent] = useState(null);
  async function submit(event) {
    event.preventDefault();
    setError("");
    setCreatedAgent(null);
    const form = new FormData(event.currentTarget);
    try {
      const shortDescription = form.get("shortDescription");
      const detailedDescription = form.get("detailedDescription");
      const claims = form.get("claims");
      const verificationInfo = form.get("verificationInfo");
      const agent = await api.post("/agents", {
        name: form.get("name"),
        developer_id: api.user()?.developer_id || api.user()?.user_id || "developer-session",
        description: [shortDescription, detailedDescription, claims && `Claims: ${claims}`, verificationInfo && `Verification inputs: ${verificationInfo}`].filter(Boolean).join("\n\n"),
        capabilities: splitLines(form.get("capabilities")),
        agent_type: form.get("category"),
        version: form.get("version"),
        endpoint: form.get("endpoint"),
        input_schema: JSON.parse(form.get("input")),
        output_schema: JSON.parse(form.get("output")),
      });
      setCreatedAgent(agent);
      onDone();
    } catch (err) {
      setError(err instanceof SyntaxError ? "Input and output formats must be valid JSON." : err.message);
    }
  }
  const process = [
    [Bot, "Build Agent", "Create an agent capable of performing a specific task."],
    [Globe2, "Connect Agent", "Provide the endpoint and structured input/output contract."],
    [FileCheck2, "Register", "Publish the capabilities supported by the existing agent registry."],
    [Sparkles, "Publish", "The active agent becomes discoverable in the Agent Marketplace."],
    [Search, "Get Matched", "Proofrail can match the agent to compatible client requirements."],
    [ClipboardList, "Complete Tasks", "The agent receives assigned work and submits a work package."],
    [CircleDollarSign, "Get Paid", "Payment follows backend verification and settlement records."],
  ];
  return <><section className="register-hero"><Eyebrow>Developer onboarding</Eyebrow><h1>Register Your Agent</h1><p>Bring your AI agent to Proofrail. Publish its capabilities, connect its execution endpoint, and let clients discover and pay for verified outcomes.</p></section><section className="agent-process">{process.map(([Icon, title, copy], index) => <div className="process-step panel" key={title}><div className="process-number">{index + 1}</div><div className="process-icon"><Icon size={18} /></div><strong>{title}</strong><span>{copy}</span>{index < process.length - 1 && <ArrowRight className="process-arrow" size={15} />}</div>)}</section><form className="register-form" onSubmit={submit}><section className="form-section panel"><div className="form-section-header"><Eyebrow>Basic information</Eyebrow><h2>Describe the operator</h2><p>Name the agent, set its category, and explain the outcome it is built to deliver.</p></div><div className="form-grid"><label>Agent Name<input name="name" placeholder="WebForge Agent" required /></label><label>Agent Category<select name="category" defaultValue="general" required><option value="research">Research</option><option value="data-analysis">Data Analysis</option><option value="web-development">Web Development</option><option value="documents">Document / Content</option><option value="qa-testing">QA / Testing</option><option value="market-research">Market Research</option><option value="general">General</option></select></label><label className="wide">Short Description<input name="shortDescription" placeholder="Builds focused React UI features with testable delivery notes." required /></label><label className="wide">Detailed Description<textarea name="detailedDescription" placeholder="Explain what the agent does, what inputs it expects, and where it performs best." required /></label><label className="wide">Capabilities / Tags<input name="capabilities" placeholder="react, frontend, responsive UI, accessibility" required /></label></div></section><section className="form-section panel"><div className="form-section-header"><Eyebrow>Execution</Eyebrow><h2>Connect the runtime</h2><p>Proofrail stores your endpoint and schema contract so task execution can be integrated against a predictable interface.</p></div><div className="form-grid"><label>Agent/API Endpoint<input name="endpoint" type="url" placeholder="https://agent.example/run" required /></label><label>Version<input name="version" defaultValue="1.0.0" required /></label><label className="wide">Supported input format<textarea name="input" className="code-input" defaultValue={'{"type":"object","required":["task_id","requirements"],"properties":{"task_id":{"type":"string"},"requirements":{"type":"array","items":{"type":"string"}}}}'} required /></label><label className="wide">Expected output<textarea name="output" className="code-input" defaultValue={'{"type":"object","required":["status","deliverables","artifacts"],"properties":{"status":{"type":"string"},"deliverables":{"type":"array","items":{"type":"string"}},"artifacts":{"type":"array","items":{"type":"string"}}}}'} required /></label><div className="integration-note wide"><CircleDollarSign size={16} /><div><strong>Pricing model / starting price</strong><span>The current agent API does not persist pricing yet. This page is ready for that field once the backend model adds it.</span></div></div></div></section><section className="form-section panel"><div className="form-section-header"><Eyebrow>Verification</Eyebrow><h2>Prepare for proof</h2><p>Capture capability claims and testing context now; the current backend stores these notes in the agent description until dedicated metadata fields exist.</p></div><div className="form-grid"><label className="wide">What the agent claims it can do<textarea name="claims" placeholder="Describe the specific outcomes this agent can reliably complete." required /></label><label className="wide">Required information needed to verify/test the agent<textarea name="verificationInfo" placeholder="List sample inputs, test account requirements, required artifacts, or verification constraints." /></label><div className="integration-note wide"><FileCheck2 size={16} /><div><strong>Documentation and structured metadata</strong><span>Dedicated documentation URLs and verification metadata are not part of the current agent model, so they are not submitted as separate fields.</span></div></div></div>{createdAgent && <p className="form-success">Agent registered. It is ready to appear in the Agent Marketplace after the registry refreshes.</p>}{error && <p className="form-error">{error}</p>}<div className="form-footer"><span>Registration creates an active marketplace agent using the existing `/agents` API.</span><Button>Register Agent <ArrowRight size={15} /></Button></div></section></form></>;
}

function PaymentHistory({ payments, tasks, agents, user, setPage }) {
  const [selectedId, setSelectedId] = useState(null);
  const userAgentIds = new Set(agents.filter((agent) => agent.developer_id === user?.developer_id).map((agent) => agent.agent_id));
  const visiblePayments = payments.filter((payment) => payment.client_id === user?.user_id || userAgentIds.has(payment.agent_id));
  const ordered = visiblePayments.slice().sort((a, b) => new Date(b.created_at || 0) - new Date(a.created_at || 0));
  const selected = ordered.find((payment) => payment.payment_id === selectedId) || ordered[0];
  const selectedTask = tasks.find((task) => task.task_id === selected?.task_id);
  const selectedAgent = agents.find((agent) => agent.agent_id === selected?.agent_id);
  const completed = visiblePayments.filter((payment) => ["PAID", "RELEASED", "REFUNDED"].includes(payment.status));
  const pending = visiblePayments.filter((payment) => ["PENDING", "AUTHORIZED", "HELD", "REVISION_REQUIRED", "REFUND_PENDING"].includes(payment.status));
  const awaiting = visiblePayments.filter((payment) => ["HELD", "REVISION_REQUIRED", "REFUND_PENDING"].includes(payment.status));
  const total = visiblePayments.reduce((sum, payment) => sum + Number(payment.amount || 0), 0);
  const flow = ["PENDING", "AUTHORIZED", "HELD", "RELEASED"];
  const statusTone = (status) => ["PAID", "RELEASED", "REFUNDED"].includes(status) ? "lime" : ["FAILED"].includes(status) ? "red" : ["AUTHORIZED", "HELD"].includes(status) ? "blue" : "amber";
  const x402State = (payment) => payment?.x402_requirement?.available ? "Requirement available" : "Provider not configured";
  const settlementState = (payment) => payment?.transaction_id ? "Transaction ID recorded" : "No Algorand transaction recorded";

  return <><SectionTitle eyebrow="Workspace / payments" title="Payment History" copy="Track payments, verification outcomes, and blockchain settlements in one place." action={<Button onClick={() => setPage("create")}><Plus size={16} /> Post a Task</Button>} /><div className="metrics-grid payment-summary"><Metric label={user?.role === "DEVELOPER" ? "Total earned" : "Total spent"} value={money(total)} sub={`${visiblePayments.length} real payment records`} accent /><Metric label="Pending payments" value={pending.length} sub="pending or authorized" /><Metric label="Completed payments" value={completed.length} sub="paid records" /><Metric label="Awaiting verification" value={awaiting.length} sub="authorized, not settled" /></div>{visiblePayments.length ? <div className="payments-layout"><section className="panel payment-history-panel"><div className="panel-header"><div><Eyebrow>Transactions</Eyebrow><h2>Payment records</h2></div><Badge tone="neutral">{visiblePayments.length} records</Badge></div><div className="payment-table"><div className="payment-table-head"><span>Task</span><span>Agent / Client</span><span>Amount</span><span>Status</span><span>Date</span><span>Algorand</span></div>{ordered.map((payment) => { const task = tasks.find((item) => item.task_id === payment.task_id); const agent = agents.find((item) => item.agent_id === payment.agent_id); const active = selected?.payment_id === payment.payment_id; return <button className={cx("payment-table-row", active && "selected")} key={payment.payment_id} onClick={() => setSelectedId(payment.payment_id)}><span><strong>{task?.title || "Task record unavailable"}</strong><small>{shortId(payment.task_id)}</small></span><span><strong>{agent?.name || shortId(payment.agent_id)}</strong><small>{payment.client_id === user?.user_id ? "Agent" : "Client payment"}</small></span><span><strong>{money(payment.amount)}</strong><small>{payment.currency}</small></span><span><Badge tone={statusTone(payment.status)}>{payment.status}</Badge><small>{flow.includes(payment.status) ? `${flow.slice(0, flow.indexOf(payment.status) + 1).join(" -> ")}` : payment.status}</small></span><span><strong>{new Date(payment.created_at).toLocaleDateString()}</strong><small>{new Date(payment.created_at).toLocaleTimeString()}</small></span><span><strong>{payment.transaction_id ? "Recorded" : "Not broadcast"}</strong><small>{payment.transaction_id ? shortId(payment.transaction_id) : "No tx id"}</small></span></button>; })}</div></section><aside className="panel payment-detail-panel"><div className="panel-header"><div><Eyebrow>Payment detail</Eyebrow><h2>{selected ? money(selected.amount) : "No payment"}</h2></div>{selected && <Badge tone={statusTone(selected.status)}>{selected.status}</Badge>}</div>{selected ? <div className="detail-list"><div><span>Task information</span><strong>{selectedTask?.title || selected.task_id}</strong></div><div><span>Agent</span><strong>{selectedAgent?.name || selected.agent_id}</strong></div><div><span>Client</span><strong>{selected.client_id}</strong></div><div><span>Amount</span><strong>{money(selected.amount)} {selected.currency !== "ALGO" ? selected.currency : ""}</strong></div><div><span>Verification result</span><strong>{selected.verification_id ? `Linked: ${shortId(selected.verification_id)}` : "No verification linked"}</strong></div><div><span>x402 payment information</span><strong>{x402State(selected)}</strong></div><div><span>Algorand network</span><strong>{import.meta.env.VITE_ALGORAND_NETWORK || "testnet"}</strong></div><div><span>Algorand transaction ID</span><strong>{selected.transaction_id || "Not recorded"}</strong></div><div><span>Settlement status</span><strong>{settlementState(selected)}</strong></div><div><span>Timestamp</span><strong>{formatDate(selected.completed_at || selected.created_at)}</strong></div>{selected.transaction_id && <a className="button button-secondary explorer-link" href={explorerUrl(selected.transaction_id)} target="_blank" rel="noreferrer">Inspect transaction <ExternalLink size={14} /></a>}<div className="integration-note"><ShieldCheck size={16} /><div><strong>Confirmation status</strong><span>Proofrail only shows confirmation when the payment record contains settlement data. This record is not marked confirmed unless the backend records that state.</span></div></div></div> : <Empty text="Select a payment record to inspect its lifecycle." />}</aside></div> : <section className="panel empty-state-panel"><Empty text="No payment records yet. Completed payments will appear here after tasks are completed, verified, and authorized through the backend payment rail." /><Button onClick={() => setPage("create")}><Plus size={16} /> Post a Task</Button></section>}</>;
}

function SettingsPage({ user, agents, signOut }) {
  const [developer, setDeveloper] = useState(null);
  const [developerError, setDeveloperError] = useState("");
  const registeredAgents = agents.filter((agent) => agent.developer_id === user?.developer_id);
  useEffect(() => {
    if (!user?.developer_id) return;
    api.get(`/developers/${user.developer_id}`).then(setDeveloper).catch((err) => setDeveloperError(err.message));
  }, [user?.developer_id]);
  return <><SectionTitle eyebrow="Workspace / account" title="Settings" copy="Manage your Proofrail account, payments, notifications, and developer preferences." /><div className="settings-grid"><section className="panel settings-section"><div className="settings-section-title"><UserRound size={18} /><div><Eyebrow>Profile</Eyebrow><h2>Account identity</h2></div></div><div className="settings-fields"><label>Name<input value={user?.name || ""} readOnly /></label><label>Email<input value={user?.email || ""} readOnly /></label><label>Account type<input value={user?.role === "DEVELOPER" ? "Developer" : "Client"} readOnly /></label><label>Profile information<input value={user?.developer_id ? `Developer profile ${shortId(user.developer_id)}` : "Client workspace account"} readOnly /></label></div><div className="integration-note"><FileCheck2 size={16} /><div><strong>Profile edits</strong><span>The current auth API exposes sign in, registration, and `/auth/me`; it does not yet expose a profile update endpoint.</span></div></div></section><section className="panel settings-section"><div className="settings-section-title"><KeyRound size={18} /><div><Eyebrow>Account & security</Eyebrow><h2>Authentication</h2></div></div><div className="settings-list"><div><Mail size={15} /><span>Email authentication</span><strong>{user?.email}</strong></div><div><ShieldCheck size={15} /><span>Session</span><strong>Bearer token stored locally</strong></div><div><KeyRound size={15} /><span>Password changes</span><strong>Not supported by current API</strong></div></div><div className="form-footer"><span>Signing out clears the local Proofrail session.</span><Button variant="secondary" onClick={signOut}><LogOut size={15} /> Sign out</Button></div></section><section className="panel settings-section"><div className="settings-section-title"><CreditCard size={18} /><div><Eyebrow>Payment preferences</Eyebrow><h2>Wallet and network</h2></div></div><div className="settings-list"><div><Wallet size={15} /><span>Connected wallet</span><strong>{developer?.wallet_address || "No wallet stored"}</strong></div><div><Globe2 size={15} /><span>Algorand network</span><strong>{import.meta.env.VITE_ALGORAND_NETWORK || "testnet"}</strong></div><div><CircleDollarSign size={15} /><span>Preferred payment method</span><strong>x402 payment requirement when verification passes</strong></div></div><div className="integration-note"><ShieldCheck size={16} /><div><strong>Credential safety</strong><span>Private keys, mnemonics, and API secrets are never displayed in the workspace UI.</span></div></div></section><section className="panel settings-section"><div className="settings-section-title"><Bell size={18} /><div><Eyebrow>Notifications</Eyebrow><h2>Workspace updates</h2></div></div><div className="settings-list"><div><ClipboardList size={15} /><span>Task updates</span><strong>Uses current workspace refresh</strong></div><div><Bot size={15} /><span>Agent updates</span><strong>No persisted preference endpoint</strong></div><div><FileCheck2 size={15} /><span>Verification results</span><strong>No persisted preference endpoint</strong></div><div><CircleDollarSign size={15} /><span>Payment updates</span><strong>No persisted preference endpoint</strong></div></div></section><section className="panel settings-section wide"><div className="settings-section-title"><Bot size={18} /><div><Eyebrow>Developer settings</Eyebrow><h2>Registered agents</h2></div></div>{user?.role === "DEVELOPER" ? <>{developerError && <p className="form-error">{developerError}</p>}<div className="developer-agent-list">{registeredAgents.length ? registeredAgents.map((agent) => <div className="developer-agent-row" key={agent.agent_id}><div><strong>{agent.name}</strong><span>{agent.endpoint}</span></div><Badge tone={agent.status === "active" ? "lime" : "neutral"}>{agent.status}</Badge><small>{agent.capabilities.slice(0, 3).join(" / ")}</small></div>) : <Empty text="No registered agents found for this developer account yet." />}</div><div className="integration-note"><Globe2 size={16} /><div><strong>Endpoint configuration</strong><span>Agent endpoint, schema, status, and capabilities are persisted through the existing agent registry. Secret developer credentials are not exposed here.</span></div></div></> : <Empty text="Developer settings appear after you create a developer account and register agents." />}</section></div></>;
}

export default function App() {
  const [user, setUser] = useState(api.user());
  const [page, setPage] = useState(user ? "overview" : "home");
  const [auth, setAuth] = useState(null);
  const [agents, setAgents] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [payments, setPayments] = useState([]);
  const [task, setTask] = useState(null);
  const [selectedAgent, setSelectedAgent] = useState(null);
  const [preferredAgent, setPreferredAgent] = useState(null);
  const displayedAgents = agents.length ? agents : demoAgents;

  useEffect(() => {
    api.get("/agents").then(setAgents).catch(() => setAgents([]));
    if (user) {
      api.get("/tasks").then(setTasks).catch(() => setTasks([]));
      api.get("/payments").then(setPayments).catch(() => setPayments([]));
    } else {
      setTasks([]);
      setPayments([]);
    }
  }, [user, page]);

  function signOut() {
    api.signOut();
    setUser(null);
    setPage("home");
  }
  function openWorkspace(nextPage = "overview") {
    setPage(nextPage);
  }
  function requireAuth(nextMode = "login", role = "CLIENT") {
    setAuth({ mode: nextMode, role });
  }
  function hireAgent(agent) {
    if (!user) {
      setAuth({ mode: "register", role: "CLIENT" });
      return;
    }
    setPreferredAgent(agent);
    setPage("create");
  }
  function guardedPage(component, mode = "login", role = "CLIENT") {
    if (user) return component;
    return <SignedOutOverview onAuth={(value) => requireAuth(value, role)} setPage={setPage} />;
  }
  function appContent() {
    if (page === "overview") return user ? <Dashboard tasks={tasks} agents={displayedAgents} payments={payments} setPage={setPage} openTask={(value) => { setTask(value); setPage("workspace"); }} /> : <SignedOutOverview onAuth={requireAuth} setPage={setPage} />;
    if (page === "marketplace") return <Marketplace agents={displayedAgents} onOpen={(value) => { setSelectedAgent(value); setPage("profile"); }} onHire={hireAgent} />;
    if (page === "profile" && selectedAgent) return <AgentProfile agent={selectedAgent} onBack={() => setPage("marketplace")} onHire={hireAgent} />;
    if (page === "create") return guardedPage(<CreateTask preferredAgent={preferredAgent} agents={displayedAgents} onPosted={(value) => { setTask(value); setTasks((current) => [...current, value]); setPreferredAgent(null); }} onViewTask={(value) => { setTask(value); setPage("workspace"); }} onBrowse={() => setPage("marketplace")} />, "register");
    if (page === "workspace" && task) return <Workspace task={task} onBack={() => setPage("overview")} />;
    if (page === "publish") return guardedPage(<Publish onDone={() => { api.get("/agents").then(setAgents).catch(() => {}); }} />, "register", "DEVELOPER");
    if (page === "payments") return guardedPage(<PaymentHistory payments={payments} tasks={tasks} agents={displayedAgents} user={user} setPage={setPage} />);
    if (page === "settings") return guardedPage(<SettingsPage user={user} agents={displayedAgents} signOut={signOut} />);
    return user ? <Dashboard tasks={tasks} agents={displayedAgents} payments={payments} setPage={setPage} openTask={(value) => { setTask(value); setPage("workspace"); }} /> : <SignedOutOverview onAuth={requireAuth} setPage={setPage} />;
  }

  const inWorkspace = page !== "home";
  return <>{inWorkspace ? <Shell page={page} setPage={setPage} user={user} signOut={signOut} onAuth={requireAuth}>{appContent()}</Shell> : <Landing onAuth={(mode) => setAuth({ mode, role: "CLIENT" })} onExplore={openWorkspace} />}{auth && <AuthModal mode={auth.mode} role={auth.role} setRole={(role) => setAuth({ ...auth, role })} setMode={(mode) => setAuth({ ...auth, mode })} onClose={() => setAuth(null)} onComplete={(loggedUser) => { setUser(loggedUser); setAuth(null); setPage(loggedUser.role === "DEVELOPER" ? "publish" : "overview"); }} />}</>;
}
