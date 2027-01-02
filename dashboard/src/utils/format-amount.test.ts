import {
  formatExactNumber,
  formatGain,
  formatMoney,
  formatPercent,
  formatPrice,
  formatRate,
  formatReturn,
  formatSignedMoney,
  formatUsd,
  NOT_AVAILABLE,
} from './format-amount';

describe('formatExactNumber', () => {
  it.each([
    ['60000', '60.000'],
    ['0.01', '0,01'],
    ['1234567.125', '1.234.567,125'],
    ['999', '999'],
    ['-3150.5', '-3150,5'],
    ['12345', '12.345'],
    ['0', '0'],
  ])('writes the quantity %s of the API in Italian, digit for digit, as %s', (number, written) => {
    expect(formatExactNumber(number)).toBe(written);
  });
});

// ADR importi-ai-centesimi-nella-dashboard: one function for every amount of money, with the rule of the messages.
describe('formatMoney (ADR importi-ai-centesimi-nella-dashboard)', () => {
  it.each([
    ['143.66769753948285', '143,67'],
    ['8353.32058137512803990000001', '8353,32'],
    ['4.2', '4,20'],
    ['2', '2'],
    ['2.999', '3'],
    ['-25.5', '-25,50'],
    ['12345.678', '12.345,68'],
    ['123456789012345678.125', '123.456.789.012.345.678,13'],
    ['1.005', '1,01'],
    ['0.0123', '0,0123'],
    ['0.000123456', '0,0001235'],
    ['0.5', '0,50'],
    ['0.99999', '1'],
    ['0', '0'],
    ['-0', '0'],
    ['0E-18', '0'],
    ['1E+3', '1000'],
  ])('writes the amount %s as %s', (amount, written) => {
    expect(formatMoney(amount)).toBe(written);
  });
});

describe('formatSignedMoney', () => {
  it.each([
    ['12', '+12'],
    ['-0.5', '-0,50'],
    ['34.666666666666666', '+34,67'],
    ['0', '0'],
  ])('writes the amount %s with its sign as %s', (amount, written) => {
    expect(formatSignedMoney(amount)).toBe(written);
  });
});

describe('formatPercent', () => {
  it.each([
    ['5', '+5,00%'],
    ['-6.666666666666666666666666667', '-6,67%'],
    ['0', '0,00%'],
    ['1234.5', '+1234,50%'],
    ['12345.5', '+12.345,50%'],
  ])('writes the percent %s with its sign and two decimals as %s', (percent, written) => {
    expect(formatPercent(percent)).toBe(written);
  });
});

describe('formatRate', () => {
  it('writes a rate with two decimals and no sign', () => {
    expect(formatRate('50.00')).toBe('50,00%');
    expect(formatRate('66.67')).toBe('66,67%');
  });
});

describe('formatUsd', () => {
  it('writes a cost with the cents and the decimals below the cent', () => {
    expect(formatUsd('1.2')).toBe('1,20');
    expect(formatUsd('0')).toBe('0,00');
    expect(formatUsd('0.0031')).toBe('0,0031');
    expect(formatUsd('12.3456789')).toBe('12,35');
    expect(formatUsd('3')).toBe('3,00');
  });
});

describe('formatGain', () => {
  it.each([
    ['2.5', '+2,50'],
    ['-1.2', '-1,20'],
    ['0', '0,00'],
    ['12345.678', '+12.345,68'],
    ['2', '+2,00'],
    ['0.0042', '+0,0042'],
  ])('writes the gain %s with its sign and the cents as %s', (gain, written) => {
    expect(formatGain(gain)).toBe(written);
  });
});

// Proof of ADR formato-dei-prezzi-condiviso: one shared format for every price column.
describe('formatPrice (ADR formato-dei-prezzi-condiviso)', () => {
  it.each([
    ['63996.0322580645161290322580', '63.996,03'],
    ['3000', '3000'],
    ['3150.5', '3150,5'],
    ['1000', '1000'],
    ['1000.005', '1000,01'],
    ['91000.5', '91.000,5'],
    ['999.123456789', '999,123'],
    ['0.5', '0,5'],
    ['0.000123456789', '0,000123457'],
    ['12.3456789', '12,3457'],
    ['0', '0'],
  ])(
    'writes the price %s at two decimals from 1000, at six significant digits below, as %s',
    (price, written) => {
      expect(formatPrice(price)).toBe(written);
    },
  );
});

describe('formatReturn', () => {
  it.each([
    ['10.00', '+10,00%'],
    ['-10.00', '-10,00%'],
    ['0.00', '0,00%'],
  ])('writes the return %s with its sign as %s', (percent, written) => {
    expect(formatReturn(percent)).toBe(written);
  });

  it('says the return is not available without initial capital', () => {
    expect(formatReturn(null)).toBe(NOT_AVAILABLE);
    expect(NOT_AVAILABLE).toBe('non disponibile');
  });
});
