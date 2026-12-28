// ADR-exchange-della-rete-nella-piattaforma-finta-della-dashboard (Bug 874): the network of an account is the one of
// its exchange, «Hyperliquid» on the real network and «Hyperliquid Testnet» on the test network
// (ADR hyperliquid-testnet-come-adapter-dedicato). The fake platform of the tests has no network to set on an exchange,
// and no scenario of the dashboard speaks of an exchange configured on a network.
import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const DASHBOARD = fileURLToPath(new URL('..', import.meta.url));
const REPOSITORY = fileURLToPath(new URL('../..', import.meta.url));
const SOURCES = join(DASHBOARD, 'src');
const SCENARIO_STEPS = join(DASHBOARD, 'e2e');
const SPECS = fileURLToPath(new URL('../../specs', import.meta.url));

type SourceFile = { readonly path: string; readonly source: string };

const filesUnder = (directory: string, accepted: (path: string) => boolean): SourceFile[] =>
  readdirSync(directory, { encoding: 'utf8', recursive: true })
    .filter(accepted)
    .map((path) => ({
      path: relative(REPOSITORY, join(directory, path)),
      source: readFileSync(join(directory, path), 'utf8'),
    }));

const isTypeScript = (path: string): boolean => /\.tsx?$/.test(path);

// The fakes of src/testing and the unit tests beside the modules; every source of e2e is read whole.
const isUnitTestSource = (path: string): boolean =>
  isTypeScript(path) && (path.startsWith('testing') || /\.test\.tsx?$/.test(path));

const isDashboardFeature = (path: string): boolean =>
  path.endsWith('.feature') && path.split(/[\\/]/).includes('dashboard');

const SETTABLE_NETWORK = /\b(?:configureExchangeNetwork|exchangeNetwork|exchangeNetworkName)\b/;
const CONFIGURED_NETWORK = /configurat[oa] sulla rete/;

/** Each test source that sets the network of the exchange instead of choosing the exchange of the network. */
const settableNetworks = (files: readonly SourceFile[]): string[] =>
  files
    .filter((file) => SETTABLE_NETWORK.test(file.source))
    .map((file) => `${file.path}: rete impostabile sull'exchange`);

/** Each scenario file that speaks of an exchange configured on a network. */
const configuredNetworks = (files: readonly SourceFile[]): string[] =>
  files
    .filter((file) => CONFIGURED_NETWORK.test(file.source))
    .map((file) => `${file.path}: exchange configurato sulla rete`);

const testSource = (source: string): SourceFile[] => [{ path: 'platform.ts', source }];
const feature = (source: string): SourceFile[] => [{ path: 'R2.3.10.feature', source }];

describe('ADR-exchange-della-rete-nella-piattaforma-finta-della-dashboard: the exchange chooses the network', () => {
  it.each([
    "fakePlatform.configureExchangeNetwork('real');",
    'const network = fakePlatform.exchangeNetwork();',
    'network_name: fakePlatform.exchangeNetworkName(),',
  ])('is red when a test source sets or reads one network of the exchange, as %s', (source) => {
    expect(settableNetworks(testSource(source))).toEqual([
      "platform.ts: rete impostabile sull'exchange",
    ]);
  });

  it('is silent when a test source chooses the exchange of the account', () => {
    const source = "fakePlatform.addAccountOn('anna', 'vero-1', REAL_EXCHANGE);";

    expect(settableNetworks(testSource(source))).toEqual([]);
  });

  it('is red when a scenario speaks of an exchange configured on a network', () => {
    const source = 'Dato che l\'exchange "Hyperliquid" è configurato sulla rete reale';

    expect(configuredNetworks(feature(source))).toEqual([
      'R2.3.10.feature: exchange configurato sulla rete',
    ]);
  });

  it('is silent when a scenario names the exchange of the network', () => {
    const source = 'Dato che l\'exchange "Hyperliquid Testnet" è sulla rete di test "testnet"';

    expect(configuredNetworks(feature(source))).toEqual([]);
  });

  it('finds no test source of the dashboard with a network to set on the exchange', () => {
    const files = [
      ...filesUnder(SOURCES, isUnitTestSource),
      ...filesUnder(SCENARIO_STEPS, isTypeScript),
    ];

    expect(settableNetworks(files)).toEqual([]);
  });

  it('finds no scenario of the dashboard on an exchange configured on a network', () => {
    expect(configuredNetworks(filesUnder(SPECS, isDashboardFeature))).toEqual([]);
  });
});
