import { useMemo, useState } from 'react';

import { ConfirmationDialog } from '@/components/ui/confirmation-dialog';
import { ErrorMessage } from '@/components/ui/error-message';
import { Loading } from '@/components/ui/loading';
import type { TrialChanges } from '@/types/trial-changes';

import { isDraft, useFlow, type Flow } from '../api/get-flow';
import { useOpenPositions, type HeldPosition } from '../api/get-open-positions';
import { useModifyFlow } from '../api/save-flow';
import {
  changesOf,
  decisionChanged,
  formValuesOf,
  trialChangesOf,
  type FlowFormValues,
} from '../utils/flow-form';

import { FlowForm } from './flow-form';
import { WithCatalogs } from './with-catalogs';

const savedMessageOf = (flow: Flow, modified: Flow): string => {
  if (modified.version !== flow.version) {
    return `Modifiche salvate: versione ${modified.version}`;
  }
  return modified.name === flow.name ? 'Nessuna modifica da salvare' : 'Modifiche salvate';
};

const positionText = ({ asset, side, stop_price: stop }: HeldPosition): string =>
  stop === null ? `${side} su ${asset}` : `${side} su ${asset}, stop loss a ${stop}`;

type StrategyChangeProps = {
  readonly flowId: string;
  readonly onConfirm: () => void;
  readonly onCancel: () => void;
  readonly pending: boolean;
  readonly error: Error | null;
};

/**
 * The confirmation of a change of how the flow decides, with the positions it holds: from the next cycle the new
 * strategy manages them and may close them, with the take profit and stop loss set at their opening (R7.1.1).
 */
const StrategyChangeConfirmation = ({
  flowId,
  onConfirm,
  onCancel,
  pending,
  error,
}: StrategyChangeProps) => {
  const positions = useOpenPositions(flowId);
  const held = positions.data?.positions ?? [];
  return (
    <ConfirmationDialog
      title="Cambiare come decide il flusso?"
      confirmLabel="Conferma il cambio"
      onConfirm={onConfirm}
      onCancel={onCancel}
      pending={pending}
      error={error}
    >
      {positions.isPending && <Loading />}
      {positions.error !== null && <ErrorMessage error={positions.error} />}
      {positions.data !== undefined && held.length === 0 && (
        <p>Il flusso non ha posizioni aperte.</p>
      )}
      {held.length > 0 && (
        <>
          <ul aria-label="Posizioni aperte" className="list-inside list-disc">
            {held.map((position) => (
              <li key={`${position.asset}-${position.side}`}>{positionText(position)}</li>
            ))}
          </ul>
          <p>
            Dal ciclo successivo le gestisce la strategia nuova, che può chiuderle; take profit e
            stop loss restano quelli fissati all&apos;apertura.
          </p>
        </>
      )}
    </ConfirmationDialog>
  );
};

type TryFlow = (changes: TrialChanges) => void;

const FlowEditor = ({ flow, onTry }: { flow: Flow; onTry: TryFlow }) => {
  const modifyFlow = useModifyFlow(flow);
  const [saved, setSaved] = useState<string>();
  const [awaiting, setAwaiting] = useState<FlowFormValues>();
  const values = useMemo(() => formValuesOf(flow), [flow]);

  const apply = async (submitted: FlowFormValues) => {
    setSaved(undefined);
    const modified = await modifyFlow.mutateAsync(changesOf(flow, submitted));
    setAwaiting(undefined);
    setSaved(savedMessageOf(flow, modified));
  };

  // Every change is a new version, in force from the next cycle (R1.1.3); a new name alone is not (ADR
  // nome-del-flusso-modificabile). A change of how the flow decides waits for its confirmation (R7.1.1).
  const save = async (submitted: FlowFormValues) => {
    if (decisionChanged(flow, submitted)) {
      modifyFlow.reset();
      setAwaiting(submitted);
      return;
    }
    await apply(submitted);
  };

  return (
    <div className="space-y-3">
      <h2 className="text-xl font-semibold">{flow.name}</h2>
      <p className="text-slate-600">Versione in vigore: {flow.version}</p>
      <p role="status" className="text-green-800">
        {saved}
      </p>
      {awaiting !== undefined && (
        <StrategyChangeConfirmation
          flowId={flow.id}
          onConfirm={() => void apply(awaiting).catch(() => undefined)}
          onCancel={() => setAwaiting(undefined)}
          pending={modifyFlow.isPending}
          error={modifyFlow.error}
        />
      )}
      <WithCatalogs>
        {(catalogs) => (
          <FlowForm
            {...catalogs}
            values={values}
            accountChosen={isDraft(flow)}
            flowId={flow.id}
            submitLabel="Salva le modifiche"
            onSave={save}
            onTry={(edited) => onTry(trialChangesOf(flow, edited))}
          />
        )}
      </WithCatalogs>
    </div>
  );
};

/** The configuration of a flow of the tenant, changed from the dashboard (R2.3.3). */
export const EditFlow = ({ flowId, onTry }: { flowId: string; onTry: TryFlow }) => {
  const flow = useFlow(flowId);
  if (flow.isPending) {
    return <Loading />;
  }
  if (flow.isError) {
    return <ErrorMessage error={flow.error} />;
  }
  if (flow.data === undefined) {
    return <p>Flusso non trovato.</p>;
  }
  return <FlowEditor flow={flow.data} onTry={onTry} />;
};
