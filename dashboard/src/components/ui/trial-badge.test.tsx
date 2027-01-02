import { render, screen } from '@testing-library/react';

import { TrialBadge } from './trial-badge';

describe('TrialBadge', () => {
  it('marks a trial', () => {
    render(<TrialBadge />);

    expect(screen.getByText('PROVA')).toBeVisible();
  });
});
