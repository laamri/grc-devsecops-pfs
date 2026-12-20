'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { Icon, type IconName } from './components/ui-icon';

interface Task {
  title: string;
  status: string;
}

type HealthPhase = 'checking' | 'available' | 'unavailable' | 'error';
type Health = { phase: HealthPhase; response: string; checkedAt: string | null };
type Feedback = { type: 'success' | 'error'; message: string } | null;

// The existing same-origin proxies also comply with the CSP from develop.
const AUTH_API = process.env.NEXT_PUBLIC_AUTH_API_URL || '/api/auth';
const TASK_API = process.env.NEXT_PUBLIC_TASK_API_URL || '/api/task';
const initialHealth: Health = { phase: 'checking', response: '', checkedAt: null };
const healthLabels: Record<HealthPhase, string> = {
  checking: 'Vérification…',
  available: 'Disponible',
  unavailable: 'Indisponible',
  error: 'Erreur',
};
const navigation: { id: string; label: string; icon: IconName }[] = [
  { id: 'overview', label: 'Vue d’ensemble', icon: 'overview' },
  { id: 'tasks', label: 'Gestion des tâches', icon: 'tasks' },
  { id: 'services', label: 'Microservices', icon: 'activity' },
];

function statusLabel(status: string) {
  const labels: Record<string, string> = { todo: 'À faire', in_progress: 'En cours', done: 'Terminée', completed: 'Terminée' };
  return Object.hasOwn(labels, status) ? labels[status] : status || 'Sans statut';
}

function statusTone(status: string) {
  if (status === 'todo') return 'pending';
  if (status === 'done' || status === 'completed') return 'available';
  return 'neutral';
}

function fetchSignal(signal?: AbortSignal) {
  const timeout = AbortSignal.timeout(10000);
  return signal ? AbortSignal.any([signal, timeout]) : timeout;
}

async function readHealth(base: string, signal?: AbortSignal): Promise<Health> {
  const checkedAt = () => new Date().toLocaleTimeString('fr-FR');
  try {
    const response = await fetch(`${base}/health`, { signal: fetchSignal(signal) });
    if (!response.ok) return { phase: 'error', response: `HTTP ${response.status}`, checkedAt: checkedAt() };
    const data: unknown = await response.json();
    if (!data || typeof data !== 'object' || !('status' in data) || typeof data.status !== 'string' || !data.status.trim()) {
      return { phase: 'error', response: 'Réponse de santé invalide', checkedAt: checkedAt() };
    }
    return { phase: data.status === 'ok' ? 'available' : 'unavailable', response: data.status, checkedAt: checkedAt() };
  } catch (error) {
    if (signal?.aborted) throw error;
    return {
      phase: error instanceof SyntaxError ? 'error' : 'unavailable',
      response: error instanceof SyntaxError ? 'Réponse de santé invalide' : 'Service injoignable',
      checkedAt: checkedAt(),
    };
  }
}

function HealthBadge({ health }: { health: Health }) {
  return <span className={`status-badge ${health.phase}`}><span className="status-dot" />{healthLabels[health.phase]}</span>;
}

function ServiceCard({ name, port, description, health, icon }: { name: string; port: number; description: string; health: Health; icon: IconName }) {
  return (
    <article className="service-card">
      <div className="service-card-heading">
        <span className="service-icon"><Icon name={icon} /></span>
        <HealthBadge health={health} />
      </div>
      <h3>{name}</h3>
      <p className="service-description">{description}</p>
      <div className="health-response">
        <span className="endpoint"><span>GET</span> /health</span>
        <code>{name} ({port}): {health.phase === 'checking' ? 'Vérification…' : health.response}</code>
      </div>
      <div className="service-checked"><Icon name="clock" /><span>{health.checkedAt ? `Vérifié à ${health.checkedAt}` : 'Vérification en cours'}</span></div>
    </article>
  );
}

export default function Home() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [tasksLoaded, setTasksLoaded] = useState(false);
  const [tasksLoading, setTasksLoading] = useState(true);
  const [tasksError, setTasksError] = useState('');
  const [newTitle, setNewTitle] = useState('');
  const [titleError, setTitleError] = useState('');
  const [creating, setCreating] = useState(false);
  const [feedback, setFeedback] = useState<Feedback>(null);
  const [authHealth, setAuthHealth] = useState<Health>(initialHealth);
  const [taskHealth, setTaskHealth] = useState<Health>(initialHealth);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<string | null>(null);
  const [activeSection, setActiveSection] = useState('overview');
  const titleInput = useRef<HTMLInputElement>(null);

  const fetchTasks = useCallback((signal?: AbortSignal) => {
    return fetch(`${TASK_API}/tasks/`, { signal: fetchSignal(signal) })
      .then((response) => {
        if (!response.ok) throw new Error(`Le service a retourné une erreur HTTP ${response.status}.`);
        return response.json();
      })
      .then((data: unknown) => {
        if (signal?.aborted) return;
        if (!Array.isArray(data) || !data.every((task: unknown) => task !== null && typeof task === 'object' && 'title' in task && typeof task.title === 'string' && 'status' in task && typeof task.status === 'string')) {
          throw new Error('Le format des tâches reçu est invalide.');
        }
        setTasks(data);
        setTasksLoaded(true);
        setTasksError('');
      })
      .catch((error: unknown) => {
        if (!signal?.aborted) setTasksError(error instanceof Error && !(error instanceof TypeError) && error.name !== 'TimeoutError' ? error.message : 'Le service des tâches est injoignable. Réessayez dans un instant.');
      })
      .finally(() => { if (!signal?.aborted) setTasksLoading(false); });
  }, []);

  const checkServices = useCallback(async (signal?: AbortSignal) => {
    await Promise.all([
      readHealth(AUTH_API, signal).then((health) => { if (!signal?.aborted) setAuthHealth(health); }),
      readHealth(TASK_API, signal).then((health) => { if (!signal?.aborted) setTaskHealth(health); }),
    ]);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void fetchTasks(controller.signal);
    void checkServices(controller.signal).catch(() => { /* Effect cleanup cancels pending checks. */ });
    return () => controller.abort();
  }, [fetchTasks, checkServices]);

  useEffect(() => {
    const observer = new IntersectionObserver((entries) => {
      const visible = entries.filter((entry) => entry.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      if (visible[0]) setActiveSection(visible[0].target.id);
    }, { rootMargin: '-80px 0px -50% 0px' });
    navigation.forEach(({ id }) => {
      const section = document.getElementById(id);
      if (section) observer.observe(section);
    });
    return () => observer.disconnect();
  }, []);

  const addTask = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (creating || tasksLoading) return;
    setFeedback(null);
    if (!newTitle.trim()) {
      setTitleError('Saisissez un titre pour votre tâche.');
      titleInput.current?.focus();
      return;
    }
    setTitleError('');
    setCreating(true);
    try {
      const response = await fetch(`${TASK_API}/tasks/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: newTitle, status: 'todo' }),
        signal: fetchSignal(),
      });
      if (!response.ok) throw new Error(`La création a échoué (HTTP ${response.status}). Votre titre a été conservé.`);
      setNewTitle('');
      setSearch('');
      setStatusFilter(null);
      setFeedback({ type: 'success', message: 'Tâche créée avec succès.' });
      setTasksLoading(true);
      await fetchTasks();
    } catch (error) {
      setFeedback({ type: 'error', message: error instanceof Error && error.name === 'TimeoutError' ? 'Le délai de réponse est dépassé. Actualisez la liste avant de réessayer : la tâche a peut-être été créée.' : error instanceof Error && !(error instanceof TypeError) ? error.message : 'La réponse du service n’a pas pu être reçue. Actualisez la liste avant de réessayer.' });
    } finally {
      setCreating(false);
    }
  };

  const statuses = [...new Set(tasks.map((task) => task.status))];
  const filteredTasks = tasks.filter((task) => (statusFilter === null || task.status === statusFilter) && task.title.toLocaleLowerCase('fr').includes(search.trim().toLocaleLowerCase('fr')));
  const checking = authHealth.phase === 'checking' || taskHealth.phase === 'checking';
  const refreshing = tasksLoading || checking;
  const availableServices = [authHealth, taskHealth].filter((health) => health.phase === 'available').length;
  const taskCount = (status?: string) => tasksLoaded ? (status ? tasks.filter((task) => task.status === status).length : tasks.length).toLocaleString('fr-FR') : '—';
  const resetFilters = () => { setSearch(''); setStatusFilter(null); };
  const focusNewTask = () => { setActiveSection('tasks'); titleInput.current?.focus(); };
  const refreshTasks = () => { setTasksLoading(true); void fetchTasks(); };
  const refreshServices = () => { setAuthHealth(initialHealth); setTaskHealth(initialHealth); void checkServices(); };

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Aller au contenu principal</a>
      <aside className="sidebar" aria-label="Espace GovernSecOps">
        <a className="brand" href="#overview" aria-label="GovernSecOps — Accueil" onClick={() => setActiveSection('overview')}>
          <span className="brand-mark"><Icon name="shield" /></span>
          <span className="brand-name">Govern<span>SecOps</span><small>DEVSECOPS &amp; GRC</small></span>
        </a>
        <div className="workspace-label"><span className="workspace-symbol">G</span><span>Espace de démonstration<small>Projet académique · PFS</small></span><span className="demo-dot" /></div>
        <div className="nav-caption">ESPACE DE TRAVAIL</div>
        <nav className="main-nav" aria-label="Navigation principale">
          {navigation.map((item) => (
            <a key={item.id} href={`#${item.id}`} className={`nav-link ${activeSection === item.id ? 'active' : ''}`} aria-current={activeSection === item.id ? 'location' : undefined} onClick={() => setActiveSection(item.id)}>
              <Icon name={item.icon} /><span>{item.label}</span>
              {item.id === 'tasks' && tasksLoaded && <span className="nav-count">{tasks.length}</span>}
            </a>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="project-card"><span className="project-icon"><Icon name="layers" /></span><p>Une architecture.<br /><strong>Trois tiers.</strong></p><div className="stack-line"><span>Next.js</span><i /><span>FastAPI</span><i /><span>MongoDB</span></div></div>
          <div className="sidebar-signature"><Icon name="shield" /><span>DevSecOps <span className="signature-times">×</span> GRC<small>Application de démonstration</small></span></div>
        </div>
      </aside>

      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumb"><Icon name="overview" /><span>Espace de travail</span><span className="breadcrumb-separator">/</span><strong>Tableau de bord</strong></div>
          <div className="topbar-context"><span className="environment-badge"><span className="status-dot" />Démonstration</span><span className="topbar-divider" /><span className="session-label"><Icon name="lock" /><span>Session simulée</span></span></div>
        </header>

        <main id="main-content" className="dashboard" tabIndex={-1}>
          <section id="overview" className="overview-section" aria-labelledby="page-heading">
            <div className="page-heading">
              <div><div className="eyebrow"><span />PILOTEZ L’ESSENTIEL</div><h1 id="page-heading">Vue d’ensemble<span>.</span></h1><p>Vos tâches et vos microservices, dans un même espace.</p></div>
              <div className="page-actions">
                <button type="button" className="button button-secondary" onClick={() => { refreshTasks(); refreshServices(); }} disabled={refreshing || creating}><Icon name="refresh" className={refreshing ? 'spin' : ''} /><span>{refreshing ? 'Actualisation…' : 'Actualiser'}</span></button>
                <button type="button" className="button button-primary" onClick={focusNewTask}><Icon name="plus" />Nouvelle tâche</button>
              </div>
            </div>

            <div className="section-label"><span>ACTIVITÉ DE L’APPLICATION</span><span className="live-label"><span className="status-dot" />Données des API</span></div>
            <div className="metrics-grid">
              <article className="metric-card metric-featured">
                <div className="metric-top"><span>Total des tâches</span><span className="metric-icon"><Icon name="tasks" /></span></div>
                <div className="metric-value">{taskCount()}<span>tâches</span></div>
                <div className="metric-bottom"><span className="mini-dot" />{tasksError ? 'Données non actualisées' : tasksLoading ? 'Chargement des données…' : 'Enregistrées dans MongoDB'}<Icon name="database" /></div>
              </article>
              <article className="metric-card">
                <div className="metric-top"><span>Tâches à faire</span><span className="metric-icon amber"><Icon name="clock" /></span></div>
                <div className="metric-value">{taskCount('todo')}<span>à faire</span></div>
                <div className="metric-bottom"><span className="mini-dot amber" />Statut <code>todo</code><span className="metric-spacer" /><span>À traiter</span></div>
              </article>
              {[{ name: 'Auth Service', health: authHealth, icon: 'lock' as const }, { name: 'Task Service', health: taskHealth, icon: 'server' as const }].map(({ name, health, icon }) => (
                <article className="metric-card" key={name}>
                  <div className="metric-top"><span>{name}</span><span className="metric-icon"><Icon name={icon} /></span></div>
                  <div className={`metric-health ${health.phase}`}><span className="status-dot" />{healthLabels[health.phase]}</div>
                  <div className="metric-bottom"><Icon name="activity" /><span>État de l’endpoint health</span></div>
                </article>
              ))}
            </div>
          </section>

          <div className="content-grid">
            <section id="tasks" className="panel tasks-panel" aria-labelledby="tasks-heading">
              <div className="panel-heading"><div className="panel-eyebrow"><Icon name="tasks" />VOTRE ESPACE DE TRAVAIL</div><h2 id="tasks-heading">Gestion des tâches <span className="count-badge">{taskCount()}</span></h2><p>Organisez les actions qui font avancer votre projet.</p></div>

              <form className="task-form" onSubmit={addTask} noValidate aria-label="Créer une tâche">
                <label htmlFor="new-title">Une nouvelle action à planifier ?</label>
                <div className="task-form-fields">
                  <div className={`input-wrap ${titleError ? 'input-invalid' : ''}`}>
                    <Icon name="plus" />
                    <input ref={titleInput} id="new-title" type="text" value={newTitle} onChange={(event) => { setNewTitle(event.target.value); if (titleError) setTitleError(''); }} placeholder="Donnez un titre à votre tâche…" required disabled={creating} aria-invalid={Boolean(titleError)} aria-describedby={titleError ? 'title-error' : 'task-form-hint'} autoComplete="off" />
                  </div>
                  <button className="button button-primary" type="submit" disabled={creating || tasksLoading}><Icon name={creating ? 'loader' : 'plus'} className={creating ? 'spin' : ''} />{creating ? 'Création…' : 'Ajouter'}</button>
                </div>
                {titleError ? <p id="title-error" className="field-error" role="alert"><Icon name="alert" />{titleError}</p> : <p className="form-hint" id="task-form-hint"><Icon name="info" />Les nouvelles tâches sont créées avec le statut « À faire ».</p>}
                <div aria-live="polite" aria-atomic="true">{feedback && <p className={`feedback ${feedback.type}`}><Icon name={feedback.type === 'success' ? 'circleCheck' : 'alert'} />{feedback.message}</p>}</div>
              </form>

              <div className="task-list-toolbar">
                <h3>Liste des tâches <span>{tasksLoaded ? tasks.length : '—'}</span></h3>
                <div className="search-wrap"><Icon name="search" /><input type="search" aria-label="Rechercher une tâche" placeholder="Rechercher une tâche…" value={search} onChange={(event) => setSearch(event.target.value)} />{search && <button type="button" className="clear-search" aria-label="Effacer la recherche" onClick={() => setSearch('')}><Icon name="close" /></button>}</div>
              </div>
              <div className="task-filters" role="group" aria-label="Filtrer les tâches par statut">
                <button type="button" className={`filter-tab ${statusFilter === null ? 'selected' : ''}`} aria-pressed={statusFilter === null} onClick={() => setStatusFilter(null)}>Toutes <span>{tasksLoaded ? tasks.length : '—'}</span></button>
                {statuses.map((status) => <button type="button" key={status} className={`filter-tab ${statusFilter === status ? 'selected' : ''}`} aria-pressed={statusFilter === status} onClick={() => setStatusFilter(status)} title={`Statut : ${status}`}><span className={`status-dot ${statusTone(status)}`} />{statusLabel(status)}<span>{tasks.filter((task) => task.status === status).length}</span></button>)}
              </div>

              <div className="task-results" aria-busy={tasksLoading}>
                {tasksError && <div className="load-error" role="alert"><Icon name="alert" /><div><strong>Impossible de charger les tâches</strong><p>{tasksError}{tasksLoaded ? ' Les dernières données chargées restent affichées.' : ''}</p></div><button type="button" className="text-button" onClick={refreshTasks} disabled={tasksLoading || creating}>Réessayer<Icon name="refresh" /></button></div>}
                {tasksLoading && !tasksLoaded ? (
                  <div className="empty-state" role="status"><span className="empty-icon"><Icon name="loader" className="spin" /></span><h3>Chargement de vos tâches</h3><p>Récupération des données du Task Service…</p></div>
                ) : !tasksLoaded ? (
                  <div className="empty-state"><span className="empty-icon"><Icon name="server" /></span><h3>Les données sont indisponibles</h3><p>Réessayez lorsque le service sera accessible.</p></div>
                ) : tasks.length === 0 ? (
                  <div className="empty-state"><span className="empty-icon"><Icon name="tasks" /><span className="empty-icon-plus">+</span></span><h3>Une première tâche, un premier pas.</h3><p>Votre espace est prêt. Ajoutez une tâche<br />pour commencer à organiser votre projet.</p><button type="button" className="text-button" onClick={focusNewTask}>Créer ma première tâche<Icon name="arrow" /></button></div>
                ) : filteredTasks.length === 0 ? (
                  <div className="empty-state" role="status"><span className="empty-icon"><Icon name="search" /></span><h3>Aucune tâche ne correspond</h3><p>Essayez un autre titre ou un autre statut.</p><button type="button" className="text-button" onClick={resetFilters}>Réinitialiser les filtres<Icon name="arrow" /></button></div>
                ) : (
                  <><div className="task-table-heading" aria-hidden="true"><span>N°</span><span>TÂCHE</span><span>STATUT</span></div><ul className="task-list" aria-label="Tâches enregistrées" tabIndex={0}>{filteredTasks.map((task, index) => <li className="task-row" key={`${task.title}-${task.status}-${index}`}><span className="task-number">{String(index + 1).padStart(2, '0')}</span><span className="task-title"><span className="task-row-icon"><Icon name="tasks" /></span><span>{task.title || 'Sans titre'}</span></span><span className={`status-badge task-status ${statusTone(task.status)}`} title={`Statut : ${task.status}`}><span className="status-dot" />{statusLabel(task.status)}</span></li>)}</ul></>
                )}
              </div>
              <div className="task-list-footer"><span role="status">{tasksLoaded ? `${filteredTasks.length} tâche${filteredTasks.length > 1 ? 's' : ''} affichée${filteredTasks.length > 1 ? 's' : ''}` : 'En attente des données'}{tasksLoading && tasksLoaded ? ' · Actualisation…' : ''}</span><span className="storage-label"><Icon name="database" />MongoDB</span></div>
            </section>

            <section id="services" className="panel services-panel" aria-labelledby="services-heading">
              <div className="panel-heading"><div className="panel-eyebrow"><Icon name="activity" />SUPERVISION APPLICATIVE</div><div className="services-title"><h2 id="services-heading">Microservices</h2><span className={`service-count ${checking ? '' : availableServices === 2 ? 'available' : 'pending'}`}>{checking ? '…' : availableServices}<span> / 2</span></span></div><p>Un regard sur l’état de vos services.</p></div>
              <div className="service-list" aria-live="polite" aria-atomic="true"><ServiceCard name="Auth Service" port={8001} description="Service d’authentification simulée" health={authHealth} icon="lock" /><ServiceCard name="Task Service" port={8002} description="Service de gestion des tâches" health={taskHealth} icon="server" /></div>
              <div className="health-scope"><Icon name="info" /><p>Ces états reflètent uniquement les endpoints <code>/health</code>. Ils ne vérifient ni la sécurité ni l’ensemble des dépendances.</p></div>
              <button type="button" className="service-refresh" onClick={refreshServices} disabled={checking}><Icon name="refresh" className={checking ? 'spin' : ''} />{checking ? 'Vérification en cours…' : 'Vérifier les services'}<Icon name="arrow" /></button>
            </section>
          </div>

          <footer className="dashboard-footer"><div><span className="footer-brand"><Icon name="shield" />GovernSecOps</span><span className="footer-separator">/</span><span>DevSecOps &amp; GRC — Application de démonstration</span></div><span className="footer-project">PROJET PFS<span className="mini-dot" />ARCHITECTURE 3 TIERS</span></footer>
        </main>
      </div>
    </div>
  );
}
