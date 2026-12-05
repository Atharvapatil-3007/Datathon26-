/**
 * The "AI Assistant" page.
 *
 * Audit Medium: this page used to answer from a separate, client-side rule
 * engine (`lib/assistantEngine.ts`) over the cached analysis, while "Ask AI"
 * on the analysis pages used the backend chat, so the same question could
 * get two different answers. Both now use the backend chat (`ChatPanel`)
 * with the same dataset, mode and session, so they agree and share the
 * conversation.
 */
import { useMemo, useSyncExternalStore } from "react";
import { Link } from "react-router-dom";
import { Card } from "@/components/ui/Card";
import { PageHeader } from "@/components/ui/PageHeader";
import { EmptyState } from "@/components/ui/States";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { BRAND } from "@/config/brand";
import {
  getLastAnalysisMode,
  getLastAnalysisResult,
  getLastDatasetId,
  getLastDatasetName,
  getRememberedDomain,
  subscribeActiveDataset,
} from "@/lib/assistantContext";
import type { AnalysisMode } from "@/lib/types";

const MODE_LABEL: Record<AnalysisMode, string> = {
  self_analysis: "Self analysis",
  merger_partnership_analysis: "Merger analysis",
  competitor_market_benchmark: "Competitor benchmark",
};

export default function AssistantPage() {
  const datasetId = useSyncExternalStore(subscribeActiveDataset, getLastDatasetId);
  const datasetName = useSyncExternalStore(subscribeActiveDataset, getLastDatasetName);

  // Use the last analysis only if it was run on the active dataset.
  const context = useMemo(() => {
    const result = getLastAnalysisResult();
    const mode = getLastAnalysisMode();
    const matches = !!result && !!datasetId && result.primary_entity?.entity_id === datasetId;
    return {
      mode: (matches && mode) || ("self_analysis" as AnalysisMode),
      secondary: matches ? result!.secondary_entity : null,
      market: matches ? result!.market_entity : null,
      domain: datasetId ? getRememberedDomain(datasetId)?.domain ?? null : null,
    };
  }, [datasetId]);

  if (!datasetId) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Financial Intelligence Assistant"
          title="Ask about your data"
          subtitle={`${BRAND.name} answers questions about a dataset you've opened. Pick one to start.`}
        />
        <EmptyState
          title="No dataset selected"
          hint="Open a dataset (or run an analysis) and the assistant will answer from its numbers."
          action={
            <Link to="/datasets" className="text-sm font-medium text-brand hover:text-brand-strong">
              Go to datasets →
            </Link>
          }
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Financial Intelligence Assistant"
        title="Ask about your data"
        subtitle={`The same assistant as "Ask AI" on the analysis pages: answers come from ${datasetName ?? "your dataset"}'s verified numbers, with the evidence behind each one.`}
      />

      <div className="grid grid-cols-1 lg:grid-cols-[1fr_320px] gap-6">
        <ChatPanel
          datasetId={datasetId}
          datasetName={datasetName ?? undefined}
          analysisMode={context.mode}
          businessDomain={context.domain}
          secondaryDatasetId={context.secondary?.entity_id ?? null}
          secondaryDatasetName={context.secondary?.display_name ?? null}
          marketDatasetId={context.market?.entity_id ?? null}
          marketDatasetName={context.market?.display_name ?? null}
          title="Financial Intelligence Assistant"
        />

        <div className="space-y-4">
          <Card eyebrow="Context" title="What I'm reading">
            <dl className="space-y-2 text-sm">
              <ContextRow label="Dataset" value={datasetName ?? datasetId} />
              <ContextRow label="Analysis" value={MODE_LABEL[context.mode]} />
              {context.secondary && <ContextRow label="Compared with" value={context.secondary.display_name} />}
              {context.market && <ContextRow label="Market" value={context.market.display_name} />}
            </dl>
            <Link
              to={`/datasets/${datasetId}/analysis`}
              className="mt-3 inline-block text-xs text-ink-muted hover:text-ink"
            >
              Open analysis hub →
            </Link>
          </Card>

          <Card eyebrow="How this works" title="Grounded, not generative">
            <p className="text-xs text-ink-muted leading-relaxed">
              Every answer is computed from your dataset on the server and shows the values it used, labelled
              <span className="text-ink"> Reported</span>, <span className="text-ink">Calculated</span>,
              <span className="text-ink"> Estimated</span> or <span className="text-ink">Scenario</span>, the same
              labels used elsewhere in the app.
            </p>
          </Card>
        </div>
      </div>
    </div>
  );
}

function ContextRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="text-ink-faint text-xs">{label}</dt>
      <dd className="text-ink text-right truncate" title={value}>
        {value}
      </dd>
    </div>
  );
}
