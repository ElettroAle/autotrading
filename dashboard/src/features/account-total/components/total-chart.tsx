import { useId, useState } from 'react';

import { curveStyleOf, TimeLines, type ChartLine } from '@/components/charts/time-lines';
import { Card } from '@/components/ui/card';

import type { AccountTotalData, TotalPoint } from '../api/get-account-total';

const TOTAL = 'Totale';

const amountFormat = new Intl.NumberFormat('it-IT', { maximumFractionDigits: 2 });
const amountText = (value: number): string => amountFormat.format(value);

const pointsOf = (points: readonly TotalPoint[]) =>
  points.map((point) => ({ plannedAt: point.instant, value: Number(point.value) }));

// Each line keeps its own style whichever lines are shown: the total the first, then the flows in their order.
const linesOf = (total: AccountTotalData, shown: ReadonlySet<string>): ChartLine[] => [
  { id: TOTAL, name: TOTAL, points: pointsOf(total.points), ...curveStyleOf(0) },
  ...total.flows
    .map((flow, index) => ({
      id: flow.flow_id,
      name: flow.flow_name,
      points: pointsOf(flow.points),
      ...curveStyleOf(index + 1),
    }))
    .filter((line) => shown.has(line.id)),
];

const toggled = (shown: ReadonlySet<string>, id: string): ReadonlySet<string> => {
  const next = new Set(shown);
  if (!next.delete(id)) {
    next.add(id);
  }
  return next;
};

/** The value of the account in time: the line of the total and, on request, the line of each flow (R2.2.9). */
export const TotalChart = ({ total }: { readonly total: AccountTotalData }) => {
  const titleId = useId();
  const [shown, setShown] = useState<ReadonlySet<string>>(new Set());
  return (
    <Card as="section" aria-labelledby={titleId} className="mt-4 min-w-0">
      <h3 id={titleId} className="text-lg font-semibold">
        Valore nel tempo
      </h3>
      {total.points.length === 0 ? (
        <p className="text-slate-600">Nessun ciclo nel periodo</p>
      ) : (
        <>
          <fieldset className="my-2 flex flex-wrap gap-x-4">
            <legend className="text-sm text-slate-600">Linee dei flussi</legend>
            {total.flows.map((flow) => (
              <label key={flow.flow_id} className="inline-flex min-h-11 items-center gap-2">
                <input
                  type="checkbox"
                  checked={shown.has(flow.flow_id)}
                  onChange={() => setShown((current) => toggled(current, flow.flow_id))}
                />
                {flow.flow_name}
              </label>
            ))}
          </fieldset>
          <TimeLines
            label="Valore del conto nel tempo"
            lines={linesOf(total, shown)}
            text={amountText}
          />
        </>
      )}
    </Card>
  );
};
