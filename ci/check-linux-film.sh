#!/usr/bin/env bash
# Run the same tests in the local release container and the hosted jobs.
set -euo pipefail
clang -std=c11 -Wall -Wextra -Werror tests/test_film_canvas.c -o bin/check-film-canvas
bin/check-film-canvas
python3 tests/test_film_host.py
python3 tests/test_character_film.py
python3 tests/test_film_code.py
python3 tests/test_mcp_direction.py
python3 tests/test_directed_bloodshot.py
