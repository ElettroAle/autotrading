import { render, screen } from '@testing-library/react';

import { StartBar } from './start-bar';

type Props = Parameters<typeof StartBar>[0];

const renderBar = (
  estimate: { data?: { cycles: number; model_cost_usd: string }; error?: Error },
  start: { error?: Error; isPending?: boolean } = {},
) =>
  render(
    <StartBar
      estimate={{ error: null, ...estimate } as unknown as Props['estimate']}
      start={{ error: null, isPending: false, ...start } as unknown as Props['start']}
    />,
  );

const startButton = () => screen.getByRole('button', { name: 'Avvia la prova' });

describe('StartBar', () => {
  it('waits for the estimate before it starts', () => {
    renderBar({});

    expect(screen.queryByLabelText('Stima')).toBeNull();
    expect(startButton()).toBeDisabled();
  });

  it('says the cycles and the cost of the AI, if any', () => {
    renderBar({ data: { cycles: 48, model_cost_usd: '1.5' } });

    expect(screen.getByLabelText('Stima')).toHaveTextContent('48 cicli · costo IA 1,50 USD');
    expect(startButton()).toBeEnabled();
  });

  it('says why a trial is not possible or did not start', () => {
    renderBar({ error: new Error('troppo lungo') }, { error: new Error('coda piena') });

    const [estimate, start] = screen.getAllByRole('alert');
    expect(estimate).toHaveTextContent('Prova non possibile');
    expect(start).toHaveTextContent('Avvio non riuscito');
  });

  it('does not start twice', () => {
    renderBar({ data: { cycles: 1, model_cost_usd: '0' } }, { isPending: true });

    expect(startButton()).toBeDisabled();
  });
});
