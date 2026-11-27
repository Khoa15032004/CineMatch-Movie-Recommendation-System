"""Conservative, deterministic query normalization for TMDB searches."""
import re
import unicodedata
import wordninja
from symspellpy import SymSpell, Verbosity
from importlib.resources import files
from functools import lru_cache
import math


# Common Vietnamese display titles; deliberately small, auditable mapping.
ALIASES = {
    'nguoi nhen': 'Spider-Man',
    'nguoi sat': 'Iron Man',
    'biet doi sieu anh hung': 'The Avengers',
    'ky sinh trung': 'Parasite',
    'ke huy diet': 'The Terminator',
}


def normalize_query(value):
    value = unicodedata.normalize('NFKC', str(value or '')).strip()
    return re.sub(r'\s+', ' ', value)[:120]


def accentless(value):
    value = value.replace('đ', 'd').replace('Đ', 'D')
    return ''.join(c for c in unicodedata.normalize('NFD', value)
                   if unicodedata.category(c) != 'Mn').casefold()


def search_variants(query):
    """Return a short, deduplicated list; no speculative typo substitutions."""
    cleaned = normalize_query(query)
    if not cleaned:
        return []
    variants = [cleaned]
    folded = accentless(cleaned)
    alias = ALIASES.get(folded)
    if alias:
        variants.append(alias)
    # 'ironman' -> 'iron man' is useful, but avoid broad, noisy transformations.
    compact = {'ironman': 'Iron Man', 'spiderman': 'Spider-Man',
               'batman': 'Batman', 'interstelar': 'Interstellar',
               'avenger': 'Avengers'}
    if folded in compact:
        variants.append(compact[folded])
    return list(dict.fromkeys(variants))


import math
from rapidfuzz import fuzz



def normalize_search(text):
    text = unicodedata.normalize(
        "NFKD",
        str(text or "").casefold()
    )

    text = "".join(
        char for char in text
        if not unicodedata.combining(char)
    )

    text = text.replace("đ", "d")

    # Chuan hoa ky tu & thanh and
    text = text.replace("&", " and ")

    # Loai bo ky tu dac biet
    text = re.sub(r"[^\w\s]", " ", text)

    # Loai bo khoang trang thua
    text = re.sub(r"\s+", " ", text)

    return text.strip()[:120]



def compact_search(text):
    """Loai bo khoang trang va dau phan cach."""
    return "".join(
        char for char in normalize_search(text)
        if char.isalnum()
    )





def dynamic_search_variants(query):
    original = normalize_query(query)

    if not original:
        return []

    normalized = normalize_search(original)
    words = normalized.split()
    variants = []
    seen = set()

    def add(value):
        value = value.strip()
        key = value.casefold()

        if value and key not in seen:
            variants.append(value)
            seen.add(key)

    # 1. Giu nguyen tu khoa goc
    add(original)

    # 2. Xu ly cac alias cu
    for value in search_variants(original):
        add(value)

    # 3. WordNinja xu ly doc lap
    segmented = segment_query(original)

    # 4. SymSpell xu ly tu khoa goc
    if original.isascii():
        for value in selective_correction_variants(original):
            add(value)
        corrected_original = correct_query(original)
        add(corrected_original)

    # 5. Them ket qua WordNinja
    add(segmented)

    # 6. Sua chinh ta sau khi tach tu
    if (
        original.isascii()
        and segmented != normalized
    ):
        corrected_segmented = correct_query(segmented)
        add(corrected_segmented)

    # 7. Chuan hoa tu khoa
    add(normalized)

    # 8. Co che du phong V3
    if len(words) > 1:
        add(" ".join(words[:-1]))

        if len(words[-1]) >= 5:
            add(
                " ".join(
                    words[:-1] + [words[-1][:4]]
                )
            )

        longest_word = max(words, key=len)

        if len(longest_word) >= 4:
            add(longest_word)

    elif len(normalized) >= 6:
        size = len(normalized)

        lengths = [
            max(4, round(size * 0.65)),
            5,
            max(4, round(size * 0.50)),
            4,
        ]

        for length in lengths:
            if length < size:
                add(normalized[:length])

    return variants







# Numeric equivalence is restricted to the final title token.
_NUMBER_WORDS = dict(zip(
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(),
    range(1, 21),
))
_ROMAN_NUMBERS = dict(zip(
    "I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX".split(),
    range(1, 21),
))

def numeric_title(text):
    raw = str(text or "")
    # Remove English possessive only before a numeric suffix comparison.
    normalized = normalize_search(re.sub(r"['’]s\b", "", raw, flags=re.I))
    words = normalized.split()
    if len(words) < 2:
        return None
    last = words[-1]
    number = _NUMBER_WORDS.get(last)
    raw_last = re.search(r"\b([IVX]+)\W*$", raw)
    if number is None and raw_last:
        number = _ROMAN_NUMBERS.get(raw_last.group(1))
    if number is None and last.isdecimal() and len(last) <= 2:
        number = int(last)
    if number is None:
        return None
    return " ".join(words[:-1] + [str(number)])


def exact_title_match(query, movie):
    key = compact_search(query)
    return bool(key) and any(key == compact_search(movie.get(field, ""))
                             for field in ("title", "original_title"))


def title_similarity(query, title):
    query_normal = normalize_search(query)
    title_normal = normalize_search(title)

    query_compact = compact_search(query)
    title_compact = compact_search(title)

    if not query_compact or not title_compact:
        return 0.0

    if query_compact == title_compact:
        return 100.0

    numeric_query = numeric_title(query)
    numeric_candidate = numeric_title(title)
    if numeric_query and numeric_query == numeric_candidate:
        return 100.0

    scores = [
        fuzz.ratio(
            query_normal,
            title_normal
        ),
        fuzz.ratio(
            query_compact,
            title_compact
        ),
        fuzz.token_sort_ratio(
            query_normal,
            title_normal
        ),
    ]

    # Compare titles without leading articles
    query_without_article = compact_search(
        remove_leading_article(query)
    )

    title_without_article = compact_search(
        remove_leading_article(title)
    )

    if (
        query_without_article
        and title_without_article
        and len(query_without_article) >= 5
    ):
        scores.append(
            fuzz.ratio(
                query_without_article,
                title_without_article
            ) * 0.98
        )

    # Partial title matching
    if (
        len(query_compact) >= 5
        and len(title_compact) >= len(query_compact)
    ):
        scores.append(
            fuzz.partial_ratio(
                query_compact,
                title_compact
            ) * 0.85
        )

    return max(scores)




def movie_similarity(query, movie):
    """So sanh tu khoa voi ten hien thi va ten goc."""
    return max(
        title_similarity(query, movie.get("title", "")),
        title_similarity(
            query,
            movie.get("original_title", "")
        ),
    )



def prefix_title_coverage(query, movie):
    """
    Calculate title coverage for incomplete prefix searches.
    Returns a value between 0 and 1.
    """

    query_key = compact_search(query)

    if len(query_key) < 5:
        return 0.0

    best_coverage = 0.0

    for field in ("title", "original_title"):

        title = movie.get(field) or ""

        title_keys = {
            compact_search(title),
            compact_search(
                remove_leading_article(title)
            ),
        }

        for title_key in title_keys:

            if len(title_key) <= len(query_key):
                continue

            if not title_key.startswith(query_key):
                continue

            coverage = len(query_key) / len(title_key)

            best_coverage = max(
                best_coverage,
                coverage
            )

    return best_coverage



def rank_movies(query, movies, min_similarity=60):
    if not movies:
        return []

    parsed = parse_search_query(query)

    title_query = parsed["title"]
    release_year = parsed["year"]
    sequel_number = parsed["sequel"]

    candidates = []

    # 1. Filter candidates
    for movie in movies:

        if release_year is not None:
            movie_year = str(
                movie.get("release_date") or ""
            )[:4]

            if movie_year != str(release_year):
                continue

        similarity = movie_similarity(
            title_query,
            movie
        )

        if similarity < min_similarity:
            continue

        candidates.append((movie, similarity))

    if not candidates:
        return []

    max_popularity = max(
        (
            max(0, float(m.get("popularity") or 0))
            for m, _ in candidates
        ),
        default=0
    )

    max_vote_count = max(
        (
            max(0, int(m.get("vote_count") or 0))
            for m, _ in candidates
        ),
        default=0
    )

    ranked = []

    for movie, similarity in candidates:

        popularity = max(
            0, float(movie.get("popularity") or 0)
        )

        vote_count = max(
            0, int(movie.get("vote_count") or 0)
        )

        popularity_score = (
            math.log1p(popularity)
            / math.log1p(max_popularity)
            * 100
            if max_popularity > 0
            else 0
        )

        vote_score = (
            math.log1p(vote_count)
            / math.log1p(max_vote_count)
            * 100
            if max_vote_count > 0
            else 0
        )

        # 2. Relevance weighting
        relevance = (similarity / 100) ** 2

        final_score = (
            0.80 * similarity
            + 0.10 * popularity_score * relevance
            + 0.10 * vote_score * relevance
        )
        if similarity < 100 and sequel_number is None:
    
            coverage = prefix_title_coverage(
                title_query,
                movie
            )

            final_score += 12.0 * coverage

        # 3. Exact match bonus
        if similarity == 100:
            final_score += 5

# Penalize records with very limited metadata
        if (
            vote_count == 0
            and not movie.get("release_date")
            and popularity < 1
        ):
            final_score -= 15

        # 4. Sequel matching
        if sequel_number is not None:

            if matches_sequel(movie, sequel_number):
                final_score += 10

            else:
                final_score -= 15

        ranked.append((final_score, movie))

    ranked.sort(
        key=lambda item: item[0],
        reverse=True
    )

    return [item[1] for item in ranked]





def segment_query(query):
    normalized = normalize_search(query)

    if not normalized:
        return ""

    if " " in normalized:
        return normalized

    if len(normalized) < 6:
        return normalized

    if not normalized.isascii():
        return normalized

    words = wordninja.split(normalized)

    if len(words) <= 1:
        return normalized

    # Khong chap nhan neu mat ky tu
    if "".join(words) != normalized:
        return normalized

    # Han che tach thanh cac ky tu le
    if any(len(word) < 2 for word in words):
        return normalized

    return " ".join(words)


@lru_cache(maxsize=1)
def get_symspell():
    sym_spell = SymSpell(
        max_dictionary_edit_distance=2,
        prefix_length=7
    )

    dictionary_path = files("symspellpy").joinpath(
        "frequency_dictionary_en_82_765.txt"
    )

    loaded = sym_spell.load_dictionary(
        str(dictionary_path),
        term_index=0,
        count_index=1
    )

    if not loaded:
        raise RuntimeError(
            "Cannot load SymSpell dictionary"
        )

    return sym_spell


def correct_query(query):
    normalized = normalize_search(query)

    if not normalized:
        return ""

    sym_spell = get_symspell()
    words = normalized.split()
    corrected_words = []

    for word in words:

        # Khong sua tu qua ngan hoac chua so
        if (
            len(word) < 4
            or not word.isascii()
            or not word.isalpha()
        ):
            corrected_words.append(word)
            continue

        max_distance = 1 if len(word) <= 5 else 2

        suggestions = sym_spell.lookup(
            word,
            Verbosity.TOP,
            max_edit_distance=max_distance,
            include_unknown=True
        )

        if suggestions:
            corrected_words.append(
                suggestions[0].term
            )
        else:
            corrected_words.append(word)

    return " ".join(corrected_words)


def parse_search_query(query):
    normalized = normalize_search(query)

    title_query = normalized
    release_year = None
    sequel_number = None

    # Detect release year at the end
    year_match = re.search(
        r"\s+((?:19|20)\d{2})$",
        normalized
    )

    if year_match:
        # Lazy import avoids circular import during module initialization.
        from .movie_index import load_movie_index
        if any(exact_title_match(normalized, movie) for movie in load_movie_index()):
            year_match = None

    if year_match:
        release_year = int(year_match.group(1))

        title_query = normalized[
            :year_match.start()
        ].strip()

    # Detect sequel number
    sequel_match = re.search(
        r"\s+(\d{1,2})$",
        title_query
    )

    if sequel_match:
        sequel_number = int(
            sequel_match.group(1)
        )

    return {
        "title": title_query,
        "year": release_year,
        "sequel": sequel_number,
    }


def matches_sequel(movie, sequel_number):
    if sequel_number is None:
        return True

    titles = [
        normalize_search(movie.get("title", "")),
        normalize_search(
            movie.get("original_title", "")
        ),
    ]

    for field in ("title", "original_title"):
        canonical = numeric_title(movie.get(field, ""))
        if canonical and canonical.split()[-1] == str(sequel_number):
            return True

    pattern = rf"\b{sequel_number}\b"

    return any(
        re.search(pattern, title)
        for title in titles
    )


def remove_leading_article(text):
    normalized = normalize_search(text)

    return re.sub(
        r"^(the|a|an)\s+",
        "",
        normalized
    ).strip()


def filter_search_results(
    query,
    movies,
    min_similarity=65,
    max_gap=20
):
    if not movies:
        return []

    parsed = parse_search_query(query)
    title_query = parsed["title"]
    sequel_number = parsed["sequel"]

    scored_movies = [
        (
            movie,
            movie_similarity(title_query, movie)
        )
        for movie in movies
    ]

    best_similarity = max(
        score for _, score in scored_movies
    )

    threshold = max(
        min_similarity,
        best_similarity - max_gap
    )

    filtered = [
        movie
        for movie, score in scored_movies
        if score >= threshold
    ]

    # Prefer the requested installment
    if sequel_number is not None:
        sequel_matches = [
            movie
            for movie in filtered
            if matches_sequel(
                movie,
                sequel_number
            )
        ]

        if sequel_matches:
            return sequel_matches

    return filtered



def selective_correction_variants(query):
    normalized = normalize_search(query)

    if not normalized:
        return []

    words = normalized.split()
    corrected = correct_query(normalized).split()

    if len(words) != len(corrected):
        return []

    variants = []
    seen = set()

    for index, (original, replacement) in enumerate(
        zip(words, corrected)
    ):
        if original == replacement:
            continue

        new_words = words.copy()
        new_words[index] = replacement

        variant = " ".join(new_words)

        if variant not in seen:
            variants.append(variant)
            seen.add(variant)

    return variants
