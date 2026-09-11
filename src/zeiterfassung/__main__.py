"""Einstiegspunkt: ``python -m zeiterfassung`` und das gebündelte Programm.

Im gebündelten Programm gibt es kein zweites Kommando mehr — nur dieses eine.
Deshalb werden hier auch die Diagnosebefehle bedient: Ein Bündel lässt sich
nicht betreten, und ohne diesen Weg gäbe es keine Möglichkeit, von außen
nachzusehen, ob alles beisammen ist.
"""

from __future__ import annotations

import sys

#: Befehle, die ohne Oberfläche laufen und ihre Ausgabe auf der Konsole lassen.
#: Sie stehen hier und nicht in ``cli``: Dort hinge die ganze Kommandozeile am
#: gebündelten Programm, obwohl nur diese wenigen Befehle gebraucht werden.
KONSOLENBEFEHLE = {
    "--selbsttest": "selbsttest",
    "--db-info": "db-info",
}


def main(argv: list[str] | None = None) -> int:
    """Startet die Oberfläche — oder einen Konsolenbefehl, wenn einer gewünscht ist.

    Der Konsolenweg ist bewusst **vor** dem Aufbau der Oberfläche: Er soll auch
    dann laufen, wenn mit der Oberfläche etwas nicht stimmt. Genau dafür ist er da.
    """
    argumente = list(sys.argv[1:] if argv is None else argv)

    if argumente and argumente[0] in KONSOLENBEFEHLE:
        from zeiterfassung.cli import main as cli_main

        return cli_main([KONSOLENBEFEHLE[argumente[0]], *argumente[1:]])

    from zeiterfassung.app import main as app_main

    return app_main()


if __name__ == "__main__":
    raise SystemExit(main())
