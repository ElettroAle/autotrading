const THOUSANDS = /\B(?=(\d{3})+(?!\d))/g;
// Italian groups the thousands from five digits on: 3150, but 60.000 (CLDR, as Intl writes the percents below).
const GROUPED_FROM_DIGITS = 5;

const LOCALE = 'it-IT';

const PERCENT = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: 'exceptZero',
});
const RATE = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
// An amount of money as it is read: rounded to the cents from one unit up, to four significant digits below, so a small
// amount never becomes zero (ADR importi-ai-centesimi-nella-dashboard, the rule of the messages).
const PLAIN_TEXT = { useGrouping: false, signDisplay: 'negative' } as const;
const CENTS = new Intl.NumberFormat('en-US', { ...PLAIN_TEXT, maximumFractionDigits: 2 });
const FOUR_DIGITS = new Intl.NumberFormat('en-US', { ...PLAIN_TEXT, maximumSignificantDigits: 4 });
const LONE_DECIMAL = /,\d$/;
const PRICE_FROM_THOUSAND = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 2 });
const PRICE_BELOW_THOUSAND = new Intl.NumberFormat(LOCALE, { maximumSignificantDigits: 6 });
const THOUSAND = 1000;

// Intl formats the decimal text itself, so no digit goes through a binary number on the way (ADR 0018).
type DecimalText = `${number}`;

const decimal = (text: string): DecimalText => text as DecimalText;

/**
 * A number as the API writes it (a decimal string, ADR 0018), in Italian: grouped thousands and decimal comma. The
 * text is rewritten digit for digit, never through a binary number: for the quantities and the percents the platform or
 * the user sets, which lose nothing on the screen. An amount of money reads with formatMoney.
 */
export const formatExactNumber = (number: string): string => {
  const negative = number.startsWith('-');
  const [whole = '', fraction] = (negative ? number.slice(1) : number).split('.');
  const grouped = whole.length < GROUPED_FROM_DIGITS ? whole : whole.replace(THOUSANDS, '.');
  return `${negative ? '-' : ''}${fraction === undefined ? grouped : `${grouped},${fraction}`}`;
};

/** An amount of money: whole without decimals, otherwise at least the cents: 143,67, 4,20, 2, 0,0123. */
export const formatMoney = (amount: string): string => {
  const format = Math.abs(Number(amount)) < 1 ? FOUR_DIGITS : CENTS;
  const written = formatExactNumber(format.format(decimal(amount)));
  return LONE_DECIMAL.test(written) ? `${written}0` : written;
};

/** An amount with its sign, as a result reads: +12 for a gain, -0,50 for a loss. */
export const formatSignedMoney = (amount: string): string =>
  Number(amount) > 0 ? `+${formatMoney(amount)}` : formatMoney(amount);

// The cents also on a whole amount, where a column or a summary keeps them.
const withCents = (written: string): string => (written.includes(',') ? written : `${written},00`);

/** A percent of the API with its sign, to two decimals: only the display is rounded. */
export const formatPercent = (percent: string): string => `${PERCENT.format(Number(percent))}%`;

/** A rate of the API without sign, to two decimals, as a share of the whole reads: 66,67%. */
export const formatRate = (percent: string): string => `${RATE.format(decimal(percent))}%`;

/** A gain of a flow with its sign and its cents, as the summary of its results reads: +2,50, -1,20, 0,00 (R6.4.2). */
export const formatGain = (amount: string): string => withCents(formatSignedMoney(amount));

/** A cost in USD: cents always, and the fractions of a cent a model call can cost. */
export const formatUsd = (amount: string): string => withCents(formatMoney(amount));

/**
 * A price of the API rounded for reading (Bug 431): from 1000 on to at most two decimals, below to at most six
 * significant digits. The API and the CSV keep every digit.
 */
export const formatPrice = (price: string): string =>
  (Math.abs(Number(price)) >= THOUSAND ? PRICE_FROM_THOUSAND : PRICE_BELOW_THOUSAND).format(
    decimal(price),
  );

export const NOT_AVAILABLE = 'non disponibile';

/** The return the API measured (ADR 0127), with its sign; not available without initial capital. */
export const formatReturn = (percent: string | null): string =>
  percent === null ? NOT_AVAILABLE : formatPercent(percent);
