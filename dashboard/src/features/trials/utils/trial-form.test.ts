import { formSchema } from './trial-form';

const VALUES = {
  period: '3m',
  from: '',
  to: '',
  capital: '8000',
  slippage: '0.1',
  strategy: '',
  preset: '',
  parameters: {},
  assets: [],
  model: '',
  instructions: '',
};

describe('formSchema', () => {
  it('takes the values as typed, with one of the periods of the buttons', () => {
    expect(formSchema.parse(VALUES)).toEqual(VALUES);
    expect(formSchema.safeParse({ ...VALUES, period: '1y' }).success).toBe(false);
  });
});
