### SIT SARDEGNA - VINCOLI SOVRACOMUNALI REGIONE SARDEGNA.
Progetto QGIS che rappresenta le aree tutelate e vincolate della Regione Sardegna a scala sovracomunale.   
Layer tematici derivati dal geoportale regionale.
Azioni e automazioni personalizzate progettate sulla struttura normalizzata dei layer tematici (vedi struttura di esempio).   
Versione stabile al 29.12.2026.   
QGIS 3.44.15.   
Supporto Geopakage.   
Struttura organizzazione dati di supporto:   
- Home progetto
  - media
    - stili
      - _Particelle_WFS_.qml
    - template
      - 00_TemplateReportParticella.docx
      - 01_TemplateReportOggetti.docx
    - tutorial
      - playlist.txt
  - python
    - AGis_IntersctionEngine.py (motore intersezioni)

Plugin personalizzati:
- AGis_CopiaActionDaLayer (copiare azioni da un layer ad un altro)
- AGis_FinderLocal (ricerca particelle da archivio zip locale scaricato dal geoportale nazionale)
- AGisCatastoFinder (ricerca particelle sul servizio WFS dell'Agenzia delle Entrate)
- AGisTutorial_Youtube (tasto di apertura playlist tutorial)
