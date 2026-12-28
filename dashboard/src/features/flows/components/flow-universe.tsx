import { useId } from 'react';

import { Card } from '@/components/ui/card';
import { CollapsibleSection } from '@/components/ui/collapsible-section';
import { DETAIL_VALUE, DETAILS_GRID } from '@/components/ui/details-list';

import { useFlowUniverse } from '../api/get-flow-universe';
import { assetsText, universeSummaryOf } from '../utils/universe-summary';

/**
 * The automatic universe of the flow in the overview: how many assets, when it was updated and when it will be, the
 * assets that entered and left at the latest update and, on demand, the whole list; nothing for a flow with the list
 * of assets (R7.2.4, ADR universo-automatico-degli-asset-per-volume).
 */
export const FlowUniverse = ({ flowId }: { flowId: string }) => {
  const titleId = useId();
  const universe = useFlowUniverse(flowId).data;
  if (universe === undefined || universe === null) {
    return null;
  }
  return (
    <Card as="section" aria-labelledby={titleId} className="mt-4 space-y-2">
      <h3 id={titleId} className="text-lg font-semibold">
        Universo automatico
      </h3>
      <p>{universeSummaryOf(universe)}</p>
      <dl className={DETAILS_GRID}>
        <dt className="font-semibold">Entrati</dt>
        <dd className={DETAIL_VALUE}>{assetsText(universe.entered)}</dd>
        <dt className="font-semibold">Usciti</dt>
        <dd className={DETAIL_VALUE}>{assetsText(universe.exited)}</dd>
      </dl>
      <CollapsibleSection title="Lista completa" open={false}>
        <p>{assetsText(universe.assets)}</p>
      </CollapsibleSection>
    </Card>
  );
};
