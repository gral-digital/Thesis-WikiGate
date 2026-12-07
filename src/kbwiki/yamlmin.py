"""Lettura e scrittura del sottoinsieme di YAML usato nel frontmatter delle pagine.

Il progetto non ha dipendenze esterne: questo modulo gestisce soltanto cio' che
serve ai contratti di discesa, cioe' mappe e liste a blocchi, mappe e liste in
linea ({a: 1}, [a, b]) e scalari (stringhe, interi, decimali, booleani, null).
Le date restano stringhe. Un file scritto da `scrivi` e' YAML valido e puo'
essere letto da qualunque libreria YAML.
"""
import json
import re

_SICURA = re.compile(r"^[A-Za-zÀ-ÿ_][A-Za-zÀ-ÿ0-9_ ./()'%*+<>=-]*$")
_NUMERO = re.compile(r"^-?\d+(\.\d+)?$")
_RISERVATE = {"true", "false", "null", "yes", "no", "on", "off", "~"}


class ErroreYaml(ValueError):
    pass


# ---------------------------------------------------------------- scrittura

def _scalare(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v) if isinstance(v, float) else str(v)
    s = str(v)
    if (_SICURA.match(s) and s.lower() not in _RISERVATE and not s.endswith(" ")
            and ": " not in s and " #" not in s and not s.endswith(":")):
        return s
    if re.match(r"^\d{4}-\d{2}(-\d{2})?$", s):
        return s  # date e mesi: lasciati senza virgolette per leggibilita'
    return json.dumps(s, ensure_ascii=False)


def _semplice(v):
    return not isinstance(v, (dict, list))


def _in_linea(v):
    if isinstance(v, list) and all(_semplice(x) for x in v):
        return "[" + ", ".join(_scalare(x) for x in v) + "]"
    if isinstance(v, dict) and v and all(_semplice(x) for x in v.values()):
        return "{" + ", ".join("%s: %s" % (k, _scalare(x)) for k, x in v.items()) + "}"
    return None


def scrivi(obj, rientro=0, larghezza=92):
    """Restituisce il testo YAML di `obj` (mappa o lista)."""
    righe = []
    pad = " " * rientro
    if isinstance(obj, dict):
        for k, v in obj.items():
            if _semplice(v):
                righe.append("%s%s: %s" % (pad, k, _scalare(v)))
                continue
            lin = _in_linea(v)
            if lin is not None and len(pad) + len(k) + 2 + len(lin) <= larghezza:
                righe.append("%s%s: %s" % (pad, k, lin))
            elif isinstance(v, (dict, list)) and not v:
                righe.append("%s%s: %s" % (pad, k, "{}" if isinstance(v, dict) else "[]"))
            else:
                righe.append("%s%s:" % (pad, k))
                righe.append(scrivi(v, rientro + 2, larghezza))
    elif isinstance(obj, list):
        for v in obj:
            if _semplice(v):
                righe.append("%s- %s" % (pad, _scalare(v)))
                continue
            lin = _in_linea(v)
            if lin is not None and len(pad) + 2 + len(lin) <= larghezza:
                righe.append("%s- %s" % (pad, lin))
            elif isinstance(v, dict):
                corpo = scrivi(v, rientro + 2, larghezza).split("\n")
                righe.append("%s- %s" % (pad, corpo[0].lstrip()))
                righe.extend(corpo[1:])
            else:
                raise ErroreYaml("liste annidate non supportate")
    else:
        raise ErroreYaml("atteso dict o list")
    return "\n".join(righe)


# ------------------------------------------------------------------ lettura

def _valore_scalare(s):
    s = s.strip()
    if s == "" or s in ("null", "~"):
        return None
    if s == "true":
        return True
    if s == "false":
        return False
    if s.startswith('"'):
        return json.loads(s)
    if s.startswith("'") and s.endswith("'") and len(s) >= 2:
        return s[1:-1].replace("''", "'")
    if _NUMERO.match(s):
        return float(s) if "." in s else int(s)
    return s


def _dividi(s):
    """Divide sulle virgole di primo livello, rispettando virgolette e parentesi."""
    parti, prof, cor, virg = [], 0, [], None
    for ch in s:
        if virg:
            cor.append(ch)
            if ch == virg:
                virg = None
            continue
        if ch in "\"'":
            virg = ch
            cor.append(ch)
        elif ch in "[{":
            prof += 1
            cor.append(ch)
        elif ch in "]}":
            prof -= 1
            cor.append(ch)
        elif ch == "," and prof == 0:
            parti.append("".join(cor))
            cor = []
        else:
            cor.append(ch)
    if "".join(cor).strip():
        parti.append("".join(cor))
    return parti


def _valore_in_linea(s):
    s = s.strip()
    if s.startswith("["):
        if not s.endswith("]"):
            raise ErroreYaml("lista in linea non chiusa: %r" % s)
        return [_valore_in_linea(p) for p in _dividi(s[1:-1])]
    if s.startswith("{"):
        if not s.endswith("}"):
            raise ErroreYaml("mappa in linea non chiusa: %r" % s)
        out = {}
        for p in _dividi(s[1:-1]):
            k, sep, v = p.partition(":")
            if not sep:
                raise ErroreYaml("coppia non valida: %r" % p)
            out[k.strip()] = _valore_in_linea(v)
        return out
    return _valore_scalare(s)


def _chiave(contenuto):
    """Restituisce (chiave, resto) se la riga e' 'chiave: resto', altrimenti None."""
    if contenuto.startswith(("[", "{", '"', "'")):
        return None
    m = re.match(r"^([^:\[\]{}\"']+?):(?:\s+(.*)|\s*)$", contenuto)
    if not m:
        return None
    return m.group(1).strip(), (m.group(2) or "").strip()


def carica(testo):
    righe = []
    for grezza in testo.split("\n"):
        if not grezza.strip() or grezza.lstrip().startswith("#"):
            continue
        righe.append((len(grezza) - len(grezza.lstrip(" ")), grezza.strip()))
    if not righe:
        return {}
    valore, i = _blocco(righe, 0, righe[0][0])
    if i != len(righe):
        raise ErroreYaml("rientro inatteso alla riga: %r" % righe[i][1])
    return valore


def _blocco(righe, i, rientro):
    if righe[i][1].startswith("- ") or righe[i][1] == "-":
        return _lista(righe, i, rientro)
    return _mappa(righe, i, rientro)


def _mappa(righe, i, rientro, prima=None):
    out = {}
    while i < len(righe) or prima is not None:
        if prima is not None:
            contenuto, prima = prima, None
            avanzare = False
        else:
            r, contenuto = righe[i]
            if r < rientro:
                break
            if r > rientro:
                raise ErroreYaml("rientro inatteso: %r" % contenuto)
            if contenuto.startswith("- "):
                break
            avanzare = True
        kv = _chiave(contenuto)
        if kv is None:
            raise ErroreYaml("attesa 'chiave: valore': %r" % contenuto)
        k, resto = kv
        if avanzare:
            i += 1
        if resto:
            out[k] = _valore_in_linea(resto)
        elif i < len(righe) and righe[i][0] > rientro:
            out[k], i = _blocco(righe, i, righe[i][0])
        elif i < len(righe) and righe[i][0] == rientro and righe[i][1].startswith("- "):
            out[k], i = _lista(righe, i, rientro)  # lista allo stesso rientro della chiave
        else:
            out[k] = None
    return out, i


def _lista(righe, i, rientro):
    out = []
    while i < len(righe):
        r, contenuto = righe[i]
        if r != rientro or not (contenuto.startswith("- ") or contenuto == "-"):
            if r > rientro:
                raise ErroreYaml("rientro inatteso: %r" % contenuto)
            break
        corpo = contenuto[2:].strip() if contenuto != "-" else ""
        i += 1
        if not corpo:
            valore, i = _blocco(righe, i, righe[i][0])
            out.append(valore)
        elif _chiave(corpo) is not None:
            valore, i = _mappa(righe, i, rientro + 2, prima=corpo)
            out.append(valore)
        else:
            out.append(_valore_in_linea(corpo))
    return out, i
