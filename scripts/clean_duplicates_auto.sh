#!/bin/bash
# Script de nettoyage AUTOMATIQUE des doublons
# Supprime TOUS les doublons sauf les représentants - SANS CONFIRMATION

set -euo pipefail

IMMICH_URL="http://localhost:2283"
PLUGIN_URL="http://localhost:3001"

# Récupérer l'API key
API_KEY=$(grep IMMICH_API_KEY .env.secrets | cut -d= -f2 | tr -d ' "')

if [ -z "$API_KEY" ]; then
    echo "❌ Erreur: IMMICH_API_KEY non trouvé"
    exit 1
fi

echo "🔄 Lancement du scan..."

# Lancer le scan
SCAN_RESPONSE=$(curl -s -X POST "$PLUGIN_URL/api/v1/scan" \
  -H "Content-Type: application/json" \
  -d '{"similarity_threshold": 5, "hash_type": "phash", "hash_size": 8, "force_recompute": false}')

SUCCESS=$(echo "$SCAN_RESPONSE" | jq -r '.success')
if [ "$SUCCESS" != "true" ]; then
    echo "❌ Erreur scan: $(echo "$SCAN_RESPONSE" | jq -r '.message')"
    exit 1
fi

TOTAL_GROUPS=$(echo "$SCAN_RESPONSE" | jq '.duplicate_groups | length')
TOTAL_DUPLICATES=$(echo "$SCAN_RESPONSE" | jq -r '.total_duplicates')
TOTAL_IMAGES=$(echo "$SCAN_RESPONSE" | jq -r '.total_images')

echo "📊 Scan terminé:"
echo "   Images: $TOTAL_IMAGES | Doublons: $TOTAL_DUPLICATES | Groupes: $TOTAL_GROUPS"

if [ "$TOTAL_GROUPS" -eq 0 ]; then
    echo "✅ Aucun doublon trouvé"
    exit 0
fi

DELETED_COUNT=0
ERROR_COUNT=0

# Pour chaque groupe, supprimer tous sauf le représentant
for GROUP in $(echo "$SCAN_RESPONSE" | jq -c '.duplicate_groups[]'); do
    REP_ID=$(echo "$GROUP" | jq -r '.representative_asset_id')
    GROUP_ID=$(echo "$GROUP" | jq -r '.group_id')
    
    # Obtenir la liste des asset_ids
    ASSET_IDS=($(echo "$GROUP" | jq -r '.asset_ids[]'))
    
    echo ""
echo "Groupe $GROUP_ID:"
    echo "  Représentant: $REP_ID (CONSERVÉ)"
    
    # Collecter les IDs à supprimer (seront mis à la corbeille)
    TO_TRASH_JSON="[]"
    for ASSET_ID in "${ASSET_IDS[@]}"; do
        if [ "$ASSET_ID" != "$REP_ID" ]; then
            TO_TRASH_JSON=$(echo "$TO_TRASH_JSON" | jq --arg id "$ASSET_ID" '. + [$id]')
        fi
    done
    
    # Mettre à la corbeille (API Immich v4: DELETE /api/assets met à la corbeille)
    if [ "$TO_TRASH_JSON" != "[]" ]; then
        echo "  Mise à la corbeille..."
        if curl -s -X DELETE "$IMMICH_URL/api/assets" \
            -H "x-api-key: $API_KEY" \
            -H "Content-Type: application/json" \
            -d "$TO_TRASH_JSON" > /dev/null 2>&1; then
            COUNT=$(echo "$TO_TRASH_JSON" | jq 'length')
            echo "    ✅ $COUNT asset(s) mis à la corbeille"
            DELETED_COUNT=$((DELETED_COUNT + COUNT))
        else
            echo "    ❌ ÉCHEC"
            ERROR_COUNT=$((ERROR_COUNT + 1))
        fi
    fi
done

echo ""
echo "=========================================="
echo "✅ Nettoyage terminé!"
echo "   Assets mis à la corbeille: $DELETED_COUNT"
echo "   Échecs: $ERROR_COUNT"
echo ""

# Vider la corbeille pour suppression définitive
if [ $DELETED_COUNT -gt 0 ]; then
    read -p "Voulez-vous vider la corbeille (suppression définitive) ? (y/N) " -n 1 -r
    echo ""
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo "🗑️  Vidage de la corbeille..."
        if curl -s -X POST "$IMMICH_URL/api/trash/empty" \
            -H "x-api-key: $API_KEY" > /dev/null 2>&1; then
            echo "   ✅ Corbeille vidée - suppression définitive effectuée"
        else
            echo "   ❌ Échec du vidage de la corbeille"
        fi
    else
        echo "   ℹ️  Les assets restent dans la corbeille (peuvent être restaurés)"
        echo "   Pour vider la corbeille manuellement: POST /api/trash/empty"
    fi
fi

echo "=========================================="
