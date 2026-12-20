#!/bin/sh
# Script d'attente pour s'assurer que le point de montage est accessible
# avant de lancer l'application Immich
# Usage: Ce script est conçu pour être utilisé comme entrypoint dans Docker
# Il attend que le volume monté soit accessible, puis exécute la commande Immich

set -e

MOUNT_POINT="/data"
MAX_ATTEMPTS=24
ATTEMPT=0
INTERVAL=5

echo "[wait-for-mount] ✅ Script de vérification du montage démarré"
echo "[wait-for-mount] Vérification de: $MOUNT_POINT"
echo "[wait-for-mount] Tentatives max: $MAX_ATTEMPTS x $INTERVAL secondes"

while [ $ATTEMPT -lt $MAX_ATTEMPTS ]; do
  ATTEMPT=$((ATTEMPT + 1))
  
  # Vérifier que le point de montage existe ET est writable
  if [ -d "$MOUNT_POINT" ] && [ -w "$MOUNT_POINT" ]; then
    # Vérifier aussi qu'on peut créer un fichier temporaire
    TEST_FILE="$MOUNT_POINT/.mount_check_$$"
    if touch "$TEST_FILE" 2>/dev/null && rm -f "$TEST_FILE" 2>/dev/null; then
      echo "[wait-for-mount] ✅ $MOUNT_POINT est prêt (tentative $ATTEMPT/$MAX_ATTEMPTS)"
      
      # Exécuter la commande principale d'Immich
      # Dans l'image immich-server:v4, la commande par défaut est "start.sh"
      echo "[wait-for-mount] Lancement de Immich..."
      exec tini -- /bin/bash -c 'start.sh'
    fi
  fi
  
  echo "[wait-for-mount] ⏳ $MOUNT_POINT non prêt, attente... (tentative $ATTEMPT/$MAX_ATTEMPTS)"
  sleep $INTERVAL
done

echo "[wait-for-mount] ❌ ERREUR: $MOUNT_POINT toujours pas prêt après $MAX_ATTEMPTS tentatives"
echo "[wait-for-mount] Vérifiez que le disque est bien monté et accessible"

# Afficher des infos de dépannage
if [ -e "$MOUNT_POINT" ]; then
  echo "[wait-for-mount] Le point de montage existe mais n'est pas writable"
  ls -la "$MOUNT_POINT" || true
else
  echo "[wait-for-mount] Le point de montage n'existe pas"
fi

exit 1
