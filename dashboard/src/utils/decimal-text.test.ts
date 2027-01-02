import { decimalOf, isBlank } from './decimal-text';

describe('decimalOf', () => {
  it('writes a typed number with a point and without the blanks around it', () => {
    expect(decimalOf(' 0,5 ')).toBe('0.5');
    expect(decimalOf('8000')).toBe('8000');
  });
});

describe('isBlank', () => {
  it('is what holds nothing but blanks', () => {
    expect([isBlank('  '), isBlank(''), isBlank('0')]).toEqual([true, true, false]);
  });
});
