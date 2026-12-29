import { useEffect, useState } from 'react';
import { readableError, request } from './api';

// Replacing a selection invalidates any older response, even on a slow connection.
export function useReport<T>(path: string | null) {
  const [revision, setRevision] = useState(0);
  const [response, setResponse] = useState<{ path: string; revision: number; data?: T; error?: string }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    request<T>(path, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setResponse({ path, revision, data }); })
      .catch(e => { if (!controller.signal.aborted) setResponse({ path, revision, error: readableError(e) }); });
    return () => controller.abort();
  }, [path, revision]);
  const current = response?.path === path ? response : null;
  return {
    data: current?.data, error: current?.error,
    loading: !!path && current?.revision !== revision,
    refresh: () => setRevision(v => v + 1),
  };
}
