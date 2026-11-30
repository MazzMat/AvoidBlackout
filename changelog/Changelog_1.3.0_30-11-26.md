# Changelog 1.3.0 — 30/11/2026

## Ripristino automatico, notifiche e trigger per automazioni

### Ripristino automatico
- Tre modalità: **disattivato**, **a tempo**, **intelligente** (default per le nuove installazioni).
- Ordine LIFO: l'ultimo carico sganciato è il primo riacceso, uno alla volta.
- Tempo minimo di spegnimento (protezione compressori), margine di sicurezza, durata minima del margine.
- Anti-flapping: se un carico appena riacceso viene ri-sganciato entro 5 minuti è un tentativo fallito;
  l'attesa raddoppia e, dopo N tentativi, il ripristino automatico viene sospeso con notifica.
- Potenza del carico letta dal sensore del device o stimata dal calo del consumo totale.
- Lo storico dei carichi sganciati è salvato su disco e sopravvive al riavvio.
- Flag per dispositivo **solo ripristino manuale**: il carico viene sganciato normalmente ma non viene mai
  riacceso in automatico (es. stufetta o fornelletto); card, notifica e registro lo indicano.
- Le installazioni esistenti restano con ripristino **disattivato**.

### Notifiche
- Notifiche dirette verso entità `notify.*`, servizi legacy (`notify.mobile_app_*`) e notifica persistente.
- Il messaggio contiene il carico, i watt, il consumo e l'elenco dei carichi sganciati.

### Automazioni
- Registro attività (logbook) leggibile: ogni voce dice quale carico è stato sganciato o riacceso, con watt e consumo,
  ed è collegata al carico (es. "Forno — sganciato da AvoidBlackout (1800 W): consumo 3400 W, soglia 3300 W").
- Device trigger: carico sganciato / ripristinato, sovraccarico iniziato / terminato, ripristino sospeso.
- Entità nuove: `sensor.avoidblackout_shed_loads`, `binary_sensor.avoidblackout_overload`,
  `event.avoidblackout_activity`, `select.avoidblackout_restore_mode`.
- Eventi `avoidblackout_*` sul bus (l'evento `powermanager_load_shedding` resta per compatibilità).
- Servizio `avoidblackout.restore_loads`.

### Card
- Elenco carichi con watt, tempo trascorso, tentativi e pulsante "Riaccendi".
- Prossimo ripristino con conto alla rovescia o margine necessario.
- "Ripristina tutto" ora riaccende davvero i carichi; "Dimentica" svuota l'elenco.

### Fix
- Sensori `unavailable` non più contati come 0 W.
- Modalità test: niente più sganci ripetuti dello stesso dispositivo.
- Step di conferma del config flow mai mostrato.
- Sensore di stato senza device.
- URL della card con versione del manifest e data di modifica del file (niente card vecchia in cache).
- Ritorno immediato a `monitoring` dopo l'ultimo sgancio.

### Sviluppo
- `dev/`: Home Assistant di test in Docker con impianto simulato (`fakeplant`).
- `tests/`: test pytest eseguiti in Docker.
