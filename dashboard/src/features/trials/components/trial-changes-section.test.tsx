import { render, screen } from '@testing-library/react';

import { TrialChangesSection } from './trial-changes-section';

describe('TrialChangesSection', () => {
  it('keeps the changes closed and says the real flow is not touched', () => {
    render(
      <TrialChangesSection title="Cambia solo per la prova">
        <p>campi</p>
      </TrialChangesSection>,
    );

    expect(screen.getByRole('group')).not.toHaveAttribute('open');
    expect(screen.getByText('Cambia solo per la prova')).toBeVisible();
    expect(screen.getByText('Il flusso vero non viene toccato')).toBeVisible();
    expect(screen.getByText('campi')).not.toBeVisible();
  });
});
