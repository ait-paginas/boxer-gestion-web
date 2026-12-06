#!/usr/bin/env python3
"""Arma webinars.html a partir de data/eventos.json.

Uso (desde la raiz del repo):

    python3 scripts/eventos.py           # reescribe las partes generadas de webinars.html
    python3 scripts/eventos.py --check   # sale con 1 si webinars.html no esta al dia

Las tarjetas se escriben en el HTML (no se arman con JS) para que Google las
lea igual que el resto de la web, junto con los datos estructurados `Event`.
Solo se incluyen los eventos que todavia no terminaron, en orden de fecha.
En el navegador, assets/boxer.js ademas oculta los que terminan despues de la
ultima vez que se corrio este script, y muestra el aviso de "no hay eventos"
si no queda ninguno.

Lo generado va entre marcas <!-- EVENTOS:<PARTE>:INICIO --> y
<!-- EVENTOS:<PARTE>:FIN --> en webinars.html. No editar a mano adentro de
las marcas: se pisa la proxima vez que se corra el script.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATOS = os.path.join(RAIZ, "data", "eventos.json")
PAGINA = os.path.join(RAIZ, "webinars.html")
URL = "https://boxergestion.com/webinars"
ART = dt.timezone(dt.timedelta(hours=-3))

# Tienen que coincidir con lo que espera el flujo de n8n `inscripcion-eventos`.
WEBHOOK = "https://diegooabanto.app.n8n.cloud/webhook/inscripcion-eventos"
TOKEN = "boxer-eventos-2026"
FORMULARIO = "webinars-inscripcion"
# Mismos value que los formularios de demo (home, modulos, planes, asesoria).
TIPOS_NEGOCIO = [("Casa de repuestos", "Repuestera"), ("Taller Mecánico", "Taller"),
                 ("Lubricentro", "Lubricentro"), ("Otro", "Otro")]

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
CAMPOS = ["id", "tipo", "titulo", "bajada", "inicio", "duracion_min", "modalidad",
          "para_quien", "temario"]

e = html.escape


def cargar() -> list[dict]:
    with open(DATOS, encoding="utf-8") as fh:
        eventos = json.load(fh)["eventos"]
    ids = set()
    for ev in eventos:
        falta = [c for c in CAMPOS if not ev.get(c)]
        if falta:
            sys.exit(f"data/eventos.json: al evento {ev.get('id', '?')} le falta {', '.join(falta)}")
        if ev["id"] in ids:
            sys.exit(f"data/eventos.json: el id {ev['id']} esta repetido")
        if not re.fullmatch(r"[A-Za-z0-9-]+", ev["id"]):
            sys.exit(f"data/eventos.json: el id {ev['id']} solo puede tener letras, numeros y guiones")
        ids.add(ev["id"])
        ev["_inicio"] = dt.datetime.fromisoformat(ev["inicio"])
        if ev["_inicio"].tzinfo is None:
            sys.exit(f"data/eventos.json: {ev['id']}: a 'inicio' le falta la zona horaria (-03:00)")
        ev["_fin"] = ev["_inicio"] + dt.timedelta(minutes=int(ev["duracion_min"]))
    return eventos


def vigentes(eventos: list[dict], ahora: dt.datetime) -> list[dict]:
    return sorted((ev for ev in eventos if ev["_fin"] > ahora), key=lambda ev: ev["_inicio"])


def hora(d: dt.datetime) -> str:
    return d.strftime("%H:%M")


def fecha_larga(ev: dict) -> str:
    d = ev["_inicio"].astimezone(ART)
    return f"{DIAS[d.weekday()].capitalize()} {d.day} de {MESES[d.month - 1]}"


def horario(ev: dict) -> str:
    return f"{hora(ev['_inicio'].astimezone(ART))} a {hora(ev['_fin'].astimezone(ART))} hs (hora de Argentina)"


def duracion(ev: dict) -> str:
    m = int(ev["duracion_min"])
    if m % 60 == 0:
        return "1 hora" if m == 60 else f"{m // 60} horas"
    return f"{m} minutos" if m < 60 else f"{m // 60} h {m % 60} min"


def tipo_txt(ev: dict) -> str:
    return {"webinar": "Webinar", "curso": "Curso"}.get(ev["tipo"].lower(), ev["tipo"].capitalize())


def datos_iso(ev: dict) -> str:
    return ev["_inicio"].isoformat()


# ---------- partes de la pagina ----------

def agenda(evs: list[dict]) -> str:
    if not evs:
        return ""
    filas = []
    for ev in evs:
        d = ev["_inicio"].astimezone(ART)
        filas.append(f'''    <a href="#{e(ev["id"])}" data-evento-fin="{ev["_fin"].isoformat()}" class="bxh6" style="display:flex;align-items:center;gap:16px;background:#fff;border:1px solid #ECECF1;border-radius:16px;padding:14px 18px;color:#18163D;transition:background .18s,border-color .18s">
      <span style="flex:none;width:58px;text-align:center;border-radius:12px;background:#FEF5E8;padding:8px 0"><span style="display:block;font-size:11px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#B96B10">{e(MESES[d.month - 1][:3])}</span><span style="display:block;font-size:24px;font-weight:800;line-height:1">{d.day}</span></span>
      <span style="flex:1;min-width:0"><span style="display:block;font-size:12px;font-weight:700;color:#6B6A89">{e(tipo_txt(ev))} · {e(DIAS[d.weekday()].capitalize())} {hora(d)} hs</span><span style="display:block;font-size:16px;font-weight:700;line-height:1.3;margin-top:2px">{e(ev["titulo"])}</span></span>
      <i class="material-icons" style="flex:none;color:#E2881C">arrow_downward</i>
    </a>''')
    return ('  <div data-agenda="" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;margin-top:40px">\n'
            + "\n".join(filas) + "\n  </div>")


def dato(icono: str, etiqueta: str, valor: str) -> str:
    return (f'<div style="display:flex;gap:12px;align-items:flex-start"><i class="material-icons" style="font-size:20px;color:#3368B2;margin-top:2px">{icono}</i>'
            f'<div><div style="font-size:11px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#6B6A89">{etiqueta}</div>'
            f'<div style="font-size:15px;font-weight:600;color:#18163D;margin-top:2px">{valor}</div></div></div>')


def campo(etiqueta: str, control: str) -> str:
    return f'<label style="display:flex;flex-direction:column;gap:6px;font-size:12px;font-weight:700;color:#4A4770">{etiqueta}{control}</label>'


ESTILO_INPUT = "border:1px solid #DCDBE3;border-radius:8px;padding:12px 14px;font:inherit;font-size:15px;font-weight:500;color:#18163D;background:#F9F9F9"


def formulario(ev: dict) -> str:
    opciones = '<option value="">Elegí una opción</option>' + "".join(
        f'<option value="{e(v)}">{e(t)}</option>' for v, t in TIPOS_NEGOCIO)
    ocultos = "\n".join(f'<input type="hidden" name="{n}" value="">' for n in (
        "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
        "gclid", "gbraid", "wbraid", "fbclid", "token", "formulario", "pagina",
        "referrer", "aterrizaje"))
    return f'''    <form data-formcard="" data-bxevento="" data-webhook="{WEBHOOK}" data-token="{TOKEN}" data-formulario="{FORMULARIO}" style="background:#fff;border-radius:20px;padding:32px;width:100%;max-width:440px;justify-self:end;align-self:start;box-shadow:0 0.46875rem 2.1875rem rgba(90,97,105,.10),0 0.9375rem 1.40625rem rgba(90,97,105,.10)">
      <div data-si="enviado" style="display:contents">
        <div style="text-align:center;padding:24px 8px;animation:bxFadeUp .4s ease-out both">
          <div style="width:64px;height:64px;border-radius:50%;background:#E1F7EC;display:grid;place-items:center;margin:0 auto"><i class="material-icons" style="font-size:34px;color:#17C671">check</i></div>
          <div style="font-size:22px;font-weight:800;color:#18163D;margin-top:18px;letter-spacing:-.01em">¡Listo, ya estás anotado!</div>
          <p style="font-size:15px;color:#4A4770;line-height:1.55;margin:10px 0 0">Te esperamos el {e(fecha_larga(ev).lower())} a las {hora(ev["_inicio"].astimezone(ART))} hs. Antes del {e(tipo_txt(ev).lower())} te mandamos el link para conectarte.</p>
          <button type="button" data-accion="reset" style="margin-top:20px;border:0;background:transparent;font:inherit;font-size:14px;font-weight:700;color:#3368B2;cursor:pointer">Anotar a otra persona</button>
        </div>
      </div>
      <div data-si="noEnviado" style="display:contents">
        <div style="display:flex;flex-direction:column;gap:14px">
          <div data-formtitle="" style="font-size:18px;font-weight:800;color:#18163D;letter-spacing:-.01em">Reservá tu lugar gratis</div>
          {campo("Nombre y apellido", f'<input name="nombre" autocomplete="name" placeholder="Tu nombre y apellido" style="{ESTILO_INPUT}" required>')}
          {campo("WhatsApp", f'<input name="tel" type="tel" autocomplete="tel" placeholder="+54 9 11 1234 5678" style="{ESTILO_INPUT};font-variant-numeric:tabular-nums" required>')}
          {campo("Email", f'<input name="email" type="email" autocomplete="email" placeholder="tu@email.com" style="{ESTILO_INPUT}" required>')}
          {campo("Nombre del negocio", f'<input name="negocio" autocomplete="organization" placeholder="Repuestos San Martín" style="{ESTILO_INPUT}" required>')}
          {campo("Tipo de negocio", f'<select name="tipo" style="{ESTILO_INPUT}" required>{opciones}</select>')}
          {campo("Ciudad", f'<input name="ciudad" autocomplete="address-level2" placeholder="Córdoba" style="{ESTILO_INPUT}" required>')}
          <div data-si="hayError" style="display:contents">
            <div style="font-size:13px;font-weight:600;color:#C4183C"><span data-error></span></div>
          </div>
          <button type="submit" style="margin-top:4px;border:0;cursor:pointer;background:#E2881C;color:#18163D;font:inherit;font-size:15px;font-weight:700;padding:15px;border-radius:999px;transition:background .18s" class="bxh3">Quiero anotarme</button>
          <div style="font-size:12px;color:#6B6A89;line-height:1.5">Es gratis. Usamos tus datos solo para mandarte el acceso y novedades de este {e(tipo_txt(ev).lower())}.</div>
        </div>
      </div>
<input type="hidden" name="evento_id" value="{e(ev["id"])}">
<input type="hidden" name="evento_titulo" value="{e(ev["titulo"])}">
<input type="hidden" name="evento_fecha" value="{datos_iso(ev)}">
<input type="hidden" name="evento_tipo" value="{e(ev["tipo"].lower())}">
{ocultos}
    </form>'''


def tarjeta(ev: dict, i: int) -> str:
    d = ev["_inicio"].astimezone(ART)
    chips = [f'<span style="display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#3368B2;background:#E6EEF8;padding:6px 12px;border-radius:999px"><i class="material-icons" style="font-size:16px">{"school" if ev["tipo"].lower() == "curso" else "videocam"}</i>{e(tipo_txt(ev))} en vivo</span>']
    if ev.get("gratis", True):
        chips.append('<span style="display:inline-flex;align-items:center;font-size:12px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:#0B3D22;background:#BDF0D5;padding:6px 12px;border-radius:999px">Gratis</span>')
    if ev.get("borrador"):
        chips.append('<span style="display:inline-flex;align-items:center;font-size:12px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:#fff;background:#C4183C;padding:6px 12px;border-radius:999px">Borrador: textos a confirmar</span>')

    datos = [dato("event", "Fecha", e(fecha_larga(ev))),
             dato("schedule", "Horario", e(horario(ev))),
             dato("timer", "Duración", e(duracion(ev))),
             dato("laptop" if "meet" in ev["modalidad"].lower() or "zoom" in ev["modalidad"].lower() or "online" in ev["modalidad"].lower() else "place", "Modalidad", e(ev["modalidad"])),
             dato("payments", "Costo", "Gratis" if ev.get("gratis", True) else e(str(ev.get("precio", ""))))]
    if ev.get("cupo"):
        datos.append(dato("group", "Cupo", f"{int(ev['cupo'])} lugares"))

    temario = "\n".join(
        f'          <li style="display:flex;gap:10px"><i class="material-icons" style="font-size:20px;color:#E2881C;flex:none">check_circle</i><span>{e(t)}</span></li>'
        for t in ev["temario"])

    if ev.get("oradores"):
        oradores = "\n".join(
            f'''          <div style="display:flex;align-items:center;gap:12px"><span style="flex:none;width:44px;height:44px;border-radius:50%;background:#18163D;color:#fff;display:grid;place-items:center;font-weight:800;font-size:15px">{e("".join(p[0] for p in o["nombre"].split()[:2]).upper())}</span><span><span style="display:block;font-size:15px;font-weight:700;color:#18163D">{e(o["nombre"])}</span><span style="display:block;font-size:13px;color:#6B6A89">{e(o.get("rol", ""))}</span></span></div>'''
            for o in ev["oradores"])
    else:
        oradores = '          <div style="font-size:15px;color:#4A4770">Equipo de Boxer Gestión (a confirmar).</div>'

    imagen = ""
    if ev.get("imagen"):
        imagen = f'      <img src="{e(ev["imagen"])}" alt="{e(ev["titulo"])}" loading="lazy" decoding="async" style="display:block;width:100%;border-radius:16px;margin-bottom:28px">\n'

    retardo = "" if i == 0 else ""
    return f'''<article id="{e(ev["id"])}" data-evento-fin="{ev["_fin"].isoformat()}" style="scroll-margin-top:96px;margin-top:{48 if i else 0}px">
  <div data-reveal="" data-cardpad="" style="background:#fff;border:1px solid #DCDBE3;border-radius:28px;padding:48px;display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:48px;opacity:0;transform:translateY(28px);transition:opacity .8s cubic-bezier(.2,.7,.2,1){retardo},transform .8s cubic-bezier(.2,.7,.2,1){retardo}">
    <div>
{imagen}      <div style="display:flex;flex-wrap:wrap;gap:8px">{"".join(chips)}</div>
      <h3 style="font-size:clamp(26px,2.8vw,36px);font-weight:800;line-height:1.1;letter-spacing:-.02em;margin:18px 0 0;color:#18163D;text-wrap:pretty">{e(ev["titulo"])}</h3>
      <p style="font-size:17px;line-height:1.55;color:#4A4770;margin:14px 0 0;text-wrap:pretty">{e(ev["bajada"])}</p>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:18px;margin-top:28px;padding:24px;background:#F9F9F9;border-radius:16px">
        {"".join(datos)}
      </div>
      <h4 style="font-size:13px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#B96B10;margin:32px 0 0">Qué vas a ver</h4>
      <ul style="list-style:none;padding:0;margin:14px 0 0;display:flex;flex-direction:column;gap:10px;font-size:15px;line-height:1.5;color:#2E2C5C">
{temario}
      </ul>
      <h4 style="font-size:13px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#B96B10;margin:28px 0 0">Para quién es</h4>
      <p style="font-size:15px;line-height:1.55;color:#2E2C5C;margin:10px 0 0">{e(ev["para_quien"])}</p>
      <h4 style="font-size:13px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#B96B10;margin:28px 0 0">Quiénes lo dictan</h4>
      <div style="display:flex;flex-wrap:wrap;gap:16px 28px;margin-top:14px">
{oradores}
      </div>
    </div>
{formulario(ev)}
  </div>
</article>'''


def tarjetas(evs: list[dict]) -> str:
    return "\n".join(tarjeta(ev, i) for i, ev in enumerate(evs))


def vacio(evs: list[dict]) -> str:
    oculto = " hidden" if evs else ""
    return f'''<div data-eventos-vacio=""{oculto} style="background:#fff;border:1px solid #DCDBE3;border-radius:28px;padding:48px;text-align:center">
  <i class="material-icons" style="font-size:40px;color:#E2881C">event_available</i>
  <div style="font-size:24px;font-weight:800;color:#18163D;margin-top:12px;letter-spacing:-.01em">Por ahora no hay fechas nuevas.</div>
  <p style="font-size:16px;line-height:1.55;color:#4A4770;max-width:520px;margin:10px auto 0">Estamos armando los próximos webinars y cursos. Sumate al grupo de la comunidad y te avisamos apenas abramos la inscripción.</p>
  <a href="https://chat.whatsapp.com/JvZ0bDoFU16L9edRbBVFwM" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;gap:10px;margin-top:24px;background:#17C671;color:#0B3D22;font-weight:700;font-size:15px;padding:14px 22px;border-radius:999px" class="bxh8"><i class="material-icons" style="font-size:20px">chat</i>Unirme al grupo de la comunidad</a>
</div>'''


def jsonld(evs: list[dict]) -> str:
    grafo: list[dict] = [
        {
            "@type": "WebPage",
            "@id": f"{URL}#webpage",
            "url": URL,
            "name": "Webinars y cursos gratuitos de Boxer Gestión",
            "description": "Webinars y cursos gratuitos y en vivo para casas de repuestos, talleres y lubricentros.",
            "inLanguage": "es-AR",
            "isPartOf": {"@id": "https://boxergestion.com/#website"},
            "about": {"@id": "https://boxergestion.com/#software"},
        },
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Inicio", "item": "https://boxergestion.com/"},
                {"@type": "ListItem", "position": 2, "name": "Webinars y cursos", "item": URL},
            ],
        },
    ]
    for ev in evs:
        online = any(p in ev["modalidad"].lower() for p in ("meet", "zoom", "online", "virtual"))
        item = {
            "@type": "Event",
            "@id": f"{URL}#{ev['id']}",
            "name": ev["titulo"],
            "description": ev["bajada"],
            "startDate": ev["_inicio"].isoformat(),
            "endDate": ev["_fin"].isoformat(),
            "eventStatus": "https://schema.org/EventScheduled",
            "eventAttendanceMode": "https://schema.org/" + ("OnlineEventAttendanceMode" if online else "OfflineEventAttendanceMode"),
            "location": ({"@type": "VirtualLocation", "url": f"{URL}#{ev['id']}"} if online
                         else {"@type": "Place", "name": ev.get("lugar") or ev["modalidad"],
                               "address": ev.get("direccion") or ev["modalidad"]}),
            "image": ["https://boxergestion.com/" + ev["imagen"] if ev.get("imagen") else "https://boxergestion.com/og-image.png"],
            "inLanguage": "es-AR",
            "isAccessibleForFree": bool(ev.get("gratis", True)),
            "organizer": {"@type": "Organization", "name": "Boxer Gestión", "url": "https://boxergestion.com/"},
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "ARS",
                       "availability": "https://schema.org/InStock", "url": f"{URL}#{ev['id']}",
                       "validFrom": "2026-01-01T00:00:00-03:00"},
            "audience": {"@type": "BusinessAudience", "audienceType": ev["para_quien"]},
        }
        if ev.get("oradores"):
            item["performer"] = [{"@type": "Person", "name": o["nombre"]} for o in ev["oradores"]]
        if ev.get("cupo"):
            item["maximumAttendeeCapacity"] = int(ev["cupo"])
        grafo.append(item)
    cuerpo = json.dumps({"@context": "https://schema.org", "@graph": grafo}, ensure_ascii=False, indent=2)
    return f'<script type="application/ld+json">\n{cuerpo}\n</script>'


PARTES = {"AGENDA": agenda, "TARJETAS": tarjetas, "VACIO": vacio, "JSONLD": jsonld}


def armar(txt: str, evs: list[dict]) -> str:
    for parte, fn in PARTES.items():
        patron = re.compile(rf"(<!-- EVENTOS:{parte}:INICIO[^>]*-->\n).*?(\n?<!-- EVENTOS:{parte}:FIN -->)", re.S)
        if not patron.search(txt):
            sys.exit(f"webinars.html: no encuentro las marcas EVENTOS:{parte}")
        contenido = fn(evs)
        txt = patron.sub(lambda m: m.group(1) + contenido + ("\n" if contenido else "") + m.group(2).lstrip("\n"), txt)
    return txt


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="no escribe; sale con 1 si webinars.html no esta al dia")
    ap.add_argument("--ahora", help="fecha/hora a usar como 'ahora' (ISO, para probar)")
    args = ap.parse_args()

    ahora = dt.datetime.fromisoformat(args.ahora) if args.ahora else dt.datetime.now(dt.timezone.utc)
    eventos = cargar()
    evs = vigentes(eventos, ahora)
    with open(PAGINA, encoding="utf-8") as fh:
        actual = fh.read()
    nuevo = armar(actual, evs)

    if args.check:
        if nuevo != actual:
            print("webinars.html no esta al dia con data/eventos.json: correr python3 scripts/eventos.py")
            sys.exit(1)
        print("webinars.html al dia")
        return
    if nuevo != actual:
        with open(PAGINA, "w", encoding="utf-8") as fh:
            fh.write(nuevo)
    print(f"webinars.html: {len(evs)} evento(s) vigente(s) de {len(eventos)}")
    for ev in evs:
        print(f"  {ev['id']}  {ev['_inicio'].astimezone(ART):%d/%m %H:%M}  {ev['titulo']}"
              + ("  [BORRADOR]" if ev.get("borrador") else ""))


if __name__ == "__main__":
    main()
