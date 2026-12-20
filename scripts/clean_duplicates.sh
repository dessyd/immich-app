#!/bin/bash
# Script automatique de nettoyage des doublons Immich
# Version: 2.0
# Utilisation: ./clean_duplicates.sh [--dry-run] [--no-trash-empty] [--threshold N] [--log FILE]

set -euo pipefail

# Configuration par défaut
IMMICH_URL="http://localhost:2283"
PLUGIN_URL="http://localhost:3001"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
LOG_FILE="$ROOT_DIR/logs/clean_duplicates_$(date +%Y%m%d_%H%M%S).log"
DRY_RUN=false
EMPTY_TRASH=true
THRESHOLD=5

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --dry-run)
            DRY_RUN=true
            shift
            ;;
        --no-trash-empty)
            EMPTY_TRASH=false
            shift
            ;;
        --threshold)
            THRESHOLD="$2"
            shift 2
            ;;
        --log)
            LOG_FILE="$2"
            shift 2
            ;;
        *)
            echo "Usage: $0 [--dry-run] [--no-trash-empty] [--threshold N] [--log FILE]"
            exit 1
            ;;
    esac
done

# Créer le dossier logs s'il n'existe pas
mkdir -p "$(dirname "$LOG_FILE")"

# Rediriger toute la sortie vers le log
exec > >(tee -a "$LOG_FILE") 2>&1

echo "========================================"
echo "🧹 Immich Duplicates Cleanup"
echo "   Date: $(date)"
echo "   Mode: ${DRY_RUN:-false} (dry-run: $DRY_RUN, empty-trash: $EMPTY_TRASH)"
echo "   Threshold: $THRESHOLD"
echo "   Log: $LOG_FILE"
echo "========================================"

# Récupérer l'API key
API_KEY=$(grep IMMICH_API_KEY "$ROOT_DIR/.env.secrets" | cut -d= -f2 | tr -d ' "')
if [ -z "$API_KEY" ]; then
    echo "❌ Erreur: IMMICH_API_KEY non trouvé dans $ROOT_DIR/.env.secrets"
    exit 1
fi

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
  -d "{\"similarity_threshold\": $THRESHOLD, \"force_recompute\": true}")

SUCCESS=$(echo "$SCAN_RESPONSE" | jq -r '.success')
if [ "$SUCCESS" != "true" ]; then
    echo "❌ Erreur lors du scan: $(echo "$SCAN_RESPONSE" | jq -r '.message')"
    exit 1
fi

TOTAL_GROUPS=$(echo "$SCAN_RESPONSE" | jq '.duplicate_groups | length')
TOTAL_DUPLICATES=$(echo "$SCAN_RESPONSE" | jq -r '.total_duplicates')
TOTAL_IMAGES=$(echo "$SCAN_RESPONSE" | jq -r '.total_images')

echo "📊 Résultat du scan:"
echo "   - Images analysées: $TOTAL_IMAGES"
echo "   - Doublons trouvés: $TOTAL_DUPLICATES"
echo "   - Groupes de doublons: $TOTAL_GROUPS"
echo ""

if [ "$TOTAL_GROUPS" -eq 0 ]; then
    echo "✅ Aucun doublon trouvé. Rien à faire."
    exit 0
fi

# Compter combien d'assets seront supprimés
TOTAL_TO_DELETE=0
for GROUP in $(echo "$SCAN_RESPONSE" | jq -c '.duplicate_groups[]'); do
    ASSET_COUNT=$(echo "$GROUP" | jq '.total_assets')
    TOTAL_TO_DELETE=$((TOTAL_TO_DELETE + ASSET_COUNT - 1))
done

echo "⚠️  $TOTAL_TO_DELETE assets à supprimer (en gardant 1 par groupe)"
echo ""

if [ "$DRY_RUN" = true ]; then
    echo "🔧 Mode DRY-RUN: Affichage des actions sans exécution"
    echo ""
    echo "Groupes à traiter:"
    for GROUP in $(echo "$SCAN_RESPONSE" | jq -c '.duplicate_groups[]'); do
        GROUP_ID=$(echo "$GROUP" | jq -r '.group_id')
        REP_ID=$(echo "$GROUP" | jq -r '.representative_asset_id')
        ASSET_IDS=($(echo "$GROUP" | jq -r '.asset_ids[]'))
        
        echo "  Groupe $GROUP_ID:"
        echo "    - Représentant: $REP_ID (CONSERVÉ)"
        echo "    - À supprimer:"
        for ASSET_ID in "${ASSET_IDS[@]}"; do
            if [ "$ASSET_ID" != "$REP_ID" ]; then
                echo "      - $ASSET_ID"
            fi
        done
    done
    echo ""
    echo "✅ Mode dry-run terminé. Aucune modification apportée."
    exit 0
fi

# Traiter chaque groupe
DELETED_COUNT=0
ERROR_COUNT=0
TRASHED_ASSETS=()

for GROUP in $(echo "$SCAN_RESPONSE" | jq -c '.duplicate_groups[]'); do
    GROUP_ID=$(echo "$GROUP" | jq -r '.group_id')
    REP_ID=$(echo "$GROUP" | jq -r '.representative_asset_id')
    SIMILARITY=$(echo "$GROUP" | jq -r '.average_similarity')
    
    # Extraire tous les asset_ids
    ASSET_IDS=($(echo "$GROUP" | jq -r '.asset_ids[]'))
    
    echo "Groupe $GROUP_ID (similarité: $SIMILARITY):"
    echo "  Représentant: $REP_ID (CONSERVÉ)"
    
    # Collecter les IDs à mettre à la corbeille
    TO_TRASH=()
    for ASSET_ID in "${ASSET_IDS[@]}"; do
        if [ "$ASSET_ID" != "$REP_ID" ]; then
            TO_TRASH+=("$ASSET_ID")
            TRASHED_ASSETS+=("$ASSET_ID")
        fi
    done
    
    if [ ${#TO_TRASH[@]} -eq 0 ]; then
        echo "  ✓ Aucun doublon à supprimer"
        continue
    fi
    
    echo "  À supprimer: ${#TO_TRASH[@]} asset(s)"
    for ASSET_ID in "${TO_TRASH[@]}"; do
        echo "    - $ASSET_ID"
    done
    
    # Mettre à la corbeille (Immich v4: DELETE /api/assets met à la corbeille)
    TO_TRASH_JSON=$(printf '%s\n' "${TO_TRASH[@]}" | jq -R . | jq -s .)
    
    echo "  → Mise à la corbeille..."
    if curl -s -X DELETE "$IMMICH_URL/api/assets" \
        -H "x-api-key: $API_KEY" \
        -H "Content-Type: application/json" \
        -d "{\"ids\": $TO_TRASH_JSON}" > /dev/null 2>&1; then
        echo "    ✅ ${#TO_TRASH[@]} asset(s) mis à la corbeille"
        DELETED_COUNT=$((DELETED_COUNT + ${#TO_TRASH[@]}))
    else
        echo "    ❌ ÉCHEC"
        ERROR_COUNT=$((ERROR_COUNT + 1))
    fi
done

echo ""
echo "=========================================="
echo "✅ Nettoyage phase 1 terminé!"
echo "   Assets mis à la corbeille: $DELETED_COUNT"
echo "   Échecs: $ERROR_COUNT"
echo ""

# Vider la corbeille pour suppression définitive
if [ $DELETED_COUNT -gt 0 ] && [ "$EMPTY_TRASH" = true ]; then
    echo "🗑️  Vidage de la corbeille (suppression définitive)..."
    if curl -s -X POST "$IMMICH_URL/api/trash/empty" \
        -H "x-api-key: $API_KEY" > /dev/null 2>&1; then
        echo "   ✅ Corbeille vidée - suppression définitive effectuée"
        echo ""
        echo "   Assets définitivement supprimés:"
        for ASSET_ID in "${TRASHED_ASSETS[@]}"; do
            echo "     - $ASSET_ID"
        done
    else
        echo "   ❌ Échec du vidage de la corbeille"
        echo ""
        echo "   ⚠️  Les assets restent dans la corbeille."
        echo "   Pour vider manuellement:"
        echo "     curl -X POST $IMMICH_URL/api/trash/empty -H \"x-api-key: $API_KEY\""
    fi
fi

echo ""
echo "=========================================="
echo "📈 Résumé final:"
echo "   - Images scannées: $TOTAL_IMAGES"
echo "   - Doublons trouvés: $TOTAL_DUPLICATES"
echo "   - Groupes traités: $TOTAL_GROUPS"
echo "   - Assets supprimés: $DELETED_COUNT"
echo "   - Échecs: $ERROR_COUNT"
echo "   - Log: $LOG_FILE"
echo "=========================================="

exit 0
