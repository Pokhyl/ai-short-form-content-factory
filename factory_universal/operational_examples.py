"""Cited business examples with a visible operation for each narration beat."""

import re
from itertools import product


# Match whole sentences in the retrieved revision before using an example.
# The narration variants are editorial translations of those sentences.
CHECKOUT = (
    (
        "scan",
        r"Selling prices are linked to the product code .*cashier merely scans this code to process a sale",
        {
            "en": (
                "A retail checkout is one example of business automation. The item code is linked to its price, so the cashier scans the code to process the sale.",
                "At a checkout, the item code is linked to its price. The cashier scans the code to process the sale.",
            ),
            "pl": (
                "Kasa w sklepie to przykład automatyzacji. Cena jest przypisana do kodu produktu. Kasjer skanuje kod, aby zarejestrować sprzedaż.",
                "Kasjer skanuje kod produktu, do którego przypisana jest cena.",
            ),
            "ru": (
                "Один из примеров автоматизации бизнеса — касса в магазине. Цена привязана к коду товара. Кассир сканирует этот код, чтобы оформить продажу.",
                "На кассе цена привязана к коду товара. Кассир сканирует этот код, чтобы оформить продажу.",
            ),
            "uk": (
                "Один із прикладів автоматизації бізнесу — касова система в магазині. Ціну товару пов’язують із його кодом. Щоб оформити продаж, касир сканує цей код.",
                "На касі ціна прив’язана до коду товару. Касир сканує цей код, щоб оформити продаж.",
            ),
        },
    ),
    (
        "payment",
        r"To make a payment, payment terminals.*touch screens",
        {
            "en": ("The customer can pay using a payment terminal. A checkout can also use a touchscreen and other equipment to handle payment.",),
            "pl": ("Do obsługi płatności można używać terminala płatniczego, ekranu dotykowego oraz innych urządzeń.",),
            "ru": ("Для оплаты кассовая система может использовать платёжный терминал, сенсорный экран и другое оборудование.",),
            "uk": ("Для оплати в касовій системі можна використовувати платіжний термінал, сенсорний екран та інше обладнання.",),
        },
    ),
    (
        "checkout",
        r"Compared to regular cash registers.*automatic updating of the inventory library stock levels when selling products",
        {
            "en": (
                "A point of sale system can automatically update inventory as products are sold. A regular register processes the sale and prints the receipt.",
                "The checkout system can also update inventory automatically as products are sold.",
            ),
            "pl": (
                "System kasowy może automatycznie aktualizować stan zapasów podczas sprzedaży. Zwykła kasa rejestruje sprzedaż i drukuje paragon.",
                "System kasowy może automatycznie aktualizować stan zapasów podczas sprzedaży.",
            ),
            "ru": (
                "При продаже кассовая система может автоматически обновлять остатки товаров. Обычная касса регистрирует продажу и печатает чек.",
                "При продаже кассовая система может автоматически обновлять остатки товаров.",
            ),
            "uk": (
                "Під час продажу касова система може автоматично оновлювати залишки товарів. Звичайний касовий апарат реєструє продаж і друкує чек.",
                "Під час продажу касова система може автоматично оновлювати залишки товарів.",
            ),
        },
    ),
)

PHOTO_RULES = {
    "scan": (
        ('incategory:"Barcode scanning"', 'cashier scanning barcode supermarket', 'product barcode handheld scanner'),
        r"\b(?:bar[ -]?codes?|scanner|self[ -](?:service|checkout))\b",
        "using a barcode scanner on a product at a checkout or stock station",
    ),
    "payment": (
        ('incategory:"Payment terminals"', 'incategory:"Contactless payment"', 'credit card reader at supermarket checkout'),
        r"\b(?:card reader|card terminal|payment terminal|contactless payment|card payment|paying|cashless payment)\b",
        "a physical payment terminal used for card or phone payments at a retail checkout",
    ),
    "checkout": (
        ('supermarket checkout register', 'supermarket point of sale cash register', 'self checkout retail'),
        r"\b(?:checkout|check-out|cash register|point of sale|pos terminal)\b",
        "a working retail checkout counter with a register or self checkout screen",
    ),
}

LABELS = {
    "en": "Example · retail checkout",
    "pl": "Przykład · kasa sklepowa",
    "ru": "Пример · касса в магазине",
    "uk": "Приклад · каса в магазині",
}


def cited_steps(source, split_sentences):
    if not source.get("revision_id") or not source.get("revision_url"):
        return []
    text = source["text"]
    spans = [sentence for paragraph in text.splitlines() for sentence in split_sentences(paragraph)]
    steps = []
    for operation, pattern, variants in CHECKOUT:
        proof = next((span for span in spans if re.search(pattern, span, re.I)), None)
        if proof is None:
            return []
        steps.append((operation, proof, text.index(proof), variants))
    return steps


def plans(source, language):
    scan, payment, checkout = source["operational_steps"]
    for steps in ((scan, checkout), (scan, payment, checkout)):
        if any(step[1] in source.get("excluded_visual_sentences", ()) for step in steps):
            continue
        for captions in product(*(step[3][language] for step in steps)):
            yield [
                {"text": caption, "source_sentence": step[1], "source_position": step[2],
                 "source_index": 0, "language": language, "operation": step[0], "process_intent": False,
                 "resolved_topic": source["title"]}
                for step, caption in zip(steps, captions, strict=True)
            ]


def photo_matches(candidate, operation):
    if candidate.get("provider") != "commons":
        return False
    title = candidate.get("depiction", "")
    caption = candidate.get("alt", "").removeprefix(title).strip()[:300]
    metadata = title + " " + caption
    rejected = r"\b(?:logo|barcode generator|demonstration board|exhibition stand|parking|diesel pump|train station|bus|prototype|museum|stock photo agency)\b"
    if operation == "checkout" and re.search(r"\b(?:weighing|scale)\b", title, re.I):
        return False
    return bool(re.search(PHOTO_RULES[operation][1], metadata, re.I) and not re.search(rejected, metadata, re.I))


def photo_score(candidate, operation):
    if not photo_matches(candidate, operation):
        return -1
    title = candidate.get("depiction", "")
    direct_scan = operation == "scan" and re.search(r"\bscann\w*\b", title, re.I) and re.search(r"\bbar[ -]?codes?\b", title, re.I)
    return 21 if direct_scan else 20
