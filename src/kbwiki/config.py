"""Parametri del caso di studio: ufficio commerciale di un'azienda di distribuzione.

Tutti i valori che determinano i dati sintetici sono raccolti qui, in modo che la
valutazione sia riproducibile a partire dal solo seme.
"""
from datetime import date

SEME = 20261031

# Arco temporale dei dati e date della valutazione
DATA_INIZIO = date(2024, 1, 1)
DATA_COMPILAZIONE = date(2026, 10, 31)  # tc: stato del database su cui si compila la wiki
DATA_DOMANDE = date(2026, 11, 20)       # stato del database su cui si pongono le domande
DATA_ORIZZONTE = date(2026, 12, 31)     # ultimo giorno generato (serve alle analisi di sensibilita')

# Periodo coperto dalle viste del testo (mesi inclusi)
VISTE_DAL = "2025-10"
VISTE_AL = "2026-09"

NAZIONE = "Italia"
AREE = ["Lombardia", "Piemonte", "Veneto", "Emilia-Romagna", "Lazio"]
PESO_AREA = {"Lombardia": 1.35, "Piemonte": 0.90, "Veneto": 1.00, "Emilia-Romagna": 0.95, "Lazio": 0.80}
PUNTI_PER_AREA = 3
PESO_PUNTO = [1.20, 1.00, 0.80]

CATEGORIE = ["Elettronica", "Casa", "Giardino", "Ufficio", "Sport"]
ARTICOLI_PER_CATEGORIA = 8
PESO_CATEGORIA = {"Elettronica": 1.25, "Casa": 1.10, "Giardino": 0.75, "Ufficio": 0.95, "Sport": 0.95}
PREZZO_BASE = {"Elettronica": 240.0, "Casa": 85.0, "Giardino": 60.0, "Ufficio": 45.0, "Sport": 70.0}

# Volume degli ordini: valore atteso per punto vendita e per giorno, prima dei fattori
ORDINI_BASE_GIORNO = 3.03
STAGIONALITA = [0.92, 0.90, 0.98, 1.00, 1.03, 1.02, 0.95, 0.78, 1.05, 1.08, 1.12, 1.25]
PESO_GIORNO_SETTIMANA = [1.10, 1.10, 1.10, 1.10, 1.10, 1.00, 0.50]  # lunedi' ... domenica
CRESCITA_ANNUA = 0.04

# Resi
TASSO_RESO_BASE = 0.066
FATTORE_RESO_CATEGORIA = {"Elettronica": 1.30, "Casa": 0.90, "Giardino": 0.80, "Ufficio": 0.90, "Sport": 1.10}
FATTORE_RESO_AREA = {"Lombardia": 0.95, "Piemonte": 1.00, "Veneto": 0.90, "Emilia-Romagna": 1.05, "Lazio": 1.10}
# Anomalia documentata nelle pagine: lotto difettoso di elettronica consegnato nel Lazio a settembre 2026
ANOMALIA = {"area": "Lazio", "categoria": "Elettronica", "mese": "2026-09", "fattore": 2.2}
GIORNI_RESO = (2, 25)                 # giorni tra consegna e reso
MOTIVI_RESO = ["difettoso", "non conforme", "ripensamento", "danneggiato nel trasporto"]
PESO_MOTIVO = [0.30, 0.20, 0.35, 0.15]
# Ritardo di registrazione del reso: (probabilita' cumulata, giorni minimi, giorni massimi)
RITARDO_REGISTRAZIONE = [(0.90, 0, 3), (0.97, 4, 15), (1.00, 30, 75)]

# Rettifiche dell'importo di un ordine, registrate dopo la consegna
PROB_RETTIFICA = 0.02
GIORNI_RETTIFICA = (20, 110)
RIDUZIONE_RETTIFICA = (0.80, 0.97)

# Giorni dopo i quali un periodo e' considerato consolidato (nessuna modifica attesa):
# deve superare il ritardo massimo delle modifiche (110 giorni per le rettifiche).
CONSOLIDAMENTO_GIORNI = 120

MESI_IT = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
           "agosto", "settembre", "ottobre", "novembre", "dicembre"]
PREPOSIZIONE_AREA = {"Lombardia": "in Lombardia", "Piemonte": "in Piemonte", "Veneto": "in Veneto",
                     "Emilia-Romagna": "in Emilia-Romagna", "Lazio": "nel Lazio"}
