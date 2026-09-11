"""Urlaub oder Krankheit für einen ganzen Zeitraum eintragen.

Zwei Wochen Urlaub einzeln Tag für Tag zu erfassen wäre eine Zumutung — und
fehleranfällig: Ein vergessener Tag fällt erst auf, wenn die Urlaubsrechnung
nicht stimmt.

**Eingetragen wird nur an Arbeitstagen.** Das sind die Tage, an denen laut
Wocheneinstellung ein Soll anfällt — und die keine Feiertage sind:

- **Ein Wochenende bekommt keinen Urlaub.** Das Soll ist dort ohnehin null; der
  Tag stünde nur in der Liste und verbrauchte den Anspruch.
- **Ein Feiertag bekommt keinen Urlaub.** Dasselbe: Das Soll ist null, der
  Feiertag ist schon frei. Ihn zusätzlich als Urlaubstag zu buchen, würde einen
  Tag des knappen Anspruchs verschenken.

Wer samstags arbeitet, bekommt seinen Urlaub auch am Samstag — maßgeblich ist
die Wocheneinstellung, nicht der Wochentagsname.
"""

from __future__ import annotations

from datetime import date

from zeiterfassung.db import repo_abwesenheiten
from zeiterfassung.domain.modelle import HALBTAGE_PRO_TAG, Abwesenheit
from zeiterfassung.domain.urlaub import arbeitstage_im_zeitraum
from zeiterfassung.konstanten import AbwesenheitsArt
from zeiterfassung.services.kontext import Kontext

__all__ = ["beschreibe_zeitraum", "trage_zeitraum_ein"]


def _freie_arbeitstage(kontext: Kontext, von: date, bis: date) -> list[date]:
    """Die Arbeitstage des Zeitraums, die noch keine Abwesenheit haben.

    Vorhandene Tage bleiben unangetastet. Wer versehentlich zweimal denselben
    Zeitraum einträgt, soll nichts doppeln — und ein kranker Tag soll nicht
    dadurch zu Urlaub werden, dass er in einem Urlaubszeitraum liegt.
    """
    arbeitszeit = kontext.arbeitszeit
    tage = arbeitstage_im_zeitraum(
        von, bis, arbeitszeit=arbeitszeit, feiertage=kontext.feiertage
    )
    return [
        tag for tag in tage if not repo_abwesenheiten.fuer_tag(kontext.conn, tag)
    ]


def trage_zeitraum_ein(
    kontext: Kontext,
    *,
    von: date,
    bis: date,
    art: AbwesenheitsArt,
    notiz: str = "",
) -> int:
    """Trägt die Abwesenheit an allen freien Arbeitstagen ein.

    Gibt zurück, wie viele Tage eingetragen wurden — die Oberfläche meldet das
    weiter. Ein ganzer Tag je Tag; halbe Tage sind etwas für den Einzeltag, wo
    sich sagen lässt, welcher Halbtag gemeint ist.
    """
    tage = _freie_arbeitstage(kontext, von, bis)

    for tag in tage:
        repo_abwesenheiten.anlegen(
            kontext.conn,
            Abwesenheit(datum=tag, art=art, halbtage=HALBTAGE_PRO_TAG, notiz=notiz),
        )

    if tage:
        kontext.bus.abwesenheiten_geaendert.emit()
        kontext.bus.daten_neu_geladen.emit()
    return len(tage)


def beschreibe_zeitraum(kontext: Kontext, *, von: date, bis: date) -> str:
    """Sagt vorher an, was das Eintragen bewirken würde.

    Die Zahl der Tage ist das, was der Nutzer wissen will — und die Zahl der
    übersprungenen, sonst wundert er sich über eine kürzere Urlaubsliste als
    erwartet.
    """
    if bis < von:
        return "Das Bis-Datum liegt vor dem Von-Datum — es würde nichts eingetragen."

    alle = arbeitstage_im_zeitraum(
        von, bis, arbeitszeit=kontext.arbeitszeit, feiertage=kontext.feiertage
    )
    frei = _freie_arbeitstage(kontext, von, bis)
    uebersprungen = (bis - von).days + 1 - len(alle)

    if not alle:
        return (
            "In diesem Zeitraum liegt kein Arbeitstag — es würde nichts "
            "eingetragen."
        )

    text = f"{len(frei)} Arbeitstage werden eingetragen."
    if len(frei) < len(alle):
        text += f" {len(alle) - len(frei)} haben schon eine Abwesenheit."
    if uebersprungen:
        text += (
            f" {uebersprungen} Tage werden übersprungen (Wochenende oder Feiertag)."
        )
    return text
