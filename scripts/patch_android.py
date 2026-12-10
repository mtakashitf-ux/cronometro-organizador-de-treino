"""Ajusta o projeto Android gerado pelo `flet build apk`.

1. Aplica o patcher do flet-android-notifications (receivers do alarme,
   foreground service do tipo specialUse, desugaring no Gradle).
2. Marca a MainActivity com showWhenLocked/turnScreenOn para o alarme em tela
   cheia aparecer sobre a tela bloqueada e acender o display.

Uso:
    python scripts/patch_android.py build/flutter          # aplica
    python scripts/patch_android.py build/flutter --check  # só confere (CI)
"""

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ANDROID = "http://schemas.android.com/apk/res/android"
A = f"{{{ANDROID}}}"
FGS_SUBTYPE = "Cronômetro de treino em andamento: mostra o tempo e toca o alarme no fim do descanso"
REQUIRED_RECEIVER = "com.dexterous.flutterlocalnotifications.ScheduledNotificationReceiver"
REQUIRED_SERVICE = "com.dexterous.flutterlocalnotifications.ForegroundService"
REQUIRED_PERMISSIONS = (
    "android.permission.POST_NOTIFICATIONS",
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.FOREGROUND_SERVICE_SPECIAL_USE",
    "android.permission.USE_EXACT_ALARM",
    "android.permission.USE_FULL_SCREEN_INTENT",
)


def manifest_path(root: Path) -> Path:
    return root / "android" / "app" / "src" / "main" / "AndroidManifest.xml"


def main_activity(app: ET.Element) -> ET.Element:
    for act in app.findall("activity"):
        for action in act.iter("action"):
            if action.get(A + "name") == "android.intent.action.MAIN":
                return act
    raise ValueError("MainActivity não encontrada no AndroidManifest.xml")


def patch_activity(path: Path) -> bool:
    ET.register_namespace("android", ANDROID)
    ET.register_namespace("tools", "http://schemas.android.com/tools")
    tree = ET.parse(path, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    act = main_activity(tree.getroot().find("application"))
    changed = False
    for attr in ("showWhenLocked", "turnScreenOn"):
        if act.get(A + attr) != "true":
            act.set(A + attr, "true")
            changed = True
    if changed:
        ET.indent(tree, space="    ")
        tree.write(path, encoding="utf-8", xml_declaration=True)
    return changed


def check(root: Path) -> list[str]:
    tree = ET.parse(manifest_path(root))
    manifest = tree.getroot()
    app = manifest.find("application")
    problems = []
    if not any(r.get(A + "name") == REQUIRED_RECEIVER for r in app.findall("receiver")):
        problems.append("receiver do alarme agendado ausente")
    service = next((s for s in app.findall("service") if s.get(A + "name") == REQUIRED_SERVICE), None)
    if service is None or service.get(A + "foregroundServiceType") != "specialUse":
        problems.append("foreground service specialUse ausente")
    declared = {p.get(A + "name") for p in manifest.findall("uses-permission")}
    problems += [f"permissão ausente: {p}" for p in REQUIRED_PERMISSIONS if p not in declared]
    act = main_activity(app)
    if act.get(A + "showWhenLocked") != "true" or act.get(A + "turnScreenOn") != "true":
        problems.append("MainActivity sem showWhenLocked/turnScreenOn")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default="build/flutter", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    if not args.check:
        from flet_android_notifications.patcher import patch_android_project

        result = patch_android_project(
            args.root,
            foreground_service_type="specialUse",
            foreground_service_subtype=FGS_SUBTYPE,
        )
        result["activity"] = patch_activity(manifest_path(args.root))
        for name, changed in result.items():
            print(f"{name}: {'ajustado' if changed else 'já estava ok'}")

    problems = check(args.root)
    for p in problems:
        print(f"ERRO: {p}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
