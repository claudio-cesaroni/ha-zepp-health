# Zepp Health (Amazfit) per Home Assistant

> ⚠️ Progetto non ufficiale, non affiliato a Zepp Health. Usa un'API cloud non documentata che può cambiare in qualsiasi momento. Solo per uso personale sul proprio account.

Integrazione custom (non ufficiale) che legge dal cloud Zepp i dati del T-Rex 3:
passi, distanza, calorie, battito, FC a riposo/max, PAI, sonno (profondo/leggero/REM/sveglio,
orari), stress, SpO2. Aggiornamento ogni 30 minuti.

## Installazione da Home Assistant (HACS)
1. Se non hai HACS: https://hacs.xyz/docs/use/download/download/
2. **HACS > ⋮ (in alto a destra) > Repository personalizzati**
   - Repository: `https://github.com/claudio-cesaroni/ha-zepp-health`
   - Tipo: **Integrazione** > Aggiungi
3. Cerca **Zepp Health (Amazfit)** in HACS > **Scarica**.
4. **Impostazioni > Sistema > Riavvia** Home Assistant.
5. **Impostazioni > Dispositivi e servizi > Aggiungi integrazione > "Zepp Health"**
   e inserisci email e password Zepp (restano salvate solo nel tuo HA).
6. Dashboard: crea una nuova dashboard, apri l'editor YAML e incolla
   [`dashboard_zepp.yaml`](dashboard_zepp.yaml).

Gli aggiornamenti compariranno in HACS e in Impostazioni > Aggiornamenti.

### Installazione manuale (alternativa)
Copia `custom_components/zepp_health` in `/config/custom_components/` e riavvia.

## Script da riga di comando
`tools/zepp_export.py` esporta gli stessi dati in CSV/JSON (`pip install requests`).

## Sviluppo / test
```bash
pip install pytest-homeassistant-custom-component
pytest tests
```

## Note
- I dati arrivano nel cloud solo quando l'**app Zepp sul telefono sincronizza** l'orologio.
- Il login Zepp ha un limite di frequenza: l'integrazione salva il token e rifà il login solo se scade.
- Account con login Google/Apple: il login email/password non funziona.
- Problemi? Impostazioni > Dispositivi e servizi > Zepp Health > ⋮ > **Scarica diagnostica**
  (email, token e ID sono oscurati) e per i log aggiungi a `configuration.yaml`:
  ```yaml
  logger:
    logs:
      custom_components.zepp_health: debug
  ```
