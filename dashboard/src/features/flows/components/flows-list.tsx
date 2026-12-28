import { useState } from 'react';

import { Card } from '@/components/ui/card';
import { ErrorMessage } from '@/components/ui/error-message';
import { SelectField } from '@/components/ui/form/select-field';
import { Loading } from '@/components/ui/loading';
import { usePeriod } from '@/components/ui/period-selector/use-period';
import { STRATEGY_KIND_CHOICES } from '@/utils/strategy-kind';

import { useFlowOverviews, type FlowOverview } from '../api/get-flow-overviews';

import { FlowOverviewCard } from './flow-overview-card';

const KIND_INFO =
  "Mostra solo i flussi che decidono in questo modo: con l'IA, con una strategia classica o con regole tue.";

// No kind chosen lists every flow (R7.1.1).
const ofKind = (flows: FlowOverview[], kind: string): FlowOverview[] =>
  kind === '' ? flows : flows.filter((flow) => flow.strategy_kind === kind);

/**
 * The flows in use of the user, each at a glance, with its results in the period chosen above the list (R2.2.2, R6.4.2),
 * filtered by how they decide (R7.1.1).
 */
export const FlowsList = () => {
  const [period] = usePeriod();
  const [kind, setKind] = useState('');
  const flows = useFlowOverviews(period);
  if (flows.isPending) {
    return <Loading />;
  }
  // A failed rereading keeps the flows already read on the page: the warning is the page's (ADR 0119).
  if (flows.data === undefined) {
    return <ErrorMessage error={flows.error} />;
  }
  if (flows.data.length === 0) {
    return <p>Non hai ancora flussi.</p>;
  }
  const listed = ofKind(flows.data, kind);
  return (
    <>
      <div className="mb-3 max-w-xs">
        <SelectField
          id="flows-kind"
          label="Tipo"
          info={KIND_INFO}
          placeholder="Tutti i tipi"
          choices={STRATEGY_KIND_CHOICES}
          value={kind}
          onChange={(event) => setKind(event.target.value)}
        />
      </div>
      {listed.length === 0 ? (
        <p>Nessun flusso di questo tipo.</p>
      ) : (
        <ul aria-label="Flussi" className="space-y-3">
          {listed.map((flow) => (
            <Card as="li" key={flow.id}>
              <FlowOverviewCard flow={flow} />
            </Card>
          ))}
        </ul>
      )}
    </>
  );
};
