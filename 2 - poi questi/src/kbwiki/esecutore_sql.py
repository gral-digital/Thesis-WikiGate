"""Esecuzione delle query in sola lettura.

La sola lettura e' garantita dal database e non dallo strumento:
- il file e' aperto in modalita' di sola lettura;
- un'autorizzazione a livello di database consente soltanto la lettura delle
  tabelle dichiarate nei contratti (il contratto definisce cosi' il perimetro
  dei dati accessibili all'agente);
- ogni chiamata esegue una sola istruzione: le richieste con piu' istruzioni
  separate da punto e virgola, come COMMIT seguito da DROP, vengono rifiutate;
- sono imposti un limite di righe e un limite di tempo.

Con PostgreSQL le stesse garanzie si ottengono con un ruolo che ha il solo
privilegio SELECT sulle tabelle dei contratti e con una sola istruzione per
chiamata (protocollo esteso).
"""
import sqlite3
import time


class QueryRifiutata(Exception):
    pass


def _istruzioni(sql):
    """Divide sulle istruzioni, ignorando i punti e virgola dentro stringhe e commenti."""
    parti, cor, i, n = [], [], 0, len(sql)
    while i < n:
        ch = sql[i]
        if ch in "'\"":
            j = i + 1
            while j < n:
                if sql[j] == ch:
                    if j + 1 < n and sql[j + 1] == ch:
                        j += 2
                        continue
                    break
                j += 1
            cor.append(sql[i:j + 1])
            i = j + 1
        elif sql.startswith("--", i):
            j = sql.find("\n", i)
            i = n if j < 0 else j
        elif sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif ch == ";":
            parti.append("".join(cor))
            cor = []
            i += 1
        else:
            cor.append(ch)
            i += 1
    parti.append("".join(cor))
    return [p.strip() for p in parti if p.strip()]


class Esecutore:
    def __init__(self, percorso_db, tabelle_ammesse, max_righe=200, max_secondi=5.0):
        self.conn = sqlite3.connect("file:%s?mode=ro" % percorso_db, uri=True)
        self.ammesse = set(tabelle_ammesse)
        self.max_righe = max_righe
        self.max_secondi = max_secondi
        self.conn.set_authorizer(self._autorizza)
        self.contatori = {"completa": 0, "controllo": 0, "metadati": 0}
        self.registro = []  # (tipo, sql, parametri, righe)

    def _autorizza(self, azione, arg1, arg2, _db, _trigger):
        if azione == sqlite3.SQLITE_SELECT or azione == sqlite3.SQLITE_FUNCTION:
            return sqlite3.SQLITE_OK
        if azione == sqlite3.SQLITE_READ:
            return sqlite3.SQLITE_OK if arg1 in self.ammesse else sqlite3.SQLITE_DENY
        if azione == sqlite3.SQLITE_PRAGMA and arg1 == "table_info" and arg2 in self.ammesse:
            return sqlite3.SQLITE_OK  # usato soltanto da descrivi_tabella
        return sqlite3.SQLITE_DENY

    def esegui(self, sql, parametri=(), tipo="completa"):
        istruzioni = _istruzioni(sql)
        if len(istruzioni) != 1:
            raise QueryRifiutata("e' ammessa una sola istruzione per chiamata")
        prima = istruzioni[0].lstrip("( \n\t").split(None, 1)[0].upper()
        if prima not in ("SELECT", "WITH"):
            raise QueryRifiutata("sono ammesse soltanto istruzioni SELECT")
        scadenza = time.time() + self.max_secondi
        self.conn.set_progress_handler(lambda: 1 if time.time() > scadenza else 0, 10000)
        try:
            cur = self.conn.execute(istruzioni[0], parametri)
            righe = cur.fetchmany(self.max_righe + 1)
        except sqlite3.DatabaseError as e:
            raise QueryRifiutata(str(e))
        finally:
            self.conn.set_progress_handler(None, 0)
        if len(righe) > self.max_righe:
            raise QueryRifiutata("la query restituisce piu' di %d righe" % self.max_righe)
        self.contatori[tipo] += 1
        self.registro.append((tipo, istruzioni[0], tuple(parametri), righe))
        return righe

    def descrivi_tabella(self, tabella):
        """Colonne di una tabella ammessa, dal catalogo del database."""
        if tabella not in self.ammesse:
            raise QueryRifiutata("tabella fuori dal perimetro dei contratti: %s" % tabella)
        righe = self.conn.execute("PRAGMA table_info(%s)" % tabella).fetchall()
        self.contatori["metadati"] += 1
        return [{"colonna": r[1], "tipo": r[2]} for r in righe]

    def chiudi(self):
        self.conn.close()
