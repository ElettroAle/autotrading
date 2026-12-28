import { Card } from '@/components/ui/card';
import { DETAIL_VALUE, DETAILS_GRID } from '@/components/ui/details-list';
import { useClassicStrategies, type ClassicStrategy } from '@/hooks/use-classic-strategies';

import { useFlow } from '../api/get-flow';
import type { Flow } from '../api/get-flows';

const NOTHING = '—';

type Parameter = { readonly key: string; readonly label: string; readonly value: string };

// The parameters by the labels of the catalog, in its order; before the catalog is read, by their keys.
const parametersOf = (
  strategy: NonNullable<Flow['classic_strategy']>,
  catalog: ClassicStrategy | undefined,
): Parameter[] => {
  const labelled = catalog?.parameters ?? [];
  const keys =
    labelled.length === 0 ? Object.keys(strategy.parameters) : labelled.map(({ key }) => key);
  return keys.map((key) => ({
    key,
    label: labelled.find((parameter) => parameter.key === key)?.label ?? key,
    value: strategy.parameters[key] ?? NOTHING,
  }));
};

const StrategyCard = ({ strategy }: { strategy: NonNullable<Flow['classic_strategy']> }) => {
  const catalog = useClassicStrategies();
  const definition = catalog.data?.find((candidate) => candidate.key === strategy.strategy);
  return (
    <Card as="section" title="Strategia" description={strategy.name} className="mt-4">
      <p className="mb-2">{strategy.summary}</p>
      <dl aria-label="Parametri della strategia" className={`${DETAILS_GRID} text-sm`}>
        {parametersOf(strategy, definition).map(({ key, label, value }) => (
          <div key={key} className="contents">
            <dt className="text-slate-600">{label}</dt>
            <dd className={DETAIL_VALUE}>{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
};

/**
 * The card "Strategia" of the Panoramica of a classic flow: the sentence that sums its strategy up and its parameters
 * (R7.1.1); nothing for a flow that decides otherwise.
 */
export const StrategyOverview = ({ flowId }: { flowId: string }) => {
  const flow = useFlow(flowId);
  const strategy = flow.data?.classic_strategy ?? null;
  return strategy === null ? null : <StrategyCard strategy={strategy} />;
};
