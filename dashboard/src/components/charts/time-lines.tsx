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

/** A point of a line: its instant and its value, null where the value is not defined. */
export type LinePoint = { readonly plannedAt: string; readonly value: number | null };

export type ChartLine = CurveStyle & {
  readonly id: string;
  readonly name: string;
  readonly points: readonly LinePoint[];
};

const instantFormat = new Intl.DateTimeFormat('it-IT', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
});

const instantText = (instant: number): string => instantFormat.format(new Date(instant));

/** What the tooltip says first: the instant of the points. */
export const tooltipLabel = (instant: unknown): string => instantText(Number(instant));

/** What the tooltip says of a line: its value at the instant, as the chart writes it, with its name. */
export const tooltipValueOf =
  (text: (value: number) => string) =>
  (value: unknown, name: unknown): [string, string] => [text(Number(value)), String(name)];

type PlottedPoint = { readonly instant: number; readonly value: number | null };

const plotted = (points: readonly LinePoint[]): PlottedPoint[] =>
  points.map((point) => ({ instant: Date.parse(point.plannedAt), value: point.value }));

const LineDot = ({
  cx,
  cy,
  payload,
  name,
  color,
  radius,
  text,
}: DotItemDotProps & {
  name: string;
  color: string;
  radius: number;
  text: (value: number) => string;
}) => {
  const point = payload as PlottedPoint;
  if (point.value === null) {
    return null;
  }
  return (
    <circle
      cx={cx}
      cy={cy}
      r={radius}
      fill={color}
      role="img"
      aria-label={`${name} ${text(point.value)} del ${instantText(point.instant)}`}
    />
  );
};

// The mark of a solid curve is its point, told apart by its colour; a dashed curve shows a piece of its dashes beside
// the point too.
const legendEntryOf = ({ name, color, dashes }: ChartLine): LegendEntry => {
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

// The points of the longest curve decide how crowded the chart is.
const mostPoints = (lines: readonly ChartLine[]): number =>
  Math.max(0, ...lines.map((line) => line.points.length));

type TimeLinesProps = {
  /** The name of the chart for the readers of the page. */
  readonly label: string;
  readonly lines: readonly ChartLine[];
  /** How a value reads, on the axis, on the points and in the tooltip. */
  readonly text: (value: number) => string;
  /** A horizontal line the values are read against; none unless given. */
  readonly reference?: number;
};

/**
 * Any number of lines on the same time axis, each with its name in the legend below (ADR legenda-condivisa-dei-grafici).
 * The chart is as wide as its room, never wider, with fewer dates and smaller points as they crowd, in the frame every
 * chart shares (ADR grafici-condivisi-larghi-come-lo-schermo).
 */
export const TimeLines = ({ label, lines, text, reference }: TimeLinesProps) => {
  const crowded = lines.length > CURVES_IN_A_HOVER_TOOLTIP;
  const [width, setWidth] = useChartWidth();
  const radius = dotRadius(mostPoints(lines), width);
  return (
    <ChartFrame
      label={label}
      onResize={setWidth}
      footer={<ChartLegend entries={lines.map(legendEntryOf)} />}
    >
      <LineChart accessibilityLayer>
        <CartesianGrid strokeDasharray="3 3" />
        <TimeAxis dataKey="instant" domain={['dataMin', 'dataMax']} />
        <YAxis domain={['auto', 'auto']} tickFormatter={text} width={72} />
        <ChartTooltip
          labelFormatter={tooltipLabel}
          formatter={tooltipValueOf(text)}
          trigger={crowded ? 'click' : 'hover'}
          wrapperStyle={crowded ? { pointerEvents: 'auto' } : undefined}
        />
        {reference === undefined ? null : (
          <ReferenceLine y={reference} stroke="#475569" strokeDasharray="4 4" />
        )}
        {lines.map((line) => (
          <Line
            key={line.id}
            type="linear"
            data={plotted(line.points)}
            dataKey="value"
            name={line.name}
            stroke={line.color}
            strokeWidth={2}
            strokeDasharray={line.dashes}
            dot={(props: DotItemDotProps) => (
              <LineDot
                key={props.index}
                {...props}
                name={line.name}
                color={line.color}
                radius={radius}
                text={text}
              />
            )}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ChartFrame>
  );
};
