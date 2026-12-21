#!/usr/bin/env bash
# Three calls that show the API working. Run the server first:
#   python3 manage.py runserver
set -euo pipefail
BASE="${BASE:-http://127.0.0.1:8000}"

echo "== health"
curl -s "$BASE/api/health/"; echo

echo
echo "== short trip: no fuel stop needed (under 500 miles on the free first tank)"
curl -s "$BASE/api/route/?start=Austin,TX&finish=Dallas,TX&geometry=0" | python3 -m json.tool | head -40

echo
echo "== long trip: cheapest fuel stops across three states"
curl -s "$BASE/api/route/?start=Austin,TX&finish=Los%20Angeles,CA&geometry=0" | python3 -m json.tool | head -80

echo
echo "== same trip again: zero routing API calls, served from cache"
curl -s "$BASE/api/route/?start=Austin,TX&finish=Los%20Angeles,CA&geometry=0" \
  | python3 -c "import json,sys; d=json.load(sys.stdin); print('routing_api_calls:', d['route']['routing_api_calls'], 'cached:', d['route']['cached'])"

echo
echo "== error path: unknown place"
curl -s "$BASE/api/route/?start=Nowhere,ZZ&finish=Austin,TX" | python3 -m json.tool
