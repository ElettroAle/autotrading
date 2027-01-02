import { curveStyleOf, TimeLines } from './time-lines';

/** A point of a compared curve: the change of the equity from the first point of the period, null if not defined. */
export type ChangePoint = { readonly plannedAt: string; readonly changePercent: number | null };

export type ComparedSeries = {
  readonly id: string;
  readonly name: string;
  readonly points: readonly ChangePoint[];
};

/** A point as the API gives it, its change as a text, as the chart draws it. */
export const changePointOf = (plannedAt: string, changePercent: string | null): ChangePoint => ({
  plannedAt,
  changePercent: changePercent === null ? null : Number(changePercent),
});

const percentFormat = new Intl.NumberFormat('it-IT', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: 'exceptZero',
});

export const percentText = (percent: number): string => `${percentFormat.format(percent)}%`;

/**
 * The equity curves of any number of flows on the same time axis, each as the change in percent from its first point
 * of the period, so flows with different capitals compare (R2.4.3, ADR 0121, ADR 0137), drawn as every chart of lines.
 */
export const ComparisonChart = ({ series }: { series: readonly ComparedSeries[] }) => (
  <TimeLines
    label="Equity curve sovrapposte"
    lines={series.map(({ id, name, points }, index) => ({
      id,
      name,
      points: points.map(({ plannedAt, changePercent }) => ({ plannedAt, value: changePercent })),
      ...curveStyleOf(index),
    }))}
    text={percentText}
    reference={0}
  />
);
