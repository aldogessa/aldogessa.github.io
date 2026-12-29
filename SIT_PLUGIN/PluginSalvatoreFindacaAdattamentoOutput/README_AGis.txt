AGis - WFS Catasto Particelle (variante del plugin di Salvatore Fiandaca)

OBIETTIVO
Mantiene le modalità originali di acquisizione WFS e normalizza l'output secondo
lo schema di AGis Catasto Finder.

SCHEMA OUTPUT (ordine e tipi)
1. LOCAL_ID   testo
2. NAMESPACE  testo
3. Etichetta  testo
4. NCR        testo
5. COD_COM    testo
6. SEZ        testo
7. FOGLIOW    testo
8. ALL        testo
9. SV         testo
10. MAPPALEW  testo
11. AREA      decimale
12. FID       intero
13. FOGLIO    intero
14. ALLEGATO  testo
15. MAPPALE   testo
16. SUPCALC   decimale

CRS
Le geometrie ricevute dal WFS (EPSG:6706) vengono trasformate realmente nel CRS
del progetto QGIS. AREA e SUPCALC sono calcolati sulla geometria trasformata,
con QgsDistanceArea e l'ellissoide del CRS del progetto, come in Catasto Finder.

DEDUPLICAZIONE
La chiave catastale NCR è prioritaria nella deduplicazione. In modalità append,
le particelle già presenti sono escluse confrontando NCR.

APPEND
È consentito solo verso un layer con esattamente i 16 campi Finder nell'ordine
e nei tipi previsti e con CRS uguale al CRS del progetto. In caso contrario
l'operazione viene interrotta senza scrivere dati.

NOTE
- Le opzioni di espansione catastale e i campi diagnostici geometrici sono stati
  rimossi dall'output.
- Il caricamento WMS e le modalità originali di selezione restano disponibili.
- La verifica effettuata in questa fase è statica (compilazione sintattica);
  il collaudo funzionale deve essere eseguito in QGIS con una richiesta WFS reale.
- Il plugin originale è di Salvatore Fiandaca; questa è una variante AGis.


Versione 1.0.1 - Stile: priorità al QML condiviso con AGis Catasto Finder nel percorso media/stili/__Particelle_WFS__.qml; se assente o non caricabile, viene mantenuto lo stile originale Fiandaca.

Versione 1.0.2 - I nuovi layer temporanei vengono inseriti nel gruppo "Particelle Fbbox"; se il gruppo non esiste viene creato in prima posizione nell’albero dei layer.
