#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
: "${DATABASE_URL:?Укажи DATABASE_URL отдельной учебной базы}"

run_race() {
    local mode=$1 script=$2 output
    printf '\n=== %s · %s ===\n' "$mode" "$script"
    if ! output=$(ORDER_MECHANISM="$mode" python "$script" 2>&1); then
        printf '%s\n' "$output"
        return 1
    fi
    printf '%s\n' "$output"
    if grep -Eq 'Traceback|Exception in thread' <<<"$output"; then
        printf 'Стенд сообщил об исключении\n' >&2
        return 1
    fi
    awk '
        /^прогон / {
            total++
            if ($2 == (total ":") && $3 == "успехов=1" && $5 == "заказов=1")
                passed++
        }
        END {
            if (total != 10 || passed != 10) {
                printf "Ожидалось 10 прогонов с одним успехом и одним заказом, получено %d из %d\n", passed, total > "/dev/stderr"
                exit 1
            }
        }
    ' <<<"$output"
}

for mode in lock cas; do
    python setup.py
    run_race "$mode" race.py
    python setup_stock.py
    run_race "$mode" race_stock.py
done

printf '\n=== Ограничения CHECK ===\n'
python setup.py
python -m alembic stamp base
python -m alembic upgrade head
python prove_constraints.py

printf '\n=== Стенды после установки CHECK ===\n'
run_race lock race.py
run_race cas race.py
run_race lock race_stock.py
run_race cas race_stock.py