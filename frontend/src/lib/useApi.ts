"use client";

import { useCallback, useEffect, useState } from "react";

import { api, type ApiOptions } from "./api";

type Result<T> = { key: string; data: T | null; error: Error | null };

/**
 * Load data from the API. Re-fetches when the path, purpose or params change,
 * or when ``reload()`` is called. State is only set when a request settles,
 * and a stale response never overwrites a newer one.
 */
export function useApi<T>(path: string | null, opts: Pick<ApiOptions, "purpose" | "params"> = {}) {
  const paramsJson = JSON.stringify(opts.params ?? {});
  const purpose = opts.purpose ?? null;
  const [nonce, setNonce] = useState(0);
  const key = path ? `${path}|${purpose ?? ""}|${paramsJson}|${nonce}` : "";
  const [result, setResult] = useState<Result<T>>({ key: "", data: null, error: null });

  useEffect(() => {
    if (!path) return;
    let current = true;
    api<T>(path, { purpose, params: JSON.parse(paramsJson) })
      .then((data) => { if (current) setResult({ key, data, error: null }); })
      .catch((error: Error) => { if (current) setResult((r) => ({ key, data: r.data, error })); });
    return () => { current = false; };
  }, [path, purpose, paramsJson, key]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  const loading = Boolean(path) && result.key !== key;
  return { data: path ? result.data : null, error: result.key === key ? result.error : null, loading, reload };
}
