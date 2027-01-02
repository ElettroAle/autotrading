import { render, screen } from '@testing-library/react';

import { TaintedBadge } from './tainted-badge';

describe('TaintedBadge', () => {
  it('marks a trial as potentially tainted', () => {
    render(<TaintedBadge />);

    expect(screen.getByText('potenzialmente viziata')).toBeVisible();
  });
});
