import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { StartBar } from './start-bar';

type Props = Parameters<typeof StartBar>[0];

const estimateOf = (cycles: number, calls: number, cost: string) => ({
  cycles,
  model_calls: calls,
  model_cost_usd: cost,
  cost_basis: null,
  cutoff_warning: null,
});

const onStart = vi.fn();

const renderBar = (
  estimate: { data?: ReturnType<typeof estimateOf>; error?: Error },
  start: { error?: Error; isPending?: boolean } = {},
) =>
  render(
    <StartBar
      estimate={{ error: null, ...estimate } as unknown as Props['estimate']}
      start={{ error: null, isPending: false, ...start } as unknown as Props['start']}
      onStart={onStart}
    />,
  );

const startButton = () => screen.getByRole('button', { name: 'Avvia la prova' });

describe('StartBar', () => {
  beforeEach(() => onStart.mockClear());

  it('waits for the estimate before it starts', () => {
    renderBar({});

    expect(screen.queryByLabelText('Stima')).toBeNull();
    expect(startButton()).toBeDisabled();
  });

  it('says the cycles and the cost of the AI, if any', () => {
    renderBar({ data: estimateOf(48, 48, '1.5') });

    expect(screen.getByLabelText('Stima')).toHaveTextContent(
      '48 cicli · 48 chiamate al modello · costo IA stimato 1,50 USD',
    );
    expect(startButton()).toBeEnabled();
  });

  it('starts a trial without model calls at once, and a paid one only once confirmed', async () => {
    const view = renderBar({ data: estimateOf(48, 0, '0') });
    await userEvent.click(startButton());

    expect(onStart).toHaveBeenCalledTimes(1);
    view.unmount();

    renderBar({ data: estimateOf(48, 48, '1.5') });
    await userEvent.click(startButton());

    expect(onStart).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByRole('button', { name: 'Conferma e avvia' }));
    expect(onStart).toHaveBeenCalledTimes(2);
  });

  it('says why a trial is not possible or did not start', () => {
    renderBar({ error: new Error('troppo lungo') }, { error: new Error('coda piena') });

    const [estimate, start] = screen.getAllByRole('alert');
    expect(estimate).toHaveTextContent('Prova non possibile');
    expect(start).toHaveTextContent('Avvio non riuscito');
  });

  it('does not start twice', () => {
    renderBar({ data: estimateOf(1, 0, '0') }, { isPending: true });

    expect(startButton()).toBeDisabled();
  });
});
