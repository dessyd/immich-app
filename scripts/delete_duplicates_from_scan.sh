#!/bin/bash
# Script de nettoyage des doublons Immich via pHash Plugin
# Supprime TOUS les doublons sauf le représentant de chaque groupe

set -euo pipefail

IMMICH_URL="http://localhost:2283"
PLUGIN_URL="http://localhost:3001"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Récupérer l'API key
if [ -f "$SCRIPT_DIR/.env.secrets" ]; then
    API_KEY=$(grep IMMICH_API_KEY "$SCRIPT_DIR/.env.secrets" | cut -d= -f2 | tr -d ' "')
else
    echo "❌ Erreur: Fichier .env.secrets introuvable dans $SCRIPT_DIR"
    exit 1
fi

if [ -z "$API_KEY" ]; then
    echo "❌ Erreur: IMMICH_API_KEY non trouvé dans .env.secrets"
    exit 1
fi

echo "✅ API Key chargée"

# Vérifier que les services répondent
echo "🔍 Vérification des services..."
if ! curl -s -f "$PLUGIN_URL/api/v1/health" > /dev/null 2>&1; then
    echo "❌ Erreur: Le plugin pHash ne répond pas sur $PLUGIN_URL"
    exit 1
fi

if ! curl -s -f "$IMMICH_URL/api/users/me" -H "x-api-key: $API_KEY" > /dev/null 2>&1; then
    echo "❌ Erreur: Immich ne répond pas ou API key invalide"
    exit 1
fi

echo "✅ Services accessibles"
echo ""

# Lancer le scan
echo "🔄 Lancement du scan pour détecter les doublons..."
SCAN_RESPONSE=$(curl -s -X POST "$PLUGIN_URL/api/v1/scan" \
  -H "Content-Type: application/json" \
  -d '{"similarity_threshold": 5, "hash_type": "phash", "hash_size": 8, "force_recompute": false}')

# Vérifier si le scan a réussi
SUCCESS=$(echo "$SCAN_RESPONSE" | jq -r '.success')
if [ "$SUCCESS" != "true" ]; then
    echo "❌ Erreur lors du scan: $(echo "$SCAN_RESPONSE" | jq -r '.message')"
    exit 1
fi

TOTAL_GROUPS=$(echo "$SCAN_RESPONSE" | jq '.duplicate_groups | length')
TOTAL_DUPLICATES=$(echo "$SCAN_RESPONSE" | jq -r '.total_duplicates')
TOTAL_IMAGES=$(echo "$SCAN_RESPONSE" | jq -r '.total_images')

echo ""
echo "📊 Résultat du scan:"
echo "   - Images analysées: $(echo "$SCAN_RESPONSE" | jq -r '.total_images')"
echo "   - Doublons trouvés: $TOTAL_DUPLICATES"
echo "   - Groupes de doublons: $TOTAL_GROUPS"
echo ""

if [ "$TOTAL_GROUPS" -eq 0 ]; then
    echo "✅ Aucun doublon trouvé. Rien à supprimer."
    exit 0
fi

# Compter combien d'assets seront supprimés
TOTAL_TO_DELETE=0
for GROUP in $(echo "$SCAN_RESPONSE" | jq -c '.duplicate_groups[]'); do
    ASSET_COUNT=$(echo "$GROUP" | jq '.total_assets')
    TOTAL_TO_DELETE=$((TOTAL_TO_DELETE + ASSET_COUNT - 1))
done

echo "⚠️  ATTENTION: Ce script va supprimer $TOTAL_TO_DELETE assets (en gardant 1 par groupe)"
echo ""
read -p "Voulez-vous continuer ? (y/N) " -n 1 -r
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo ""
    echo "❌ Opération annulée"
    exit 0
fi
echo ""

# Mode automatique ou interactif
read -p "Mode automatique (supprimer tout sans confirmation) ? (y/N) " -n 1 -r
AUTO_MODE=false
if [[ $REPLY =~ ^[Yy]$ ]]; then
    AUTO_MODE=true
fi
echo ""

# Traiter chaque groupe
DELETED_COUNT=0
SKIPPED_COUNT=0
ERROR_COUNT=0

for GROUP in $(echo "$SCAN_RESPONSE" | jq -c '.duplicate_groups[]'); do
    GROUP_ID=$(echo "$GROUP" | jq -r '.group_id')
    REP_ID=$(echo "$GROUP" | jq -r '.representative_asset_id')
    SIMILARITY=$(echo "$GROUP" | jq -r '.average_similarity')
    
    # Extraire tous les asset_ids
    ASSET_IDS=($(echo "$GROUP" | jq -r '.asset_ids[]'))
    
    echo "============================================"
    echo "Groupe: $GROUP_ID"
    echo "  Similarité moyenne: $SIMILARITY"
    echo "  Représentant (à GARDER): $REP_ID"
    echo "  Assets dans le groupe: ${#ASSET_IDS[@]}"
    echo "--------------------------------------------"
    
    # Trouver les assets à supprimer (tous sauf le représentant)
    TO_DELETE=()
    for ASSET_ID in "${ASSET_IDS[@]}"; do
        if [ "$ASSET_ID" != "$REP_ID" ]; then
            TO_DELETE+=("$ASSET_ID")
        fi
    done
    
    if [ ${#TO_DELETE[@]} -eq 0 ]; then
        echo "  ✓ Aucun doublon à supprimer (groupe de 1 seul asset)"
        SKIPPED_COUNT=$((SKIPPED_COUNT + 1))
        continue
    fi
    
    echo "  À SUPPRIMER: ${#TO_DELETE[@]} asset(s)"
    for ASSET_ID in "${TO_DELETE[@]}"; do
        echo "    - $ASSET_ID"
    done
    echo ""
    
    if [ "$AUTO_MODE" = true ]; then
        ACTION="y"
    else
        read -p "  Supprimer ces doublons ? [y/N/s/k/q] " -n 1 -r
        ACTION=$REPLY
        echo ""
    fi
    
    case $ACTION in
        y|Y)
            for ASSET_ID in "${TO_DELETE[@]}"; do
                echo "  → Suppression de $ASSET_ID..."
                if curl -s -X DELETE "$IMMICH_URL/api/assets/$ASSET_ID" \
                    -H "x-api-key: $API_KEY" > /dev/null 2>&1; then
                    echo "     ✅ Supprimé"
                    DELETED_COUNT=$((DELETED_COUNT + 1))
                else
                    echo "     ❌ Échec de la suppression"
                    ERROR_COUNT=$((ERROR_COUNT + 1))
                fi
            done
            ;;
        s|S)
            echo "  ⏭️  Annulé pour ce groupe"
            SKIPPED_COUNT=$((SKIPPED_COUNT + 1))
            ;;
        k|K)
            # Garder tous les assets de ce groupe
            echo "  🔒 Tous les assets de ce groupe sont conservés"
            SKIPPED_COUNT=$((SKIPPED_COUNT + 1))
            ;;
        q|Q)
            echo ""
            echo "❌ Opération annulée par l'utilisateur"
            exit 0
            ;;
        *)
            echo "  ⏭️  Annulé"
            SKIPPED_COUNT=$((SKIPPED_COUNT + 1))
            ;;
    esac
done

echo ""
echo "============================================"
echo "📈 Résumé de l'opération:"
echo "   - Assets supprimés: $DELETED_COUNT"
echo "   - Groupes annulés: $SKIPPED_COUNT"
echo "   - Échecs: $ERROR_COUNT"
echo "============================================"

if [ $DELETED_COUNT -gt 0 ]; then
    echo ""
    echo "✅ Nettoyage terminé!"
else
    echo ""
    echo "ℹ️  Aucun asset supprimé"
fi

exit 0
