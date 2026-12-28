/**
 * The catalog of the classic strategies as the API declares it, and what the API computes of a strategy while the form
 * is filled: the refusals of the parameters, the sentence that sums it up and the warning of coherence with the total
 * margin (R7.1.1, R7.2.5). Only the rules the tests of the dashboard go through are here.
 */

type FakeStrategyParameter = {
  readonly key: string;
  readonly label: string;
  readonly group: string;
  readonly info: string;
  readonly kind: string;
  readonly default: string | null;
  readonly allowed: string;
  readonly choices: readonly string[];
  readonly optional: boolean;
};

const parameter = (
  key: string,
  label: string,
  group: string,
  kind: string,
  value: string | null,
  allowed: string,
  info: string,
): FakeStrategyParameter => ({
  key,
  label,
  group,
  info,
  kind,
  default: value,
  allowed,
  choices: kind === 'scelta' && value !== null ? [value] : [],
  optional: value === null,
});

const RANKING = 'Classifica';
const POSITIONS = 'Posizioni';

const PARAMETERS: readonly FakeStrategyParameter[] = [
  parameter(
    'valore_classifica',
    'Valore di classifica',
    RANKING,
    'scelta',
    'variazione',
    'uno tra: variazione',
    'Il numero delle fonti attive che mette in classifica gli asset: la variazione del prezzo della fonte indicatori.',
  ),
  parameter(
    'periodo_ore',
    'Periodo',
    RANKING,
    'intero',
    '336',
    'da 24 a 2160',
    'Ore della variazione del prezzo su cui si fa la classifica: 336 sono 14 giorni.',
  ),
  parameter(
    'forti',
    'Forti',
    RANKING,
    'intero',
    '5',
    'da 0 a 20',
    'Quanti asset in cima alla classifica vanno long.',
  ),
  parameter(
    'deboli',
    'Deboli',
    RANKING,
    'intero',
    '5',
    'da 0 a 20',
    'Quanti asset in fondo alla classifica vanno short; 0 per lavorare solo long.',
  ),
  parameter(
    'fascia_uscita',
    'Fascia di uscita',
    RANKING,
    'intero',
    '0',
    'da 0 a 20',
    'Posti in più prima di chiudere.',
  ),
  parameter(
    'dato_minimo',
    'Dato minimo',
    RANKING,
    'percentuale',
    '50',
    'da 10% a 100%',
    'Quota degli asset che deve avere il valore di classifica: sotto, il ciclo mantiene tutto.',
  ),
  parameter(
    'quota',
    'Quota per posizione',
    POSITIONS,
    'percentuale',
    '6',
    'da 0,5% a 50%',
    'Margine di ogni posizione, in percentuale del capitale del flusso.',
  ),
  parameter(
    'leva',
    'Leva',
    POSITIONS,
    'intero',
    '2',
    'da 1 alla leva massima del flusso',
    'Leva di ogni posizione, fino alla leva massima del flusso.',
  ),
  parameter(
    'stop_loss',
    'Stop loss',
    POSITIONS,
    'percentuale',
    '25',
    'da 1% a 90%',
    'Distanza dello stop loss dal prezzo di ingresso, in percentuale.',
  ),
  parameter(
    'take_profit',
    'Take profit',
    POSITIONS,
    'percentuale',
    null,
    'vuoto o da 1% a 500%',
    'Distanza del take profit dal prezzo di ingresso, in percentuale; vuoto per nessuno.',
  ),
];

export const RELATIVE_STRENGTH_KEY = 'forza_relativa';
export const RELATIVE_STRENGTH_NAME = 'Forza relativa';
export const RELATIVE_STRENGTH_PRESET = '14 giorni, 34 asset, 5 contro 5';

const DEFAULTS: Readonly<Record<string, string | null>> = Object.fromEntries(
  PARAMETERS.map(({ key, default: value }) => [key, value]),
);

export const FAKE_CLASSIC_STRATEGIES = [
  {
    key: RELATIVE_STRENGTH_KEY,
    name: RELATIVE_STRENGTH_NAME,
    description:
      'Mette in classifica gli asset per variazione di prezzo, long sui più forti e short sui più deboli.',
    labels: ['più asset', 'long e short', 'fonte: indicatori'],
    parameters: PARAMETERS,
    presets: [{ name: RELATIVE_STRENGTH_PRESET, parameters: DEFAULTS }],
  },
];

/** The source the strategy activates, read-only, with the adapter the catalog offers first. */
export const RELATIVE_STRENGTH_SOURCES = [
  { name: 'indicatori', adapters: [{ name: 'Hyperliquid', weight: 5, parameters: {} }] },
];

// The whole-number ranges the scenarios of the dashboard write beyond.
const WHOLE_RANGES: Readonly<Record<string, readonly [number, number]>> = {
  periodo_ore: [24, 2160],
  forti: [0, 20],
  deboli: [0, 20],
  fascia_uscita: [0, 20],
};

export type FakeStrategyValues = Readonly<Record<string, string | null>>;

export type FakeParameterRefusal = { readonly parameter: string; readonly reason: string };

/** The values of the strategy: the preset or the defaults, with what the request sends over them. */
export const strategyValuesOf = (sent: unknown): Record<string, string | null> => ({
  ...DEFAULTS,
  ...((sent ?? {}) as Record<string, string | null>),
});

/** The first value out of its range, as the API refuses it. */
export const parameterRefusalOf = (
  values: FakeStrategyValues,
  assets: number,
): FakeParameterRefusal | undefined => {
  for (const [key, [minimum, maximum]] of Object.entries(WHOLE_RANGES)) {
    const value = Number(values[key]);
    if (!Number.isInteger(value) || value < minimum || value > maximum) {
      return { parameter: key, reason: `da ${minimum} a ${maximum}` };
    }
  }
  if (assets > 0 && Number(values.forti) + Number(values.deboli) > assets) {
    return { parameter: 'forti', reason: 'forti più deboli non superano gli asset del flusso' };
  }
  return undefined;
};

const everyText = (minutes: number): string => {
  if (minutes % 60 !== 0) {
    return `Ogni ${minutes} minuti`;
  }
  const hours = minutes / 60;
  return hours === 1 ? 'Ogni ora' : `Ogni ${hours} ore`;
};

const sidesText = (strong: number, weak: number): string => {
  const long = `va long sui ${strong} più forti`;
  const short = `short sui ${weak} più deboli`;
  if (weak === 0) {
    return long;
  }
  return strong === 0 ? `va ${short}` : `${long} e ${short}`;
};

/** The sentence that sums the strategy up, as the API writes it. */
export const strategySummaryOf = (
  values: FakeStrategyValues,
  assets: number,
  minutes: number,
): string => {
  const counted = assets > 0 ? `i ${assets} asset` : 'gli asset';
  return `${everyText(minutes)} mette in classifica ${counted} per variazione a ${values.periodo_ore} ore, ${sidesText(Number(values.forti), Number(values.deboli))}, ${values.quota}% del capitale per posizione con leva ${values.leva}`;
};

/** Where the total margin of the flow would cut the openings of the strategy; the warning never refuses. */
export const strategyWarningsOf = (
  values: FakeStrategyValues,
  totalMarginPercent: string | null,
): string[] => {
  const positions = Number(values.forti) + Number(values.deboli);
  const total = positions * Number(values.quota);
  if (totalMarginPercent === null || total <= Number(totalMarginPercent)) {
    return [];
  }
  return [
    `${positions} posizioni da ${values.quota}% di margine fanno ${total}%, il massimo complessivo è ${totalMarginPercent}%: le ultime aperture verrebbero ridotte`,
  ];
};

/** Whether the values differ from those of the preset they start from. */
export const modifiedFromPreset = (values: FakeStrategyValues, preset: string | null): boolean =>
  preset !== null && Object.entries(DEFAULTS).some(([key, value]) => values[key] !== value);

/** A cycle of the relative strength on three assets, as the journal records it: one strong, one weak, one out. */
export const RELATIVE_STRENGTH_DECISION = {
  strategia: RELATIVE_STRENGTH_NAME,
  valore: 'variazione 336h',
  nota: null,
  asset: [
    {
      asset: 'BTC',
      posto: 1,
      valore: '12.4',
      categoria: 'forte',
      posizione: null,
      azione: 'apri',
      motivo: 'posto 1 su 2, variazione 336h +12,4%: forte, senza posizione, apre long',
    },
    {
      asset: 'ETH',
      posto: 2,
      valore: '-3',
      categoria: 'debole',
      posizione: 'long',
      azione: 'inverti',
      motivo: 'posto 2 su 2, variazione 336h -3,0%: debole, in long, inverte',
    },
    {
      asset: 'SOL',
      posto: null,
      valore: null,
      categoria: 'fuori classifica',
      posizione: null,
      azione: 'mantieni',
      motivo: 'senza variazione 336h: fuori classifica, mantiene',
    },
  ],
};
