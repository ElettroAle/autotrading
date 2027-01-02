import { screen } from '@testing-library/react';

import { fakePlatform } from '@/testing/mocks/platform';
import { server } from '@/testing/mocks/server';
import { fakeTrials } from '@/testing/mocks/trials';
import { renderInApp } from '@/testing/test-utils';

import { useTrial, useTrialCycles, useTrialDetails, useTrials } from './get-trials';

const Probe = () => {
  const list = useTrials();
  const one = useTrial('trial-1');
  const [detail] = useTrialDetails(['trial-1']);
  const cycles = useTrialCycles('trial-1', 1);
  return (
    <>
      <output aria-label="elenco">{list.data?.map((trial) => trial.flow_name).join()}</output>
      <output aria-label="prova">{one.data?.trial.flow_name}</output>
      <output aria-label="dettaglio">{detail?.data?.equity.length}</output>
      <output aria-label="cicli">{cycles.data?.[0]?.outcome}</output>
    </>
  );
};

describe('the readings of the trials', () => {
  it('give the list, a trial, its detail and its cycles', async () => {
    fakePlatform.addUser('anna', { hasUserRole: true });
    fakeTrials.add('anna', { id: 'flow-alfa', name: 'alfa' });
    const pages: (string | null)[] = [];
    const recordPage = ({ request }: { request: Request }) => {
      const url = new URL(request.url);
      if (url.pathname.endsWith('/cycles')) {
        pages.push(url.searchParams.get('page'));
      }
    };
    server.events.on('request:start', recordPage);
    await renderInApp(<Probe />, { account: 'anna' });

    expect(await screen.findByText('concluso')).toBeVisible();
    expect(await screen.findByText('3')).toBeVisible();
    expect(screen.getByLabelText('elenco')).toHaveTextContent('alfa');
    expect(screen.getByLabelText('prova')).toHaveTextContent('alfa');
    expect(pages).toEqual(['1']);
    server.events.removeListener('request:start', recordPage);
  });
});
