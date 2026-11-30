import { useEffect, useState } from "react";
import { getChanges, resetBaseline, type Changes } from "../services/api";

export function ChangesPanel({ projectId, refreshKey, onOpen }: { projectId: string; refreshKey: number; onOpen: (path: string) => void }) {
  const [changes, setChanges] = useState<Changes | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    getChanges(projectId, controller.signal).then(setChanges).catch((reason: unknown) => {
      if ((reason as { name?: string }).name !== "AbortError") setError("Unable to load changes");
    });
    return () => controller.abort();
  }, [projectId, refreshKey]);
  return <section className="changes-panel" aria-label="Changes">
    <div className="panel-heading"><span>CHANGES ({changes?.summary.files ?? 0})</span><button aria-label="Reset baseline" onClick={() => void resetBaseline(projectId).then(() => location.reload())}>Reset baseline</button></div>
    {error && <p role="alert">{error}</p>}
    {changes?.files.map((file) => <button className="change-file" key={file.path} onClick={() => onOpen(file.path)} aria-label={`Open ${file.status} ${file.path}`}><b>{file.status}</b><span>{file.path}</span><small>+{file.added} −{file.deleted}</small></button>)}
    {changes && !changes.files.length && <p className="no-files">No working changes</p>}
  </section>;
}
