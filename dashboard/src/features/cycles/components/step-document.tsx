import { CollapsibleSection } from '@/components/ui/collapsible-section';
import { DETAIL_VALUE, DETAILS_GRID } from '@/components/ui/details-list';
import { StrategyRankingTable } from '@/components/ui/strategy-ranking-table';
import { strategyDecisionOf } from '@/types/strategy-decision';
import { formatPrice } from '@/utils/format-amount';

import type { StepDocument } from '../api/get-cycle';
import {
  contextOf,
  decisionsOf,
  exitPlanOf,
  sourcesOf,
  type AgentDecision,
  type ContextMessage,
  type Decision,
  type SourceReading,
} from '../utils/cycle-documents';

import { DecisionLabel } from './decision-label';
import { RecordedText, RecordedValue } from './recorded-text';

// The steps by the names the API gives them (R1.2.1).
const COLLECT_SOURCES = 'raccolta dei dati delle fonti';
const COMPOSE_CONTEXT = 'composizione del contesto';
const AGENT_DECISION = "decisione dell'agente";

const SOURCES_TITLE = 'Dati delle fonti';
const CONTEXT_TITLE = 'Contesto inviato';
const DECISIONS_TITLE = 'Decisioni e ragionamento';
const STRATEGY_DECISION_TITLE = 'Decisione della strategia';

const TITLE_OF_STEP: Readonly<Record<string, string>> = {
  'lettura dello stato del flusso': "Flusso all'avvio",
  'controllo del rischio': 'Controllo del rischio',
  'esecuzione degli ordini': 'Esecuzione degli ordini',
  'aggiornamento dello stato del flusso': 'Flusso alla fine',
};

const RecordedSection = ({ title, value }: { title: string; value: unknown }) => (
  <CollapsibleSection title={title}>
    <RecordedValue value={value} />
  </CollapsibleSection>
);

const SourcesSection = ({ readings }: { readings: SourceReading[] }) => (
  <CollapsibleSection title={SOURCES_TITLE}>
    {readings.map((reading) => (
      <div key={reading.fonte}>
        <h3 className="font-medium">{reading.fonte}</h3>
        <RecordedValue value={reading.dati} />
      </div>
    ))}
  </CollapsibleSection>
);

const ContextSection = ({ messages }: { messages: ContextMessage[] }) => (
  <CollapsibleSection title={CONTEXT_TITLE}>
    {messages.map((message, index) => (
      // The messages have no identity of their own: their order is the context.
      <div key={index}>
        <h3 className="font-medium">{message.ruolo}</h3>
        <RecordedText text={message.contenuto} />
      </div>
    ))}
  </CollapsibleSection>
);

const DetailOf = ({ term, value }: { term: string; value: string | null }) =>
  value === null ? null : (
    <>
      <dt className="font-medium text-slate-600">{term}</dt>
      <dd className={DETAIL_VALUE}>{value}</dd>
    </>
  );

// The confidence and the levels of the plan as the agent gave them, in one shared label-value list (ADR
// piano-di-uscita-nella-dashboard, ADR confidenza-nella-dashboard).
const DecisionDetailsOf = ({ decision }: { decision: Decision }) => {
  const plan = exitPlanOf(decision);
  const confidence = decision.confidence ?? null;
  if (plan === undefined && confidence === null) {
    return null;
  }
  return (
    <div role="group" aria-label={`Decisione su ${decision.asset}`}>
      <dl className={`${DETAILS_GRID} text-sm`}>
        <DetailOf term="Confidenza" value={confidence === null ? null : String(confidence)} />
        {plan !== undefined && (
          <>
            <DetailOf
              term="Obiettivo"
              value={plan.target === null ? null : formatPrice(plan.target)}
            />
            <DetailOf term="Stop" value={plan.stop === null ? null : formatPrice(plan.stop)} />
            <DetailOf term="Invalidazione" value={plan.invalidation} />
          </>
        )}
      </dl>
    </div>
  );
};

const DecisionSections = ({ decision }: { decision: AgentDecision }) => (
  <>
    <CollapsibleSection title={DECISIONS_TITLE}>
      {decision.decisioni.length === 0 && <p>Nessuna decisione valida.</p>}
      {decision.decisioni.map((each) => (
        <div key={each.asset}>
          <h3 className="font-medium">
            <DecisionLabel decision={each} />
          </h3>
          <DecisionDetailsOf decision={each} />
          <RecordedText text={each.reasoning} />
        </div>
      ))}
      {decision.scartate.length > 0 && (
        <div>
          <h3 className="font-medium">Decisioni scartate</h3>
          <RecordedValue value={decision.scartate} />
        </div>
      )}
      {decision.mancanti.length > 0 && <p>Asset senza decisione: {decision.mancanti.join(', ')}</p>}
    </CollapsibleSection>
    <CollapsibleSection title="Risposta integrale dell'agente">
      <RecordedText text={decision.risposta} />
    </CollapsibleSection>
  </>
);

/** What one step produced; a document of a shape it does not know is shown as it is. */
export const StepDocumentView = ({ document }: { document: StepDocument }) => {
  const { step, content } = document;
  if (step === COLLECT_SOURCES) {
    const readings = sourcesOf(content);
    return readings === undefined ? (
      <RecordedSection title={SOURCES_TITLE} value={content} />
    ) : (
      <SourcesSection readings={readings} />
    );
  }
  if (step === COMPOSE_CONTEXT) {
    const messages = contextOf(content);
    return messages === undefined ? (
      <RecordedSection title={CONTEXT_TITLE} value={content} />
    ) : (
      <ContextSection messages={messages} />
    );
  }
  if (step === AGENT_DECISION) {
    // A classic strategy decided the cycle, without a model: its ranking stands where the reasoning of the model would
    // (R7.1.1, R7.2.5).
    const strategyDecision = strategyDecisionOf(content);
    if (strategyDecision !== undefined) {
      return (
        <CollapsibleSection title={STRATEGY_DECISION_TITLE}>
          <StrategyRankingTable decision={strategyDecision} />
        </CollapsibleSection>
      );
    }
    const decision = decisionsOf(content);
    return decision === undefined ? (
      <RecordedSection title={DECISIONS_TITLE} value={content} />
    ) : (
      <DecisionSections decision={decision} />
    );
  }
  return <RecordedSection title={TITLE_OF_STEP[step] ?? step} value={content} />;
};
