/**
 * Loads the solution plans (explained, simulated and compared fixes) for
 * every weakness and risk of an analysis result. Plans are deterministic and
 * computed by the backend in milliseconds; one request per result is shared by
 * the Weaknesses and Risks sections.
 */
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { AnalysisResult, SolutionPlans } from "@/lib/types";

const cache = new WeakMap<AnalysisResult, SolutionPlans>();
const inflight = new WeakMap<AnalysisResult, Promise<SolutionPlans>>();

function load(result: AnalysisResult): Promise<SolutionPlans> {
  const running = inflight.get(result);
  if (running) return running;
  const promise = api.analysisSolutions(result).then((plans) => {
    cache.set(result, plans);
    return plans;
  });
  inflight.set(result, promise);
  promise.catch(() => inflight.delete(result));
  return promise;
}

export function useSolutionPlans(result: AnalysisResult) {
  const [plans, setPlans] = useState<SolutionPlans | null>(() => cache.get(result) ?? null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const hit = cache.get(result);
    if (hit) {
      setPlans(hit);
      return;
    }
    let alive = true;
    setPlans(null);
    setError(null);
    load(result).then(
      (p) => alive && setPlans(p),
      (err) => alive && setError((err as ApiError).message || "Could not load solutions."),
    );
    return () => {
      alive = false;
    };
  }, [result]);

  return { plans, error, loading: !plans && !error };
}
