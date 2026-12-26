# language: it
@R0.5.5
Funzionalità: R0.5.5 Integrazione automatica degli aggiornamenti compatibili delle dipendenze
  Come proprietario del repository
  Voglio che gli aggiornamenti compatibili delle dipendenze entrino da soli nel ramo principale quando superano tutti i controlli
  Perché le dipendenze restino aggiornate senza che io debba integrarle a mano

  Dependabot apre una pull request a settimana per ecosistema con gli aggiornamenti patch, e una pull request per ogni aggiornamento minor o major,
  così un aggiornamento non compatibile non trattiene gli altri.
  Un aggiornamento è compatibile quando la versione di partenza e quella di arrivo sono versioni stabili con la stessa parte compatibile:
  la major se è almeno 1, altrimenti la major e la minor (da 0.17.4 a 0.17.7 è compatibile, da 0.28.1 a 0.29.0 no).
  Una versione con parti non numeriche (0.67b2, 2.0.0-rc.1) non è stabile; un prefisso "v" non conta.
  Una pull request è ammessa all'integrazione automatica solo se è di Dependabot e ogni aggiornamento che contiene è compatibile.
  Le altre pull request di Dependabot restano all'integrazione del proprietario, a mano.

  Fuori ambito: aggiornamenti delle immagini di base per digest, senza una versione; approvazione della promozione in prod, che resta al proprietario.

  Schema dello scenario: Un aggiornamento singolo è ammesso solo se è compatibile
    Dato che Dependabot apre una pull request che aggiorna "<dipendenza>" da "<partenza>" a "<arrivo>"
    Quando la pipeline valuta la pull request
    Allora la pull request è "<esito>"

    Esempi:
      | dipendenza                                | partenza          | arrivo            | esito                                  |
      | prettier                                  | 3.10.1            | 3.10.3            | ammessa all'integrazione automatica    |
      | SonarSource/sonarqube-scan-action         | v8.4.0            | v8.5.1            | ammessa all'integrazione automatica    |
      | ruff                                      | 0.17.4            | 0.17.7            | ammessa all'integrazione automatica    |
      | httpx                                     | 0.28.1            | 0.29.0            | lasciata all'integrazione a mano       |
      | @eslint/js                                | 9.39.5            | 10.0.1            | lasciata all'integrazione a mano       |
      | opentelemetry-instrumentation-sqlalchemy  | 0.66b2            | 0.67b2            | lasciata all'integrazione a mano       |
      | chainguard/python                         | 6f1b4c2           | 9a3e7d1           | lasciata all'integrazione a mano       |

  Scenario: Un gruppo con tutti gli aggiornamenti compatibili è ammesso
    Dato che Dependabot apre una pull request di gruppo con questi aggiornamenti:
      | dipendenza | partenza | arrivo |
      | ruff       | 0.17.4   | 0.17.7 |
      | pydantic   | 2.12.1   | 2.13.0 |
    Quando la pipeline valuta la pull request
    Allora la pull request è "ammessa all'integrazione automatica"

  Scenario: Un gruppo con un aggiornamento non compatibile resta a mano
    Dato che Dependabot apre una pull request di gruppo con questi aggiornamenti:
      | dipendenza | partenza | arrivo |
      | ruff       | 0.17.4   | 0.17.7 |
      | mypy       | 1.19.0   | 2.5.0  |
    Quando la pipeline valuta la pull request
    Allora la pull request è "lasciata all'integrazione a mano"

  Scenario: Una pull request di cui non si riconosce nessun aggiornamento resta a mano
    Dato che Dependabot apre una pull request senza aggiornamenti riconoscibili
    Quando la pipeline valuta la pull request
    Allora la pull request è "lasciata all'integrazione a mano"

  Scenario: Una pull request che non è di Dependabot non è mai ammessa
    Dato che una persona apre una pull request che aggiorna "prettier" da "3.10.1" a "3.10.3"
    Quando la pipeline valuta la pull request
    Allora la pull request è "lasciata all'integrazione a mano"

  @pipeline
  Scenario: Una pull request ammessa entra da sola quando supera tutti i controlli
    Dato che una pull request di Dependabot è ammessa all'integrazione automatica
    Quando supera tutti i controlli obbligatori
    Allora la pull request è integrata nel ramo principale come un unico commit, senza intervento del proprietario

  @pipeline
  Scenario: Una pull request ammessa con un controllo fallito resta aperta
    Dato che una pull request di Dependabot è ammessa all'integrazione automatica
    Quando un controllo obbligatorio fallisce
    Allora la pull request resta aperta e non è integrata

  @pipeline
  Scenario: Una pull request ammessa rimasta indietro viene aggiornata
    Dato che una pull request di Dependabot ammessa è rimasta indietro rispetto al ramo principale
    Quando il ramo principale riceve un nuovo commit
    Allora il ramo della pull request viene aggiornato dal ramo principale
    E i controlli obbligatori ripartono sul ramo aggiornato

  @pipeline
  Scenario: L'integrazione automatica rilascia in dev e non in prod
    Dato che una pull request di Dependabot è stata integrata da sola
    Quando la pipeline di rilascio parte dal nuovo commit del ramo principale
    Allora l'artefatto è rilasciato in dev
    E la promozione in prod attende l'approvazione del proprietario
