import re
from retrieve import companies_in


NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3,
    "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90
}

SCALES = {
    "hundred": 100,
    "thousand": 1000,
    "million": 1000000,
    "billion": 1000000000
}


def parse_number_words(words):
    """Convert a sequence of number words into a numeric value."""

    total = 0
    current = 0
    decimal_digits = []
    decimal_mode = False

    for word in words:
        if word == "and":
            continue

        if word == "point":
            decimal_mode = True
            continue

        if word not in NUMBER_WORDS and word not in SCALES:
            continue

        if decimal_mode:
            if word in NUMBER_WORDS and NUMBER_WORDS[word] < 10:
                decimal_digits.append(str(NUMBER_WORDS[word]))
            else:
                return None
            continue

        if word in NUMBER_WORDS:
            current += NUMBER_WORDS[word]

        elif word == "hundred":
            current = max(current, 1) * 100

        else:
            total += max(current, 1) * SCALES[word]
            current = 0

    value = total + current

    if decimal_digits:
        return str(value) + "." + "".join(decimal_digits)

    return str(value)


def normalize_number_words(text):
    """Convert written number phrases into digits."""

    pattern = re.compile(
        r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|"
        r"ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
        r"seventeen|eighteen|nineteen|twenty|thirty|forty|"
        r"fifty|sixty|seventy|eighty|ninety|hundred|thousand|"
        r"million|billion|and|point)(?:[\s-]+"
        r"(?:zero|one|two|three|four|five|six|seven|eight|nine|"
        r"ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
        r"seventeen|eighteen|nineteen|twenty|thirty|forty|"
        r"fifty|sixty|seventy|eighty|ninety|hundred|thousand|"
        r"million|billion|and|point))*\b",
        re.IGNORECASE
    )

    def replace(match):
        words = re.findall(r"[a-z]+", match.group().lower())
        value = parse_number_words(words)
        return value if value is not None else match.group()

    return pattern.sub(replace, text)


def extract_numbers(text):
    """Extract numerical values from normalized text."""

    normalized = normalize_number_words(
        str(text).replace(",", "")
    )

    return re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", normalized)


def numbers_ok(answer_text, cited_chunks):
    """Check whether numerical claims appear in cited evidence."""

    answer_numbers = extract_numbers(answer_text)

    context = " ".join(
        chunk["text"] for chunk in cited_chunks
    )

    context_numbers = extract_numbers(context)

    return all(
        number in context_numbers
        for number in answer_numbers
    )


def validate(question, out, hits):
    """Validate LLM source references and construct citations."""

    sources = out.get("sources")

    if not isinstance(sources, list) or not sources:
        return None, "No sources provided"

    if not all(
        type(number) is int and 1 <= number <= len(hits)
        for number in sources
    ):
        return None, "Invalid source number"

    cited = [
        hits[number - 1][1]
        for number in dict.fromkeys(sources)
    ]

    named = companies_in(question)

    if named:
        if any(
            chunk["company"] not in named
            for chunk in cited
        ):
            return None, "Cited an unrelated company"

    if not numbers_ok(str(out.get("answer", "")), cited):
        return None, "Answer contains unsupported numerical claims"

    citations = []
    seen = set()

    for chunk in cited:
        key = (
            chunk["company"],
            chunk["report"],
            chunk["page"],
            chunk["section"]
        )

        if key not in seen:
            seen.add(key)

            citations.append({
                "company": chunk["company"],
                "report": chunk["report"],
                "page": chunk["page"],
                "section": chunk["section"]
            })

    return citations, None