import { useSearchParams } from 'react-router';

import { ComparisonChart } from '@/components/charts/comparison-chart';
import { Card } from '@/components/ui/card';
import { ErrorMessage } from '@/components/ui/error-message';
import { Loading } from '@/components/ui/loading';
import { comparedTrialsIn } from '@/utils/compared-flows';
import { formatDayRange } from '@/utils/format-day-range';

import { useTrialDetails } from '../api/get-trials';
import type { TrialDetail } from '../api/trial-schemas';
import { drawdownText, returnText, usdcText, winRateText } from '../utils/trial-figures';

type Figure = {
  readonly name: string;
  readonly of: (statistics: NonNullable<TrialDetail['statistics']>) => string;
};

const FIGURES: readonly Figure[] = [
  { name: 'Rendimento', of: (figures) => returnText(figures.return_percent) },
  { name: 'Solo tenere BTC', of: (figures) => returnText(figures.btc_return_percent) },
  { name: 'Calo massimo', of: (figures) => drawdownText(figures.max_drawdown_percent) },
  { name: 'Operazioni', of: (figures) => String(figures.operations) },
  { name: 'Operazioni vinte', of: (figures) => winRateText(figures.win_rate_percent) },
  { name: 'Commissioni', of: (figures) => usdcText(figures.total_fees) },
  { name: 'Funding', of: (figures) => usdcText(figures.funding) },
];

// Two trials of one flow are told apart by their period.
const nameOf = ({ trial }: TrialDetail): string =>
  `${trial.flow_name} (${formatDayRange(trial.since, trial.until)})`;

const FiguresTable = ({ details }: { readonly details: readonly TrialDetail[] }) => (
  <Card className="overflow-x-auto">
    <table aria-label="Cifre a confronto" className="w-full text-sm">
      <thead>
        <tr>
          <td />
          {details.map((detail) => (
            <th key={detail.trial.id} scope="col" className="px-2 py-1 text-left wrap-anywhere">
              {nameOf(detail)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {FIGURES.map((figure) => (
          <tr key={figure.name} className="border-t border-slate-200">
            <th scope="row" className="py-1 text-left font-medium text-slate-600">
              {figure.name}
            </th>
            {details.map((detail) => (
              <td key={detail.trial.id} className="px-2 py-1">
                {detail.statistics === null ? 'non disponibile' : figure.of(detail.statistics)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  </Card>
);

const Compared = ({ details }: { readonly details: readonly TrialDetail[] }) => (
  <div className="space-y-3">
    <ComparisonChart
      series={details.map((detail) => ({
        id: detail.trial.id,
        name: nameOf(detail),
        points: detail.equity.map((point) => ({
          plannedAt: point.at,
          changePercent: point.change_percent === null ? null : Number(point.change_percent),
        })),
      }))}
    />
    <FiguresTable details={details} />
  </div>
);

/** The chosen trials with their curves over each other and their figures side by side (R4.2.4). */
export const TrialComparison = () => {
  const [search] = useSearchParams();
  const reads = useTrialDetails(comparedTrialsIn(search));
  if (reads.length === 0) {
    return <p className="text-slate-600">Scegli le prove da confrontare nell&apos;elenco.</p>;
  }
  const failed = reads.find((read) => read.isError && read.data === undefined);
  if (failed?.error) {
    return <ErrorMessage error={failed.error} />;
  }
  const details = reads.flatMap((read) => (read.data === undefined ? [] : [read.data]));
  return details.length < reads.length ? <Loading /> : <Compared details={details} />;
};
