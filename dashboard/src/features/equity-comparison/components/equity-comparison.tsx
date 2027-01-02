import { ComparisonChart, type ComparedSeries } from '@/components/charts/comparison-chart';
import { ErrorMessage } from '@/components/ui/error-message';
import { Loading } from '@/components/ui/loading';
import { isComplete, usePeriod, type Period } from '@/components/ui/period-selector/use-period';
import { useComparedTrials } from '@/hooks/use-compared-trials';
import { formatDayRange } from '@/utils/format-day-range';

import { useComparedEquities, useComparedTrialEquities } from '../api/get-compared-equities';
import { useComparedFlowIds } from '../hooks/use-compared-flow-ids';

import { OfferedTrials } from './offered-trials';

/** A flow the user can compare: the name is what the legend shows. */
export type ComparableFlow = { readonly id: string; readonly name: string };

const trialName = ({ flow_name: flow, since, until }: TrialName): string =>
  `${flow} (PROVA ${formatDayRange(since, until)})`;

type TrialName = { readonly flow_name: string; readonly since: string; readonly until: string };

const ComparedCurves = ({
  flows,
  trialIds,
  period,
}: {
  flows: readonly ComparableFlow[];
  trialIds: readonly string[];
  period: Period;
}) => {
  const equities = useComparedEquities(
    flows.map((flow) => flow.id),
    period,
  );
  const trials = useComparedTrialEquities(trialIds, period);
  const reads = [...equities, ...trials];
  // A failed rereading keeps the curves already read on the page: the warning is the page's (ADR 0119).
  const [error] = reads.flatMap((read) =>
    read.error === null || read.data !== undefined ? [] : [read.error],
  );
  if (error !== undefined) {
    return <ErrorMessage error={error} />;
  }
  if (reads.some((read) => read.isPending)) {
    return <Loading />;
  }
  const series: ComparedSeries[] = [
    ...flows.map((flow, index) => ({ ...flow, points: equities[index]?.data ?? [] })),
    ...trials.flatMap((read, index) =>
      read.data === undefined
        ? []
        : [{ id: trialIds[index] ?? '', name: trialName(read.data), points: read.data.points }],
    ),
  ];
  if (series.every((curve) => curve.points.length === 0)) {
    return <p className="text-slate-600">Nessun ciclo nel periodo scelto</p>;
  }
  return <ComparisonChart series={series} />;
};

const ChosenCurves = ({ flows }: { flows: readonly ComparableFlow[] }) => {
  const [period] = usePeriod();
  const chosen = useComparedFlowIds().flatMap((flowId) =>
    flows.filter((flow) => flow.id === flowId),
  );
  const { chosen: trialIds } = useComparedTrials();
  if (chosen.length === 0 && trialIds.length === 0) {
    return <p className="text-slate-600">Scegli i flussi da confrontare nella classifica.</p>;
  }
  if (!isComplete(period)) {
    return <p className="text-slate-600">Scegli l&apos;inizio e la fine dell&apos;intervallo.</p>;
  }
  return <ComparedCurves flows={chosen} trialIds={trialIds} period={period} />;
};

/**
 * The equity curves of the flows chosen in the ranking, on the same chart and over the period of the page
 * (R2.4.3, ADR 0137). A flow the user does not have is not compared.
 */
export const EquityComparison = ({ flows }: { flows: readonly ComparableFlow[] }) => (
  <>
    <ChosenCurves flows={flows} />
    <OfferedTrials />
  </>
);
