#!/usr/bin/env python3
"""Install the open-source Argos English-to-Ukrainian model for the RSS workflow."""

from __future__ import annotations

import os
import sys


def main() -> int:
    os.environ.setdefault("ARGOS_CHUNK_TYPE", "NONE")
    try:
        import argostranslate.package
        import argostranslate.translate
    except ImportError as exc:
        print(f"[TRANSLATION-SETUP] Argos Translate is not installed: {exc}", file=sys.stderr)
        return 1

    installed = argostranslate.translate.get_installed_languages()
    source = next((language for language in installed if language.code == "en"), None)
    target = next((language for language in installed if language.code == "uk"), None)
    if source is not None and target is not None:
        try:
            source.get_translation(target)
            print("[TRANSLATION-SETUP] Модель en→uk уже встановлена.")
            return 0
        except Exception:
            pass

    print("[TRANSLATION-SETUP] Завантаження відкритої локальної моделі en→uk…")
    argostranslate.package.update_package_index()
    packages = argostranslate.package.get_available_packages()
    package = next(
        (item for item in packages if item.from_code == "en" and item.to_code == "uk"),
        None,
    )
    if package is None:
        print("[TRANSLATION-SETUP] У каталозі Argos не знайдено модель en→uk.", file=sys.stderr)
        return 2

    downloaded = package.download()
    argostranslate.package.install_from_path(downloaded)
    installed = argostranslate.translate.get_installed_languages()
    source = next((language for language in installed if language.code == "en"), None)
    target = next((language for language in installed if language.code == "uk"), None)
    if source is None or target is None:
        print("[TRANSLATION-SETUP] Після встановлення не знайдено мову en або uk.", file=sys.stderr)
        return 3
    source.get_translation(target)
    print(f"[TRANSLATION-SETUP] Модель en→uk готова: {package.package_version}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
