import { startingParametersOf } from './starting-parameters';

const STRATEGY = {
  parameters: [
    { key: 'forti', default: '5' },
    { key: 'take_profit', default: null },
  ],
  presets: [{ name: 'prudente', parameters: { take_profit: '10' } }],
};

describe('startingParametersOf', () => {
  it('starts from the defaults without a preset', () => {
    expect(startingParametersOf(STRATEGY, '')).toEqual({ forti: '5', take_profit: '' });
  });

  it('starts from the preset alone once one is chosen, blank what it leaves out', () => {
    expect(startingParametersOf(STRATEGY, 'prudente')).toEqual({ forti: '', take_profit: '10' });
  });
});
