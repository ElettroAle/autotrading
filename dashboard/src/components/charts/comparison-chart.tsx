import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  YAxis,
  type DotItemDotProps,
} from 'recharts';

import {
  ChartFrame,
  ChartTooltip,
  DOT_RADIUS,
  dotRadius,
  TimeAxis,
  useChartWidth,
} from './chart-frame';
import { ChartLegend, type LegendEntry } from './chart-legend';

/** A point of a compared curve: the change of the equity from the first point of the period, null if not defined. */
export type ChangePoint = { readonly plannedAt: string; readonly changePercent: number | null };

export type ComparedSeries = {
  readonly id: string;
  readonly name: string;
  readonly points: readonly ChangePoint[];
};

/** The colours of the first curves, told apart also with the common forms of colour blindness. */
export const COMPARISON_COLORS = ['#0072B2', '#E69F00', '#009E73', '#CC79A7', '#D55E00'] as const;

// A solid line first, then the dashes that tell apart the curves repeating a colour.
const COMPARISON_DASHES = [undefined, '8 4', '2 3', '10 3 2 3'] as const;
// Hues a golden angle apart stay far from each other however many they are.
const GOLDEN_ANGLE = 137.508;
// Half the width of the mark of a curve in the legend: wide enough for its dashes to show beside the point.
const LEGEND_LINE_REACH = 16;
// Beyond these curves the tooltip is taller than the chart: it opens on a click and stays still, so it can scroll.
const CURVES_IN_A_HOVER_TOOLTIP = 10;

export type CurveStyle = { readonly color: string; readonly dashes: string | undefined };

/**
 * How the curve in this position is drawn, different from every other: the palette with a solid line, then the palette
 * again with each of the dashes, then colours generated as needed (ADR confronto-senza-limite-di-flussi).
 */
export const curveStyleOf = (index: number): CurveStyle => ({
  color:
    COMPARISON_COLORS[index] ??
    (index < COMPARISON_COLORS.length * COMPARISON_DASHES.length
      ? (COMPARISON_COLORS[index % COMPARISON_COLORS.length] as string)
      : `hsl(${((index * GOLDEN_ANGLE) % 360).toFixed(2)} 70% 38%)`),
  dashes:
    COMPARISON_DASHES[Math.floor(index / COMPARISON_COLORS.length) % COMPARISON_DASHES.length],
});

const percentFormat = new Intl.NumberFormat('it-IT', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: 'exceptZero',
});
const instantFormat = new Intl.DateTimeFormat('it-IT', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
});

export const percentText = (percent: number): string => `${percentFormat.format(percent)}%`;
const instantText = (instant: number): string => instantFormat.format(new Date(instant));

/** What the tooltip says: the instant of the cycle, then the change of each flow with its name. */
export const tooltipLabel = (instant: unknown): string => instantText(Number(instant));
export const tooltipValue = (value: unknown, name: unknown): [string, string] => [
  percentText(Number(value)),
  String(name),
];

type PlottedPoint = { readonly instant: number; readonly changePercent: number | null };

const plotted = (points: readonly ChangePoint[]): PlottedPoint[] =>
  points.map((point) => ({
    instant: Date.parse(point.plannedAt),
    changePercent: point.changePercent,
  }));

type StyledSeries = ComparedSeries & CurveStyle;

const styled = (series: readonly ComparedSeries[]): StyledSeries[] =>
  series.map((flow, index) => ({ ...flow, ...curveStyleOf(index) }));

const ChangeDot = ({
  cx,
  cy,
  payload,
  name,
  color,
  radius,
}: DotItemDotProps & { name: string; color: string; radius: number }) => {
  const point = payload as PlottedPoint;
  if (point.changePercent === null) {
    return null;
  }
  return (
    <circle
      cx={cx}
      cy={cy}
      r={radius}
      fill={color}
      role="img"
      aria-label={`${name} ${percentText(point.changePercent)} del ${instantText(point.instant)}`}
    />
  );
};

// The mark of a solid curve is its point, told apart by its colour; a dashed curve shows a piece of its dashes beside
// the point too.
const legendEntryOf = ({ name, color, dashes }: StyledSeries): LegendEntry => {
  const point = <circle r={DOT_RADIUS} fill={color} />;
  if (dashes === undefined) {
    return { mark: point, label: name };
  }
  return {
    mark: (
      <>
        <line
          x1={-LEGEND_LINE_REACH}
          x2={LEGEND_LINE_REACH}
          stroke={color}
          strokeWidth={2}
          strokeDasharray={dashes}
        />
        {point}
      </>
    ),
    label: name,
    reach: LEGEND_LINE_REACH,
  };
};

// Each flow in the legend has the mark of its curve (ADR legenda-condivisa-dei-grafici).
const legendOf = (series: readonly StyledSeries[]): LegendEntry[] => series.map(legendEntryOf);

// The points of the longest curve decide how crowded the chart is.
const mostPoints = (series: readonly ComparedSeries[]): number =>
  Math.max(0, ...series.map((flow) => flow.points.length));

/**
 * The equity curves of any number of flows on the same time axis, each as the change in percent from its first point
 * of the period, so flows with different capitals compare (R2.4.3, ADR 0121, ADR 0137). The chart is as wide as its
 * room, never wider, with fewer dates and smaller points as they crowd, in the frame every chart shares (ADR
 * grafici-condivisi-larghi-come-lo-schermo), with the shared legend below it (ADR legenda-condivisa-dei-grafici).
 */
export const ComparisonChart = ({ series }: { series: readonly ComparedSeries[] }) => {
  const curves = styled(series);
  const crowded = curves.length > CURVES_IN_A_HOVER_TOOLTIP;
  const [width, setWidth] = useChartWidth();
  const radius = dotRadius(mostPoints(curves), width);
  return (
    <ChartFrame
      label="Equity curve sovrapposte"
      onResize={setWidth}
      footer={<ChartLegend entries={legendOf(curves)} />}
    >
      <LineChart accessibilityLayer>
        <CartesianGrid strokeDasharray="3 3" />
        <TimeAxis dataKey="instant" domain={['dataMin', 'dataMax']} />
        <YAxis domain={['auto', 'auto']} tickFormatter={percentText} width={72} />
        <ChartTooltip
          labelFormatter={tooltipLabel}
          formatter={tooltipValue}
          trigger={crowded ? 'click' : 'hover'}
          wrapperStyle={crowded ? { pointerEvents: 'auto' } : undefined}
        />
        <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 4" />
        {curves.map((flow) => (
          <Line
            key={flow.id}
            type="linear"
            data={plotted(flow.points)}
            dataKey="changePercent"
            name={flow.name}
            stroke={flow.color}
            strokeWidth={2}
            strokeDasharray={flow.dashes}
            dot={(props: DotItemDotProps) => (
              <ChangeDot
                key={props.index}
                {...props}
                name={flow.name}
                color={flow.color}
                radius={radius}
              />
            )}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ChartFrame>
  );
};
