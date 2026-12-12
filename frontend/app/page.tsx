'use client';

import { useEffect, useState } from 'react';
import styles from './page.module.css';

interface Task {
  title: string;
  status: string;
}

const AUTH_API = process.env.NEXT_PUBLIC_AUTH_API_URL || 'http://localhost:8001';
const TASK_API = process.env.NEXT_PUBLIC_TASK_API_URL || 'http://localhost:8002';

export default function Home() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [newTitle, setNewTitle] = useState('');
  const [authHealth, setAuthHealth] = useState('Vérification...');
  const [taskHealth, setTaskHealth] = useState('Vérification...');

  const fetchTasks = async () => {
    try {
      const res = await fetch(`${TASK_API}/tasks/`);
      if (res.ok) {
        const data = await res.json();
        setTasks(data);
      }
    } catch (err) {
      console.error('Erreur lors de la récupération des tâches:', err);
    }
  };

  useEffect(() => {
    fetch(`${AUTH_API}/health`)
      .then((res) => res.json())
      .then((d) => setAuthHealth(d.status || 'ok'))
      .catch(() => setAuthHealth('Hors ligne'));

    fetch(`${TASK_API}/health`)
      .then((res) => res.json())
      .then((d) => setTaskHealth(d.status || 'ok'))
      .catch(() => setTaskHealth('Hors ligne'));

    fetch(`${TASK_API}/tasks/`)
      .then((res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        return res.json();
      })
      .then((data: Task[]) => setTasks(data))
      .catch((err) => console.error('Erreur de chargement des tâches:', err));
  }, []);

  const addTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;

    try {
      const res = await fetch(`${TASK_API}/tasks/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: newTitle, status: 'todo' }),
      });

      if (res.ok) {
        setNewTitle('');
        fetchTasks();
      }
    } catch (err) {
      console.error('Erreur lors de l’ajout:', err);
    }
  };

  return (
    <main className={styles.root}>
      <h1>Vérification US05 - Application 3-Tiers</h1>

      <div className={styles.healthRow}>
        <div
          className={`${styles.badge} ${authHealth === 'ok' ? styles.healthy : styles.unhealthy}`}
        >
          <strong>Auth Service (8001):</strong> {authHealth}
        </div>
        <div
          className={`${styles.badge} ${taskHealth === 'ok' ? styles.healthy : styles.unhealthy}`}
        >
          <strong>Task Service (8002):</strong> {taskHealth}
        </div>
      </div>

      <form onSubmit={addTask} className={styles.form}>
        <input
          type="text"
          placeholder="Nouvelle tâche..."
          value={newTitle}
          onChange={(e) => setNewTitle(e.target.value)}
          className={styles.input}
        />
        <button type="submit" className={styles.button}>
          Ajouter
        </button>
      </form>

      <h2>Tâches persistées en MongoDB ({tasks.length})</h2>
      <ul>
        {tasks.map((task, idx) => (
          <li key={idx} className={styles.task}>
            {task.title} <span className={styles.status}>({task.status})</span>
          </li>
        ))}
      </ul>
    </main>
  );
}
