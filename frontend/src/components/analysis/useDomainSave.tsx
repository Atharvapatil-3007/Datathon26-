/**
 * Save a dataset's business domain and *tell the user* when it fails
 * (previously every page swallowed the error with `.catch(() => undefined)`).
 */
import { useCallback, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { ErrorBanner } from "@/components/ui/States";

interface Pending {
  datasetId: string;
  domain: string;
  subcategory?: string;
}

export function useDomainSave() {
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const last = useRef<Pending | null>(null);

  const save = useCallback(async (datasetId: string, domain: string, subcategory?: string): Promise<boolean> => {
    last.current = { datasetId, domain, subcategory };
    setSaving(true);
    setError(null);
    try {
      await api.updateDatasetDomain(datasetId, domain, subcategory || undefined);
      return true;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : (err as Error).message || "Unknown error");
      return false;
    } finally {
      setSaving(false);
    }
  }, []);

  const retry = useCallback(() => {
    const p = last.current;
    if (p) void save(p.datasetId, p.domain, p.subcategory);
  }, [save]);

  const notice = error ? (
    <ErrorBanner
      title="Couldn't save the business domain"
      detail={`${error} This analysis still uses your choice, but it won't be remembered next time.`}
      onRetry={saving ? undefined : retry}
      onDismiss={() => setError(null)}
    />
  ) : null;

  return { save, saving, error, retry, notice };
}
