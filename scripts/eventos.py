#!/usr/bin/env python3
"""Arma la seccion Webinars y cursos a partir de data/eventos.json.

Uso (desde la raiz del repo):

    python3 scripts/eventos.py           # reescribe todo lo generado
    python3 scripts/eventos.py --check   # sale con 1 si algo no esta al dia

Que genera:

- webinars.html (el listado): las partes entre marcas
  <!-- EVENTOS:<PARTE>:INICIO --> y <!-- EVENTOS:<PARTE>:FIN -->:
  proximas fechas, formulario general (con un select para elegir el evento),
  eventos ya realizados, aviso de "no hay fechas" y datos estructurados.
  Lo que esta fuera de las marcas se edita a mano.
- Una pagina propia por cada evento que tenga "pagina" (<pagina>.html en la
  raiz, la URL que se pauta), con el detalle, su formulario y los datos
  estructurados Event. Se genera ENTERA: no editarla a mano. Toma el head,
  los estilos, el menu y el pie de webinars.html, asi todo queda igual.
- El bloque EVENTOS:SITEMAP de sitemap.xml, con las paginas de los eventos que
  todavia no pasaron.

Un evento que ya termino pasa solo a "Ya realizados" y su pagina muestra que
ya se hizo (sin formulario). En el navegador, assets/boxer.js hace lo mismo
con los que terminan despues de la ultima vez que se corrio este script.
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
HUB = "webinars.html"
SITEMAP = "sitemap.xml"
SITIO = "https://boxergestion.com"
ART = dt.timezone(dt.timedelta(hours=-3))
MARCA_GENERADO = "<!-- GENERADO por scripts/eventos.py desde data/eventos.json: no editar a mano -->"
INSTAGRAM = "https://www.instagram.com/boxergestion/"
# WhatsApp comercial (el de la landing de Ads): si el JS no carga, "Solicitar grabacion" abre el chat.
WHATSAPP = "5491180590819"

# Tienen que coincidir con lo que espera el flujo de n8n `inscripcion-eventos`.
WEBHOOK = "https://diegooabanto.app.n8n.cloud/webhook/inscripcion-eventos"
TOKEN = "boxer-eventos-2026"
FORM_GENERAL = "eventos-general"
# Pedidos de grabacion de los eventos ya realizados: flujo de n8n aparte (pedido-grabacion).
WEBHOOK_GRABACION = "https://diegooabanto.app.n8n.cloud/webhook/pedido-grabacion"
TOKEN_GRABACION = "boxer-grabaciones-2026"
# Mismos value que los formularios de demo (home, modulos, planes, asesoria).
TIPOS_NEGOCIO = [("Casa de repuestos", "Repuestera"), ("Taller Mecánico", "Taller"),
                 ("Lubricentro", "Lubricentro"), ("Otro", "Otro")]
# Paginas hechas a mano: un evento no puede usar estos nombres.
RESERVADAS = {"index", "modulos", "planes", "comunidad", "asesoria", "webinars",
              "sistema-gestion-casas-de-repuestos", "cerac-locro-2026"}

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
# El orden es el de los grupos del select del formulario general.
TIPOS = {"workshop": ("Workshop", "Workshops", "groups"), "webinar": ("Webinar", "Webinars", "videocam"),
         "curso": ("Curso", "Cursos", "school"), "charla": ("Charla", "Charlas", "record_voice_over")}
SIEMPRE = ["id", "tipo", "titulo", "bajada", "duracion_min"]
CON_PAGINA = ["modalidad", "para_quien", "temario"]

e = html.escape


# ---------- datos ----------

def cargar() -> list[dict]:
    with open(DATOS, encoding="utf-8") as fh:
        eventos = json.load(fh)["eventos"]
    ids, paginas = set(), set()
    for ev in eventos:
        falta = [c for c in SIEMPRE + (CON_PAGINA if ev.get("pagina") else []) if not ev.get(c)]
        if falta:
            sys.exit(f"data/eventos.json: al evento {ev.get('id', '?')} le falta {', '.join(falta)}")
        if not re.fullmatch(r"[A-Za-z0-9-]+", ev["id"]) or ev["id"] in ids:
            sys.exit(f"data/eventos.json: el id {ev['id']} esta repetido o tiene caracteres raros")
        ids.add(ev["id"])
        if ev["tipo"].lower() not in TIPOS:
            sys.exit(f"data/eventos.json: {ev['id']}: tipo tiene que ser {', '.join(TIPOS)}")
        ev["tipo"] = ev["tipo"].lower()
        if ev.get("pagina"):
            if not re.fullmatch(r"[a-z0-9-]+", ev["pagina"]) or ev["pagina"] in RESERVADAS or ev["pagina"] in paginas:
                sys.exit(f"data/eventos.json: {ev['id']}: pagina '{ev['pagina']}' no sirve "
                         "(minusculas, numeros y guiones; ni repetida ni una pagina que ya existe)")
            paginas.add(ev["pagina"])
        # Un evento puede tener varias fechas ("sesiones", cada una con su id e
        # inicio): una sola pagina y un select para elegir la fecha. Si no,
        # es una sesion con el id e inicio del evento.
        crudas = ev.get("sesiones") or [{"id": ev["id"], "inicio": ev.get("inicio"), "completo": ev.get("completo")}]
        ev["_sesiones"] = []
        for se in crudas:
            if not se.get("inicio") or not se.get("id"):
                sys.exit(f"data/eventos.json: {ev['id']}: a una fecha le falta 'id' o 'inicio'")
            if se["id"] != ev["id"]:
                if not re.fullmatch(r"[A-Za-z0-9-]+", se["id"]) or se["id"] in ids:
                    sys.exit(f"data/eventos.json: el id {se['id']} esta repetido o tiene caracteres raros")
                ids.add(se["id"])
            ini = dt.datetime.fromisoformat(se["inicio"])
            if ini.tzinfo is None:
                sys.exit(f"data/eventos.json: {se['id']}: a 'inicio' le falta la zona horaria (-03:00)")
            ev["_sesiones"].append({"id": se["id"], "_inicio": ini, "completo": bool(se.get("completo")),
                                    "_fin": ini + dt.timedelta(minutes=int(ev["duracion_min"]))})
        ev["_sesiones"].sort(key=lambda x: x["_inicio"])
        ev["_inicio"], ev["_fin"] = ev["_sesiones"][0]["_inicio"], ev["_sesiones"][-1]["_fin"]
    return eventos


def separar(eventos, ahora):
    for ev in eventos:
        vig = [x for x in ev["_sesiones"] if x["_fin"] > ahora]
        ev["_ref"] = vig or ev["_sesiones"]          # las fechas que se muestran
        ev["_abiertas"] = [x for x in vig if not x["completo"]]
        ev["_inicio"] = ev["_ref"][0]["_inicio"]
        if vig and not ev["_abiertas"]:
            ev["completo"] = True
    prox = sorted((ev for ev in eventos if ev["_fin"] > ahora), key=lambda ev: ev["_inicio"])
    pasados = sorted((ev for ev in eventos if ev["_fin"] <= ahora), key=lambda ev: ev["_inicio"], reverse=True)
    return prox, pasados


# ---------- textos ----------

def local(d): return d.astimezone(ART)
def hora(d): return local(d).strftime("%H:%M")
def tipo_txt(ev): return TIPOS[ev["tipo"]][0]
def icono_tipo(ev): return TIPOS[ev["tipo"]][2]
def url_pagina(ev): return f"{SITIO}/{ev['pagina']}"


def fecha_larga(ev):
    """'Martes 22 de diciembre' o, con varias fechas, 'Martes 22 y 29 de diciembre'."""
    if ev.get("fecha_texto"):
        return ev["fecha_texto"]
    ds = [local(x["_inicio"]) for x in ev.get("_ref") or ev["_sesiones"]]
    def una(d): return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"
    if len({(d.month, d.weekday()) for d in ds}) == 1:
        dias = [str(d.day) for d in ds]
        nums = dias[0] if len(dias) == 1 else ", ".join(dias[:-1]) + " y " + dias[-1]
        texto = f"{DIAS[ds[0].weekday()]}{'s' if len(ds) > 1 and not DIAS[ds[0].weekday()].endswith('s') else ''} {nums} de {MESES[ds[0].month - 1]}"
    else:
        textos = [una(d) for d in ds]
        texto = textos[0] if len(textos) == 1 else ", ".join(textos[:-1]) + " y " + textos[-1]
    return texto[0].upper() + texto[1:]


def fecha_corta_sesion(x):
    d = local(x["_inicio"])
    return f"{DIAS[d.weekday()][:3].capitalize()} {d.day:02d}/{d.month:02d}"


def fecha_corta(ev):
    ref = ev.get("_ref") or ev["_sesiones"]
    if len(ref) == 1:
        return fecha_corta_sesion(ref[0])
    partes = [fecha_corta_sesion(ref[0])] + [f"{local(x['_inicio']).day:02d}/{local(x['_inicio']).month:02d}" for x in ref[1:]]
    return ", ".join(partes[:-1]) + " y " + partes[-1]


def horario(ev):
    x = (ev.get("_ref") or ev["_sesiones"])[0]
    return f"{hora(x['_inicio'])} a {hora(x['_fin'])} hs (hora de Argentina)"


def duracion(ev):
    m = int(ev["duracion_min"])
    if m == 60: return "1 hora"
    if m == 90: return "1 hora y media"
    if m % 60 == 0: return f"{m // 60} horas"
    return f"{m} minutos" if m < 60 else f"{m // 60} h {m % 60} min"


def online(ev):
    return any(p in ev.get("modalidad", "").lower() for p in ("meet", "zoom", "online", "virtual"))


def iniciales(nombre):
    return "".join(p[0] for p in nombre.split()[:2]).upper()


# ---------- piezas ----------

ESTILO_INPUT = "border:1px solid #DCDBE3;border-radius:8px;padding:12px 14px;font:inherit;font-size:15px;font-weight:500;color:#18163D;background:#F9F9F9"
REVEAL = "opacity:0;transform:translateY(28px);transition:opacity .8s cubic-bezier(.2,.7,.2,1),transform .8s cubic-bezier(.2,.7,.2,1)"
KICKER = "font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#3368B2"
H2 = "font-size:clamp(28px,3.2vw,42px);font-weight:800;line-height:1.08;letter-spacing:-.025em;margin:14px 0 0;color:#18163D;text-wrap:balance"


def chip(texto, color, fondo, icono=None):
    ic = f'<i class="material-icons" style="font-size:16px">{icono}</i>' if icono else ""
    return (f'<span style="display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:800;letter-spacing:.06em;'
            f'text-transform:uppercase;color:{color};background:{fondo};padding:6px 12px;border-radius:999px">{ic}{e(texto)}</span>')


def chips(ev, en_vivo=True, solo_estado=False):
    """solo_estado: sin tipo ni 'Gratis' (en las tarjetas ya lo dice la portada)."""
    out = []
    if not solo_estado:
        out.append(chip(f"{tipo_txt(ev)} en vivo" if en_vivo else tipo_txt(ev), "#3368B2", "#E6EEF8", icono_tipo(ev)))
        if ev.get("gratis", True):
            out.append(chip("Gratis", "#0B3D22", "#BDF0D5"))
    if ev.get("completo") and en_vivo:
        out.append(chip("Cupo completo", "#B96B10", "#FCE8CE"))
    if ev.get("borrador"):
        out.append(chip("Borrador: Textos a confirmar", "#fff", "#C4183C"))
    return "".join(out)


PORTADAS = {  # fondo, color de acento
    "workshop": ("linear-gradient(135deg,#E2881C 0%,#B96B10 100%)", "#FFE3BF"),
    "webinar": ("linear-gradient(135deg,#18163D 0%,#3368B2 100%)", "#F3B975"),
    "curso": ("linear-gradient(135deg,#0E6B45 0%,#17C671 100%)", "#E1F7EC"),
    "charla": ("linear-gradient(135deg,#2E2C5C 0%,#6B4FB3 100%)", "#F3B975"),
}


def portada(ev, pasado=False):
    """Portada de la tarjeta: la imagen del evento si tiene, si no una armada
    con el tipo, la fecha y el tema."""
    gris = "filter:grayscale(.35);" if pasado else ""
    if ev.get("imagen"):
        return (f'<div style="aspect-ratio:16/9;background:#E4E3F0;{gris}"><img src="{e(ev["imagen"])}" alt="{e(ev["titulo"])}" '
                f'loading="lazy" decoding="async" style="display:block;width:100%;height:100%;object-fit:cover"></div>')
    fondo, acento = PORTADAS[ev["tipo"]]
    fecha = fecha_larga(ev)
    return f'''<div aria-hidden="true" style="position:relative;aspect-ratio:16/9;overflow:hidden;background:{fondo};color:#fff;{gris}">
        <span style="position:absolute;right:-40px;top:-40px;width:180px;height:180px;border-radius:50%;background:rgba(255,255,255,.10)"></span>
        <span style="position:absolute;right:40px;bottom:-60px;width:140px;height:140px;border-radius:50%;background:rgba(255,255,255,.08)"></span>
        <i class="material-icons" style="position:absolute;right:22px;top:20px;font-size:52px;color:rgba(255,255,255,.9)">{icono_tipo(ev)}</i>
        <div style="position:absolute;left:24px;right:24px;bottom:20px">
          <div style="font-size:11px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;color:{acento}">{e(tipo_txt(ev))}{"" if pasado else " en vivo"} · Gratis</div>
          <div style="font-size:26px;font-weight:800;line-height:1.08;letter-spacing:-.02em;margin-top:6px;text-wrap:balance">{e(ev.get("portada_texto") or ev["titulo"])}</div>
          <div style="font-size:13px;font-weight:700;margin-top:8px;opacity:.9">{e(fecha)}{"" if ev.get("fecha_texto") else " · " + hora(ev["_inicio"]) + " hs"}</div>
        </div>
        <span style="position:absolute;left:24px;top:18px;font-size:12px;font-weight:800;letter-spacing:.02em;opacity:.85">Boxer Gestión</span>
      </div>'''


def campo(etiqueta, control):
    return f'<label style="display:flex;flex-direction:column;gap:6px;font-size:12px;font-weight:700;color:#4A4770"><span>{etiqueta}</span>{control}</label>'


def ocultos():
    return "\n".join(f'<input type="hidden" name="{n}" value="">' for n in (
        "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
        "gclid", "gbraid", "wbraid", "fbclid", "token", "formulario", "pagina",
        "referrer", "aterrizaje"))


def formulario(formulario_id, titulo, exito_txt, evento=None, opciones="", etiqueta_select="¿A cuál te querés anotar?"):
    """Formulario de inscripcion. Con `evento` va fijo a ese evento; si no, lleva
    un select (opciones) y boxer.js completa evento_titulo/fecha/tipo al enviar."""
    tipos = '<option value="">Elegí una opción</option>' + "".join(
        f'<option value="{e(v)}">{e(t)}</option>' for v, t in TIPOS_NEGOCIO)
    if evento:
        fijos = (f'<input type="hidden" name="evento_id" value="{e(evento["_abiertas"][0]["id"] if evento.get("_abiertas") else evento["id"])}">\n'
                 f'<input type="hidden" name="evento_titulo" value="{e(evento["titulo"])}">\n'
                 f'<input type="hidden" name="evento_fecha" value="{(evento["_abiertas"][0] if evento.get("_abiertas") else evento)["_inicio"].isoformat()}">\n'
                 f'<input type="hidden" name="evento_tipo" value="{e(evento["tipo"])}">')
        selector = ""
        nota = f"Es gratis. Usamos tus datos solo para mandarte el acceso y novedades de este {tipo_txt(evento).lower()}."
    else:
        fijos = ('<input type="hidden" name="evento_titulo" value="">\n'
                 '<input type="hidden" name="evento_fecha" value="">\n'
                 '<input type="hidden" name="evento_tipo" value="">')
        selector = campo(f"{etiqueta_select} <span style=\"color:#C4183C\">*</span>",
                         f'<select name="evento_id" style="{ESTILO_INPUT}" required><option value="">Elegí la fecha</option>{opciones}</select>')
        nota = "Es gratis. Usamos tus datos solo para mandarte el acceso y novedades de lo que elegiste."
    return f'''<form id="inscripcion" data-formcard="" data-bxevento="" data-webhook="{WEBHOOK}" data-token="{TOKEN}" data-formulario="{e(formulario_id)}" style="scroll-margin-top:96px;background:#fff;border-radius:20px;padding:32px;width:100%;max-width:440px;justify-self:end;align-self:start;box-shadow:0 0.46875rem 2.1875rem rgba(90,97,105,.10),0 0.9375rem 1.40625rem rgba(90,97,105,.10)">
      <div data-si="enviado" style="display:contents">
        <div style="text-align:center;padding:24px 8px;animation:bxFadeUp .4s ease-out both">
          <div style="width:64px;height:64px;border-radius:50%;background:#E1F7EC;display:grid;place-items:center;margin:0 auto"><i class="material-icons" style="font-size:34px;color:#17C671">check</i></div>
          <div style="font-size:22px;font-weight:800;color:#18163D;margin-top:18px;letter-spacing:-.01em">¡Listo, ya estás anotado!</div>
          <p style="font-size:15px;color:#4A4770;line-height:1.55;margin:10px 0 0">{exito_txt}</p>
          <button type="button" data-accion="reset" style="margin-top:20px;border:0;background:transparent;font:inherit;font-size:14px;font-weight:700;color:#3368B2;cursor:pointer">Anotar a otra persona</button>
        </div>
      </div>
      <div data-si="noEnviado" style="display:contents">
        <div style="display:flex;flex-direction:column;gap:14px">
          <div data-formtitle="" style="font-size:18px;font-weight:800;color:#18163D;letter-spacing:-.01em">{titulo}</div>
          <div style="font-size:12px;color:#6B6A89;margin-top:-6px">Los campos con <span style="color:#C4183C">*</span> son obligatorios.</div>
          {selector}
          {campo("Nombre y apellido <span style=\"color:#C4183C\">*</span>", f'<input name="nombre" autocomplete="name" placeholder="Tu nombre y apellido" style="{ESTILO_INPUT}" required>')}
          {campo("WhatsApp <span style=\"color:#C4183C\">*</span>", f'<input name="tel" type="tel" autocomplete="tel" placeholder="+54 9 11 1234 5678" style="{ESTILO_INPUT};font-variant-numeric:tabular-nums" required>')}
          {campo("Email <span style=\"color:#C4183C\">*</span>", f'<input name="email" type="email" autocomplete="email" placeholder="tu@email.com" style="{ESTILO_INPUT}" required>')}
          {campo("Nombre del negocio <span style=\"color:#C4183C\">*</span>", f'<input name="negocio" autocomplete="organization" placeholder="Repuestos San Martín" style="{ESTILO_INPUT}" required>')}
          {campo("Tipo de negocio <span style=\"color:#C4183C\">*</span>", f'<select name="tipo" style="{ESTILO_INPUT}" required>{tipos}</select>')}
          <div data-si="hayError" style="display:contents">
            <div style="font-size:13px;font-weight:600;color:#C4183C"><span data-error></span></div>
          </div>
          <button type="submit" style="margin-top:4px;border:0;cursor:pointer;background:#E2881C;color:#18163D;font:inherit;font-size:15px;font-weight:700;padding:15px;border-radius:999px;transition:background .18s" class="bxh3">Quiero anotarme</button>
          <div style="font-size:12px;color:#6B6A89;line-height:1.5">{e(nota)}</div>
        </div>
      </div>
{fijos}
{ocultos()}
    </form>'''


def formulario_grabacion(formulario_id, evento=None):
    """Pedido de grabacion. Con `evento` va fijo a ese evento (pagina del evento
    ya realizado); si no, es el del dialogo del listado y boxer.js completa el
    evento al abrirlo desde la tarjeta."""
    tipos = '<option value="">Elegí una opción</option>' + "".join(
        f'<option value="{e(v)}">{e(t)}</option>' for v, t in TIPOS_NEGOCIO)
    ast = '<span style="color:#C4183C">*</span>'
    if evento:
        fijos = (f'<input type="hidden" name="evento_id" value="{e(evento["id"])}">\n'
                 f'<input type="hidden" name="evento_titulo" value="{e(evento["titulo"])}">\n'
                 f'<input type="hidden" name="evento_fecha" value="{evento["_sesiones"][0]["_inicio"].isoformat()}">\n'
                 f'<input type="hidden" name="evento_tipo" value="{e(evento["tipo"])}">')
        que = f'{tipo_txt(evento)} «{evento["titulo"]}»'
    else:
        fijos = "\n".join(f'<input type="hidden" name="{n}" value="">' for n in ("evento_id", "evento_titulo", "evento_fecha", "evento_tipo"))
        que = ""
    return f'''<form id="grabacion" data-formcard="" data-bxevento="" data-medicion="grabacion" data-webhook="{WEBHOOK_GRABACION}" data-token="{TOKEN_GRABACION}" data-formulario="{e(formulario_id)}" style="background:#fff;border-radius:20px;padding:32px;width:100%;max-width:440px;justify-self:end;align-self:start;text-align:left;box-shadow:0 0.46875rem 2.1875rem rgba(90,97,105,.10),0 0.9375rem 1.40625rem rgba(90,97,105,.10)">
      <div data-si="enviado" style="display:contents">
        <div style="text-align:center;padding:24px 8px;animation:bxFadeUp .4s ease-out both">
          <div style="width:64px;height:64px;border-radius:50%;background:#E1F7EC;display:grid;place-items:center;margin:0 auto"><i class="material-icons" style="font-size:34px;color:#17C671">check</i></div>
          <div style="font-size:22px;font-weight:800;color:#18163D;margin-top:18px;letter-spacing:-.01em">¡Listo, recibimos tu pedido!</div>
          <p style="font-size:15px;color:#4A4770;line-height:1.55;margin:10px 0 0">Te mandamos la grabación por WhatsApp en breve.</p>
          <button type="button" data-accion="reset" style="margin-top:20px;border:0;background:transparent;font:inherit;font-size:14px;font-weight:700;color:#3368B2;cursor:pointer">Pedir otra grabación</button>
        </div>
      </div>
      <div data-si="noEnviado" style="display:contents">
        <div style="display:flex;flex-direction:column;gap:14px">
          <div data-formtitle="" style="font-size:18px;font-weight:800;color:#18163D;letter-spacing:-.01em">Solicitá la grabación</div>
          <div data-grabacion-evento="" style="font-size:14px;font-weight:600;color:#B96B10;margin-top:-6px">{e(que)}</div>
          <div style="font-size:12px;color:#6B6A89;margin-top:-6px">Los campos con {ast} son obligatorios.</div>
          {campo(f"Nombre y apellido {ast}", f'<input name="nombre" autocomplete="name" placeholder="Tu nombre y apellido" style="{ESTILO_INPUT}" required>')}
          {campo(f"WhatsApp {ast}", f'<input name="tel" type="tel" autocomplete="tel" placeholder="+54 9 11 1234 5678" style="{ESTILO_INPUT};font-variant-numeric:tabular-nums" required>')}
          {campo(f"Email {ast}", f'<input name="email" type="email" autocomplete="email" placeholder="tu@email.com" style="{ESTILO_INPUT}" required>')}
          {campo(f"Nombre del negocio {ast}", f'<input name="negocio" autocomplete="organization" placeholder="Repuestos San Martín" style="{ESTILO_INPUT}" required>')}
          {campo(f"Tipo de negocio {ast}", f'<select name="tipo" style="{ESTILO_INPUT}" required>{tipos}</select>')}
          {campo(f"¿Ya usás Boxer? {ast}", f'<select name="cliente" style="{ESTILO_INPUT}" required><option value="">Elegí una opción</option><option value="Si">Sí, ya soy cliente</option><option value="No">No, todavía no</option></select>')}
          <div data-si="hayError" style="display:contents">
            <div style="font-size:13px;font-weight:600;color:#C4183C"><span data-error></span></div>
          </div>
          <button type="submit" style="margin-top:4px;border:0;cursor:pointer;background:#17C671;color:#0B3D22;font:inherit;font-size:15px;font-weight:700;padding:15px;border-radius:999px;transition:background .18s" class="bxh8">Quiero la grabación</button>
          <div style="font-size:12px;color:#6B6A89;line-height:1.5">Es gratis. Usamos tus datos solo para mandarte la grabación y novedades de Boxer.</div>
        </div>
      </div>
{fijos}
{ocultos()}
    </form>'''


def dialogo_grabacion():
    return f'''  <dialog data-grabacion-dialog="" aria-label="Solicitar grabación" style="border:0;padding:0;background:transparent;width:calc(100% - 32px);max-width:460px;max-height:calc(100% - 32px);overflow:auto">
    <div style="position:relative">
      <button type="button" data-cerrar-dialogo="" aria-label="Cerrar" style="position:absolute;right:12px;top:12px;z-index:1;width:36px;height:36px;border:0;border-radius:50%;background:#F4F4F7;color:#18163D;cursor:pointer;display:grid;place-items:center"><i class="material-icons" style="font-size:20px">close</i></button>
      {formulario_grabacion("grabacion-general")}
    </div>
  </dialog>'''


def tarjeta_proxima(ev):
    """Tarjeta de la agenda: lleva a la pagina del evento."""
    href = f'{ev["pagina"]}.html' if ev.get("pagina") else "#inscripcion"
    oradores = " y ".join(o["nombre"] for o in ev.get("oradores", []))
    linea_or = f'<div style="font-size:13px;color:#6B6A89;margin-top:10px">Con {e(oradores)}</div>' if oradores else ""
    accion = "Ver detalle e inscribirme" if not ev.get("completo") else "Ver detalle"
    return f'''    <a href="{href}" data-evento-fin="{ev["_fin"].isoformat()}" class="bxh4" style="display:flex;flex-direction:column;background:#fff;border:1px solid #DCDBE3;border-radius:20px;overflow:hidden;color:#18163D;transition:box-shadow .2s">
      {portada(ev)}
      <div style="display:flex;flex-direction:column;flex:1;padding:22px 24px 24px">
        {f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:14px">{chips(ev, solo_estado=True)}</div>' if chips(ev, solo_estado=True) else ""}
        <div style="font-size:20px;font-weight:800;line-height:1.2;letter-spacing:-.01em;text-wrap:pretty">{e(ev["titulo"])}</div>
        <div style="font-size:14px;line-height:1.5;color:#4A4770;margin-top:8px;flex:1">{e(ev["bajada"])}</div>
        <div style="display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13px;font-weight:600;color:#2E2C5C;margin-top:16px">
          <span style="display:inline-flex;align-items:center;gap:6px"><i class="material-icons" style="font-size:18px;color:#3368B2">event</i>{e(fecha_corta(ev))} · {hora(ev["_inicio"])} hs</span>
          <span style="display:inline-flex;align-items:center;gap:6px"><i class="material-icons" style="font-size:18px;color:#3368B2">timer</i>{e(duracion(ev))}</span>
          <span style="display:inline-flex;align-items:center;gap:6px"><i class="material-icons" style="font-size:18px;color:#3368B2">laptop</i>{e("Online" if online(ev) else ev.get("modalidad", ""))}</span>
        </div>
        {linea_or}
        <span style="display:inline-flex;align-items:center;gap:6px;margin-top:20px;font-size:15px;font-weight:700;color:#E2881C">{accion}<i class="material-icons" style="font-size:20px">arrow_forward</i></span>
      </div>
    </a>'''


def graba(ev):
    """Los workshops no se graban (decision de Joana): no ofrecen grabacion."""
    return ev.get("grabacion", ev["tipo"] != "workshop")


def proximo_igual(ev, prox):
    """El proximo evento del mismo tipo con pagina y lugar (para 'anotate al proximo')."""
    return next((o for o in prox if o["tipo"] == ev["tipo"] and o.get("pagina")
                 and o is not ev and o.get("_abiertas")), None)


def boton_proximo(ev, prox):
    sig = proximo_igual(ev, prox)
    href = f'{sig["pagina"]}.html' if sig else "webinars.html#agenda"
    texto = f"Anotate al próximo {tipo_txt(ev).lower()}" if sig else "Ver las próximas fechas"
    return (f'<a href="{href}" class="bxh3" style="display:inline-flex;align-items:center;gap:8px;margin-top:18px;'
            f'background:#E2881C;color:#18163D;font-weight:700;font-size:14px;padding:11px 18px;border-radius:999px">'
            f'<i class="material-icons" style="font-size:18px">event</i>{e(texto)}</a>')


def tarjeta_pasada(ev, prox=()):
    oradores = " y ".join(o["nombre"] for o in ev.get("oradores", []))
    linea_or = f'<div style="font-size:13px;color:#6B6A89;margin-top:10px">Con {e(oradores)}</div>' if oradores else ""
    borrador = chip("Borrador: Textos a confirmar", "#fff", "#C4183C") if ev.get("borrador") else ""
    return f'''    <div style="background:#fff;border:1px solid #ECECF1;border-radius:20px;overflow:hidden">
      {portada(ev, pasado=True)}
      <div style="padding:20px 24px 24px">
        {f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:14px">{borrador}</div>' if borrador else ""}
        <div style="font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#6B6A89">{e(fecha_larga(ev))} de {local(ev["_inicio"]).year}</div>
        <div style="font-size:18px;font-weight:800;line-height:1.25;color:#18163D;margin-top:6px;text-wrap:pretty">{e(ev["titulo"])}</div>
        <div style="font-size:14px;line-height:1.5;color:#4A4770;margin-top:8px">{e(ev["bajada"])}</div>
        {linea_or}
        {boton_grabacion(ev) if graba(ev) else boton_proximo(ev, prox)}
      </div>
    </div>'''


def boton_grabacion(ev):
    """Abre el formulario de pedido de grabacion (dialogo del listado). Sin JS,
    el link abre WhatsApp con el mensaje armado."""
    from urllib.parse import quote
    msj = f'Hola! Quiero la grabación del {tipo_txt(ev).lower()} "{ev["titulo"]}" ({fecha_larga(ev).lower()}).'
    return (f'<a href="https://wa.me/{WHATSAPP}?text={quote(msj)}" target="_blank" rel="noopener" data-abrir-grabacion="" '
            f'data-id="{e(ev["id"])}" data-titulo="{e(ev["titulo"])}" data-fecha="{ev["_sesiones"][0]["_inicio"].isoformat()}" '
            f'data-tipo="{e(ev["tipo"])}" data-tipo-txt="{e(tipo_txt(ev))}" '
            f'class="bxh8" style="display:inline-flex;align-items:center;gap:8px;margin-top:18px;background:#17C671;color:#0B3D22;font-weight:700;font-size:14px;padding:11px 18px;border-radius:999px">'
            f'<i class="material-icons" style="font-size:18px">play_circle</i>Solicitar grabación</a>')


def opcion(ev, x, con_titulo=True):
    texto = f"{fecha_corta_sesion(x)} · {hora(x['_inicio'])} hs" + (f" · {ev['titulo']}" if con_titulo else "")
    return (f'<option value="{e(x["id"])}" data-titulo="{e(ev["titulo"])}" data-fecha="{x["_inicio"].isoformat()}" '
            f'data-tipo="{e(ev["tipo"])}" data-evento-fin="{x["_fin"].isoformat()}">{e(texto)}</option>')


def opciones_select(prox):
    grupos = []
    for clave, (_, plural, _) in TIPOS.items():
        ops = [(x["_inicio"], opcion(ev, x)) for ev in prox if ev["tipo"] == clave for x in ev["_abiertas"]]
        if ops:
            grupos.append(f'<optgroup label="{e(plural)}">{"".join(o for _, o in sorted(ops))}</optgroup>')
    return "".join(grupos)


def vacio(prox):
    oculto = " hidden" if prox else ""
    return f'''<div data-eventos-vacio=""{oculto} style="background:#fff;border:1px solid #DCDBE3;border-radius:28px;padding:48px;text-align:center;margin-top:40px">
  <i class="material-icons" style="font-size:40px;color:#E2881C">event_available</i>
  <div style="font-size:24px;font-weight:800;color:#18163D;margin-top:12px;letter-spacing:-.01em">Por ahora no hay fechas nuevas.</div>
  <p style="font-size:16px;line-height:1.55;color:#4A4770;max-width:520px;margin:10px auto 0">Estamos armando los próximos webinars, workshops y cursos. Seguinos en Instagram y enterate apenas abramos la inscripción.</p>
  <a href="{INSTAGRAM}" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;gap:10px;margin-top:24px;background:#18163D;color:#fff;font-weight:700;font-size:15px;padding:14px 22px;border-radius:999px" class="bxh2"><i class="material-icons" style="font-size:20px">photo_camera</i>Seguir a Boxer en Instagram</a>
</div>'''


def ld(grafo):
    cuerpo = json.dumps({"@context": "https://schema.org", "@graph": grafo}, ensure_ascii=False, indent=2)
    return f'<script type="application/ld+json">\n{cuerpo}\n</script>'


def ld_evento(ev, x):
    url = url_pagina(ev) if ev.get("pagina") else f"{SITIO}/webinars"
    item = {
        "@type": "Event",
        "@id": f"{url}#{x['id']}",
        "name": ev["titulo"],
        "description": ev["bajada"],
        "url": url,
        "startDate": x["_inicio"].isoformat(),
        "endDate": x["_fin"].isoformat(),
        "eventStatus": "https://schema.org/EventScheduled",
        "eventAttendanceMode": "https://schema.org/" + ("OnlineEventAttendanceMode" if online(ev) else "OfflineEventAttendanceMode"),
        "location": ({"@type": "VirtualLocation", "url": url} if online(ev)
                     else {"@type": "Place", "name": ev.get("lugar") or ev["modalidad"],
                           "address": ev.get("direccion") or ev["modalidad"]}),
        "image": [f"{SITIO}/{ev['imagen']}" if ev.get("imagen") else f"{SITIO}/og-image.png"],
        "inLanguage": "es-AR",
        "isAccessibleForFree": bool(ev.get("gratis", True)),
        "organizer": {"@type": "Organization", "name": "Boxer Gestión", "url": f"{SITIO}/"},
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "ARS", "url": url,
                   "availability": "https://schema.org/" + ("SoldOut" if x["completo"] else "InStock"),
                   "validFrom": "2026-01-01T00:00:00-03:00"},
    }
    if ev.get("para_quien"):
        item["audience"] = {"@type": "BusinessAudience", "audienceType": ev["para_quien"]}
    if ev.get("oradores"):
        item["performer"] = [{"@type": "Person", "name": o["nombre"]} for o in ev["oradores"]]
    return item


def ld_hub(prox):
    grafo = [
        {"@type": "WebPage", "@id": f"{SITIO}/webinars#webpage", "url": f"{SITIO}/webinars",
         "name": "Webinars, workshops y cursos gratuitos de Boxer Gestión",
         "description": "Webinars, workshops y cursos gratuitos y en vivo para casas de repuestos, talleres y lubricentros.",
         "inLanguage": "es-AR", "isPartOf": {"@id": f"{SITIO}/#website"}, "about": {"@id": f"{SITIO}/#software"}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Inicio", "item": f"{SITIO}/"},
            {"@type": "ListItem", "position": 2, "name": "Webinars y cursos", "item": f"{SITIO}/webinars"}]},
    ]
    con_pagina = [ev for ev in prox if ev.get("pagina")]
    if con_pagina:
        grafo.append({"@type": "ItemList", "name": "Próximos webinars, workshops y cursos",
                      "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": url_pagina(ev), "name": ev["titulo"]}
                                          for i, ev in enumerate(con_pagina)]})
    return ld(grafo)


# ---------- listado (webinars.html) ----------

def partes_hub(prox, pasados):
    # En la agenda solo van los que tienen pagina propia (a donde llevar el clic).
    prox = [ev for ev in prox if ev.get("pagina")]
    agenda = ""
    if prox:
        agenda = ('  <div data-agenda="" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px;margin-top:40px">\n'
                  + "\n".join(tarjeta_proxima(ev) for ev in prox) + "\n  </div>")
    ops = opciones_select(prox)
    general = ""
    if ops:
        general = f'''<section id="anotarme" data-eventos-general="" style="max-width:1200px;margin:0 auto;padding:96px 40px 0">
  <div data-reveal="" data-cardpad="" style="background:#FEF5E8;border-radius:28px;padding:56px;display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:48px;align-items:center;{REVEAL}">
    <div data-ctr-m="">
      <div style="display:inline-flex;align-items:center;gap:8px;font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#B96B10;background:#FCE8CE;padding:6px 12px;border-radius:999px"><i class="material-icons" style="font-size:16px">event</i>Inscripción rápida</div>
      <h2 style="font-size:clamp(30px,3.4vw,44px);font-weight:800;line-height:1.05;letter-spacing:-.025em;margin:18px 0 0;color:#18163D;text-wrap:pretty">¿Ya sabés a cuál querés ir? Anotate acá.</h2>
      <p style="font-size:16px;line-height:1.6;color:#4A4770;margin:16px 0 0;text-wrap:pretty">Elegí la fecha en el formulario y te reservamos el lugar. Los workshops son en grupos chicos: Los cupos se llenan rápido.</p>
    </div>
    {formulario(FORM_GENERAL, "Reservá tu lugar gratis", "Te reservamos el lugar. Antes de la fecha te mandamos el link para conectarte.", opciones=ops)}
  </div>
</section>'''
    pas = ""
    if pasados:
        pas = ('  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;margin-top:40px">\n'
               + "\n".join(tarjeta_pasada(ev, prox) for ev in pasados) + "\n  </div>\n" + dialogo_grabacion())
    return {"JSONLD": ld_hub(prox), "AGENDA": agenda, "VACIO": vacio(prox), "GENERAL": general, "PASADOS": pas}


def reemplazar(txt, partes, archivo):
    for parte, contenido in partes.items():
        patron = re.compile(rf"(<!-- EVENTOS:{parte}:INICIO[^>]*-->\n).*?(<!-- EVENTOS:{parte}:FIN -->)", re.S)
        if not patron.search(txt):
            sys.exit(f"{archivo}: no encuentro las marcas EVENTOS:{parte}")
        txt = patron.sub(lambda m: m.group(1) + contenido + ("\n" if contenido else "") + m.group(2), txt)
    return txt


# ---------- pagina de cada evento ----------

def comunes(hub_txt):
    """Head, estilos, menu y pie, tomados de webinars.html."""
    def cortar(a, b):
        i = hub_txt.index(a)
        return hub_txt[i:hub_txt.index(b, i) + len(b)]
    nav = cortar("<nav ", "</nav>").replace('<a href="#" ', '<a href="webinars.html" ')
    pie = cortar("<footer", "</footer>").replace('<a href="#" ', '<a href="webinars.html" ')
    return {"etiquetas": cortar("<!-- Google Analytics 4", '<script src="assets/meta-pixel.js"></script>'),
            "estilo": cortar("<style>", "</style>"), "noscript": cortar("<!-- El diseno arranca", "</noscript>"),
            "nav": nav, "pie": pie}


def dato(icono, etiqueta, valor):
    return (f'<div style="display:flex;gap:12px;align-items:flex-start"><i class="material-icons" style="font-size:20px;color:#3368B2;margin-top:2px">{icono}</i>'
            f'<div><div style="font-size:11px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#6B6A89">{etiqueta}</div>'
            f'<div style="font-size:15px;font-weight:600;color:#18163D;margin-top:2px">{valor}</div></div></div>')


def pagina_evento(ev, prox, ahora, c):
    pasado = ev["_fin"] <= ahora
    tipo = tipo_txt(ev)
    titulo_pag = f"{ev['titulo']} · {fecha_corta(ev)} | {tipo} gratis de Boxer Gestión"
    desc = ev["bajada"] if len(ev["bajada"]) <= 158 else ev["bajada"][:155].rsplit(" ", 1)[0] + "…"
    url = url_pagina(ev)
    datos = [dato("event", "Fecha", e(fecha_larga(ev))), dato("schedule", "Horario", e(horario(ev))),
             dato("timer", "Duración", e(duracion(ev))),
             dato("laptop" if online(ev) else "place", "Modalidad", e(ev["modalidad"])),
             dato("payments", "Costo", "Gratis" if ev.get("gratis", True) else e(str(ev.get("precio", ""))))]
    if ev.get("cupo_texto"):
        datos.append(dato("group", "Cupo", e(ev["cupo_texto"])))
    destacados = ""
    if ev.get("destacados"):
        destacados = ('<div style="display:flex;flex-wrap:wrap;gap:10px 22px;margin-top:22px;font-size:14px;font-weight:600;color:#2E2C5C">'
                      + "".join(f'<span style="display:inline-flex;align-items:center;gap:6px"><i class="material-icons" style="font-size:18px;color:#17C671">check_circle</i>{e(d)}</span>' for d in ev["destacados"])
                      + "</div>")
    temario = "\n".join(
        f'        <li style="display:flex;gap:12px;background:#fff;border:1px solid #ECECF1;border-radius:14px;padding:16px 18px"><i class="material-icons" style="font-size:22px;color:#E2881C;flex:none">check_circle</i><span>{e(t)}</span></li>'
        for t in ev["temario"])
    if ev.get("oradores"):
        oradores = "\n".join(
            f'''      <div style="display:flex;gap:16px;align-items:flex-start;background:#fff;border:1px solid #DCDBE3;border-radius:20px;padding:24px">
        {f'<img src="{e(o["foto"])}" alt="{e(o["nombre"])}" loading="lazy" style="flex:none;width:64px;height:64px;border-radius:50%;object-fit:cover">' if o.get("foto") else f'<span style="flex:none;width:56px;height:56px;border-radius:50%;background:#18163D;color:#fff;display:grid;place-items:center;font-weight:800;font-size:18px">{e(iniciales(o["nombre"]))}</span>'}
        <div><div style="font-size:17px;font-weight:800;color:#18163D">{e(o["nombre"])}</div>{f'<div style="font-size:14px;font-weight:600;color:#B96B10;margin-top:2px">{e(o["rol"])}</div>' if o.get("rol") else ""}{f'<p style="font-size:14px;line-height:1.55;color:#4A4770;margin:8px 0 0">{e(o["bio"])}</p>' if o.get("bio") else ""}</div>
      </div>''' for o in ev["oradores"])
    else:
        oradores = '      <div style="background:#fff;border:1px solid #DCDBE3;border-radius:20px;padding:24px;font-size:15px;color:#4A4770">Equipo de Boxer Gestión (a confirmar).</div>'

    exito = f"Te esperamos el {e(fecha_larga(ev).lower())} a las {hora(ev['_inicio'])} hs. Antes del {tipo.lower()} te mandamos el link para conectarte."
    if ev.get("completo"):
        bloque_abierto = f'''<div id="inscripcion" data-formcard="" style="background:#fff;border-radius:20px;padding:32px;width:100%;max-width:440px;justify-self:end;align-self:start;text-align:center;box-shadow:0 0.46875rem 2.1875rem rgba(90,97,105,.10),0 0.9375rem 1.40625rem rgba(90,97,105,.10)">
      <i class="material-icons" style="font-size:40px;color:#E2881C">event_busy</i>
      <div style="font-size:22px;font-weight:800;color:#18163D;margin-top:10px">Cupo completo</div>
      <p style="font-size:15px;line-height:1.55;color:#4A4770;margin:10px 0 0">Este grupo ya se llenó. Mirá las otras fechas y reservá tu lugar.</p>
      <a href="webinars.html" style="display:inline-flex;margin-top:20px;background:#E2881C;color:#18163D;font-weight:700;font-size:15px;padding:14px 22px;border-radius:999px" class="bxh3">Ver otras fechas</a>
    </div>'''
    elif len(ev["_abiertas"]) > 1:
        bloque_abierto = formulario(
            f"evento-{ev['id'].lower()}", "Reservá tu lugar gratis",
            f"Te reservamos el lugar en la fecha que elegiste. Antes del {tipo.lower()} te mandamos el link para conectarte.",
            opciones="".join(opcion(ev, x, con_titulo=False) for x in ev["_abiertas"]),
            etiqueta_select="¿En qué fecha querés participar?")
    else:
        bloque_abierto = formulario(f"evento-{ev['id'].lower()}", "Reservá tu lugar gratis", exito, evento=ev)
    bloque_pasado = f'''<div style="display:flex;flex-direction:column;gap:16px;width:100%;max-width:440px;justify-self:end;align-self:start">
      <div style="background:#E1F7EC;border-radius:16px;padding:16px 18px;display:flex;gap:12px;align-items:flex-start">
        <i class="material-icons" style="font-size:24px;color:#0E6B45">task_alt</i>
        <div><div style="font-size:16px;font-weight:800;color:#0B3D22">Este {tipo.lower()} ya se realizó</div><div style="font-size:14px;line-height:1.5;color:#0B3D22;margin-top:4px">¿Te lo perdiste? Dejanos tus datos y te compartimos la grabación. También podés <a href="webinars.html" style="color:#0E6B45;font-weight:700;text-decoration:underline">ver las próximas fechas</a>.</div></div>
      </div>
      {formulario_grabacion(f"grabacion-{ev['id'].lower()}", evento=ev)}
    </div>'''
    if not graba(ev):
        sig = proximo_igual(ev, prox)
        href = f'{sig["pagina"]}.html' if sig else "webinars.html"
        bloque_pasado = f'''<div data-formcard="" style="background:#fff;border-radius:20px;padding:32px;width:100%;max-width:440px;justify-self:end;align-self:start;text-align:center;box-shadow:0 0.46875rem 2.1875rem rgba(90,97,105,.10),0 0.9375rem 1.40625rem rgba(90,97,105,.10)">
      <i class="material-icons" style="font-size:40px;color:#17C671">task_alt</i>
      <div style="font-size:22px;font-weight:800;color:#18163D;margin-top:10px">Este {tipo.lower()} ya se realizó</div>
      <p style="font-size:15px;line-height:1.55;color:#4A4770;margin:10px 0 0">Los {tipo.lower()}s son en vivo y en grupos chicos, por eso no se graban. ¿Te lo perdiste? Anotate a la próxima fecha.</p>
      <a href="{href}" style="display:inline-flex;margin-top:20px;background:#E2881C;color:#18163D;font-weight:700;font-size:15px;padding:14px 22px;border-radius:999px" class="bxh3">{"Anotarme al próximo " + tipo.lower() if sig else "Ver próximas fechas"}</a>
    </div>'''
    bonus = ""
    if ev.get("bonus"):
        bonus = f'''
      <div style="display:flex;gap:14px;align-items:flex-start;background:#FEF5E8;border:1px solid #F3B975;border-radius:16px;padding:18px 20px;margin-top:4px">
        <i class="material-icons" style="font-size:26px;color:#E2881C;flex:none">redeem</i>
        <div><div style="font-size:13px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#B96B10">Bonus</div><div style="font-size:16px;line-height:1.5;color:#2E2C5C;margin-top:4px">{e(ev["bonus"])}</div></div>
      </div>'''
    otros = [o for o in prox if o is not ev and o.get("pagina")]
    seccion_otros = ""
    if otros:
        seccion_otros = f'''
<!-- OTRAS FECHAS -->
<section style="max-width:1200px;margin:0 auto;padding:110px 40px 0">
  <div style="{KICKER}">También te puede interesar</div>
  <h2 style="{H2}">Otros webinars y workshops que vienen</h2>
  <div data-agenda="" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px;margin-top:32px">
{chr(10).join(tarjeta_proxima(o) for o in otros[:3])}
  </div>
</section>'''

    grafo = [*[ld_evento(ev, x) for x in ev["_ref"]],
             {"@type": "BreadcrumbList", "itemListElement": [
                 {"@type": "ListItem", "position": 1, "name": "Inicio", "item": f"{SITIO}/"},
                 {"@type": "ListItem", "position": 2, "name": "Webinars y cursos", "item": f"{SITIO}/webinars"},
                 {"@type": "ListItem", "position": 3, "name": ev["titulo"], "item": url}]}]

    cta_celu = "" if ev.get("completo") else '<a href="#inscripcion" data-solo-celu="" data-evento-abierto="" style="display:none;align-items:center;justify-content:center;gap:8px;margin-top:22px;background:#E2881C;color:#18163D;font-weight:700;font-size:16px;padding:15px 22px;border-radius:999px" class="bxh3">Reservar mi lugar gratis<i class="material-icons" style="font-size:20px">arrow_downward</i></a>'

    return f'''<!DOCTYPE html>
{MARCA_GENERADO}
<html lang="es-AR">
<head>
<meta charset="utf-8">
{c["etiquetas"]}
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titulo_pag)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta name="author" content="Boxer Gestión">

<meta property="og:site_name" content="Boxer Gestión">
<meta property="og:title" content="{e(ev["titulo"])} · {e(fecha_corta(ev))}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{SITIO}/{ev.get("imagen") or "og-image.png"}">
<meta property="og:url" content="{url}">
<meta property="og:type" content="website">
<meta property="og:locale" content="es_AR">

<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{e(ev["titulo"])} · {e(fecha_corta(ev))}">
<meta name="twitter:description" content="{e(desc)}">
<meta name="twitter:image" content="{SITIO}/{ev.get("imagen") or "og-image.png"}">

<link rel="icon" href="assets/favicon.png" type="image/png">
<link rel="apple-touch-icon" href="assets/favicon.png">

<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700;800&display=swap">
<link rel="stylesheet" href="https://fonts.googleapis.com/icon?family=Material+Icons">

{ld(grafo)}

{c["estilo"]}

{c["noscript"]}
</head>
<body>
<div data-evento-cierra="{ev["_fin"].isoformat()}" style="min-height:100vh;overflow-x:clip">

{c["nav"]}

<!-- DETALLE -->
<section style="max-width:1200px;margin:0 auto;padding:40px 40px 0">
  <a href="webinars.html" style="display:inline-flex;align-items:center;gap:6px;font-size:14px;font-weight:700;color:#3368B2"><i class="material-icons" style="font-size:18px">arrow_back</i>Todos los webinars y cursos</a>
  <div style="display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:56px;margin-top:28px">
    <div>
      {f'<img src="{e(ev["imagen"])}" alt="{e(ev["titulo"])}" style="display:block;width:100%;border-radius:20px;margin-bottom:28px">' if ev.get("imagen") else ""}
      <div style="display:flex;flex-wrap:wrap;gap:8px;animation:bxFadeUp .6s ease-out both">{chips(ev)}</div>
      <h1 style="font-size:clamp(34px,4.4vw,56px);font-weight:800;line-height:1.05;letter-spacing:-.025em;margin:20px 0 0;color:#18163D;text-wrap:balance;animation:bxFadeUp .8s ease-out .1s both">{e(ev["titulo"])}</h1>
      <p style="font-size:19px;line-height:1.55;color:#4A4770;margin:20px 0 0;text-wrap:pretty;animation:bxFadeUp .8s ease-out .2s both">{e(ev["bajada"])}</p>
      {cta_celu}
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:18px;margin-top:32px;padding:24px;background:#fff;border:1px solid #ECECF1;border-radius:20px;animation:bxFadeUp .8s ease-out .3s both">
        {"".join(datos)}
      </div>
      {destacados}
    </div>
    <div data-evento-abierto=""{" hidden" if pasado else ""} style="display:contents">
    {bloque_abierto}
    </div>
    <div data-evento-pasado=""{"" if pasado else " hidden"} style="display:contents">
    {bloque_pasado}
    </div>
  </div>
</section>

<!-- TEMARIO -->
<section style="max-width:1200px;margin:0 auto;padding:110px 40px 0">
  <div data-reveal="" style="display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.4fr);gap:48px;{REVEAL}">
    <div>
      <div style="{KICKER}">Qué vas a ver</div>
      <h2 style="{H2}">Lo que te llevás de este {tipo.lower()}</h2>
      <div style="{KICKER};margin-top:36px">Para quién es</div>
      <p style="font-size:16px;line-height:1.6;color:#2E2C5C;margin:12px 0 0;text-wrap:pretty">{e(ev["para_quien"])}</p>
    </div>
    <ul style="list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:12px;font-size:16px;line-height:1.5;color:#2E2C5C">
{temario}{bonus}
    </ul>
  </div>
</section>

<!-- ORADORES -->
<section style="max-width:1200px;margin:0 auto;padding:110px 40px 0">
  <div style="{KICKER}">Quiénes lo dictan</div>
  <h2 style="{H2}">Te acompaña el equipo de Boxer</h2>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px;margin-top:32px">
{oradores}
  </div>
</section>

<!-- QUIENES SOMOS -->
<section style="max-width:1200px;margin:0 auto;padding:110px 40px 0">
  <div data-cardpad="" style="background:#fff;border:1px solid #DCDBE3;border-radius:28px;padding:48px;display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:48px;align-items:center">
    <div>
      <div style="{KICKER}">Quiénes somos</div>
      <h2 style="{H2}">Somos Boxer Gestión</h2>
      <p style="font-size:16px;line-height:1.65;color:#4A4770;margin:16px 0 0;text-wrap:pretty">Boxer Gestión es el sistema de gestión hecho para casas de repuestos, talleres y lubricentros de Argentina. Stock, ventas, facturación ARCA, listas de precios de proveedores, cuentas corrientes y Mercado Libre en un solo lugar, 100 % web.</p>
      <p style="font-size:16px;line-height:1.65;color:#4A4770;margin:12px 0 0;text-wrap:pretty">Además del software, armamos webinars y workshops gratuitos para que el rubro aproveche la tecnología y la inteligencia artificial en el día a día.</p>
      <div style="display:flex;flex-wrap:wrap;gap:12px;margin-top:24px">
        <a href="index.html" style="display:inline-flex;align-items:center;gap:8px;background:#18163D;color:#fff;font-weight:700;font-size:15px;padding:13px 20px;border-radius:999px" class="bxh2">Conocé Boxer Gestión<i class="material-icons" style="font-size:18px">arrow_forward</i></a>
        <a href="index.html#contacto" style="display:inline-flex;align-items:center;background:#fff;border:1px solid #DCDBE3;color:#18163D;font-weight:700;font-size:15px;padding:13px 20px;border-radius:999px" class="bxh7">Pedir una demo</a>
      </div>
    </div>
    <div style="display:grid;gap:12px">
      <div style="background:#F9F9F9;border-radius:16px;padding:20px 22px"><div style="font-size:34px;font-weight:800;color:#18163D;letter-spacing:-.02em">+600</div><div style="font-size:14px;color:#4A4770;margin-top:2px">repuesteras, talleres y lubricentros ya usan Boxer</div></div>
      <div style="background:#F9F9F9;border-radius:16px;padding:20px 22px"><div style="font-size:34px;font-weight:800;color:#E2881C;letter-spacing:-.02em">+2.000</div><div style="font-size:14px;color:#4A4770;margin-top:2px">listas de precios de proveedores en actualización constante</div></div>
      <div style="background:#F9F9F9;border-radius:16px;padding:20px 22px"><div style="font-size:34px;font-weight:800;color:#3368B2;letter-spacing:-.02em">100 %</div><div style="font-size:14px;color:#4A4770;margin-top:2px">web: Sin instalar nada, desde cualquier compu o sucursal</div></div>
    </div>
  </div>
</section>
{seccion_otros}

<!-- INSTAGRAM -->
<section style="max-width:1200px;margin:0 auto;padding:96px 40px 0">
  <div data-cardpad="" style="background:#18163D;color:#fff;border-radius:24px;padding:48px;display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:32px;align-items:center">
    <div>
      <h2 style="font-size:clamp(26px,3vw,34px);font-weight:800;line-height:1.12;letter-spacing:-.02em;margin:0;text-wrap:pretty">Enterate primero de las próximas fechas.</h2>
      <p style="font-size:15px;line-height:1.6;color:#BFBDDC;margin:14px 0 0;text-wrap:pretty">Seguinos en Instagram: Ahí anunciamos cada webinar y workshop nuevo, y compartimos tips de gestión e IA para el rubro.</p>
    </div>
    <div style="justify-self:end" data-ctr-m="">
      <a href="{INSTAGRAM}" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;gap:10px;background:#E2881C;color:#18163D;font-weight:700;font-size:15px;padding:14px 22px;border-radius:999px" class="bxh3"><i class="material-icons" style="font-size:20px">photo_camera</i>Seguir a Boxer en Instagram</a>
    </div>
  </div>
</section>

{c["pie"]}

</div>
<script src="assets/boxer.js" defer></script>
</body>
</html>
'''


def bloque_sitemap(prox, lastmod):
    return "\n".join(f"  <url>\n    <loc>{url_pagina(ev)}</loc>\n    <lastmod>{lastmod(ev)}</lastmod>\n"
                     f"    <changefreq>weekly</changefreq>\n    <priority>0.7</priority>\n  </url>"
                     for ev in prox if ev.get("pagina"))


def lastmods_actuales(sitemap):
    """{loc: lastmod} de lo que ya esta en sitemap.xml."""
    return dict(re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", sitemap or ""))


# ---------- main ----------

def leer(ruta):
    p = os.path.join(RAIZ, ruta)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="no escribe; sale con 1 si algo no esta al dia")
    ap.add_argument("--ahora", help="fecha/hora a usar como 'ahora' (ISO, para probar)")
    args = ap.parse_args()
    ahora = dt.datetime.fromisoformat(args.ahora) if args.ahora else dt.datetime.now(dt.timezone.utc)

    eventos = cargar()
    prox, pasados = separar(eventos, ahora)
    hub = leer(HUB)
    salida: dict[str, str] = {}
    salida[HUB] = reemplazar(hub, partes_hub(prox, pasados), HUB)
    c = comunes(salida[HUB])
    for ev in eventos:
        if ev.get("pagina"):
            archivo = f"{ev['pagina']}.html"
            previo = leer(archivo)
            if previo is not None and MARCA_GENERADO not in previo:
                sys.exit(f"{archivo} ya existe y no lo genero este script: elegi otro 'pagina' para {ev['id']}")
            salida[archivo] = pagina_evento(ev, prox, ahora, c)
    # lastmod: si la pagina del evento no cambia se conserva la fecha que ya
    # tenia (asi --check no falla al dia siguiente); si cambia, va la de hoy.
    previos = lastmods_actuales(leer(SITEMAP))
    hoy = local(ahora).date().isoformat()

    def lastmod(ev):
        archivo = f"{ev['pagina']}.html"
        if leer(archivo) == salida.get(archivo) and url_pagina(ev) in previos:
            return previos[url_pagina(ev)]
        return hoy
    salida[SITEMAP] = reemplazar(leer(SITEMAP), {"SITEMAP": bloque_sitemap(prox, lastmod)}, SITEMAP)

    # Paginas generadas que ya no tienen evento en el JSON.
    huerfanas = [f for f in sorted(os.listdir(RAIZ)) if f.endswith(".html") and f not in salida
                 and MARCA_GENERADO in (leer(f) or "")]

    distintos = [f for f, txt in salida.items() if leer(f) != txt]
    if args.check:
        problemas = [f"{f} no esta al dia con data/eventos.json" for f in distintos]
        problemas += [f"{f} es una pagina de evento que ya no esta en data/eventos.json (borrarla o volver a sumar el evento)" for f in huerfanas]
        if problemas:
            print("; ".join(problemas) + ". Correr: python3 scripts/eventos.py")
            sys.exit(1)
        print("Webinars y cursos al dia")
        return
    for f in distintos:
        with open(os.path.join(RAIZ, f), "w", encoding="utf-8") as fh:
            fh.write(salida[f])
    print(f"Proximos ({len(prox)}):")
    for ev in prox:
        print(f"  {ev['id']:<20} {local(ev['_inicio']):%d/%m %H:%M}  {ev.get('pagina', '-'):<28} {ev['titulo'][:50]}"
              + ("  [COMPLETO]" if ev.get("completo") else "") + ("  [BORRADOR]" if ev.get("borrador") else ""))
    print(f"Ya realizados ({len(pasados)}):")
    for ev in pasados:
        print(f"  {ev['id']:<20} {local(ev['_inicio']):%d/%m/%Y}  {ev['titulo'][:60]}")
    print("Archivos actualizados: " + (", ".join(distintos) or "ninguno"))
    for f in huerfanas:
        print(f"OJO: {f} es una pagina de evento que ya no esta en data/eventos.json")


if __name__ == "__main__":
    main()
