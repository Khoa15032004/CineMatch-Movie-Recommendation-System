
import json
import time
from pathlib import Path

from django.core.management.base import (
    BaseCommand,
    CommandError,
)

from recommender.tmdb_service import tmdb_get


INDEX_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "movie_title_index.json"
)


class Command(BaseCommand):

    help = "Build local movie title index from TMDB"

    def add_arguments(self, parser):
        parser.add_argument(
            "--pages",
            type=int,
            default=20
        )

        parser.add_argument(
            "--vi-pages",
            type=int,
            default=10
        )

    def handle(self, *args, **options):

        pages = options["pages"]
        vi_pages = options["vi_pages"]

        if not 1 <= pages <= 100:
            raise CommandError(
                "--pages must be between 1 and 100"
            )

        if not 0 <= vi_pages <= 100:
            raise CommandError(
                "--vi-pages must be between 0 and 100"
            )

        movies = {}

        # Giu lai du lieu index da thu thap
        if INDEX_PATH.exists():
            with INDEX_PATH.open(
                "r", encoding="utf-8"
            ) as file:
                old_movies = json.load(file)

            for movie in old_movies:
                movies[movie["id"]] = movie

        def collect(endpoint, params, total_pages, label):

            for page in range(1, total_pages + 1):

                request_params = {
                    **params,
                    "page": page,
                    "language": "vi-VN",
                }

                data = tmdb_get(
                    endpoint,
                    request_params
                )

                results = data.get("results", [])

                if not results:
                    break

                for movie in results:

                    movie_id = movie.get("id")

                    if movie_id is None:
                        continue

                    if movie.get("adult"):
                        continue

                    movies[movie_id] = {
                        "id": movie_id,
                        "title": movie.get("title", ""),
                        "original_title": movie.get(
                            "original_title", ""
                        ),
                        "release_date": movie.get(
                            "release_date", ""
                        ),
                        "popularity": movie.get(
                            "popularity", 0
                        ),
                        "vote_count": movie.get(
                            "vote_count", 0
                        ),
                        "vote_average": movie.get(
                            "vote_average", 0
                        ),
                        "poster_path": movie.get(
                            "poster_path"
                        ),
                        "overview": movie.get(
                            "overview", ""
                        ),
                        "genre_ids": movie.get(
                            "genre_ids", []
                        ),
                    }

                self.stdout.write(
                    f"{label} | "
                    f"Page {page}/{total_pages} | "
                    f"Total: {len(movies)}"
                )

                if page >= data.get(
                    "total_pages", total_pages
                ):
                    break

                time.sleep(0.25)

        # 1. Thu thap phim pho bien
        collect(
            "/movie/popular",
            {},
            pages,
            "POPULAR"
        )

        # 2. Thu thap phim co nhieu luot danh gia
        collect(
            "/discover/movie",
            {
                "sort_by": "vote_count.desc",
                "include_adult": "false",
            },
            pages,
            "MOST VOTED"
        )

        # 3. Thu thap phim tieng Viet
        collect(
            "/discover/movie",
            {
                "with_original_language": "vi",
                "sort_by": "popularity.desc",
                "include_adult": "false",
            },
            vi_pages,
            "VIETNAMESE"
        )

        # 4. Luu danh muc phim
        INDEX_PATH.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temp_path = INDEX_PATH.with_suffix(".tmp")

        with temp_path.open(
            "w", encoding="utf-8"
        ) as file:
            json.dump(
                list(movies.values()),
                file,
                ensure_ascii=False,
                indent=2
            )

        temp_path.replace(INDEX_PATH)

        self.stdout.write(
            self.style.SUCCESS(
                f"Movie index created: {len(movies)} movies"
            )
        )

        self.stdout.write(
            f"Saved to: {INDEX_PATH}"
        )
