/**
 * RippleGraph – Global Notification System (Phase 2)
 *
 * Usage:
 *   const { notify } = useNotifications();
 *   notify({ title: "Analysis done!", message: "7 symbols affected.", type: "success" });
 *
 * Wrap your app root with <NotificationProvider>.
 */
import {
  createContext,
  useCallback,
  useContext,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { CheckCircle2, Info, AlertTriangle, XCircle, X, Loader2 } from "lucide-react";

// ─── Types ───────────────────────────────────────────────────────────────────

export type NotifType = "success" | "error" | "info" | "warning" | "loading";

export interface Notification {
  id: string;
  type: NotifType;
  title: string;
  message?: string;
  progress?: number;   // 0–100, only shown for type="loading"
  duration?: number;   // ms, 0 = sticky
}

interface NotifContextValue {
  notify: (n: Omit<Notification, "id">) => string;
  update: (id: string, patch: Partial<Omit<Notification, "id">>) => void;
  dismiss: (id: string) => void;
}

// ─── Context ─────────────────────────────────────────────────────────────────

const NotifContext = createContext<NotifContextValue | null>(null);

export function useNotifications(): NotifContextValue {
  const ctx = useContext(NotifContext);
  if (!ctx) throw new Error("useNotifications must be used inside <NotificationProvider>");
  return ctx;
}

// ─── Icons ───────────────────────────────────────────────────────────────────

function NotifIcon({ type }: { type: NotifType }) {
  const props = { size: 18, className: "notif-icon" };
  switch (type) {
    case "success": return <CheckCircle2 {...props} style={{ color: "#10b981" }} />;
    case "error":   return <XCircle      {...props} style={{ color: "#ef4444" }} />;
    case "warning": return <AlertTriangle {...props} style={{ color: "#f59e0b" }} />;
    case "loading": return <Loader2      {...props} style={{ color: "#3b82f6" }} className="spin notif-icon" />;
    default:        return <Info         {...props} style={{ color: "#3b82f6" }} />;
  }
}

// ─── Single Toast ────────────────────────────────────────────────────────────

function Toast({ notif, onDismiss }: { notif: Notification; onDismiss: (id: string) => void }) {
  return (
    <div className={`notif-toast ${notif.type}`} role="alert" aria-live="polite">
      <NotifIcon type={notif.type} />
      <div className="notif-body">
        <div className="notif-title">{notif.title}</div>
        {notif.message && <div className="notif-msg">{notif.message}</div>}
        {notif.type === "loading" && notif.progress !== undefined && (
          <div className="notif-progress-bar" style={{ width: `${notif.progress}%` }} />
        )}
      </div>
      {notif.type !== "loading" && (
        <button className="notif-close" onClick={() => onDismiss(notif.id)} aria-label="Dismiss">
          <X size={14} />
        </button>
      )}
    </div>
  );
}

// ─── Provider ────────────────────────────────────────────────────────────────

export function NotificationProvider({ children }: { children: ReactNode }) {
  const [notifs, setNotifs] = useState<Notification[]>([]);
  const timers = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());

  const dismiss = useCallback((id: string) => {
    const t = timers.current.get(id);
    if (t) { clearTimeout(t); timers.current.delete(id); }
    setNotifs((prev) => prev.filter((n) => n.id !== id));
  }, []);

  const notify = useCallback(
    (n: Omit<Notification, "id">): string => {
      const id = `notif-${Date.now()}-${Math.random().toString(36).slice(2)}`;
      const duration = n.duration ?? (n.type === "loading" ? 0 : n.type === "error" ? 7000 : 4000);
      setNotifs((prev) => [...prev.slice(-4), { ...n, id }]);  // cap at 5 toasts
      if (duration > 0) {
        const t = setTimeout(() => dismiss(id), duration);
        timers.current.set(id, t);
      }
      return id;
    },
    [dismiss]
  );

  const update = useCallback(
    (id: string, patch: Partial<Omit<Notification, "id">>) => {
      setNotifs((prev) =>
        prev.map((n) => (n.id === id ? { ...n, ...patch } : n))
      );
      // Auto-dismiss after update if completed
      if (patch.type && patch.type !== "loading") {
        const duration = patch.duration ?? (patch.type === "error" ? 7000 : 4000);
        if (duration > 0) {
          const existing = timers.current.get(id);
          if (existing) clearTimeout(existing);
          const t = setTimeout(() => dismiss(id), duration);
          timers.current.set(id, t);
        }
      }
    },
    [dismiss]
  );

  return (
    <NotifContext.Provider value={{ notify, update, dismiss }}>
      {children}
      <div className="notif-container" aria-label="Notifications">
        {notifs.map((n) => (
          <Toast key={n.id} notif={n} onDismiss={dismiss} />
        ))}
      </div>
    </NotifContext.Provider>
  );
}
