import { expect, type Locator, type Page, type Request } from '@playwright/test';

import { accessTokenOf, fakePlatform } from '@/testing/mocks/platform';

const BASE_PATH = '/dashboard';
const AUTHORIZATION_ENDPOINT = '/oauth2/v2.0/authorize';
const LOADING = 'Caricamento…';
// The title of the page of a flow before the page has read it, or when the flow does not exist.
const UNREAD_FLOW_TITLE = /^Flusso$/;

const isCallToServer = (request: Request): boolean => request.resourceType() === 'fetch';

/** What a user sees and does in the dashboard, so the steps read as the scenario. */
export class DashboardPages {
  readonly page: Page;

  private requestsInFlight = 0;

  private signInRedirects = 0;

  constructor(page: Page) {
    this.page = page;
    page.on('request', (request) => this.countSignInRedirect(request));
    page.on('request', (request) => this.countRequest(request, 1));
    page.on('requestfinished', (request) => this.countRequest(request, -1));
    page.on('requestfailed', (request) => this.countRequest(request, -1));
  }

  private countSignInRedirect(request: Request): void {
    if (request.isNavigationRequest() && request.url().includes(AUTHORIZATION_ENDPOINT)) {
      this.signInRedirects += 1;
    }
  }

  private countRequest(request: Request, change: number): void {
    if (isCallToServer(request)) {
      this.requestsInFlight += change;
    }
  }

  /**
   * Waits until the page has read its data: nothing shows as loading and no request is still unanswered. A step that
   * makes the API fail waits for it, or a reading still on its way fails too and the page shows its error (Bug 289).
   */
  async waitUntilRead(): Promise<void> {
    await expect(this.page.getByRole('status').filter({ hasText: LOADING })).toHaveCount(0);
    await expect.poll(() => this.requestsInFlight).toBe(0);
  }

  async open(path = '/'): Promise<void> {
    await this.page.goto(`${BASE_PATH}${path}`);
  }

  /** The tab of the channels of the notifications, where Telegram and the email are linked (ADR pagina-notifiche-a-schede). */
  async openNotifications(): Promise<void> {
    await this.open('/notifications?tab=channels');
  }

  async openAccounts(): Promise<void> {
    await this.open('/accounts');
  }

  async openProviderKeys(): Promise<void> {
    await this.open('/provider-keys');
  }

  async openFlow(name: string): Promise<void> {
    await this.open(`/flows/${encodeURIComponent(fakePlatform.flowNamed(name).id)}`);
  }

  async openPositionsOf(flowName: string): Promise<void> {
    await this.open(`/flows/${fakePlatform.flowNamed(flowName).id}/positions`);
  }

  async openClosedPositionsOf(flowName: string): Promise<void> {
    await this.open(`/flows/${fakePlatform.flowNamed(flowName).id}/closed-positions`);
  }

  /** The histories of R2.5.1, with the tab and the filters already in the query string when given. */
  async openHistory(search = ''): Promise<void> {
    await this.open(`/history${search}`);
  }

  /** The creation of a flow with the kind Discrezionale chosen: the rest of the form follows the choice (R7.1.1). */
  async openNewFlow(): Promise<void> {
    await this.openNewFlowChoice();
    await this.page.getByRole('radio', { name: 'Discrezionale', exact: true }).click();
  }

  /** The creation of a flow as it opens, with only the choice of how it decides (R7.1.1). */
  async openNewFlowChoice(): Promise<void> {
    await this.open('/flows/new');
  }

  async openFlowEditor(name: string): Promise<void> {
    await this.open(`/flows/${fakePlatform.flowNamed(name).id}/edit`);
  }

  /** The row of the list of the flows that names the flow. */
  flowInList(name: string): Locator {
    return this.flows()
      .getByRole('listitem')
      .filter({ has: this.page.getByRole('link', { name, exact: true }) });
  }

  async openRanking(): Promise<void> {
    await this.open('/ranking');
  }

  async openCyclesOf(flowName: string): Promise<void> {
    await this.open(`/flows/${fakePlatform.flowNamed(flowName).id}/cycles`);
  }

  /** From the gear of the page of the flow, as a user gets there (ADR impostazioni-del-flusso-dall-ingranaggio). */
  async openVersionsOf(name: string): Promise<void> {
    await this.flows().getByRole('link', { name, exact: true }).click();
    await this.settingsGear().click();
    await expect(this.versions()).toBeVisible();
  }

  /** The gear at the top right of the head of the flow, which opens its settings (Bug 560). */
  settingsGear(): Locator {
    return this.content().getByRole('link', { name: 'Impostazioni del flusso', exact: true });
  }

  /** The zone of a page with that name, a region of its content. */
  zone(name: string): Locator {
    return this.content().getByRole('region', { name, exact: true });
  }

  /**
   * The reason of the refusal of a request the dashboard no longer lets the user send, sent as the API would receive it:
   * the start of a draft that lacks something keeps its refusal on the API (R2.4.1, Bug 560).
   */
  async refusalOf(account: string, method: string, path: string): Promise<string> {
    return this.page.evaluate(
      async (request) => {
        const answer = await fetch(request.path, {
          method: request.method,
          headers: { Authorization: `Bearer ${request.token}` },
        });
        const problem = (await answer.json()) as { detail?: string };
        return problem.detail ?? '';
      },
      { token: accessTokenOf(account), method, path },
    );
  }

  async compare(first: number, second: number): Promise<void> {
    await this.page.getByLabel('Prima versione').selectOption(String(first));
    await this.page.getByLabel('Seconda versione').selectOption(String(second));
    await this.page.getByRole('button', { name: 'Confronta' }).click();
  }

  /**
   * Signs in as the account: from the sign-in page of the dashboard when it waits for the user, then with the
   * credentials typed on the page of the identity provider, which brings the user back to the page asked for.
   */
  async signInAs(account: string): Promise<void> {
    await expect(this.credentialsPage().or(this.signInButton())).toBeVisible();
    if (await this.signInButton().isVisible()) {
      await this.signInButton().click();
    }
    await expect(this.credentialsPage()).toBeVisible();
    fakePlatform.signIn(account);
    await this.page.getByRole('button', { name: 'Invia le credenziali' }).click();
    await this.page.waitForURL(
      (url) => url.pathname.startsWith(`${BASE_PATH}/`) && !url.pathname.endsWith('/login'),
    );
  }

  /** The page of the identity provider that asks the credentials. */
  credentialsPage(): Locator {
    return this.page.getByRole('heading', { name: 'Inserisci le credenziali' });
  }

  /** How many times the browser went to the identity provider to sign in, since the page opened. */
  redirectsToIdentityProvider(): number {
    return this.signInRedirects;
  }

  /** Opens the page of a flow as the account: the sign-in brings the user back to the page asked for. */
  async openFlowAs(account: string, name: string): Promise<void> {
    await this.openFlow(name);
    await this.signInAs(account);
    await expect(this.flowName().or(this.page.getByText('Flusso non trovato.'))).toBeVisible();
  }

  /** Opens the tab Decisioni of a flow as the account. */
  async openDecisionsAs(account: string, name: string): Promise<void> {
    await this.open(`/flows/${encodeURIComponent(fakePlatform.flowNamed(name).id)}/decisions`);
    await this.signInAs(account);
    await expect(this.flowName()).toBeVisible();
  }

  /** Asks the API, with the token of the account, for a command the page does not offer. */
  async send(account: string, method: string, path: string): Promise<number> {
    return this.page.evaluate(
      async (request) =>
        (
          await fetch(request.path, {
            method: request.method,
            headers: { Authorization: `Bearer ${request.token}` },
          })
        ).status,
      { token: accessTokenOf(account), method, path },
    );
  }

  async openAndSignInAs(account: string): Promise<void> {
    await this.open();
    await this.signInAs(account);
  }

  signInButton(): Locator {
    return this.page.getByRole('button', { name: 'Accedi' });
  }

  signInHeading(): Locator {
    return this.page.getByRole('heading', { name: 'Accesso alla dashboard' });
  }

  pageHeading(): Locator {
    return this.page.getByRole('heading', { level: 1 });
  }

  environment(): Locator {
    return this.page.getByLabel("Ambiente dell'installazione");
  }

  flows(): Locator {
    return this.page.getByRole('list', { name: 'Flussi' });
  }

  flowLinks(): Locator {
    return this.page.locator(`a[href^="${BASE_PATH}/flows/"]`);
  }

  /** The summary of a flow on the page of the flows, by its name. */
  flowSummary(name: string): Locator {
    return this.page.getByRole('article', { name, exact: true });
  }

  /** One fact of the summary of a flow, by the term it shows: «Stato», «Rendimento», ... */
  flowFact(name: string, term: string): Locator {
    return this.flowSummary(name).getByLabel(term, { exact: true });
  }

  /** The summary of the results of the flow, on its page or in its card of the list (R6.4.2). */
  results(within: Locator = this.content()): Locator {
    return within.getByRole('region', { name: 'Riepilogo dei risultati' });
  }

  /** One value of a summary of the results, by the term it shows: «Guadagno attuale», «Cicli falliti», ... */
  result(term: string, within?: Locator): Locator {
    return this.results(within).getByLabel(term, { exact: true });
  }

  /** The title of the page of a flow, its name, once the page has read the flow (R6.4.1). */
  flowName(): Locator {
    return this.pageHeading().filter({ hasNotText: UNREAD_FLOW_TITLE });
  }

  /** The element of the account in the compact list of the accounts (ADR elenco-dei-conti-e-pagina-del-conto). */
  accountItem(name: string): Locator {
    return this.page
      .getByRole('region', { name: 'Conti' })
      .getByRole('article', { name, exact: true });
  }

  /** One value of the element of the account in the list, by the term it shows: «Saldo (con risultato aperto)», ... */
  accountItemDetail(name: string, term: string): Locator {
    return this.accountItem(name).getByLabel(term, { exact: true });
  }

  /** The head of the account where the page shows it: its element in the list, or the head of its own page. */
  private accountHead(name: string): Locator {
    return this.accountItem(name).or(this.content().getByRole('region', { name, exact: true }));
  }

  /** The network of the account, beside its name, with its kind and the name the exchange gives it. */
  accountNetwork(name: string): Locator {
    return this.accountHead(name).getByText(/^(TEST|REALE) · /);
  }

  /** Whether the account is aligned, beside its name, with an icon and a text. */
  accountReconciliationState(name: string): Locator {
    return this.accountHead(name).getByRole('status', { name: 'Stato della riconciliazione' });
  }

  /** Chooses an action of the menu «Azioni» of the element of the account in the list. */
  async chooseAccountAction(name: string, action: string): Promise<void> {
    await this.accountItem(name)
      .getByRole('button', { name: `Azioni del conto ${name}`, exact: true })
      .click();
    await this.accountItem(name).getByRole('menuitem', { name: action, exact: true }).click();
  }

  /** A tab of the page of the account. */
  accountTab(name: string): Locator {
    return this.page
      .getByRole('navigation', { name: 'Schede del conto' })
      .getByRole('link', { name, exact: true });
  }

  /**
   * Opens the page of the account on the tab, touching the account in the list of the accounts as a user does; on the
   * page of the account already, it only chooses the tab.
   */
  async openAccount(name: string, tab = 'Panoramica'): Promise<void> {
    if (!(await this.accountTab(tab).isVisible())) {
      await this.accountItem(name).getByRole('link', { name, exact: true }).click();
      await expect(this.pageHeading()).toHaveText(name);
    }
    await this.accountTab(tab).click();
    await expect(this.accountTab(tab)).toHaveAttribute('aria-current', 'page');
  }

  /** One value of the tab of the page of the account, by the term it shows: «Valore dei flussi», «Soglia», ... */
  accountPageDetail(term: string): Locator {
    return this.content().getByLabel(term, { exact: true });
  }

  /** The section of the reconciliation of the account, in the tab Riconciliazione of its page. */
  accountReconciliation(name: string): Locator {
    return this.content().getByRole('region', { name: `Riconciliazione del conto ${name}` });
  }

  registerAccount(): Locator {
    return this.page.getByRole('button', { name: 'Registra il conto' });
  }

  flowStatus(): Locator {
    return this.page.getByText(/^Stato: /);
  }

  /** A command of the flow, by the word the scenarios use for it, whatever its case. */
  flowCommand(name: string): Locator {
    return this.page
      .getByRole('group', { name: 'Comandi del flusso' })
      .getByRole('button', { name: new RegExp(`^${name}$`, 'i') });
  }

  cycleRows(): Locator {
    return this.page.getByRole('table', { name: 'Cicli' }).locator('tbody tr');
  }

  openPositionRows(): Locator {
    return this.page.getByRole('table', { name: 'Posizioni aperte' }).locator('tbody tr');
  }

  closedPositionRows(): Locator {
    return this.page.getByRole('table', { name: 'Posizioni chiuse' }).locator('tbody tr');
  }

  /** The cell of a row under the column with the header: every cell carries its header, shown on small screens. */
  cell(row: Locator, header: string): Locator {
    return row.locator('td').filter({ has: this.page.getByText(header, { exact: true }) });
  }

  content(): Locator {
    return this.page.getByRole('main');
  }

  nextPage(): Locator {
    return this.page.getByRole('link', { name: 'Pagina successiva' });
  }

  /** A section of the detail of a cycle, by the title it shows. */
  section(title: string): Locator {
    return this.page.getByRole('group', { name: title, exact: true });
  }

  failure(): Locator {
    return this.page.getByRole('region', { name: 'Errore del ciclo' });
  }

  /** An alert of the dashboard, by the words it shows: a page can show more than one at a time. */
  warning(text: string): Locator {
    return this.page.getByRole('alert').and(this.page.getByText(text, { exact: true }));
  }

  /** A message the dashboard tells the user, as an alert or as a status, with exactly this text. */
  message(text: string): Locator {
    return this.page
      .getByRole('alert')
      .or(this.page.getByRole('status'))
      .and(this.page.getByText(text, { exact: true }));
  }

  /** A tab of the page of the flow (R6.4.3). */
  flowTab(name: string): Locator {
    return this.page
      .getByRole('navigation', { name: 'Dati del flusso' })
      .getByRole('link', { name, exact: true });
  }

  /** The cycles of the flow in the tab Cicli of its page (R6.4.3). */
  cycles(): Locator {
    return this.page.getByRole('table', { name: 'Cicli' });
  }

  lastUpdate(): Locator {
    return this.page.getByText(/^Ultimo aggiornamento:/);
  }

  /** How far the page reaches beyond the width of the screen: what the user would have to scroll sideways. */
  async horizontalOverflow(): Promise<number> {
    return this.page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
  }

  /** A command of the bar on top of every page, a button or a link, by the words it shows. */
  headerCommand(name: string): Locator {
    return this.page
      .getByRole('banner')
      .getByRole('button', { name, exact: true })
      .or(this.page.getByRole('banner').getByRole('link', { name, exact: true }));
  }

  button(name: string): Locator {
    return this.page.getByRole('button', { name });
  }

  linkCode(): Locator {
    return this.page.getByLabel('Codice di collegamento');
  }

  linkCodeExpiry(): Locator {
    return this.page.getByLabel('Scadenza del codice');
  }

  botLink(): Locator {
    return this.page.getByRole('link', { name: 'Apri il bot e collega la chat' });
  }

  linkedChat(): Locator {
    return this.page.getByLabel('Chat collegata');
  }

  // Exact: the summary of the results of a flow has a «Guadagno nel periodo» on the same page (R6.4.2).
  period(): Locator {
    return this.page.getByLabel('Periodo', { exact: true });
  }

  historyTab(name: string): Locator {
    return this.page.getByRole('tab', { name });
  }

  // The page reads a change of its filters from the address it last showed: a change made before the page shows the
  // previous one would start from the old address and undo it (Bug 289). Each change waits until the page shows it.

  async openHistoryTab(name: string): Promise<void> {
    await this.historyTab(name).click();
    await expect(this.historyTab(name)).toHaveAttribute('aria-selected', 'true');
  }

  /** Chooses an option of a filter of the histories, by the label of both. */
  async chooseFilter(label: string, option: string): Promise<void> {
    await this.filter(label).selectOption({ label: option });
    await expect(this.filter(label).locator('option:checked')).toHaveText(option);
  }

  /** Types the value of a field of the filters of the histories, by its label. */
  async typeFilter(label: string, value: string): Promise<void> {
    await this.filter(label).fill(value);
    await expect(this.filter(label)).toHaveValue(value);
  }

  /** A filter of the histories, by the label it shows. */
  filter(label: string): Locator {
    return this.page.getByLabel(label, { exact: true });
  }

  /** The rows of a history, by the name of its table. */
  historyRows(table: string): Locator {
    return this.page
      .getByRole('table', { name: table, exact: true })
      .locator(':scope > tbody > tr');
  }

  /** A total of the search above a history, by its label: the value beside it (Bug 569). */
  historyTotal(label: string): Locator {
    return this.page
      .getByLabel('Totali della ricerca', { exact: true })
      .getByText(label, { exact: true })
      .locator('xpath=following-sibling::dd');
  }

  statistics(): Locator {
    return this.page.getByRole('region', { name: 'Statistiche' });
  }

  /** A field of a form, by its label: its accessible description is the reason the API refused its value. */
  field(label: string, scope: Locator | Page = this.page): Locator {
    return scope.getByLabel(label, { exact: true });
  }

  /** Chooses an asset of the flow as a user does: typing its name and picking it among the tradable ones. */
  async chooseAsset(asset: string): Promise<void> {
    await this.field('Asset').fill(asset);
    await this.page
      .getByRole('list', { name: 'Asset negoziabili' })
      .getByRole('button', { name: asset, exact: true })
      .click();
  }

  /** The assets chosen for the flow, each a label the user can remove. */
  chosenAssets(): Locator {
    return this.page.getByRole('list', { name: 'Asset scelti' }).getByRole('listitem');
  }

  /** The key of the provider in the list of the keys. */
  providerKey(provider: string): Locator {
    return this.page
      .getByRole('list', { name: 'Chiavi dei fornitori IA' })
      .getByRole('listitem', { name: provider });
  }

  /** The window that asks to confirm an operation or a command, by its title. */
  confirmation(title: string): Locator {
    return this.page.getByRole('alertdialog', { name: title });
  }

  /** Whether the text shows anywhere in the page: in what it displays, in its markup or in the value of a field. */
  async shows(text: string): Promise<boolean> {
    const values = await this.page
      .locator('input, textarea')
      .evaluateAll((fields) => fields.map((field) => (field as HTMLInputElement).value));
    const markup = await this.page.content();
    return markup.includes(text) || values.some((value) => value.includes(text));
  }

  /** The value the statistics panel shows beside a label. */
  statistic(label: string): Locator {
    return this.statistics().getByLabel(label, { exact: true });
  }

  /** The error the panel of the forecasts shows beside an asset and a horizon, as «BTC · 1 ora» (R3.6.1). */
  forecastError(label: string): Locator {
    return this.page
      .getByRole('region', { name: 'Errore della previsione' })
      .getByLabel(label, { exact: true });
  }

  equityCurve(): Locator {
    return this.page.getByRole('figure', { name: 'Equity curve' });
  }

  /** The points of the equity curve: each names its equity, its instant and the area it falls in. */
  equityPoints(): Locator {
    return this.equityCurve().getByRole('img', { name: /^Equity / });
  }

  equityPoint(equity: number): Locator {
    return this.equityCurve().getByRole('img', { name: new RegExp(`^Equity ${equity} del `) });
  }

  versions(): Locator {
    return this.page.getByRole('list', { name: 'Versioni' });
  }

  comparison(): Locator {
    return this.page.getByRole('table', { name: 'Confronto delle versioni' });
  }

  /**
   * The configuration of the flow on the page, in the settings of the flow behind the gear of its page (ADR
   * impostazioni-del-flusso-dall-ingranaggio): from the page of the flow it chooses the gear, on the settings it stays.
   */
  async openConfiguration(): Promise<void> {
    const configuration = this.page.getByLabel('Configurazione', { exact: true });
    if (!(await configuration.isVisible())) {
      await this.settingsGear().click();
    }
    await expect(configuration).toBeVisible();
  }

  /** The value the configuration of a flow shows for one part of it. */
  detail(label: string): Locator {
    return this.page
      .getByLabel('Configurazione')
      .locator('dt', { hasText: label })
      .locator('xpath=following-sibling::dd[1]');
  }

  draftLabel(): Locator {
    return this.page.getByText('Bozza', { exact: true });
  }

  status(status: string): Locator {
    return status === 'bozza' ? this.draftLabel() : this.page.getByText(`Stato: ${status}`);
  }

  async command(name: string): Promise<void> {
    await this.page.getByRole('button', { name, exact: true }).click();
  }

  /** The menu of the areas of the dashboard, at the side of every page of the data of the user (R2.1.3). */
  menu(): Locator {
    return this.page.getByRole('navigation', { name: 'Navigazione' });
  }

  /** An entry of the menu, by the words it shows. */
  menuEntry(name: string): Locator {
    return this.menu().getByRole('link', { name, exact: true });
  }

  /** A group of entries of the menu, by the heading it shows. */
  menuGroup(name: string): Locator {
    return this.menu().getByRole('list', { name, exact: true });
  }

  /** The views of the flows, the list and the ranking, on top of each of them. */
  flowViews(): Locator {
    return this.content().getByRole('navigation', { name: 'Viste dei flussi' });
  }

  /** The command of the page of the flows that opens and closes the import of a strategy. */
  importCommand(): Locator {
    return this.content().locator('button[aria-expanded]', { hasText: /^Importa$/ });
  }

  /** Opens the import of a strategy on the page of the flows, unless it is open already. */
  async openImport(): Promise<void> {
    await expect(this.importCommand()).toBeVisible();
    if ((await this.importCommand().getAttribute('aria-expanded')) !== 'true') {
      await this.importCommand().click();
    }
    await expect(this.importForm()).toBeVisible();
  }

  importForm(): Locator {
    return this.page.getByRole('form', { name: 'Importazione di una strategia' });
  }

  /** Imports a strategy file, chosen from the disk of the user, as a new flow with the name. */
  async importStrategy(name: string, file: string): Promise<void> {
    const form = this.importForm();
    await form.getByLabel('Nome del nuovo flusso', { exact: true }).fill(name);
    await form.getByLabel('File della strategia', { exact: true }).setInputFiles({
      name: 'strategia.json',
      mimeType: 'application/json',
      buffer: Buffer.from(file),
    });
    await form.getByRole('button', { name: 'Importa' }).click();
  }

  /** Exports the strategy of the flow on the page and gives the file the browser saved, with its name. */
  async exportStrategy(): Promise<{ name: string; content: string }> {
    await this.openConfiguration();
    const download = this.page.waitForEvent('download');
    await this.command('Esporta');
    const saved = await download;
    const chunks: Buffer[] = [];
    for await (const chunk of await saved.createReadStream()) {
      chunks.push(Buffer.from(chunk as Uint8Array));
    }
    return { name: saved.suggestedFilename(), content: Buffer.concat(chunks).toString('utf-8') };
  }

  /**
   * Sets what a draft lacks in its configuration, reached from the overview, and saves it (ADR
   * assegnazione-della-bozza-nel-form-di-configurazione): account and capital when given, then the assets.
   */
  async configureDraft(draft: {
    readonly account?: string;
    readonly capital?: string;
    readonly assets: string;
  }): Promise<void> {
    await this.page
      .getByRole('note', { name: 'Da configurare' })
      .getByRole('link', { name: 'Configura' })
      .click();
    const form = this.page.getByRole('form', { name: 'Configurazione del flusso' });
    if (draft.account !== undefined) {
      await this.field('Conto', form).selectOption({ label: draft.account });
    }
    if (draft.capital !== undefined) {
      await this.field('Capitale allocato', form).fill(draft.capital);
    }
    for (const asset of draft.assets.split(',').map((name) => name.trim())) {
      await this.chooseAsset(asset);
    }
    await form.getByRole('button', { name: 'Salva le modifiche' }).click();
    await expect(
      this.page.getByRole('status').filter({ hasText: /^Modifiche salvate/ }),
    ).toBeVisible();
  }

  ranking(): Locator {
    return this.page.getByRole('table', { name: 'Classifica dei flussi' });
  }

  /** The rows of the ranking, in the order the page shows them. */
  rankingRows(): Locator {
    return this.ranking().locator('tbody tr');
  }

  rankingRow(flow: string): Locator {
    return this.rankingRows().filter({
      has: this.page.getByRole('link', { name: flow, exact: true }),
    });
  }

  rankingHeader(column: string): Locator {
    return this.ranking().getByRole('columnheader', { name: column });
  }

  /** The box that chooses the flow for the overlaid curves (R2.4.3). */
  compareBox(flow: string): Locator {
    return this.ranking().getByRole('checkbox', { name: `Confronta ${flow}`, exact: true });
  }

  chooseAllFlows(): Locator {
    return this.page.getByRole('button', { name: 'Seleziona tutti', exact: true });
  }

  chooseNoFlow(): Locator {
    return this.page.getByRole('button', { name: 'Deseleziona tutti', exact: true });
  }

  compareLink(): Locator {
    return this.page.getByRole('link', { name: 'Confronta le curve' });
  }

  comparisonChart(): Locator {
    return this.page.getByRole('figure', { name: 'Equity curve sovrapposte' });
  }

  /** The points of the curve of a flow on the comparison chart, oldest first: each names its change and instant. */
  comparisonPoints(flow: string): Locator {
    return this.comparisonChart().getByRole('img', {
      name: new RegExp(`^${flow} [+-]?[0-9,]+% del `),
    });
  }

  /** The entry of the legend of the comparison chart with the name of the flow. */
  legendEntry(flow: string): Locator {
    return this.comparisonChart()
      .getByRole('list', { name: 'Legenda' })
      .getByRole('listitem')
      .filter({ hasText: new RegExp(`^${flow}$`) });
  }

  /** The curves drawn on the comparison chart, one per flow. */
  comparisonCurves(): Locator {
    return this.comparisonChart().locator('path.recharts-line-curve');
  }

  /** The colour and the dashes of each curve, as the browser paints it: what tells the curves apart. */
  curveStyles(): Promise<string[]> {
    return this.comparisonCurves().evaluateAll((curves) =>
      curves.map((curve) => {
        const style = getComputedStyle(curve);
        return `${style.stroke} ${style.strokeDasharray}`;
      }),
    );
  }

  /** The colour and the dashes of the mark of a flow in the legend, the same as those of its curve. */
  legendStyle(flow: string): Promise<string> {
    return this.legendEntry(flow)
      .locator('svg')
      .evaluate((mark) => {
        const line = mark.querySelector('line');
        const colour = getComputedStyle(mark.querySelector('circle') ?? mark).fill;
        return `${colour} ${line === null ? 'none' : getComputedStyle(line).strokeDasharray}`;
      });
  }

  /** The value of a flow in a column of the ranking, as the page shows it. */
  async rankingCell(flow: string, column: string): Promise<Locator> {
    const headers = await this.ranking().getByRole('columnheader').allInnerTexts();
    const index = headers.findIndex((header) => header.replace(/[▲▼]/g, '').trim() === column);
    return this.rankingRow(flow).getByRole('cell').nth(index);
  }
}
