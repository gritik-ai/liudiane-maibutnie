#!/usr/bin/env python3
"""Offline English-to-Ukrainian localization and cautious editorial context for RSS records."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Protocol


class Translator(Protocol):
    def translate(self, text: str) -> str: ...


class ArgosOfflineTranslator:
    """Thin adapter around the locally installed Argos en→uk model."""

    def __init__(self) -> None:
        import argostranslate.translate as argos_translate

        languages = argos_translate.get_installed_languages()
        source = next((language for language in languages if language.code == "en"), None)
        target = next((language for language in languages if language.code == "uk"), None)
        if source is None or target is None:
            raise RuntimeError("Не встановлено мовну пару Argos Translate en→uk.")
        self._translation = source.get_translation(target)

    def translate(self, text: str) -> str:
        return self._translation.translate(text)


def load_offline_translator() -> ArgosOfflineTranslator:
    """Load the already-installed offline model; never silently use a web API."""
    return ArgosOfflineTranslator()


def has_cyrillic(text: str) -> bool:
    return bool(re.search(r"[А-Яа-яІіЇїЄєҐґ]", text or ""))


def _split_text(text: str, max_chars: int = 520) -> list[str]:
    """Split long abstracts into manageable, sentence-aware offline model inputs."""
    paragraphs = [part.strip() for part in re.split(r"\n+", text) if part.strip()]
    chunks: list[str] = []
    for paragraph in paragraphs:
        sentences = re.split(r"(?<=[.!?])\s+", paragraph)
        current = ""
        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue
            if len(sentence) > max_chars:
                words = sentence.split()
                piece = ""
                for word in words:
                    candidate = f"{piece} {word}".strip()
                    if len(candidate) > max_chars and piece:
                        chunks.append(piece)
                        piece = word
                    else:
                        piece = candidate
                if piece:
                    if current:
                        chunks.append(current)
                        current = ""
                    chunks.append(piece)
                continue
            candidate = f"{current} {sentence}".strip()
            if len(candidate) > max_chars and current:
                chunks.append(current)
                current = sentence
            else:
                current = candidate
        if current:
            chunks.append(current)
    return chunks


def translate_to_ukrainian(text: str, translator: Translator) -> str:
    source = re.sub(r"\s+", " ", str(text or "")).strip()
    if not source:
        raise ValueError("Немає тексту для перекладу.")
    if has_cyrillic(source) and len(re.findall(r"[А-Яа-яІіЇїЄєҐґ]", source)) > len(source) * 0.18:
        return source

    translated_parts: list[str] = []
    for chunk in _split_text(source):
        translated = re.sub(r"\s+", " ", str(translator.translate(chunk) or "")).strip()
        if not translated:
            raise ValueError("Модель повернула порожній переклад.")
        translated_parts.append(translated)
    result = " ".join(translated_parts).strip()
    if not has_cyrillic(result):
        raise ValueError("Результат не містить українського тексту; переклад не опубліковано.")
    return result


def _clean_arxiv_abstract(text: str) -> str:
    # arXiv RSS adds a technical wrapper before the actual abstract.
    return re.sub(
        r"^arXiv:\S+\s+(?:Announce Type:.*?\s+)?Abstract:\s*",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    ).strip()


def _shorten(text: str, limit: int = 420) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= limit:
        return clean
    part = clean[:limit]
    sentence_end = max(part.rfind(". "), part.rfind("? "), part.rfind("! "))
    if sentence_end >= int(limit * 0.55):
        return part[:sentence_end + 1]
    return part.rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"


def _category_context(category: str) -> str:
    contexts = {
        "Медицина": "Медичні технології потрібно оцінювати за безпекою, точністю та реальною користю для пацієнтів. Результат лабораторного тесту або моделі сам по собі не доводить, що інструмент готовий до клінічного застосування.",
        "Освіта": "Для освітніх рішень важливо з'ясувати, чи покращують вони навчальні результати й доступ до знань, а не лише швидкість роботи програми або результати технічного тесту.",
        "Екологія": "Екологічний ефект слід оцінювати за вимірюваннями в реальних умовах: які саме зміни відбулися, за який період і порівняно з яким базовим рівнем.",
        "Мир і безпека": "У темах безпеки особливо важливі перевірені дані, захист цивільних, законність і оцінка можливих побічних наслідків. Технологія не замінює відповідальних фахівців та офіційні процедури.",
        "Права людини": "Технологічні рішення потрібно перевіряти на недискримінаційність, доступність, захист приватності та можливість людини оскаржити автоматизоване рішення.",
        "Державне управління": "Для державних сервісів важливі прозорість критеріїв, контроль людини, захист даних, можливість оскарження та вимірюваний результат для громадян.",
        "Економіка та добробут": "Економічну користь слід оцінювати не лише за продуктивністю чи скороченням витрат, а й за впливом на зайнятість, доходи, доступність послуг та якість життя.",
        "Надійність ШІ": "Для систем ШІ важливо перевіряти не лише середню точність, а й помилки, стійкість до нестандартних ситуацій, упередження, захист даних та ефективність людського нагляду.",
        "Наука і технології": "Технічний результат стає суспільно корисним лише тоді, коли зрозуміло, для кого він призначений, у яких умовах працює та які обмеження має.",
    }
    return contexts.get(
        category,
        "Практичну користь потрібно оцінювати за перевірюваними результатами, умовами застосування та можливими обмеженнями для людей.",
    )


def _evidence_context(level: str) -> str:
    if level == "практичне застосування або конкретний приклад":
        return "Першоджерело описує приклад практичного застосування або конкретну демонстрацію. Це ще не доводить, що результат буде таким самим в інших умовах чи масштабах."
    if level == "дослідження або оцінювання потенційного застосування":
        return "Матеріал описує дослідження, тестування або оцінювання. Такі результати допомагають зрозуміти потенціал методу, але не є автоматичним доказом його широкої практичної ефективності."
    return "Матеріал вказує на перспективний напрям. Поки немає достатніх підстав стверджувати, що описане рішення вже довело практичну користь у реальних умовах."


def localize_rss_article(article: dict[str, object], translator: Translator) -> bool:
    """Translate an RSS record, retain source text, and add a cautious Ukrainian explainer.

    The original publisher title/description remain available as originalTitle and
    originalDescription. A machine translation is never presented as human-reviewed.
    """
    current_status = str(article.get("translationStatus") or "")
    if current_status in {"machine_translated", "source_ukrainian", "human_reviewed"}:
        return True

    original_title = str(article.get("originalTitle") or article.get("title") or "").strip()
    original_description = str(
        article.get("originalDescription")
        or article.get("sourceDescription")
        or article.get("summary")
        or ""
    ).strip()
    if not original_title or len(original_description) < 30:
        raise ValueError("Недостатньо вихідного тексту для якісного перекладу та пояснення.")

    clean_description = _clean_arxiv_abstract(original_description)
    translated_title = translate_to_ukrainian(original_title, translator)
    translated_description = translate_to_ukrainian(clean_description, translator)

    if len(re.findall(r"[А-Яа-яІіЇїЄєҐґ]", translated_description)) < 20:
        raise ValueError("Переклад опису надто короткий для публікації.")

    category = str(article.get("category") or "Наука і технології")
    evidence = str(article.get("evidenceLevel") or "")
    source_domain = str(article.get("sourceDomain") or "")
    feed_id = str(article.get("feedId") or "")
    is_preprint = source_domain == "arxiv.org" or feed_id.startswith("arxiv-")

    body_parts = [
        "Про що повідомляє першоджерело:\n" + translated_description,
        "Практичний контекст:\n" + _category_context(category),
        "Як оцінювати результат:\n" + _evidence_context(evidence),
    ]
    limitations = (
        "Це автоматичний переклад опису з RSS та редакційний контекст за тематикою. "
        "Повний текст дослідження, методологію й усі наведені результати окремо не перевірено. "
        "Не сприймайте цей матеріал як доказ ефективності або готову професійну рекомендацію."
    )
    if is_preprint:
        limitations += (
            " Джерело — arXiv: розміщення роботи в репозитарії не означає, що вона пройшла "
            "незалежне рецензування або була опублікована в науковому журналі."
        )
    body_parts.append("Обмеження та статус перевірки:\n" + limitations)
    body_parts.append(
        "Мова першоджерела: англійська. Український текст підготовлено локальною моделлю "
        "машинного перекладу; редактор-людина ще не перевірив переклад."
    )

    article["originalTitle"] = original_title
    article["originalDescription"] = original_description
    article["translatedDescription"] = translated_description
    article["title"] = translated_title
    article["summary"] = _shorten(translated_description)
    # A human-written body is never replaced by machine-generated copy.
    human_body_locked = (
        article.get("editorialDecisionSource") == "human"
        and bool(article.get("editorialReviewedAt"))
    )
    if not human_body_locked:
        article["body"] = "\n\n".join(body_parts)
    article["translationStatus"] = "machine_translated"
    article["translationEngine"] = "Argos Translate · offline en→uk"
    article["translationReviewed"] = False
    article["translationGeneratedAt"] = datetime.now(timezone.utc).isoformat()
    return True
