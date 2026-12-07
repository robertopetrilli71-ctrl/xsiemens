# Monitor Siemens S7

[Portale ufficiale Hicks](https://www.xhicks.com/)

Applicazione desktop Hicks per Windows che permette di leggere e modificare variabili nei **blocchi dati (DB) dei PLC Siemens** tramite il protocollo S7 classico. Un progetto YAML raccoglie più server, anche con numeri di DB diversi. L’operatore avvia il polling, osserva i valori nella stessa griglia e conferma le scritture direttamente nella cella.

![Monitor Siemens S7 con due server, una variabile in modifica e le righe del server offline in arancione](docs/immagini/monitor-siemens-s7.png)

*Nella schermata, acquisita con indirizzi di loopback e porte locali di prova, l’operatore sta modificando la velocità nel DB 999. Il secondo server è offline. Il primo continua a rispondere.*

## Indice

- [Avvio rapido](#avvio-rapido)
- [Installazione dai sorgenti](#installazione-dai-sorgenti)
- [Primo progetto](#primo-progetto)
- [Interfaccia e menu](#interfaccia-e-menu)
- [Lettura e scrittura](#lettura-e-scrittura)
- [Formato del progetto YAML](#formato-del-progetto-yaml)
- [Tipi Siemens e indirizzamento](#tipi-siemens-e-indirizzamento)
- [Prova completa con un PLC simulato](#prova-completa-con-un-plc-simulato)
- [Diagnostica](#diagnostica)
- [Architettura e sorgenti](#architettura-e-sorgenti)
- [Test e build Windows](#test-e-build-windows)

## Avvio rapido

**Se disponi dell’eseguibile**, apri `Monitor Siemens S7.exe`. Contiene l’interprete Python, Qt, il driver S7 e le risorse grafiche. Puoi copiarlo sul PC di reparto e conservare i progetti YAML in una cartella separata.

**Se hai clonato il repository**, puoi avviare subito il programma dai sorgenti. Per distribuire la versione autonoma, la build locale genera l’eseguibile nella cartella `dist`, esclusa dal versionamento. [Installazione dai sorgenti](#installazione-dai-sorgenti) · [Creare l’eseguibile](#creare-leseguibile)

A ogni avvio senza argomenti compare **Senza nome.yaml**, con albero vuoto e polling fermo. Da qui puoi aggiungere il primo server oppure scegliere **File → Apri…**. Per aprire direttamente un progetto da PowerShell, esegui il comando dalla radice del progetto dopo la build.

```powershell
& ".\dist\Monitor Siemens S7.exe" ".\esempi\Linea di imbottigliamento.yaml"
```

Il file di esempio contiene **due server, tre DB e undici variabili**. Puoi esplorarne la struttura senza avviare connessioni. Per provare anche la comunicazione, la guida include un progetto e un simulatore che comunicano su `127.0.0.1`, porta `1102`. [Progetto di esempio](esempi/Linea%20di%20imbottigliamento.yaml) · [Prova con il simulatore](#prova-completa-con-un-plc-simulato)

## Installazione dai sorgenti

La configurazione di sviluppo verificata è **Windows x64 con Python 3.13**. Apri PowerShell nella cartella che contiene `main.py`.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

I comandi usano direttamente l’interprete dell’ambiente virtuale. Per aprire un file all’avvio dai sorgenti, aggiungi il percorso come primo argomento.

```powershell
.\.venv\Scripts\python.exe main.py ".\esempi\Linea di imbottigliamento.yaml"
```

| Dipendenza | Versione del progetto | Impiego |
| --- | --- | --- |
| `PySide6-Essentials` | `6.12.1` | Finestra desktop Qt, modelli della griglia, dialoghi, grafica SVG e thread di polling |
| `python-snap7` | `3.7.0` | Client S7 classico, codifica dei tipi e server usato nei test locali. Il modulo usato dal programma si importa con `s7` |
| `PyYAML` | `6.0.4` | Lettura, validazione strutturale e scrittura dei progetti YAML |
| `PyInstaller` | `6.22.3` per la build verificata | Creazione dell’eseguibile Windows a file singolo |

Le prime tre dipendenze sono fissate nel file dei requisiti. PyInstaller serve a chi ricostruisce l’eseguibile. [Dipendenze di esecuzione](requirements.txt)

### Collegamento a una CPU Siemens

Il monitor usa accessi **assoluti** ai DB. Prima di configurare una variabile, recupera dalla mappatura della macchina l’IPv4 della CPU, la porta TCP, il rack, lo slot, il numero DB, il tipo e l’offset. Per un booleano serve anche il bit. Per una stringa serve la capacità dichiarata nel blocco.

Il driver gestisce il protocollo S7 classico per S7-300/400 e per configurazioni compatibili di S7-1200/1500. Su queste ultime CPU, l’accesso richiede che la configurazione consenta PUT/GET e che i DB interessati siano accessibili con indirizzi assoluti, con disposizione non ottimizzata. I permessi assegnati a una variabile nel monitor regolano l’interfaccia. La CPU applica anche i propri permessi. [Compatibilità del driver 3.7.0](https://pypi.org/project/python-snap7/3.7.0/)

## Primo progetto

Ecco come costruire da interfaccia la struttura `192.168.1.10 → DB 999 / DB 100`.

1. Premi **+ Server**. Inserisci un nome descrittivo, per esempio *Confezionamento*, l’indirizzo `192.168.1.10` e i parametri della CPU. Il dialogo propone porta `102`, rack `0` e slot `1`. Conferma con **Aggiungi**.
2. Seleziona il server e premi **+ DB**. Inserisci `999` come numero e *Produzione* come nome. Ripeti sullo stesso server per `100` e *Ordini*.
3. Seleziona **DB 999** e premi **+ Variabile**. Crea *Marcia*, tipo `BOOL`, offset byte `3`, bit `0`, accesso **Lettura**. L’indirizzo è `DB999.DBX3.0`.
4. Sempre nel DB 999, crea *Velocità target*, tipo `INT`, offset byte `60`, accesso **Lettura / scrittura**. Occupa i byte 60 e 61.
5. Seleziona **DB 100**. Crea *Codice ordine*, tipo `STRING`, offset byte `100`, lunghezza massima `18`, accesso **Lettura / scrittura**. Il dialogo mostra un ingombro di 20 byte, da 100 a 119 inclusi.
6. Scegli **File → Salva con nome…** e assegna un nome con estensione `.yaml`. Il nome del file appare nell’intestazione. Premi **Avvia sincronizzazione** quando vuoi usare gli indirizzi configurati.

Il nome descrittivo aiuta l’operatore a riconoscere una variabile. Il driver individua i dati attraverso i parametri di connessione, il DB, l’offset e il tipo. Puoi usare gli stessi numeri DB su server diversi.

## Interfaccia e menu

| Area | Uso |
| --- | --- |
| **Intestazione del progetto** | Mostra il nome file, lo stato del polling, l’intervallo e il comando di avvio o arresto. L’asterisco accanto al nome indica modifiche alla configurazione da salvare. |
| **Esplora progetto** | L’albero raggruppa i blocchi dati per server. Seleziona il server per aggiungervi un DB, oppure seleziona un DB per lavorare sulle sue variabili. |
| **Variabili del DB** | L’elenco sotto l’albero segue il DB selezionato. Selezionando una voce raggiungi la relativa riga nella griglia. Il doppio clic apre la mappatura. |
| **Variabili mappate** | Mostra tutte le variabili del progetto. Ogni riga riporta nome, server, DB, tipo, offset, accesso, valore e stato. La ricerca accetta nome, indirizzo del server, tipo o numero DB, per esempio `DB999`. |
| **Barra di stato** | Riporta server connessi sul totale, ora dell’ultimo ciclo completato e numero di scritture in attesa. Il dettaglio di una variabile è disponibile passando il mouse su **Valore** o **Stato**. |

I menu con il **tasto destro** sull’albero e sull’elenco locale permettono di modificare o rimuovere server, blocchi e variabili. Nella griglia il menu distingue **Modifica valore…**, che riguarda il dato, da **Modifica mappatura…**, che riguarda la configurazione. La rimozione di un server comprende i suoi DB, quella di un DB comprende le sue variabili. Il programma chiede conferma per la rimozione dal progetto.

### Comandi e scorciatoie

| Comando | Scorciatoia | Effetto |
| --- | --- | --- |
| File → Nuovo progetto | `Ctrl+N` | Apre una mappatura vuota e ferma il polling del progetto precedente. |
| File → Apri… | `Ctrl+O` | Legge un file `.yaml` o `.yml`. Il progetto viene sostituito dopo la validazione del file. |
| File → Salva | `Ctrl+S` | Aggiorna il file corrente. Per un progetto nuovo o per il modello di esempio incluso propone una destinazione. |
| File → Salva con nome… | `Ctrl+Maiusc+S` | Scrive il progetto nel percorso scelto e aggiorna il titolo. |
| Info → Informazioni su Hicks… | — | Mostra il logo Hicks e l’indirizzo selezionabile del portale. |
| Modifica valore | `F2` o `Invio` sulla riga | Apre l’editor di una variabile scrivibile quando il server è connesso. Anche il clic nella cella **Valore** apre l’editor. |
| Conferma o annulla | `Invio` o `Esc` nell’editor | Conferma un valore modificato oppure scarta la modifica. I pulsanti **✓** e **×** svolgono le stesse operazioni. |

Quando si apre un altro progetto, si crea un progetto nuovo o si chiude la finestra, eventuali modifiche alla configurazione producono la scelta **Salva / Scarta / Annulla**. La cartella utilizzata per i file viene ricordata per i dialoghi successivi.

### Informazioni su Hicks

La finestra **Info → Informazioni su Hicks…** usa il logo incluso nell’applicazione. Un clic sull’indirizzo apre il portale nel browser predefinito del PC. **Chiudi** riporta alla schermata del monitor. [Portale Hicks](https://www.xhicks.com/)

![Finestra Informazioni su Hicks con il logo e il collegamento al portale](docs/immagini/info-hicks.png)

## Lettura e scrittura

| Accesso nella griglia | Valore nel file YAML | Dato mostrato durante il polling |
| --- | --- | --- |
| **L** | `lettura` | Valore letto dal PLC. La cella è consultabile. |
| **S** | `scrittura` | Prima della prima scrittura appare `—`. Dopo la conferma del PLC viene mostrato l’ultimo valore inviato con successo. |
| **L/S** | `lettura_scrittura` | Valore letto dal PLC. L’operatore può aprire l’editor e preparare un nuovo valore. |

### Cosa succede durante una modifica

Supponiamo che il PLC restituisca `1200` per *Velocità target*. Quando l’operatore digita `1250`, la cella mostra **In modifica**. Le letture continuano in background, mentre l’editor conserva `1250`. **Esc** scarta il testo e la griglia torna all’ultimo valore disponibile.

Con **Invio** il programma valida l’ingresso e lo converte nel formato Siemens configurato. Una modifica valida entra in coda per il ciclo utile successivo. Un ingresso fuori intervallo lascia aperto l’editor con il dettaglio dell’errore. Confermare il valore iniziale, anche in una forma equivalente dopo la conversione, chiude l’editor senza accodare una scrittura.

Dopo la risposta del PLC, una variabile **S** mostra **Scritta**. Per una variabile **L/S** il ciclo prosegue con una lettura, che mostra il contenuto effettivamente restituito dal DB. Se il programma della CPU aggiorna a sua volta la variabile, la griglia rispecchia la nuova lettura. Se il server va offline mentre scrivi, l’editor conserva la bozza. Potrai confermarla quando torna la connessione. Cambiare il filtro o fermare il polling chiude l’editor e scarta la bozza.

### Frequenza, arresto e riconnessione

L’intervallo predefinito è **500 ms**. Il selettore offre `100`, `250`, `500`, `1000`, `2000` e `5000` ms e consente di digitare un valore personalizzato. L’intervallo vale per tutti i server del progetto ed è modificabile durante la sincronizzazione.

Ogni connessione esegue in sequenza le proprie scritture e letture su un thread dedicato. Il tempo è misurato tra gli **inizi** di due cicli dello stesso server. Se un ciclo richiede più tempo dell’intervallo scelto, il successivo può partire al termine di quello in corso. Il tempo effettivo dipende dal numero di richieste, dalla CPU e dalla rete.

Le righe di un server irraggiungibile diventano **arancioni** e mostrano **Offline**. Gli altri server continuano i propri cicli. Il monitor ritenta la connessione con un intervallo tra gli inizi dei tentativi pari almeno al maggiore tra l’intervallo configurato e due secondi, salvo riconfigurazioni. La ricezione del driver usa un timeout di `2000` ms. Al ritorno della connessione il colore normale viene ripristinato.

**Ferma sincronizzazione** scarta le scritture ancora da inviare e attende la conclusione delle operazioni in corso. Se cade la connessione dopo l’invio di una scrittura e prima della risposta, l’esito può essere incerto. Il dettaglio compare sulla riga e il monitor evita la ripetizione automatica del comando. Per un campo L/S verifica il valore riletto prima di decidere se inviarlo di nuovo. Per un campo S usa i riscontri disponibili sulla macchina per verificare l’esito.

## Formato del progetto YAML

Usa l’estensione `.yaml` o `.yml` e la codifica UTF-8. Il progetto memorizza la mappatura e l’intervallo di polling. Valori letti, bozze nell’editor, scritture in coda, orari e stato delle connessioni appartengono alla sessione. Riaprendo un file, la griglia attende la prima lettura del PLC.

Il progetto vuoto più piccolo è il seguente.

```yaml
versione: 1
```

### Un progetto con due blocchi dati

Salva questo esempio come **`banco.yaml`**. Gli indirizzi, gli offset e le capacità coincidono con quelli del simulatore descritto in **Prova completa con un PLC simulato**.

```yaml
versione: 1
intervallo_polling_ms: 500
server:
  - nome: Banco di prova
    ip: 127.0.0.1
    porta: 1102
    rack: 0
    slot: 1
    blocchi_dati:
      - numero: 999
        nome: Produzione
        variabili:
          - nome: Marcia
            tipo: BOOL
            offset_byte: 3
            bit: 0
            accesso: lettura

          - nome: Velocità target
            tipo: INT
            offset_byte: 60
            accesso: lettura_scrittura

      - numero: 100
        nome: Ordini
        variabili:
          - nome: Codice ordine
            tipo: STRING
            offset_byte: 100
            lunghezza_massima: 18
            accesso: lettura_scrittura
```

### Riferimento dei campi

| Livello | Campo | Obbligatorio | Valore e significato |
| --- | --- | --- | --- |
| Progetto | `versione` | Sì | Intero `1`. Identifica il formato del file |
| Progetto | `intervallo_polling_ms` | No | Intero da `1` a `2147483647`. Predefinito `500` ms |
| Progetto | `server` | No | Elenco dei server. Predefinito `[]` |
| Server | `ip` | Sì | Indirizzo IPv4, ad esempio `192.168.1.10` |
| Server | `porta` | No | Porta TCP da `1` a `65535`. Predefinita `102` |
| Server | `rack`, `slot` | No | Interi. Rack da `0` a `7`, predefinito `0`. Slot da `0` a `31`, predefinito `1` |
| Server | `nome`, `blocchi_dati` | No | Nome descrittivo, predefinito vuoto, ed elenco di DB, predefinito `[]` |
| DB | `numero` | Sì | Numero intero del blocco da `1` a `65535` |
| DB | `nome`, `variabili` | No | Nome descrittivo ed elenco delle variabili. Predefiniti rispettivamente testo vuoto ed elenco vuoto |
| Variabile | `nome` | Sì | Testo non vuoto. Identifica il campo nell’elenco e nella griglia |
| Variabile | `tipo` | Sì | Un tipo della tabella seguente. Il programma normalizza il nome in maiuscolo |
| Variabile | `offset_byte` | Sì | Indice intero del primo byte nel DB, a partire da `0` |
| Variabile | `accesso` | Sì | `lettura`, `scrittura` oppure `lettura_scrittura` |
| Variabile | `bit` | Per `BOOL` | Intero da `0` a `7` all’interno del byte scelto |
| Variabile | `lunghezza_massima` | Per `STRING`, `WSTRING`, `FSTRING` | Capacità dichiarata, esclusa l’intestazione. Limiti nella tabella dei tipi testuali |

Il programma convalida i campi durante l’apertura. Due server devono differire per almeno uno fra IP, porta, rack e slot. Ogni numero di DB deve essere univoco sullo stesso server. I nomi delle variabili devono essere univoci nello stesso DB anche cambiando solo le maiuscole. Lo stesso nome e lo stesso numero di DB possono ricomparire su server diversi.

Per modificare il file con un editor, mantieni l’indentazione YAML e usa numeri interi senza virgolette per offset, bit, lunghezze e intervallo. Il caricatore segnala le chiavi sconosciute e quelle duplicate. Metti tra virgolette i nomi che YAML potrebbe interpretare come un valore di altro tipo, per esempio `nome: "ON"`. Il campo `bit` riguarda i booleani e `lunghezza_massima` riguarda le stringhe.

Il salvataggio scrive prima un file temporaneo nella cartella di destinazione e sostituisce il progetto dopo aver completato la scrittura. La cartella deve quindi consentire la creazione e la sostituzione di file. Quando l’app risalva un progetto scritto a mano, rigenera il documento dai campi riconosciuti. Eventuali commenti YAML e la formattazione personalizzata si perdono.

## Tipi Siemens e indirizzamento

Il monitor gestisce **29 tipi**. Il numero di DB sceglie il blocco, `offset_byte` sceglie il primo byte del campo all’interno del blocco. Gli offset sono assoluti. Il prefisso `DBW` sulla mappa PLC identifica una parola di due byte. È il tipo definito nel progetto, per esempio `INT` o `WORD`, a determinare come quei byte vengono interpretati.

### Bit, interi e numeri in virgola mobile

| Tipo | Ingombro | Formato ed esempio |
| --- | --- | --- |
| `BOOL` | 1 bit | `TRUE` o `FALSE`. Per `DB999.DBX3.0` imposta DB `999`, byte `3` e bit `0` |
| `BYTE`, `WORD`, `DWORD`, `LWORD` | 1, 2, 4, 8 byte | Valori senza segno. Per una maschera puoi inserire `0xFF`. La griglia mostra `255` |
| `SINT`, `INT`, `DINT`, `LINT` | 1, 2, 4, 8 byte | Interi con segno. `INT` accetta valori da `-32768` a `32767` |
| `USINT`, `UINT`, `UDINT`, `ULINT` | 1, 2, 4, 8 byte | Interi senza segno. `UINT` accetta valori da `0` a `65535` |
| `REAL`, `LREAL` | 4, 8 byte | Numeri in virgola mobile a 32 o 64 bit. In scrittura sono ammessi valori finiti, con punto o virgola decimale |

Per `DB999.DBW60` di tipo `INT` imposta `offset_byte: 60`. La variabile occupa i byte `60` e `61`. Un `DINT` allo stesso offset occuperebbe i byte dal `60` al `63`. Una scrittura `BOOL` indirizza il singolo bit tramite il protocollo S7 e lascia disponibili gli altri sette bit del byte.

### Caratteri e stringhe

`N` indica il valore di `lunghezza_massima`. Per i tipi con intestazione, l’offset punta al primo byte dell’intestazione.

| Tipo | Ingombro | Contenuto e limiti |
| --- | --- | --- |
| `CHAR` | 1 byte | Un carattere Latin-1, per esempio `è` |
| `WCHAR` | 2 byte | Un carattere UTF-16BE del piano multilingue di base, per esempio `Ω` |
| `STRING` | `2 + N` byte | Testo Latin-1. Capacità da `1` a `254`. I primi due byte indicano capacità e lunghezza corrente |
| `WSTRING` | `4 + 2 × N` byte | Caratteri UTF-16BE del piano multilingue di base. Capacità da `1` a `16382`. Due parole iniziali contengono capacità e lunghezza corrente |
| `FSTRING` | `N` byte | Testo Latin-1 a lunghezza fissa, senza intestazione, completato con spazi. Da `1` a `2097152` byte, entro lo spazio indirizzabile dall’offset |

Una `STRING[18]` a offset `100` occupa i byte dal `100` al `119` inclusi. Il primo carattere è al byte `102` e il prossimo campo indipendente può iniziare a `120`. Per `STRING` e `WSTRING` la lettura controlla che la capacità registrata nell’intestazione del PLC coincida con quella del progetto.

### Date, orari e durate

| Tipo | Ingombro | Valore da inserire o unità |
| --- | --- | --- |
| `DATE` | 2 byte | Data di calendario, ad esempio `2026-03-27`. Il driver accetta in scrittura dal 1 gennaio 1990 al 31 dicembre 2168 |
| `TIME`, `LTIME` | 4, 8 byte | Durata intera con segno, rispettivamente in millisecondi o nanosecondi. Per 1,5 s in `TIME` inserisci `1500` |
| `S5TIME` | 2 byte | Durata S5, ad esempio `0:00:12.300`. Il massimo è `2:46:30`. La codifica usa passi di 10 ms, 100 ms, 1 s o 10 s e tronca la frazione che non può rappresentare |
| `TOD`, `LTOD` | 4, 8 byte | Tempo dalla mezzanotte, in millisecondi o nanosecondi. Intervalli da `0` a `86399999` e da `0` a `86399999999999` |
| `DT` | 8 byte | Data e ora BCD, ad esempio `2026-03-27 12:45:13.123`. Anni dal 1990 al 2089 e precisione al millisecondo |
| `DTL` | 12 byte | Data e ora strutturate, fino a nove cifre decimali per i secondi. Esempio `2026-03-27 12:45:13.123456789` |
| `LDT` | 8 byte | Tempo assoluto in nanosecondi dall’epoca Unix UTC. L’editor usa data e ora, per esempio `2026-03-27 12:45:13.000000001` |

Per `DT`, `DTL` e `LDT` puoi separare la data dall’ora con uno spazio o con `T`. Inserisci l’ora in UTC per `LDT`, senza suffisso di fuso.

Il limite dell’indirizzo S7 impone `offset_byte + ingombro ≤ 2097152`. La dimensione effettiva del DB sulla macchina può essere inferiore. La validazione verifica i limiti di ogni campo individualmente. Se assegni due variabili allo stesso intervallo di byte, una scrittura può cambiare il valore osservato da entrambe. Confronta gli intervalli con la dichiarazione del DB, soprattutto quando aggiungi una stringa o modifichi un tipo già mappato.

## Prova completa con un PLC simulato

Questa prova usa il server S7 fornito da `python-snap7` nell’ambiente virtuale. Il simulatore ascolta sul loopback del PC e conserva due DB in memoria. Puoi provare lettura, modifica, arresto e riconnessione anche su una postazione senza connessione alla rete di reparto.

1. Prepara l’ambiente virtuale come descritto in **Installazione dai sorgenti**.
2. Salva il progetto YAML a due DB come `banco.yaml` nella cartella che contiene `main.py`. [YAML completo del banco di prova](#un-progetto-con-due-blocchi-dati)
3. Nella stessa cartella crea `plc_demo.py` con il codice seguente.

```python
from s7 import Server, SrvArea, util

produzione = bytearray(62)
ordini = bytearray(120)
util.set_bool(produzione, 3, 0, True)
util.set_int(produzione, 60, 1200)
util.set_string(ordini, 100, "OF-2048", 18)

server = Server()
server.register_area(SrvArea.DB, 999, produzione)
server.register_area(SrvArea.DB, 100, ordini)
server.start_to("127.0.0.1", 1102)

try:
    print("Banco S7 attivo su 127.0.0.1:1102", flush=True)
    input("Premi Invio per fermare il simulatore.\n")
finally:
    server.stop()
```

Avvia il simulatore nella prima finestra PowerShell. Lasciala aperta mentre usi il monitor.

```powershell
.\.venv\Scripts\python.exe plc_demo.py
```

Apri una seconda finestra PowerShell nella stessa cartella e avvia il monitor con il progetto.

```powershell
.\.venv\Scripts\python.exe main.py ".\banco.yaml"
```

| Azione | Risultato da osservare |
| --- | --- |
| Premi **Avvia sincronizzazione** | La barra di stato passa a `1/1 server connessi`. La griglia mostra *Marcia* = `TRUE`, *Velocità target* = `1200`, *Codice ordine* = `OF-2048` |
| Digita `1250` nel valore di *Velocità target* e attendi alcuni cicli | Il testo resta `1250` nell’editor. Premi **Esc** e la griglia torna a `1200` |
| Ripeti la modifica e premi **Invio** | Dopo la scrittura, il monitor rilegge `1250` dal DB 999. Anche *Codice ordine* può essere modificato, entro i 18 caratteri Latin-1 |
| Premi **Invio** nella console del simulatore, lasciando attivo il monitor | Dopo il rilevamento della disconnessione, le tre righe sono arancioni e riportano **Offline** |
| Riavvia `plc_demo.py` nella prima console | Il monitor si riconnette e rilegge i valori iniziali. Il simulatore ricrea i due buffer a ogni avvio |
| Premi **Ferma sincronizzazione** e chiudi il simulatore | L’acquisizione termina. Gli ultimi valori osservati restano visibili nel monitor fermo |

Se la porta `1102` è già occupata, scegli una porta locale libera e usa lo stesso numero nel campo `porta` di `banco.yaml` e nella chiamata `server.start_to`.

## Diagnostica

Passa il mouse sulla colonna **Stato** per leggere l’errore restituito dal driver. Il suggerimento della colonna **Valore** può mostrare anche l’ultima lettura, l’ultima scrittura o il valore in coda. Sul campo **Server** trovi IP, porta, rack e slot completi.

| Segnale | Interpretazione e controlli |
| --- | --- |
| **Avvia sincronizzazione** disabilitato | Aggiungi un server al progetto. Se compare **Arresto in corso…**, attendi che le operazioni già avviate terminino. |
| **Connessione** | Il monitor sta aprendo il collegamento. Controlla il contatore dei server connessi e attendi l’esito del tentativo. |
| **Offline**, riga arancione | La sessione S7 del server è indisponibile. Verifica alimentazione, interfaccia di rete del PC, percorso di rete, porta configurata e parametri CPU. Per il banco locale, verifica che sia aperta la console del simulatore con la porta indicata nel progetto. |
| **Errore lettura** su alcune variabili di un server connesso | Verifica che il DB esista e che ciascun intervallo di byte rientri nell’area leggibile. Per `STRING` e `WSTRING` confronta anche la capacità dichiarata nel PLC con `lunghezza_massima`. |
| **Errore scrittura** | Leggi il dettaglio sulla riga. Verifica tipo, offset e permessi effettivi del DB. Se il collegamento è caduto durante l’invio, controlla il valore effettivo prima di inviarlo nuovamente. |
| **In coda** | La conferma è stata accettata dall’interfaccia e attende l’esito del ciclo. La barra inferiore riporta il totale delle scritture in attesa. |
| **In attesa** o **Pronta** con valore `—` | **In attesa** indica che manca un valore acquisito. **Pronta** su un campo di sola scrittura indica che il server è online e attende il primo comando dell’operatore. |
| **Ultimo valore** | Il polling è fermo. Il dato appartiene alla sessione appena conclusa. Avvia la sincronizzazione per acquisire nuovamente. |
| La cella non apre l’editor | Verifica che l’accesso sia **S** o **L/S**, che il polling sia attivo, che il server sia connesso e che si sia conclusa l’eventuale scrittura precedente sulla riga. |
| Il valore torna rapidamente a quello precedente | Su un campo **L/S** controlla sia l’esito della scrittura sia la lettura seguente. Il programma della CPU può avere aggiornato di nuovo il campo. |
| Il progetto YAML viene rifiutato | Leggi il messaggio all’apertura. Controlla estensione, indentazione, `versione: 1`, nomi delle chiavi, campi obbligatori, duplicati e limiti del tipo. |
| Salvataggio impossibile | Controlla che la cartella di destinazione sia accessibile in scrittura e che il file possa essere sostituito. **File → Salva con nome…** permette di scegliere un altro percorso. |
| Il collegamento al portale non apre il browser | L’indirizzo è visibile e selezionabile in **Info → Informazioni su Hicks…**. Puoi copiarlo nel browser e verificare l’associazione HTTPS di Windows. |

## Architettura e sorgenti

| Componente | Responsabilità |
| --- | --- |
| [main.py](main.py) | Avvio di Qt, lingua italiana, tema e caricamento del percorso facoltativo passato a riga di comando |
| [window.py](monitor_s7/window.py) | Finestra principale, menu File e Info, ciclo di vita del progetto, controlli di polling e barra di stato |
| [sidebar.py](monitor_s7/sidebar.py) | Albero server/DB, elenco delle variabili del DB selezionato e comandi di mappatura |
| [dialogs.py](monitor_s7/dialogs.py) | Moduli per server, DB e variabili. Contiene anche la finestra Info e il collegamento HTTPS a Hicks |
| [grid.py](monitor_s7/grid.py) | Modello Qt della griglia, filtro, ruoli di visualizzazione, colori, stato delle celle ed editor inline |
| [project.py](monitor_s7/project.py) | Modello del progetto, convalida della mappatura, lettura YAML e sostituzione del file al salvataggio |
| [types.py](monitor_s7/types.py) | Ingombro dei tipi Siemens, conversione dei dati PLC in testo e validazione degli ingressi dell’operatore |
| [polling.py](monitor_s7/polling.py) | Un client e un thread per endpoint, piano di lettura per DB, scritture in coda e recupero della connessione |
| [style.py](monitor_s7/style.py) e [assets](assets) | Palette, foglio di stile Qt, icone, logo SVG e icona Windows |
| [esempi](esempi) e [docs/immagini](docs/immagini) | Progetto di esempio e schermate del programma utilizzate in questo README |
| [tests](tests) e [specifica PyInstaller](Monitor%20Siemens%20S7.spec) | Suite automatica e impostazioni dell’eseguibile Windows |

Il modello di progetto associa ogni riga a **endpoint, numero di DB e variabile**. Il motore genera un piano con i soli campi leggibili e raggruppa intervalli adiacenti o sovrapposti nello stesso DB. Quando il PLC rifiuta la lettura di un gruppo per un errore dell’area dati, il worker riprova sulle singole variabili del gruppo. Questo consente di continuare a visualizzare un campo valido accanto a uno che eccede il limite del DB.

Le operazioni di rete avvengono sui thread di polling. I risultati arrivano alla finestra tramite segnali Qt. Il valore ricevuto, la bozza dell’operatore e la scrittura in attesa hanno stati distinti. Se si cambia progetto durante l’acquisizione, il motore ferma i vecchi worker e riconosce a quale connessione appartengono gli aggiornamenti.

## Test e build Windows

### Eseguire i test

Dalla radice del repository, con le dipendenze installate, esegui la suite `unittest`.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

I test del modello verificano l’apertura e il salvataggio YAML, il mantenimento del file precedente in caso di errore, la validazione della mappatura, la conversione dei 29 tipi, l’indirizzamento del singolo bit e il raggruppamento delle letture. [Test del modello e dei tipi](tests/test_project.py)

I test dell’interfaccia avviano Qt e un server S7 su una porta di loopback assegnata al test. Verificano avvio vuoto, navigazione e mappatura, protezione del valore in modifica, conferma e annullamento, coda delle scritture, disconnessione e riconnessione, colore delle righe offline e cambio progetto. Il test del menu Info verifica il logo e l’indirizzo consegnato al gestore del browser quando si attiva il collegamento. [Test dell’interfaccia e del polling](tests/test_monitor.py)

### Creare l’eseguibile

Esegui la build da Windows, con lo stesso ambiente virtuale usato per i test.

```powershell
.\.venv\Scripts\python.exe -m pip install "pyinstaller==6.22.3"
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm "Monitor Siemens S7.spec"
```

La build genera **`dist\Monitor Siemens S7.exe`**. Il file `.spec` configura un unico eseguibile grafico senza console, con icona Windows, risorse Qt, cartelle `assets` ed `esempi` e metadati del driver. Puoi copiare il solo eseguibile su un PC Windows compatibile. I progetti creati dagli operatori rimangono normali file YAML da conservare e distribuire separatamente.

Per verificare la copia compilata, avviala senza argomenti e controlla che mostri **Senza nome.yaml**. Apri **Info → Informazioni su Hicks…** per verificare il logo e il portale. Poi, con il simulatore locale avviato, apri `banco.yaml` nell’eseguibile e controlla la prima lettura del DB 999.

```powershell
& ".\dist\Monitor Siemens S7.exe"
& ".\dist\Monitor Siemens S7.exe" ".\banco.yaml"
```
