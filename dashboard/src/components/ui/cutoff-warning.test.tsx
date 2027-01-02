import { render, screen } from '@testing-library/react';

import { CutoffWarning } from './cutoff-warning';

describe('CutoffWarning', () => {
  it('writes the warning on the cutoff of the model', () => {
    render(<CutoffWarning warning="cutoff sconosciuto" />);

    expect(screen.getByText('cutoff sconosciuto')).toBeVisible();
  });

  it('writes nothing for a trial with nothing to warn of', () => {
    const { container } = render(<CutoffWarning warning={null} />);

    expect(container).toBeEmptyDOMElement();
  });
});
