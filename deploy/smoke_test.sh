#!/usr/bin/env bash
# Füstteszt a telepített alkalmazáson – ez igazolja a Definition of Done-t.
# Használat: smoke_test.sh <base_url> [elvárt_verzió]
set -euo pipefail

BASE_URL="${1:-http://localhost:8080}"
EXPECTED_VERSION="${2:-}"

echo "==> Várakozás az alkalmazásra: $BASE_URL"
for i in $(seq 1 30); do
  if curl -fsS "$BASE_URL/health" >/dev/null 2>&1; then break; fi
  [ "$i" -eq 30 ] && { echo "HIBA: az alkalmazás nem indult el"; exit 1; }
  sleep 2
done

HEALTH=$(curl -fsS "$BASE_URL/health")
echo "health: $HEALTH"
echo "$HEALTH" | grep -q '"status":"ok"' || { echo "HIBA: health nem ok"; exit 1; }

if [ -n "$EXPECTED_VERSION" ]; then
  echo "$HEALTH" | grep -q "\"version\":\"$EXPECTED_VERSION\"" \
    || { echo "HIBA: nem az elvárt verzió fut ($EXPECTED_VERSION)"; exit 1; }
  echo "OK: a(z) $EXPECTED_VERSION verzió fut"
fi

SKU="SMOKE-$(date +%s)"
echo "==> Üzleti funkció: termék létrehozása ($SKU)"
CREATED=$(curl -fsS -X POST "$BASE_URL/api/products" \
  -H 'Content-Type: application/json' \
  -d "{\"sku\":\"$SKU\",\"name\":\"Füstteszt termék\",\"quantity\":3,\"min_quantity\":5}")
echo "$CREATED"
ID=$(echo "$CREATED" | grep -o '"id":[0-9]*' | cut -d: -f2)

echo "==> Készletmozgás (+10)"
curl -fsS -X POST "$BASE_URL/api/products/$ID/movements" \
  -H 'Content-Type: application/json' -d '{"delta":10}' | grep -q '"quantity":13'

echo "==> Takarítás"
curl -fsS -o /dev/null -w '%{http_code}\n' -X DELETE "$BASE_URL/api/products/$ID" | grep -q 204

echo "==> Webes felület"
curl -fsS "$BASE_URL/" | grep -q "StockLite"

echo "FÜSTTESZT SIKERES"
